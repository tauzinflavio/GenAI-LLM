"""Ensure policy/routing/generation changes invalidate recorded quality."""
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from evaluation_versions import EVALUATED_FILES, evaluation_fingerprints, evaluation_matches

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    for name in EVALUATED_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('original')
    env = {'evaluation_sha256': evaluation_fingerprints(root)}
    assert evaluation_matches(env, root)
    assert not evaluation_matches({}, root), 'historical evidence must fail closed'
    for name in EVALUATED_FILES:
        path = root / name
        path.write_text('changed')
        assert not evaluation_matches(env, root), name
        path.write_text('original')
    assert evaluation_matches(env, root)
print(f'{len(EVALUATED_FILES) + 3} contrôles de provenance réussis')
