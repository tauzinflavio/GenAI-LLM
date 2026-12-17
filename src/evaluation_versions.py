"""Bind quality results to the inference implementation that produced them."""
import hashlib
from pathlib import Path

EVALUATED_FILES = ('src/orchestrator.py', 'src/local_llm.py',
                   'src/model_roles.py',
                   'src/app.py', 'src/ops.py', 'scripts/tp09_campaign.py',
                   'configs/llm_models.json', 'configs/prompts/report_v2.txt',
                   'configs/inference_runtime.json',
                   'experiments/test_cases_tp04.jsonl')


def evaluation_fingerprints(root):
    root = Path(root)
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in EVALUATED_FILES}


def evaluation_matches(environment, root):
    # Legacy evidence remains readable, but cannot certify untracked code versions.
    return environment.get('evaluation_sha256') == evaluation_fingerprints(root)
