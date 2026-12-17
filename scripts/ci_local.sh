#!/usr/bin/env bash
# CI locale complète : mêmes étapes que GitHub Actions + smoke HTTP réel avec les modèles.
# Usage : bash scripts/ci_local.sh   (depuis la racine, après .venv et src/prepare_demo.py)
set -euo pipefail
PY=${PY:-.venv/bin/python}
PORT=${PORT:-8792}
echo "== compilation";        $PY -m compileall -q src scripts tests tools
echo "== tests ops";          $PY tests/check_ops.py | grep -v '^\[ALERTE'
echo "== reprise API";         $PY tests/check_recovery.py
echo "== profils mémoire";     $PY tests/check_model_roles.py
echo "== orchestration";      $PY tests/check_orchestrator.py
echo "== provenance évaluation"; $PY tests/check_evaluation_versions.py
echo "== versions + gate";    $PY tests/check_versions.py
echo "== smoke chaîne";       $PY tests/check_contract_smoke.py
if ls models/verifier/*.safetensors >/dev/null 2>&1; then
  echo "== smoke HTTP réel (port $PORT)"
  RUN=$(mktemp -d)
  FRAUDLAB_DB=$RUN/app.sqlite FRAUDLAB_LOG_DIR=$RUN/logs HF_HUB_OFFLINE=1 $PY scripts/serve.py --port "$PORT" --cache 1 >"$RUN/server.log" 2>&1 &
  SERVER=$!
  trap 'kill -INT $SERVER 2>/dev/null || true; wait $SERVER 2>/dev/null || true' EXIT
  for _ in $(seq 1 120); do curl -sf "http://127.0.0.1:$PORT/ready" >/dev/null && break; sleep 2; done
  $PY scripts/service_checks.py smoke --base-url "http://127.0.0.1:$PORT" --output "${SMOKE_OUT:-evidence/ci_smoke.json}"
  $PY - "${SMOKE_OUT:-evidence/ci_smoke.json}" <<'PYEOF'
import json, sys
e = json.load(open(sys.argv[1]))
assert e['health_http'] == 200 and e['ready_http'] == 200 and e['inference_http'] == 200 and e['contract_pass'], e
print('smoke HTTP réel OK', e['trace_id'])
PYEOF
else
  echo "== modèles absents : smoke HTTP réel ignoré (lancer src/prepare_demo.py)"
fi
echo "CI locale : SUCCÈS"

