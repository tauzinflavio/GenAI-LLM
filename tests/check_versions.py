"""TP09 : non-régression des artefacts versionnés et quality gate.

Un changement de prompt, de révision de modèle, de routage/politique ou du jeu gelé doit
s'accompagner d'une nouvelle évaluation (scripts/tp09_campaign.py quality) : sinon ce test échoue.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
checks = []


def check(name, value, detail=''):
    checks.append(name)
    assert value, f'{name} {detail}'


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


# 1. Dépendances figées
for line in (ROOT / 'requirements.txt').read_text().splitlines():
    if line.strip() and not line.startswith('#'):
        check(f'pinned {line}', '==' in line)

# 2. Modèles : révisions immuables (commit Hugging Face de 40 caractères)
models = json.loads((ROOT / 'configs/llm_models.json').read_text())
for role, cfg in models.items():
    check(f'model revision pinned {role}', re.fullmatch(r'[0-9a-f]{40}', cfg['revision']) is not None)

# 3. SLO valides
ops = json.loads((ROOT / 'configs/ops.json').read_text())
check('at least three SLOs', len(ops['slos']) >= 3)
for slo in ops['slos']:
    check(f"slo fields {slo['name']}", {'sli', 'threshold', 'window_requests', 'min_requests', 'action', 'direction'} <= set(slo))

# 4. Quality gate : l'évaluation enregistrée doit correspondre aux versions actuelles
quality_path = ROOT / 'experiments/tp09/quality.json'
check('quality campaign recorded', quality_path.exists())
quality = json.loads(quality_path.read_text())
env = quality['environment']
from evaluation_versions import evaluation_matches
check('inference implementation unchanged since evaluation', evaluation_matches(env, ROOT),
      '→ code de routage, budgets ou génération modifié/non tracé : relancer la campagne quality')
check('prompt unchanged since evaluation', env['prompt_sha256'] == sha('configs/prompts/report_v2.txt'),
      '→ prompt modifié : relancer python scripts/tp09_campaign.py quality')
check('model revisions unchanged since evaluation',
      all(env['models'][r]['revision'] == models[r]['revision'] for r in models))
check('frozen set unchanged', env.get('frozen_set_sha256') == sha('experiments/test_cases_tp04.jsonl'))
production = next(r for r in quality['summary'] if r['strategy'] == 'mono_b')
threshold = next(s['threshold'] for s in ops['slos'] if s['name'] == 'succes_metier')
check('quality gate mono_b >= SLO succès', production['pass_rate'] >= threshold,
      f"({production['pass_rate']} < {threshold})")
check('cache non-regression', quality['cache_non_regression']['validated_reports_identical']
      and quality['cache_non_regression']['quality_not_degraded'])

# 5. Aucun secret versionné (motifs courants)
tracked = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True).stdout.split()
pattern = re.compile(r'(sk-[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC )?PRIVATE KEY)')
leaks = [f for f in tracked if (ROOT / f).is_file() and (ROOT / f).stat().st_size < 2_000_000
         and Path(f).suffix in {'.py', '.json', '.md', '.txt', '.csv', '.yml', '.yaml', '.html', '.example', '.jsonl', '.sh'}
         and pattern.search((ROOT / f).read_text(errors='ignore'))]
check('no secret in tracked files', not leaks, str(leaks))
check('no .env tracked', '.env' not in tracked)

print(f'{len(checks)} contrôles de versions réussis')

