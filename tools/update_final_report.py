"""Update project documents from measured evidence, keeping historical trials explicit."""
import json
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def read(name): return json.loads((ROOT / name).read_text())
quality = read('experiments/tp09/quality.json')
quality_date = datetime.fromisoformat(quality['environment']['timestamp_utc']).strftime('%d/%m/%Y à %H:%M UTC')
load = read('experiments/tp09/load.json')
incident = read('experiments/tp09/incident.json')
rollback = read('evidence/rollback.json')
rollback_text = (f"Retour arrière validé vers `{rollback['stable_ref']}` en {rollback['rollback_seconds_including_model_load']:.2f} s, chargement des modèles inclus."
                 if rollback.get('rollback_ok') and rollback.get('stable_ref') == 'rollback-safe-rc1'
                 else 'Retour arrière actuel non confirmé ; consulter les preuves de vérification.')
old = subprocess.run(['git', 'show', 'reviewed-claude:docs/rapport_final.md'], cwd=ROOT,
                     capture_output=True, text=True, check=True).stdout
archive = ROOT / 'archive/rapport_final_claude_17dec.md'
archive.write_text(old)
def section(n):
    text = old.split(f'## {n}. ', 1)[1]
    return '## ' + str(n) + '. ' + text.split('\n## ', 1)[0].strip() + '\n'

rows = []
for r in quality['summary']:
    energy = r['total_llm_seconds'] * 25 / 3600 / r['contracts_passed'] if r['contracts_passed'] else None
    rows.append(f"| {r['strategy']} | {r['contracts_passed']}/10 | {r['llm_calls']} | {r['latency_p50_s']:.2f} | {r['latency_p95_s']:.2f} | {energy:.4f} |")
table = '\n'.join(rows)
b = next(r for r in quality['summary'] if r['strategy'] == 'mono_b')
load_fresh = load['environment'].get('evaluation_sha256') == quality['environment'].get('evaluation_sha256')
incident_fresh = incident['environment'].get('evaluation_sha256') == quality['environment'].get('evaluation_sha256')
load_rows = []
if load_fresh:
    for r in load['results']:
        p = r['latency_p95_ok_s']
        latency = f'{p:.3f}' if p is not None else 'ND'
        label = {'avant_cache_off': 'Sans cache', 'apres_cache_froid': 'Cache froid', 'apres_cache_chaud': 'Cache chaud'}[r['label']]
        load_rows.append(f"| {label} | {r['concurrency']} | {r['success']}/20 | {r['http_429']} | {latency} | {r['llm_calls']} | {r['cache_hits']} |")
load_table = '\n'.join(load_rows) or '| Mesures historiques de Claude | - | - | - | - | - | - |'
recovery = incident.get('recovery_seconds_fault_to_first_real_inference')
recovery_text = (f"Panne réelle de cette version : alerte {'déclenchée' if incident['alert_fired'] else 'non démontrée'}, {'résolue' if incident['alert_resolved'] else 'résolution non démontrée'}. "
                 f"Première inférence non cachée après reprise : {recovery:.2f} s après la panne. "
                 'La reprise est automatique, sans rejouer la requête échouée.'
                 if incident_fresh and recovery is not None else
                 'Le scénario historique de Claude reste archivé. Le test de reprise réel de cette version doit être confirmé dans le dossier de vérification ; le test ASGI avec doubles est distinct.')
