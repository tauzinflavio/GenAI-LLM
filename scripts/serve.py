"""Lanceur local : mode service explicite, threads CPU bornés, aucun téléchargement.

Lit un fichier .env facultatif (clé=valeur) ; les variables déjà définies dans l'environnement priment.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env(path):
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip())


load_env(ROOT / '.env')
p = argparse.ArgumentParser()
p.add_argument('--port', type=int, default=int(os.environ.get('FRAUDLAB_PORT', 8784)))
p.add_argument('--cache', choices=['0', '1'], help='surcharge FRAUDLAB_CACHE')
a = p.parse_args()
if not 1024 <= a.port <= 65535:
    raise SystemExit('Port local attendu entre 1024 et 65535')
if a.cache is not None:
    os.environ['FRAUDLAB_CACHE'] = a.cache
os.environ['FRAUDLAB_SERVING'] = '1'
for key in ['FRAUDLAB_OPS_CONFIG', 'FRAUDLAB_LOG_DIR']:
    if key in os.environ and not Path(os.environ[key]).is_absolute():
        os.environ[key] = str(ROOT / os.environ[key])
sys.path.insert(0, str(ROOT / 'src'))
if __name__ == '__main__':
    import torch
    import uvicorn
    torch.set_num_threads(int(os.environ.get('FRAUDLAB_TORCH_THREADS', 4)))
    print(f"FraudLab sur http://127.0.0.1:{a.port}/ — cache={'on' if os.environ.get('FRAUDLAB_CACHE') == '1' else 'off'} — tableau de bord /ops", flush=True)
    uvicorn.run('app:app', host='127.0.0.1', port=a.port)
