"""Smoke de la chaîne métier sans modèles (CI) : entrée → garde → orchestrateur → contrôle strict
→ cache → journal → métriques/SLO. Les vrais modèles sont testés localement (scripts/ci_local.sh)."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from orchestrator import Orchestrator, expected_report  # noqa: E402
from ops import Ops, ResponseCache, load_config  # noqa: E402


class Double:
    def __init__(self):
        self.calls = 0

    def call(self, facts, timeout_s, max_input_tokens):
        self.calls += 1
        return {'text': json.dumps(expected_report(facts)), 'input_tokens': 120, 'output_tokens': 25,
                'model_id': 'test/double', 'revision': 'ci'}


workers = {'writer': Double(), 'verifier': Double()}
cache = ResponseCache()
facts = {'amount': 1200, 'score': 0.95, 'needs_review': True}
with tempfile.TemporaryDirectory() as d:
    ops = Ops(Path(d) / 'ci.sqlite', Path(d) / 'logs', load_config())
    for attempt in range(3):
        key = cache.key(facts, 'mono_b', {'ci': 1})
        record = cache.get(key)
        state = 'hit'
        if record is None:
            state = 'miss'
            record = Orchestrator(workers).run({'id': 'CI', 'category': 'usual', 'facts': facts,
                                                'expected': expected_report(facts)}, 'mono_b')
            assert record['contract_pass'] and record['report']['action'] == 'review'
            cache.put(key, record)
        ops.record(request_id=f'ci-{attempt}', trace_id=record['trace_id'], endpoint='/v1/generate', strategy='mono_b',
                   http_status=200, outcome='success', contract_pass=True, seconds=0.01, calls=record['calls'] if state == 'miss' else 0,
                   fallback=False, input_tokens=120, output_tokens=25, models=['test/double'], prompt_sha256='ci',
                   config_version='ci', cache=state, error=None, cpu_percent=None, rss_mb=None)
    metrics = ops.metrics()
    assert workers['verifier'].calls == 1, 'le cache doit éviter les appels répétés'
    assert metrics['traffic']['requests'] == 3 and metrics['llmops']['cache_hits'] == 2
print('smoke chaîne métier OK : 3 requêtes, 1 appel modèle, 2 hits cache, métriques alimentées')
