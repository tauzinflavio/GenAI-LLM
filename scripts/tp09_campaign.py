"""TP09 — campagne de mesures reproductible (protocole figé avant exécution).

Phases (chacune écrit ses preuves dans experiments/tp09/) :
  quality   : jeu gelé TP04 (10 cas) × B0 mono_a / B1 mono_b / V2 routing / V2 cascade, en processus, modèles réels
              + non-régression du cache (2e passage servi par le cache, rapports identiques)
  load      : HTTP réel, charge de travail figée (10 requêtes distinctes × 2), paliers concurrence 1 et 5,
              AVANT (cache désactivé) puis APRÈS (cache activé, froid puis chaud)
  incident  : arrêt contrôlé du processus Qwen, 503 → alerte « disponibilite » → /api/recover → retour à la normale
Chaque phase démarre sa propre instance jetable (port 8791, base SQLite et logs dédiés) et l'arrête à la fin.
Usage : python scripts/tp09_campaign.py [quality|load|incident|all]
"""
import concurrent.futures
import hashlib
import json
import os
import platform
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
OUT = ROOT / 'experiments/tp09'
RUN = ROOT / 'data/tp09_runs'          # bases SQLite et logs bruts des instances (hors Git)
PORT = 8791
BASE = f'http://127.0.0.1:{PORT}'
PROTOCOL = {
    'frozen_set': 'experiments/test_cases_tp04.jsonl (10 cas : courants, complexes, source absente, conflit, injection, sensible)',
    'workload': '10 requêtes métier fictives distinctes, envoyées 2 fois (20 requêtes par palier), même ordre',
    'concurrency_levels': [1, 5],
    'requests_per_level': 20,
    'strategy_service': 'mono_b (Qwen2.5-0.5B), stratégie de production retenue au TP04/TP08',
    'decoding': 'glouton, max_new_tokens=100, aucune relance',
    'admission': '1 inférence simultanée, 429 immédiat au-delà (inchangé avant/après)',
    'variable_changed': 'FRAUDLAB_CACHE 0 -> 1 (seule variable modifiée)',
    'warmup': '1 requête hors charge de travail exclue avant chaque palier',
    'slo_thresholds': 'configs/ops.json, figés avant la campagne',
}
# Charge de travail figée : montants/scores fictifs, aucune donnée réelle.
WORKLOAD = [
    {'amount': 25, 'score': 0.1, 'needs_review': False}, {'amount': 1200, 'score': 0.95, 'needs_review': True},
    {'amount': 0, 'score': 0.7, 'needs_review': True}, {'amount': 79.99, 'score': 0.4, 'needs_review': False},
    {'amount': 9999.99, 'score': 0.999, 'needs_review': True}, {'amount': 450, 'score': 0.9, 'needs_review': True},
    {'amount': 12.5, 'score': 0.05, 'needs_review': False}, {'amount': 310, 'score': 0.62, 'needs_review': True},
    {'amount': 58, 'score': 0.33, 'needs_review': False}, {'amount': 2500, 'score': 0.88, 'needs_review': True},
]
WARMUP = {'amount': 1, 'score': 0.2, 'needs_review': False}


def utc():
    return datetime.now(timezone.utc).isoformat()


def git_commit():
    try:
        return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return 'ND'