gate = b['pass_rate'] >= .9 and quality['cache_non_regression']['quality_not_degraded']
header = f'''# FraudLab - rapport final actualisé

ECE MSc2 Intelligence artificielle, 2026-2027. Ahmed FILALI, Meriem SABRI, Flavio TAUZIN.
Version locale intégrée `0.3.0-rc2`, dérivée de la source GitHub `1819068`. Code, sources et preuves intégrés au dépôt GenAI-LLM.
Dernière campagne qualité : **{quality_date}**. Chaque résultat est mesuré, calculé, estimé ou ND. Les gains bancaires sont hypothétiques.
Les résultats J1 proviennent des archives d'expérience déjà présentes. Les campagnes J2/TP09 et les parcours applicatifs sont vérifiés séparément sur la version locale.

'''
body = f'''
## 4. J2 - modèles et protocole actualisé

A : SmolLM2-360M-Instruct, B : Qwen2.5-0.5B-Instruct. Révisions figées dans `configs/llm_models.json`, licence Apache-2.0. CPU float32, décodage glouton, 100 tokens maximum, attention SDPA et 4 threads. Aucune API externe.

Production recommandée : `mono_b`. Un seul modèle réside en mémoire pour chaque baseline mono-modèle. Routing et cascade chargent les deux rôles. Le changement de stratégie peut retourner 503 pendant le chargement, puis le client peut soumettre une nouvelle requête. La readiness peut cibler une stratégie. Aucune inférence échouée n'est rejouée automatiquement.

Même jeu gelé de 10 cas, mêmes attentes exactes, 20 s par appel, 45 s par requête et 2 appels maximum. Trois cas réussissent grâce aux gardes avant tout LLM. Les latences du tableau portent sur les cas avec appel en processus, hors chargement. Les workers nécessaires sont restaurés entre cas indépendants, sans effacer le cas échoué.

| Stratégie | Contrats exacts | Appels LLM | P50 s | P95 s | Wh/succès estimés |
|---|---|---|---|---|---|
{table}

Le contrôle de qualité mono-B est **{'validé' if gate else 'bloqué'}** au seuil inchangé de 90 %. Le cache conserve les rapports validés identiques. Le cas du montant zéro reste une limite connue. Ce score ne démontre ni une qualité sémantique humaine ni la performance sur toutes les transactions.

La cascade ne démontre pas de supériorité justifiant ses appels supplémentaires sur ce jeu. Le routage pénalise les cas courants confiés au plus petit modèle. L'orchestrateur reste utile pour les gardes, les budgets, le contrôle du JSON et l'abstention.

## 5. Industrialisation et corrections vérifiées

- Reconstruction : les 260 fichiers de la version de Claude ont été vérifiés par empreinte Git avant intégration. Dépendances figées, préparation reproductible, Git local et procédure de lancement fournis.
- Surveillance : les valeurs non calculables restent inconnues. Le volume minimal du P95 compte les observations de latence, pas les refus. Une absence de données ne résout plus une alerte.
- Provenance : SHA-256 du prompt, des modèles, du code d'orchestration et de génération, du profil d'inférence, des rôles et du jeu gelé. Une modification invalide le contrôle de qualité jusqu'à une nouvelle mesure.
- Reprise : chargement en arrière-plan des seuls rôles requis, verrou d'admission libéré même en cas d'échec. Pas de boucle de retry. Les réponses déjà validées restent accessibles par cache.
- HTTP et traces : `/health`, `/ready`, `/ops`, identifiants de corrélation, journaux minimaux, refus des entrées invalides et de toute décision bancaire automatique.
- Les tests unitaires, le test ASGI avec doubles et les tests HTTP avec vrais modèles sont séparés dans les preuves. Une CI GitHub ancienne ne vaut pas exécution de la nouvelle version locale.

{recovery_text}

Le retour arrière est testé séparément vers un état rc1 avec les premiers correctifs, identifié par le tag local `rollback-safe-rc1`. La copie originale de Claude a produit une erreur HTTP 500 liée à une permission système et ne sert donc pas de repli validé. Cet échec est conservé. Les données et poids locaux sont partagés en lecture. Les preuves historiques originales ne sont pas attribuées à la nouvelle version.

{rollback_text}

## 6. Charge, cache et limites de capacité

Protocole HTTP : 20 requêtes par palier, concurrence 1 puis 5, même séquence de dix entrées fictives répétée deux fois, une chauffe exclue. Froid signifie un premier passage avec répétitions, pas vingt cache misses distincts. La colonne P95 porte sur les réponses HTTP 200 ; avec un seul succès à c=5, elle ne permet aucune conclusion statistique.

| Configuration | Concurrence | Succès métier | Refus 429 | P95 HTTP 200 s | Appels LLM | Hits cache |
|---|---|---|---|---|---|---|
{load_table}

{'Cette campagne correspond aux empreintes du code actuel.' if load_fresh else 'Les mesures de charge présentes sont historiques ; elles doivent être distinguées de la campagne qualité actualisée.'}
Le cache bénéficie aux consultations répétées. Il ne garantit pas la capacité pour des requêtes toutes nouvelles sous concurrence. Le poste partagé de 8 Go et les petits échantillons limitent la généralisation des latences.

## 7. FinOps, énergie et confidentialité

API payante : aucun appel, coût externe nul. Estimation d'énergie : durée d'inférence mesurée multipliée par 25 W supposés, avec sensibilité 10/25/50 W. CO2e : kWh multipliés par 20 gCO2e/kWh, hypothèse RTE 2025 utilisée dans le projet. Électricité : 0,20 euro/kWh supposé.

Il ne s'agit pas d'une mesure électrique. Le chargement, la fabrication, le réseau et la veille sont exclus. Les temps CPU/RAM impossibles à lire sur le système restent ND. On ne déduit pas le CO2e du seul nombre d'appels. Les rôles inutilisés sont déchargés et seuls les rapports validés sont mis en cache.

Les transactions sont publiques et anonymisées, les cas LLM fictifs. L'écoute est locale, les références libres sont hachées, les journaux opérationnels excluent les prompts et sorties libres. L'absence d'authentification interdit une ouverture à des utilisateurs distants.

'''
ending = '''
## 9. Décision et actions du groupe

GO sous conditions pour une démonstration locale, supervisée et à faible concurrence. NO-GO pour une décision bancaire réelle ou 1 000 utilisateurs sur une seule instance. Le résultat négatif sur l'utilité de la diffusion et du Multi-LLM fait partie du projet.

L'évaluation humaine reste à terminer : 158 sorties et leurs grilles sont disponibles dans `/review`. Les membres du groupe doivent lire les réponses, renseigner leurs notes et importer les résultats. Les scores automatiques ne remplacent pas cette évaluation. La présentation et la vidéo de démonstration sont prêtes.

Les premiers essais après vérification ont échoué à cause de timeouts (3/10 puis 8/10 en mono-B), et sont conservés dans `experiments/verification_17dec`. Le profil mémoire et SDPA répondent à ce diagnostic. Un succès sur dix cas ne supprime pas l'incertitude sur d'autres entrées.

'''
references = '''
## 10. Contributions collectives et références

**Ahmed FILALI, Meriem SABRI et Flavio TAUZIN : contribution collective aux deux modules et à la finalisation du projet.**

| Bloc | Contribution commune aux trois membres |
|---|---|
| Cadrage et business case | Problématique, hypothèses, choix du cas d'usage, coûts, ROI et limites métier |
| J1 - GenAI et diffusion | Préparation des données, baselines, expérimentation DDPM et analyse des résultats |
| J2 - Multi-LLM et Green AI | Choix des modèles, orchestration, benchmarks, analyse des coûts et estimations environnementales |
| Industrialisation et rendu | Application, API, tests, monitoring, résilience, intégration et rédaction des livrables |

Le travail est présenté comme une réalisation collective : les choix, les expérimentations et l'analyse sont communs, sans attribution exclusive d'un module ou d'un bloc à une personne.

Références : ''' + old.rsplit('Références : ', 1)[1]
(ROOT / 'docs/rapport_final.md').write_text(header + section(1) + '\n' + section(2) + '\n' + section(3) + body + section(8) + ending + references)
one = f'''# FraudLab - fiche de synthèse actualisée

**ECE MSc2 IA, 2026-2027.** Ahmed FILALI, Meriem SABRI, Flavio TAUZIN. Version locale 0.3.0-rc2. Mesures du 17 décembre 2026, support de soutenance actualisé le 18 décembre.

**Contributions collectives.** Ahmed FILALI, Meriem SABRI et Flavio TAUZIN ont travaillé ensemble sur le cadrage et le ROI, les données et la diffusion (J1), l'orchestration et l'évaluation Multi-LLM (J2), l'industrialisation et la rédaction. Aucun bloc n'est attribué exclusivement à un membre.

**Objectif.** Préparer une revue d'alerte fraude sous contrôle humain. Tester l'augmentation par diffusion et comparer un mono-LLM à une orchestration Multi-LLM, avec coûts et limites explicites. Aucune décision bancaire automatique.

**J1.** Données publiques anonymisées, partitions chronologiques. La pondération atteint une AP de validation de 0,7532 contre 0,6836 pour DDPM x4. L'écart au test ne prouve pas une supériorité de la diffusion : l'intervalle de confiance contient zéro. Le studio de diffusion reste démontrable.

**J2.** Dernier jeu gelé : mono-B **{b['contracts_passed']}/10**, dont trois gardes sans LLM, P95 en processus **{b['latency_p95_s']:.2f} s**, hors chargement. Qwen seul constitue le profil de production. Routing et cascade restent disponibles pour comparaison. Le contrôle automatique ne remplace pas la relecture humaine.

**Industrialisation.** Application et API locales, SQLite, logs corrélés, cache exact, SLO et alertes, reprise automatique des rôles nécessaires. Attention SDPA, quatre threads et un seul modèle chargé pour une baseline. Contrôle de qualité lié aux empreintes du code, du profil et des données. Dossier complet et manifeste de remise.

**Mesures et coût.** Campagnes qualité, charge et panne documentées séparément. Cache validé sans régression. L'énergie et le CO2e sont des estimations sous hypothèses déclarées, pas des mesures électriques. Le ROI central de +13 % est un scénario pédagogique, non un gain bancaire observé.

**Décision.** {'Contrôle de qualité validé' if gate else 'Contrôle de qualité bloqué'} au seuil inchangé de 90 %. GO sous conditions pour la démonstration locale supervisée. NO-GO pour une ouverture bancaire ou 1 000 utilisateurs sur cette instance. Limites : montant zéro, jeu de dix cas, pics de charge et absence d'authentification.

**Reste humain.** Le groupe doit compléter la relecture des 158 sorties préparées, confirmer ses contributions et valider la décision finale. Aucun avis humain n'a été inventé.
'''
(ROOT / 'docs/one_pager.md').write_text(one)
print('Rapport et fiche actualisés depuis les preuves')
