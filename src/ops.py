"""TP09 — observabilité légère : logs structurés, métriques, SLO, alertes et cache exact.

Aucune dépendance au modèle : ce module est testé en CI avec des doubles.
Règles : jamais de prompt brut, de sortie libre ni de référence client dans les journaux.
"""
import hashlib
import json
import os
import sqlite3
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def utc():
    return datetime.now(timezone.utc).isoformat()


def load_config(path=None):
    path = Path(path or os.environ.get('FRAUDLAB_OPS_CONFIG', ROOT / 'configs/ops.json'))
    return json.loads(path.read_text())


def percentile(values, q):
    """Percentile par interpolation linéaire (même convention que numpy.quantile)."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def energy_estimate(seconds, config):
    """Estimation conditionnelle : durée mesurée × puissance supposée. Jamais une mesure électrique."""
    green = config['green']
    wh = seconds * green['power_w_assumed'] / 3600
    return {'energy_wh_est': wh,
            'co2e_g_est': wh / 1000 * green['carbon_g_per_kwh'],
            'cost_eur_est': wh / 1000 * green['electricity_eur_per_kwh']}


class ResponseCache:
    """Cache exact applicatif, LRU + TTL. La clé inclut faits, stratégie, révisions des modèles,
    empreinte du prompt et politique : un changement de version invalide naturellement le cache.
    Accès local mono-analyste : pas de périmètre multi-utilisateur à séparer (à ajouter sinon)."""

    def __init__(self, max_entries=256, ttl_s=3600, enabled=True):
        self.max_entries = max_entries
        self.ttl_s = ttl_s
        self.enabled = enabled
        self._data = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(facts, strategy, versions):
        payload = json.dumps({'facts': facts, 'strategy': strategy, 'versions': versions},
                             sort_keys=True, ensure_ascii=False, allow_nan=False)
        return hashlib.sha256(payload.encode()).hexdigest()

    def get(self, key):
        if not self.enabled:
            return None
        with self._lock:
            entry = self._data.get(key)
            if entry is None or time.monotonic() - entry[0] > self.ttl_s:
                if entry is not None:
                    del self._data[key]
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return entry[1]

    def put(self, key, value):
        if not self.enabled:
            return
        with self._lock:
            self._data[key] = (time.monotonic(), value)
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)

    def clear(self):
        with self._lock:
            self._data.clear()
            self.hits = 0
            self.misses = 0

    def stats(self):
        total = self.hits + self.misses
        return {'enabled': self.enabled, 'entries': len(self._data), 'hits': self.hits, 'misses': self.misses,
                'hit_rate': self.hits / total if total else None, 'max_entries': self.max_entries, 'ttl_s': self.ttl_s}


class Ops:
    """Journal des requêtes IA + évaluation des SLO + machine d'état des alertes."""

    FIELDS = ['request_id', 'trace_id', 'timestamp_utc', 'endpoint', 'strategy', 'http_status', 'outcome',
              'contract_pass', 'seconds', 'calls', 'fallback', 'input_tokens', 'output_tokens', 'models',
              'prompt_sha256', 'config_version', 'cache', 'error', 'energy_wh_est', 'co2e_g_est', 'cost_eur_est',
              'cpu_percent', 'rss_mb']

    def __init__(self, db_path, log_dir, config=None, clock=time.time):
        self.db_path = Path(db_path)
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.config = config or load_config()
        self.clock = clock
        self._lock = threading.Lock()
        self.started = clock()
        with sqlite3.connect(self.db_path) as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS ops_requests (ts REAL, payload TEXT)')
            connection.execute('CREATE TABLE IF NOT EXISTS ops_alerts (ts REAL, payload TEXT)')
            connection.execute('CREATE TABLE IF NOT EXISTS ops_alert_state (name TEXT PRIMARY KEY, state TEXT, since TEXT)')

    # ---------- écriture ----------
    def _append(self, filename, record):
        with (self.log_dir / filename).open('a') as stream:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + '\n')

    def record(self, **fields):
        unknown = set(fields) - set(self.FIELDS)
        if unknown:
            raise ValueError(f'champs non autorisés dans le journal : {sorted(unknown)}')
        record = {k: fields.get(k) for k in self.FIELDS}
        record['timestamp_utc'] = record['timestamp_utc'] or utc()
        if record['seconds'] is not None and record['energy_wh_est'] is None and record['calls']:
            record.update(energy_estimate(record['seconds'], self.config))
        with self._lock:
            self._append('requests.jsonl', record)
            with sqlite3.connect(self.db_path, timeout=20) as connection:
                connection.execute('INSERT INTO ops_requests VALUES (?, ?)', (self.clock(), json.dumps(record)))
            self.evaluate_alerts()
        return record

    def recent(self, limit):
        with sqlite3.connect(self.db_path, timeout=20) as connection:
            rows = connection.execute('SELECT payload FROM ops_requests ORDER BY rowid DESC LIMIT ?', (limit,)).fetchall()
        return [json.loads(r[0]) for r in rows][::-1]

    # ---------- métriques ----------
    def metrics(self, window=None):
        window = window or self.config['dashboard_window_requests']
        rows = self.recent(window)
        n = len(rows)
        succeeded = [r for r in rows if r['outcome'] == 'success']
        admitted = [r for r in rows if r['http_status'] not in (429,)]
        latencies = [r['seconds'] for r in rows if r['seconds'] is not None and r['http_status'] == 200]
        stamps = self._ts(rows)
        span = (max(stamps) - min(stamps)) if n > 1 and max(stamps) > min(stamps) else None
        by_model = {}
        for r in rows:
            for model in r.get('models') or []:
                by_model[model] = by_model.get(model, 0) + 1
        cost = sum(r.get('cost_eur_est') or 0 for r in rows)
        energy = sum(r.get('energy_wh_est') or 0 for r in rows)
        llm_rows = [r for r in rows if r['calls']]
        return {
            'window_requests': n,
            'traffic': {'requests': n, 'req_per_s': n / span if span else None,
                        'success_rate': len(succeeded) / n if n else None,
                        'error_rate': sum(r['http_status'] >= 500 for r in rows) / n if n else None,
                        'timeouts': sum(r['http_status'] == 504 for r in rows),
                        'rejected_429': sum(r['http_status'] == 429 for r in rows),
                        'unavailable_503': sum(r['http_status'] == 503 for r in rows)},
            'latency_s': {'p50': percentile(latencies, .5), 'p95': percentile(latencies, .95),
                          'p99_indicative': percentile(latencies, .99) if len(latencies) >= 100 else None,
                          'samples': len(latencies)},
            'llmops': {'input_tokens': sum(r['input_tokens'] or 0 for r in rows),
                       'output_tokens': sum(r['output_tokens'] or 0 for r in rows),
                       'llm_calls': sum(r['calls'] or 0 for r in rows),
                       'calls_by_model': by_model,
                       'fallback_rate': (sum(bool(r['fallback']) for r in llm_rows) / len(llm_rows)) if llm_rows else None,
                       'cache_hits': sum(r['cache'] == 'hit' for r in rows),
                       'cache_hit_rate': (sum(r['cache'] == 'hit' for r in admitted) / len(admitted)) if admitted else None},
            'finops_green_estimated': {'energy_wh_est': energy, 'co2e_g_est': energy / 1000 * self.config['green']['carbon_g_per_kwh'],
                                       'cost_eur_est': cost, 'cost_per_success_eur_est': cost / len(succeeded) if succeeded else None,
                                       'api_cost_eur_measured': 0.0, 'method': self.config['green']['method']},
            'saturation': {'last_cpu_percent': rows[-1]['cpu_percent'] if rows else None,
                           'last_rss_mb': rows[-1]['rss_mb'] if rows else None,
                           'admission_concurrency': 1},
            'slo': self.slo_status(rows),
            'alerts': self.alert_states(),
        }

    def _ts(self, rows):
        # Horodatage SQLite non exposé : se rabattre sur ISO-8601 du journal.
        return [datetime.fromisoformat(r['timestamp_utc']).timestamp() for r in rows]

    # ---------- SLO ----------
    def slo_status(self, rows=None):
        result = []
        for slo in self.config['slos']:
            sample = rows if rows is not None else None
            sample = self.recent(slo['window_requests']) if sample is None else sample[-slo['window_requests']:]
            value = self._sli(slo, sample)
            # A rejected request is not an observation of successful latency.
            observations = (sum(r['http_status'] == 200 and r['seconds'] is not None for r in sample)
                            if slo['sli'] == 'latency_p95_s' else len(sample))
            enough = observations >= slo['min_requests'] and value is not None
            breached = enough and value is not None and (value < slo['threshold'] if slo['direction'] == 'min' else value > slo['threshold'])
            result.append({'name': slo['name'], 'sli': slo['sli'], 'value': value, 'threshold': slo['threshold'],
                           'direction': slo['direction'], 'window_requests': slo['window_requests'], 'sample': len(sample),
                           'observations': observations, 'enough_data': enough,
                           'status': 'breach' if breached else ('ok' if enough else 'insufficient_data'),
                           'action': slo['action']})
        return result

    @staticmethod
    def _sli(slo, rows):
        if not rows:
            return None
        if slo['sli'] == 'success_rate':
            return sum(r['outcome'] == 'success' for r in rows) / len(rows)
        if slo['sli'] == 'latency_p95_s':
            return percentile([r['seconds'] for r in rows if r['http_status'] == 200 and r['seconds'] is not None], .95)
        if slo['sli'] == 'cost_per_success_eur':
            successes = sum(r['outcome'] == 'success' for r in rows)
            return (sum(r.get('cost_eur_est') or 0 for r in rows) / successes) if successes else None
        if slo['sli'] == 'availability':
            return sum(r['http_status'] != 503 for r in rows) / len(rows)
        raise ValueError(slo['sli'])

    # ---------- alertes ----------
    def alert_states(self):
        with sqlite3.connect(self.db_path, timeout=20) as connection:
            rows = connection.execute('SELECT name,state,since FROM ops_alert_state').fetchall()
        return {name: {'state': state, 'since': since} for name, state, since in rows}

    def evaluate_alerts(self):
        states = self.alert_states()
        events = []
        for status in self.slo_status():
            if status['status'] == 'insufficient_data':
                continue
            previous = states.get(status['name'], {}).get('state', 'ok')
            current = 'firing' if status['status'] == 'breach' else 'ok'
            if current != previous:
                event = {'timestamp_utc': utc(), 'alert': status['name'], 'transition': f'{previous}->{current}',
                         'state': current, 'sli': status['sli'], 'value': status['value'], 'threshold': status['threshold'],
                         'window_requests': status['window_requests'], 'sample': status['sample'], 'action': status['action']}
                events.append(event)
                self._append('alerts.jsonl', event)
                # Canal d'alerte local : console horodatée (aucun envoi externe).
                print(f"[ALERTE {event['timestamp_utc']}] {event['alert']} {event['transition']} "
                      f"valeur={event['value']} seuil={event['threshold']} → {event['action']}", flush=True)
                with sqlite3.connect(self.db_path, timeout=20) as connection:
                    connection.execute('INSERT INTO ops_alerts VALUES (?, ?)', (self.clock(), json.dumps(event)))
                    connection.execute('INSERT OR REPLACE INTO ops_alert_state VALUES (?, ?, ?)',
                                       (status['name'], current, event['timestamp_utc']))
        return events

    def alert_history(self, limit=50):
        with sqlite3.connect(self.db_path, timeout=20) as connection:
            rows = connection.execute('SELECT payload FROM ops_alerts ORDER BY rowid DESC LIMIT ?', (limit,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def recent_traces(self, limit=20):
        return self.recent(limit)[::-1]

