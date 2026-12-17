"""Local HTTP recovery check with model doubles; not a real-model quality test."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
run = tempfile.TemporaryDirectory()
os.environ['FRAUDLAB_DB'] = str(Path(run.name) / 'app.sqlite')
os.environ['FRAUDLAB_LOG_DIR'] = str(Path(run.name) / 'logs')
os.environ['FRAUDLAB_SERVING'] = '0'
os.environ['FRAUDLAB_CACHE'] = '0'
import app
import asyncio

class Worker:
    process = None
    def __init__(self, fail=False):
        self.ready = True
        self.fail = fail
    def alive(self):
        return self.ready
    def start(self):
        time.sleep(1)
        self.ready = True
    def close(self):
        self.ready = False
    def call(self, facts, *args, **kwargs):
        if self.fail:
            self.fail = False
            self.ready = False
            raise TimeoutError('controlled_timeout')
        return {'text': json.dumps(app.expected_report(facts)), 'input_tokens': 10,
                'output_tokens': 10, 'model_id': 'test/double', 'revision': 'test'}

app.WORKERS.update(writer=Worker(), verifier=Worker(True))
async def call(path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else b''
    messages = []
    received = False
    async def receive():
        nonlocal received
        if not received:
            received = True
            return {'type': 'http.request', 'body': body, 'more_body': False}
        await asyncio.Event().wait()
    async def send(message):
        messages.append(message)
    scope = {'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
             'method': 'POST' if payload is not None else 'GET', 'scheme': 'http',
             'path': path, 'raw_path': path.encode(), 'query_string': b'', 'root_path': '',
             'headers': [(b'host', b'127.0.0.1:8793'), (b'content-type', b'application/json'),
                         (b'content-length', str(len(body)).encode())],
             'client': ('127.0.0.1', 12345), 'server': ('127.0.0.1', 8793)}
    await app.app(scope, receive, send)
    status = next(m['status'] for m in messages if m['type'] == 'http.response.start')
    data = b''.join(m.get('body', b'') for m in messages if m['type'] == 'http.response.body')
    return status, json.loads(data)

async def check():
    payload = {'amount': 20, 'score': .1, 'needs_review': False, 'strategy': 'mono_b'}
    failed, failed_body = await call('/v1/generate', payload)
    assert failed_body['calls'] == 1 and failed_body['usage_complete'] is False
    recovering, _ = await call('/ready')
    for _ in range(50):
        ready, _ = await call('/ready')
        if ready == 200:
            break
        await asyncio.sleep(.1)
    success, body = await call('/v1/generate', payload)
    assert (failed, recovering, ready, success) == (504, 503, 200, 200)
    assert body['contract_pass']
    assert not app.WORKERS['writer'].alive(), 'unused model must remain unloaded'
    result = {'transport': 'ASGI in-process, no network socket', 'model_double': True, 'failed_http': failed, 'recovering_ready_http': recovering,
              'recovered_ready_http': ready, 'next_request_http': success, 'contract_pass': body['contract_pass']}
    (ROOT / 'evidence/http_recovery_recheck.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
try:
    asyncio.run(check())
finally:
    for worker in app.WORKERS.values():
        worker.close()
    run.cleanup()
