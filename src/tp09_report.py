"""TP09 : tableaux avant/après calculés à partir des preuves brutes (experiments/tp09/*.json).

Écrit experiments/tp09/before_after.csv et experiments/tp09/frozen_set_comparison.csv.
Énergie/CO2e/coût : estimations = durée mesurée de traitement modèle × puissance supposée (configs/ops.json).
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ops import energy_estimate, load_config, percentile  # noqa: E402

T = ROOT / 'experiments/tp09'
config = load_config()


def gain(before, after):
    return None if before in (None, 0) or after is None else (before - after) / before * 100


def write(name, rows):
    with (T / name).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


quality = json.loads((T / 'quality.json').read_text())
frozen = []
for r in quality['summary']:
    e = energy_estimate(r['total_llm_seconds'], config)
    frozen.append({'configuration': r['configuration'], 'cases': r['cases'], 'contracts_passed': r['contracts_passed'],
                   'pass_rate': r['pass_rate'], 'llm_calls': r['llm_calls'], 'latency_p50_s': r['latency_p50_s'],
                   'latency_p95_s': r['latency_p95_s'], 'input_tokens': r['input_tokens'], 'output_tokens': r['output_tokens'],
                   'energy_wh_est': e['energy_wh_est'], 'energy_wh_per_success_est': e['energy_wh_est'] / r['contracts_passed'] if r['contracts_passed'] else None,
                   'provenance': 'qualité/latence/tokens mesurés ; énergie estimée'})
p1, p2 = quality['cache_non_regression']['passes']
for label, p in [('B1 + cache (1er passage, froid)', p1), ('B1 + cache (2e passage, chaud)', p2)]:
    e = energy_estimate(p['seconds'], config)
    frozen.append({'configuration': label, 'cases': len(p['results']), 'contracts_passed': p['contracts_passed'],
                   'pass_rate': p['contracts_passed'] / len(p['results']), 'llm_calls': p['llm_calls'], 'latency_p50_s': None,
                   'latency_p95_s': None, 'input_tokens': None, 'output_tokens': None, 'energy_wh_est': e['energy_wh_est'],
                   'energy_wh_per_success_est': e['energy_wh_est'] / p['contracts_passed'] if p['contracts_passed'] else None,
                   'provenance': f"durée totale mesurée {p['seconds']:.2f} s ; énergie estimée"})
write('frozen_set_comparison.csv', frozen)

raw = json.loads((T / 'load_raw.json').read_text())
load = {(r['label'], r['concurrency']): r for r in json.loads((T / 'load.json').read_text())['results']}
keys = [('avant_cache_off', 'avant'), ('apres_cache_froid', 'apres_froid'), ('apres_cache_chaud', 'apres_chaud')]
rows = []
for c in (1, 5):
    base = None
    for label, rawkey in keys:
        s = load[(label, c)]
        req = raw[f'{rawkey}_c{c}']
        busy = sum(r['client_seconds'] for r in req if r['cache'] != 'hit' and r['http_status'] != 429)
        e = energy_estimate(busy, config)
        row = {'configuration': f'{label} c={c}', 'concurrency': c, 'requests': s['requests'], 'success': s['success'],
               'success_rate': s['success_rate'], 'http_429': s['http_429'], 'cache_hits': s['cache_hits'],
               'latency_p50_ok_s': s['latency_p50_ok_s'], 'latency_p95_ok_s': s['latency_p95_ok_s'],
               'throughput_success_s': s['throughput_success_s'], 'llm_calls': s['llm_calls'],
               'tokens_in_out': f"{s['input_tokens']}/{s['output_tokens']}",
               'cpu_seconds_measured': s['cpu_seconds_measured'], 'model_busy_seconds_measured': busy,
               'energy_wh_est': e['energy_wh_est'], 'energy_wh_per_success_est': e['energy_wh_est'] / s['success'] if s['success'] else None,
               'co2e_mg_per_success_est': e['co2e_g_est'] * 1000 / s['success'] if s['success'] else None,
               'cost_eur_per_success_est': e['cost_eur_est'] / s['success'] if s['success'] else None}
        if base is None:
            base = row
            row.update(gain_p95_pct=None, gain_energy_per_success_pct=None, gain_throughput_pct=None)
        else:
            row.update(gain_p95_pct=gain(base['latency_p95_ok_s'], row['latency_p95_ok_s']),
                       gain_energy_per_success_pct=gain(base['energy_wh_per_success_est'], row['energy_wh_per_success_est']),
                       gain_throughput_pct=((row['throughput_success_s'] / base['throughput_success_s'] - 1) * 100)
                       if base['throughput_success_s'] else None)
        rows.append(row)
write('before_after.csv', rows)
for r in frozen:
    print('|', ' | '.join(str(round(v, 4) if isinstance(v, float) else v) for v in r.values()), '|')
print()
for r in rows:
    print('|', ' | '.join(str(round(v, 4) if isinstance(v, float) else v) for v in r.values()), '|')
