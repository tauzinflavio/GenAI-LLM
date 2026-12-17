#!/bin/zsh
set -e
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo "Créez l'environnement Python indiqué dans README.md avant le premier lancement."
  read -k 1
  exit 1
fi
export HF_HUB_OFFLINE=1
if /usr/bin/curl --silent --fail --max-time 1 http://127.0.0.1:8785/health >/dev/null; then
  open http://127.0.0.1:8785/
  exit 0
fi
exec .venv/bin/python scripts/serve.py --port 8785 --cache 1
