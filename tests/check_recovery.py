"""Exercise the API's actual recovery functions without loading model weights."""
import ast
import threading
from pathlib import Path

tree = ast.parse((Path(__file__).resolve().parents[1] / 'src/app.py').read_text())
functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
             and n.name in {'finish_inference', 'restart_failed_workers'}]
assert len(functions) == 2
events = []
done = threading.Event()

class Worker:
    def __init__(self, alive=True, fail=False):
        self.ready = alive
        self.fail = fail
        self.starts = 0
    def alive(self):
        return self.ready
    def start(self):
        self.starts += 1
        if self.fail:
            raise RuntimeError('load_failed')
        self.ready = True

lock = threading.Lock()
workers = {'writer': Worker(False), 'verifier': Worker(False)}
class Threads:
    @staticmethod
    def Thread(target, **kwargs):
        def run():
            try:
                target()
            finally:
                done.set()
        return threading.Thread(target=run, **kwargs)

scope = {'threading': Threads, 'WORKERS': workers, 'SERVICE_LOCK': lock, 'RECOVERING': False,
         'PRODUCTION_ROLES': ('verifier',), 'RECOVERY_ROLES': ('verifier',),
         'persist': lambda kind, payload: events.append(payload), 'ModelWorker': Worker}
exec(compile(ast.Module(body=functions, type_ignores=[]), '<api recovery>', 'exec'), scope)
lock.acquire()
scope['finish_inference']()
assert done.wait(2)
assert workers['verifier'].starts == 1 and workers['writer'].starts == 0
assert workers['verifier'].alive() and not lock.locked() and not scope['RECOVERING']
assert events[-1]['status'] == 'ready'
lock.acquire()
scope['finish_inference']()
assert not lock.locked() and workers['verifier'].starts == 1
workers['verifier'].ready = False
workers['verifier'].fail = True
done.clear()
lock.acquire()
scope['finish_inference']()
assert done.wait(2)
assert events[-1]['status'] == 'failed' and not lock.locked() and not scope['RECOVERING']
assert workers['verifier'].starts == 2, 'one attempt per recovery, no retry loop'
print('Reprise API vérifiée : worker arrêté, worker sain, échec de chargement, verrou libéré')