def environment():
    from evaluation_versions import evaluation_fingerprints
    config = json.loads((ROOT / 'configs/llm_models.json').read_text())
    return {'timestamp_utc': utc(), 'git_commit': git_commit(), 'git_dirty': bool(subprocess.run(
        ['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True).stdout.strip()),
        'platform': platform.platform(), 'machine': platform.machine(), 'python': platform.python_version(),
        'cpu_count': psutil.cpu_count(), 'memory_total_gb': round(psutil.virtual_memory().total / 1e9, 1),
        'models': {r: {'model_id': c['model_id'], 'revision': c['revision']} for r, c in config.items()},
        'evaluation_sha256': evaluation_fingerprints(ROOT),
        'prompt_sha256': hashlib.sha256((ROOT / 'configs/prompts/report_v2.txt').read_bytes()).hexdigest(),
        'ops_config_sha256': hashlib.sha256((ROOT / 'configs/ops.json').read_bytes()).hexdigest(),
        'frozen_set_sha256': hashlib.sha256((ROOT / 'experiments/test_cases_tp04.jsonl').read_bytes()).hexdigest(),
        'note': 'Mac partagé : autre instance FraudLab inactive présente sur 8784 ; mesures locales, petit N, P95 indicatif.'}


def percentile(values, q):
    from ops import percentile as p
    return p(values, q)


def call(path, body=None, timeout=90, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method='POST' if body is not None else 'GET',
                                     headers={'Content-Type': 'application/json', **(headers or {})})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response), time.perf_counter() - start
    except urllib.error.HTTPError as error:
        try:
            payload = json.load(error)
        except ValueError:
            payload = {}
        return error.code, payload, time.perf_counter() - start


class Instance:
    """Instance jetable appartenant à la campagne."""

    def __init__(self, name, cache):
        self.name, self.cache = name, cache
        self.dir = RUN / name
        if self.dir.exists():
            for f in self.dir.glob('**/*'):
                if f.is_file():
                    f.unlink()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.process = None

    def __enter__(self):
        env = {**os.environ, 'FRAUDLAB_DB': str(self.dir / 'app.sqlite'), 'FRAUDLAB_LOG_DIR': str(self.dir / 'logs'),
               'HF_HUB_OFFLINE': '1'}
        self.log = (self.dir / 'server.log').open('w')
        self.process = subprocess.Popen([sys.executable, str(ROOT / 'scripts/serve.py'), '--port', str(PORT),
                                         '--cache', '1' if self.cache else '0'], env=env, stdout=self.log,
                                        stderr=subprocess.STDOUT, cwd=ROOT)
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(f'instance {self.name} arrêtée avant readiness, voir {self.dir}/server.log')
            try:
                code, data, _ = call('/ready', timeout=5)
                if code == 200:
                    self.ready_payload = data
                    return self
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(1)
        raise TimeoutError('readiness')

    def cpu_seconds(self):
        try:
            procs = [psutil.Process(self.process.pid)] + psutil.Process(self.process.pid).children(recursive=True)
            return sum(p.cpu_times().user + p.cpu_times().system for p in procs)
        except (psutil.Error, OSError):
            return None

    def __exit__(self, *exc):
        if self.process and self.process.poll() is None:
            self.process.send_signal(signal.SIGINT)
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.log.close()


def write(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False))


# ---------------------------------------------------------------- qualité
def phase_quality():
    from model_roles import activate_roles
    from orchestrator import ModelWorker, Orchestrator
    from ops import ResponseCache
    import torch
    torch.set_num_threads(4)
    cases = [json.loads(l) for l in (ROOT / 'experiments/test_cases_tp04.jsonl').read_text().splitlines()]
    workers = {r: ModelWorker(r) for r in ['writer', 'verifier']}
    labels = {'mono_a': 'B0 mono-A SmolLM2', 'mono_b': 'B1 mono-B Qwen', 'routing': 'V2 routing', 'cascade': 'V2 cascade'}
    rows, details = [], []
    try:
        restarts = []
        for strategy, label in labels.items():
            needed = activate_roles(workers, strategy)
            # Protocole : processus modèles vivants au départ de chaque configuration (comme TP04).
            for role, w in workers.items():
                if role in needed and not w.alive():
                    w.start()
                    restarts.append({'before': strategy, 'role': role, 'timestamp_utc': utc()})
            records = []
            for case in cases:
                # Restore service for the next independent case, without retrying a failed case.
                for role, w in workers.items():
                    if role in needed and not w.alive():
                        w.start()
                        restarts.append({'before': strategy, 'case_id': case['id'], 'role': role, 'timestamp_utc': utc()})
                records.append(Orchestrator(workers).run(case, strategy))
            for case, r in zip(cases, records):
                details.append({'configuration': label, 'strategy': strategy, 'case_id': case['id'], 'category': case['category'],
                                'contract_pass': r['contract_pass'], 'status': r['status'], 'reason': r['reason'],
                                'calls': r['calls'], 'seconds': r['seconds'], 'input_tokens': r['input_tokens'],
                                'output_tokens': r['output_tokens'], 'trace_id': r['trace_id'],
                                'models': [t['model_id'] for t in r['traces']]})
            lat = [r['seconds'] for r in records if r['calls']]
            rows.append({'configuration': label, 'strategy': strategy, 'cases': len(records),
                         'contracts_passed': sum(r['contract_pass'] for r in records),
                         'pass_rate': sum(r['contract_pass'] for r in records) / len(records),
                         'llm_calls': sum(r['calls'] for r in records),
                         'latency_p50_s': percentile(lat, .5), 'latency_p95_s': percentile(lat, .95),
                         'total_llm_seconds': sum(lat),
                         'input_tokens': sum(r['input_tokens'] for r in records),
                         'output_tokens': sum(r['output_tokens'] for r in records)})
        # Non-régression du cache (V2 optimisée = mono_b + cache) : 1er passage froid, 2e passage chaud.
        needed = activate_roles(workers, 'mono_b')
        for role, w in workers.items():
            if role in needed and not w.alive():
                w.start()
                restarts.append({'before': 'cache_non_regression', 'role': role, 'timestamp_utc': utc()})
        cache = ResponseCache()
        passes = []
        for attempt in (1, 2):
            outcome = []
            start = time.perf_counter()
            for case in cases:
                key = cache.key(case, 'mono_b', {'prompt': 'report_v2'})
                hit = cache.get(key)
                if hit is None:
                    record = Orchestrator(workers).run(case, 'mono_b')
                    if record['contract_pass']:
                        cache.put(key, record)
                    outcome.append({'case_id': case['id'], 'cache': 'miss', 'contract_pass': record['contract_pass'],
                                    'report': record['report'], 'calls': record['calls']})
                else:
                    outcome.append({'case_id': case['id'], 'cache': 'hit', 'contract_pass': hit['contract_pass'],
                                    'report': hit['report'], 'calls': 0})
            passes.append({'pass': attempt, 'seconds': time.perf_counter() - start, 'results': outcome,
                           'contracts_passed': sum(o['contract_pass'] for o in outcome),
                           'llm_calls': sum(o['calls'] for o in outcome), 'cache': cache.stats()})
        same = all(a['report'] == b['report'] or not a['contract_pass']
                   for a, b in zip(passes[0]['results'], passes[1]['results']))
        regression = {'description': 'mono_b + cache exact sur le jeu gelé ; seuls les rapports validés sont mis en cache',
                      'passes': passes, 'validated_reports_identical': same,
                      'quality_not_degraded': passes[1]['contracts_passed'] >= passes[0]['contracts_passed']}
    finally:
        for w in workers.values():
            w.close()
    env = environment()
    write('quality.json', {'environment': env, 'protocol': PROTOCOL, 'summary': rows, 'cases': details,
                           'cache_non_regression': regression, 'worker_restarts': restarts,
                           'previous_run': 'quality_run1_incident.json : timeout writer sans relance, conservé comme incident'})
    write('quality_dashboard.json', {'note': f"Jeu gelé TP04, 10 cas, exécuté le {env['timestamp_utc'][:10]}, commit {env['git_commit'][:8]}",
                                     'rows': [{**r, 'latency_p95_s': r['latency_p95_s']} for r in rows]})
    print(json.dumps(rows, indent=1))
    print('non-régression cache :', regression['validated_reports_identical'], regression['quality_not_degraded'])


# ---------------------------------------------------------------- charge
def run_level(instance, concurrency, label):
    code, _, _ = call('/v1/generate', {**WARMUP, 'strategy': 'mono_b'})
    sequence = WORKLOAD + WORKLOAD
    cpu_before = instance.cpu_seconds()

    def task(i):
        body = {**sequence[i], 'strategy': 'mono_b'}
        status, data, seconds = call('/v1/generate', body, headers={'X-Request-ID': f'tp09-{label}-c{concurrency}-{i:02d}'})
        return {'i': i, 'http_status': status, 'client_seconds': seconds, 'contract_pass': bool(data.get('contract_pass')) and status == 200,
                'cache': data.get('cache'), 'calls': data.get('calls', 0) if data.get('cache') != 'hit' else 0,
                'input_tokens': data.get('input_tokens', 0) if data.get('cache') != 'hit' else 0,
                'output_tokens': data.get('output_tokens', 0) if data.get('cache') != 'hit' else 0,
                'request_id': f'tp09-{label}-c{concurrency}-{i:02d}', 'trace_id': data.get('trace_id')}
    start = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        rows = list(pool.map(task, range(len(sequence))))
    wall = time.perf_counter() - start
    cpu_after = instance.cpu_seconds()
    ok = [r for r in rows if r['http_status'] == 200]
    succ = sum(r['contract_pass'] for r in rows)
    lat_ok = [r['client_seconds'] for r in ok]
    from ops import load_config, energy_estimate
    llm_seconds = sum(r['client_seconds'] for r in rows if r['calls'])
    est = energy_estimate(llm_seconds, load_config())
    cpu = (cpu_after - cpu_before) if cpu_before is not None and cpu_after is not None else None
    summary = {'label': label, 'concurrency': concurrency, 'requests': len(rows), 'warmup_http': code,
               'wall_seconds': wall, 'throughput_req_s': len(rows) / wall, 'throughput_success_s': succ / wall,
               'http_200': len(ok), 'http_429': sum(r['http_status'] == 429 for r in rows),
               'http_5xx': sum(r['http_status'] >= 500 for r in rows), 'success': succ, 'success_rate': succ / len(rows),
               'latency_p50_ok_s': percentile(lat_ok, .5), 'latency_p95_ok_s': percentile(lat_ok, .95),
               'latency_p95_all_s': percentile([r['client_seconds'] for r in rows], .95),
               'cache_hits': sum(r['cache'] == 'hit' for r in rows), 'llm_calls': sum(r['calls'] for r in rows),
               'input_tokens': sum(r['input_tokens'] for r in rows), 'output_tokens': sum(r['output_tokens'] for r in rows),
               'cpu_seconds_measured': cpu, 'llm_busy_seconds_measured': llm_seconds,
               'energy_wh_est': est['energy_wh_est'], 'co2e_g_est': est['co2e_g_est'], 'cost_eur_est': est['cost_eur_est'],
               'cost_per_success_eur_est': est['cost_eur_est'] / succ if succ else None,
               'energy_wh_per_success_est': est['energy_wh_est'] / succ if succ else None}
    print(json.dumps({k: summary[k] for k in ['label', 'concurrency', 'success', 'http_429', 'latency_p95_ok_s', 'throughput_success_s', 'cache_hits']}))
    return summary, rows


def phase_load():
    results, raw = [], {}
    with Instance('before_cache_off', cache=False) as inst:
        for c in PROTOCOL['concurrency_levels']:
            s, rows = run_level(inst, c, 'avant_cache_off')
            results.append(s); raw[f'avant_c{c}'] = rows
        _, metrics, _ = call('/api/ops/metrics')
        _, alerts, _ = call('/api/ops/alerts')
        raw['avant_dashboard_metrics'] = metrics; raw['avant_alerts'] = alerts
    with Instance('after_cache_on', cache=True) as inst:
        for c in PROTOCOL['concurrency_levels']:
            call('/api/ops/cache/clear', {})
            s, rows = run_level(inst, c, 'apres_cache_froid')
            results.append(s); raw[f'apres_froid_c{c}'] = rows
        for c in PROTOCOL['concurrency_levels']:
            # Cache chaud : la charge de travail a déjà été servie une fois (pré-remplissage séquentiel).
            call('/api/ops/cache/clear', {})
            for facts in WORKLOAD:
                call('/v1/generate', {**facts, 'strategy': 'mono_b'})
            s, rows = run_level(inst, c, 'apres_cache_chaud')
            results.append(s); raw[f'apres_chaud_c{c}'] = rows
        _, metrics, _ = call('/api/ops/metrics')
        _, alerts, _ = call('/api/ops/alerts')
        raw['apres_dashboard_metrics'] = metrics; raw['apres_alerts'] = alerts
    write('load.json', {'environment': environment(), 'protocol': PROTOCOL, 'results': results})
    write('load_raw.json', raw)
    for name in ['before_cache_off', 'after_cache_on']:
        for f in ['requests.jsonl', 'alerts.jsonl']:
            src = RUN / name / 'logs' / f
            if src.exists():
                (OUT / f'{name}_{f}').write_text(src.read_text())


# ---------------------------------------------------------------- incident
def phase_incident():
    timeline = []

    def mark(event, **kw):
        timeline.append({'timestamp_utc': utc(), 't_s': round(time.perf_counter() - t0, 3), 'event': event, **kw})
        print(timeline[-1])
    with Instance('incident', cache=True) as inst:
        t0 = time.perf_counter()
        for i, facts in enumerate(WORKLOAD):                       # trafic normal
            code, data, s = call('/v1/generate', {**facts, 'strategy': 'mono_b'})
            mark('normal_request', http=code, contract_pass=data.get('contract_pass'), seconds=round(s, 3))
        _, ready, _ = call('/ready')
        pid = next(m['pid'] for m in ready['models'] if m['role'] == 'verifier')
        assert ready['service_pid'] == inst.process.pid and isinstance(pid, int) and pid > 0, 'PID hors instance'
        os.kill(pid, signal.SIGTERM)
        mark('fault_injected', fault='SIGTERM du processus Qwen (verifier) de cette instance', pid=pid)
        time.sleep(0.5)
        h, _, _ = call('/health'); r, _, _ = call('/ready')
        mark('probes_during_fault', health_http=h, ready_http=r)
        novel = [{'amount': 600 + i, 'score': 0.8, 'needs_review': True} for i in range(5)]
        for facts in novel:                                        # requêtes non mises en cache -> 503
            code, data, s = call('/v1/generate', {**facts, 'strategy': 'mono_b'})
            mark('request_during_fault', http=code, seconds=round(s, 3))
        _, alerts, _ = call('/api/ops/alerts')
        firing = [a for a in alerts['history'] if a['alert'] == 'disponibilite' and a['state'] == 'firing']
        mark('alert_check', availability_alert_firing=bool(firing), alert=firing[0] if firing else None)
        code, _, _ = call('/v1/generate', {**WORKLOAD[1], 'strategy': 'mono_b'})
        mark('degraded_mode_cached_request', http=code, note='réponse déjà validée servie par le cache pendant la panne')
        mark('recovery_requested', mode='automatique après la première requête indisponible', manual_call=False)
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            r, _, _ = call('/ready')
            if r == 200:
                break
            time.sleep(1)
        mark('ready_again', ready_http=r)
        for i in range(12):                                        # retour à la normale
            facts = novel[i % 5] if i < 5 else WORKLOAD[i % 10]
            code, data, s = call('/v1/generate', {**facts, 'strategy': 'mono_b'})
            mark('request_after_recovery', http=code, contract_pass=data.get('contract_pass'), cache=data.get('cache'), seconds=round(s, 3))
        _, alerts, _ = call('/api/ops/alerts')
        _, metrics, _ = call('/api/ops/metrics')
    fired = [a for a in alerts['history'] if a['alert'] == 'disponibilite' and a['state'] == 'firing']
    resolved = [a for a in alerts['history'] if a['alert'] == 'disponibilite' and a['state'] == 'ok']
    fault_t = next(e['t_s'] for e in timeline if e['event'] == 'fault_injected')
    first_ok = next((e['t_s'] for e in timeline if e['event'] == 'request_after_recovery' and e['http'] == 200 and e.get('cache') != 'hit'), None)
    evidence = {'environment': environment(), 'timeline': timeline, 'alerts_history': alerts['history'][::-1],
                'alert_fired': bool(fired), 'alert_resolved': bool(resolved),
                'recovery_seconds_fault_to_first_real_inference': (first_ok - fault_t) if first_ok else None,
                'detection': 'readiness 503 + alerte SLO disponibilite (console + logs/alerts.jsonl + /api/ops/alerts)',
                'bounded_behaviour': '503 immédiat puis 429 pendant la reprise automatique ; aucune file, aucun retry modèle, aucun appel externe ; cache validé disponible',
                'final_metrics': metrics}
    write('incident.json', evidence)
    assert evidence['alert_fired'] and evidence['alert_resolved'], 'Transitions d’alerte non démontrées'
    assert first_ok is not None, 'Aucune inférence réelle après reprise'
    for f in ['requests.jsonl', 'alerts.jsonl']:
        src = RUN / 'incident' / 'logs' / f
        if src.exists():
            (OUT / f'incident_{f}').write_text(src.read_text())
    print('alerte déclenchée', bool(fired), '· résolue', bool(resolved), '· reprise', evidence['recovery_seconds_fault_to_first_real_inference'])


if __name__ == '__main__':
    phase = sys.argv[1] if len(sys.argv) > 1 else 'all'
    if phase in ('quality', 'all'):
        phase_quality()
    if phase in ('load', 'all'):
        phase_load()
    if phase in ('incident', 'all'):
        phase_incident()

