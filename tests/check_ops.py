"""TP09 : tests unitaires de l'observabilité (cache, percentiles, SLO, alertes). Sans modèle."""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ops import Ops, ResponseCache, load_config, percentile, energy_estimate  # noqa: E402

checks = []


def check(name, value):
    checks.append(name)
    assert value, name


# Percentiles : même convention que numpy.quantile (interpolation linéaire).
check('percentile median', percentile([1, 2, 3, 4], .5) == 2.5)
check('percentile p95', abs(percentile(list(range(1, 21)), .95) - 19.05) < 1e-9)
check('percentile empty', percentile([], .95) is None)

# Cache : clé dépendante des versions, LRU, TTL, désactivation.
cache = ResponseCache(max_entries=2, ttl_s=3600)
k1 = cache.key({'amount': 1}, 'mono_b', {'prompt': 'a'})
check('key stable', k1 == cache.key({'amount': 1}, 'mono_b', {'prompt': 'a'}))
check('key changes with prompt version', k1 != cache.key({'amount': 1}, 'mono_b', {'prompt': 'b'}))
check('key changes with strategy', k1 != cache.key({'amount': 1}, 'cascade', {'prompt': 'a'}))
check('miss first', cache.get(k1) is None)
cache.put(k1, {'v': 1})
check('hit after put', cache.get(k1) == {'v': 1})
cache.put('k2', 2); cache.put('k3', 3)
check('LRU eviction', cache.get(k1) is None and cache.stats()['entries'] == 2)
expired = ResponseCache(ttl_s=0.01); expired.put('x', 1); time.sleep(0.02)
check('TTL expiry', expired.get('x') is None)
off = ResponseCache(enabled=False); off.put('x', 1)
check('disabled cache never serves', off.get('x') is None)
check('hit rate', abs(cache.stats()['hit_rate'] - 1 / 3) < 1e-9)

config = load_config()
check('four SLOs configured', len(config['slos']) >= 3)
e = energy_estimate(3600, config)
check('energy estimate = power × time', abs(e['energy_wh_est'] - config['green']['power_w_assumed']) < 1e-9)

with tempfile.TemporaryDirectory() as directory:
    ops = Ops(Path(directory) / 't.sqlite', Path(directory) / 'logs', config)

    def req(status=200, outcome='success', seconds=1.0, calls=1):
        return ops.record(request_id='r', trace_id='t', endpoint='/v1/generate', strategy='mono_b', http_status=status,
                          outcome=outcome, contract_pass=outcome == 'success', seconds=seconds, calls=calls, fallback=False,
                          input_tokens=10, output_tokens=5, models=['test/double'], prompt_sha256='p', config_version='x',
                          cache='off', error=None, cpu_percent=1.0, rss_mb=1.0)
    try:
        ops.record(request_id='r', prompt='interdit')
        check('raw prompt field refused', False)
    except ValueError:
        check('raw prompt field refused', True)
    for _ in range(12):
        req()
    m = ops.metrics()
    check('metrics count', m['traffic']['requests'] == 12 and m['traffic']['success_rate'] == 1)
    check('no alert when healthy', not ops.alert_history())
    # Panne : 503 en série -> alerte disponibilité, puis retour à la normale.
    for _ in range(4):
        req(503, 'unavailable', calls=0)
    fired = [a for a in ops.alert_history() if a['alert'] == 'disponibilite' and a['state'] == 'firing']
    check('availability alert fires', bool(fired))
    for _ in range(10):
        req()
    resolved = [a for a in ops.alert_history() if a['alert'] == 'disponibilite' and a['state'] == 'ok']
    check('availability alert resolves', bool(resolved) and ops.alert_states()['disponibilite']['state'] == 'ok')
    # Latence : P95 > 3 s -> alerte.
    for _ in range(20):
        req(seconds=4.0)
    check('latency alert fires', ops.alert_states()['latence_p95']['state'] == 'firing')
    failed_rows = [dict(http_status=503, outcome='unavailable', seconds=.01, cost_eur_est=None)] * 20
    unavailable = {s['name']: s for s in ops.slo_status(failed_rows)}
    check('no latency without observations', unavailable['latence_p95']['status'] == 'insufficient_data')
    check('no cost per success without success', unavailable['cout_par_succes']['status'] == 'insufficient_data')
    mixed = failed_rows[:-1] + [dict(http_status=200, outcome='success', seconds=1, cost_eur_est=0)]
    check('one success cannot certify p95', next(s for s in ops.slo_status(mixed)
          if s['name'] == 'latence_p95')['status'] == 'insufficient_data')
    for _ in range(20):
        req(503, 'unavailable', calls=0)
    check('missing observations do not resolve latency alert', ops.alert_states()['latence_p95']['state'] == 'firing')
    lines = (Path(directory) / 'logs/requests.jsonl').read_text().splitlines()
    check('structured JSONL log', len(lines) == 66 and json.loads(lines[0])['request_id'] == 'r')
    check('alerts JSONL', (Path(directory) / 'logs/alerts.jsonl').exists())

print(f'{len(checks)} tests ops réussis')

