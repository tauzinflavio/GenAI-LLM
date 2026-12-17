"""Memory profile and strategy dependencies, independent of model weights."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from model_roles import required_roles, activate_roles

class Worker:
    def __init__(self):
        self.ready = True
        self.closed = 0
    def alive(self): return self.ready
    def close(self): self.ready = False; self.closed += 1

assert required_roles('mono_a') == ('writer',)
assert required_roles('mono_b') == ('verifier',)
assert required_roles('routing') == required_roles('cascade') == ('writer', 'verifier')
try:
    required_roles('unknown')
    raise AssertionError('unsupported strategy accepted')
except ValueError:
    pass
workers = {r: Worker() for r in ('writer', 'verifier')}
assert activate_roles(workers, 'cascade') == ('writer', 'verifier')
assert all(w.alive() for w in workers.values())
activate_roles(workers, 'mono_b')
assert not workers['writer'].alive() and workers['verifier'].alive()
activate_roles(workers, 'mono_b')
assert workers['writer'].closed == 1
workers['writer'].ready = True
activate_roles(workers, 'mono_a')
assert workers['writer'].alive() and not workers['verifier'].alive()
print('Profils mémoire vérifiés : un modèle par baseline, deux pour le Multi-LLM')
