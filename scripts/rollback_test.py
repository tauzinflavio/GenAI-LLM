"""TP09 : test de retour arrière local (stratégie blue/green sur un poste).

candidate (version courante, « green ») → smoke → bascule vers la version stable (tag, « blue »)
→ smoke après rollback. Chaque version tourne depuis son propre worktree Git ; les poids, données
et artefacts binaires (hors Git) sont partagés par lien symbolique en lecture.
Le point de repli est extrait par git archive, sans créer de worktree.
Usage : python scripts/rollback_test.py --stable rollback-safe-rc1
"""
import argparse
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 8793
BASE = f'http://127.0.0.1:{PORT}'
SHARED = ['models', 'data/raw', 'data/processed', 'experiments/v1/ddpm_42.pt', 'experiments/v1/generator_scaler_42.joblib',
          'experiments/v1/B1_class_weight_42_validation_scores.npy']


def get(path, body=None):
    request = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={'Content-Type': 'application/json'})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return response.status, json.load(response), time.perf_counter() - start
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {'detail': 'non_json_error_response'}
        return error.code, payload, time.perf_counter() - start


def git(*args, cwd=ROOT):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def run_version(label, tree, run_dir, commit_ref=None):
    env = {**os.environ, 'FRAUDLAB_SERVING': '1', 'HF_HUB_OFFLINE': '1', 'FRAUDLAB_DB': str(run_dir / f'{label}.sqlite'),
           'FRAUDLAB_LOG_DIR': str(run_dir / f'{label}_logs')}
    log = (run_dir / f'{label}.log').open('w')
    # Commande commune aux deux versions (le lanceur de la v1.0 ne lit pas .env).
    process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app:app', '--app-dir', str(tree / 'src'),
                                '--host', '127.0.0.1', '--port', str(PORT)], env=env, cwd=tree, stdout=log, stderr=subprocess.STDOUT)
    started = time.perf_counter()
    try:
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f'{label} arrêté, voir {run_dir}/{label}.log')
            try:
                if get('/readyz')[0] == 200:
                    break
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(1)
        ready_s = time.perf_counter() - started
        health = get('/healthz')
        ready = get('/readyz')
        inference = get('/v1/generate', {'amount': 1200, 'score': 0.95, 'needs_review': True, 'strategy': 'mono_b'})
        return {'label': label, 'commit': commit_ref or git('rev-parse', 'HEAD', cwd=tree), 'health_http': health[0],
                'service_version': health[1].get('version'), 'ready_http': ready[0], 'time_to_ready_s': ready_s,
                'inference_http': inference[0], 'contract_pass': inference[1].get('contract_pass'),
                'trace_id': inference[1].get('trace_id'), 'inference_seconds': inference[2],
                'observability_endpoint': get('/api/ops/metrics')[0]}
    finally:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        log.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stable', default='rollback-safe-rc1')
    args = parser.parse_args()
    run_dir = ROOT / 'data/rollback_run'
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True)
    stable_tree = run_dir / 'stable_worktree'
    stable_tree.mkdir()
    snapshot = subprocess.run(['git', 'archive', args.stable], cwd=ROOT, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as archive:
        archive.extractall(stable_tree, filter='data')
    try:
        for relative in SHARED:
            target = stable_tree / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.symlink_to((ROOT / relative).resolve())
        t0 = time.perf_counter()
        candidate = run_version('candidate', ROOT, run_dir)
        switch_start = time.perf_counter()
        stable = run_version('stable', stable_tree, run_dir, git('rev-parse', args.stable))
        evidence = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'strategy': 'blue/green local : une version active à la fois sur le même port ; bascule = arrêt candidate + démarrage stable',
                    'stable_ref': args.stable, 'candidate_ref': git('rev-parse', '--abbrev-ref', 'HEAD'),
                    'candidate': candidate, 'rollback_to_stable': stable,
                    'rollback_seconds_including_model_load': time.perf_counter() - switch_start,
                    'total_seconds': time.perf_counter() - t0,
                    'rollback_ok': stable['health_http'] == 200 and stable['ready_http'] == 200 and stable['inference_http'] == 200 and bool(stable['contract_pass']),
                    'note': 'Bascule locale vers le point rc1 avec les premiers correctifs système, extrait par git archive. La copie originale de Claude a échoué au contrôle système et ne sert pas de repli validé. Aucun changement de la branche GitHub.'}
        out = ROOT / 'evidence/rollback.json'
        out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
        print(json.dumps(evidence, ensure_ascii=False, indent=2))
        assert evidence['rollback_ok'], 'Rollback non validé'
    finally:
        shutil.rmtree(stable_tree)


if __name__ == '__main__':
    main()
