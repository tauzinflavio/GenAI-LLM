> **Version locale intégrée 0.3.0-rc2** : commencer par [LISEZ_MOI_D_ABORD.md](LISEZ_MOI_D_ABORD.md). Application sur `http://127.0.0.1:8785/`. Les derniers résultats sont dans le rapport actualisé ; les essais historiques restent archivés. Présentation reportée.

# FraudLab — fraude bancaire, diffusion et Multi-LLM

ECE Paris · MSc2 Artificial Intelligence · 2026–2027 · projet fil rouge des modules **Generative AI and Diffusion Models** (J1) et **Multi-LLM Architectures and Eco-Responsible AI** (J2).
Version candidate `v1.1-rc1` (TP09 : industrialisation, monitoring, optimisation) · version stable `v1.0-stable`.

FraudLab aide un analyste fraude à traiter les alertes de transactions par carte : un détecteur pondéré score la transaction, un **DDPM tabulaire** est évalué pour enrichir les fraudes rares (J1), et une **orchestration de deux LLM locaux** rédige une note d'aide à la revue au format JSON strictement contrôlé (J2). Tout tourne en local (Mac M2 8 Go, CPU), sans clé API ni donnée client.

## Équipe et contributions

| Membre | Contributions (J1 · J2 · TP09 · livrables) |
|---|---|
| Ahmed FILALI | J1 : préparation des données et baselines · J2 : jeu d'évaluation gelé et benchmarks · TP09 : tests de charge et panne contrôlée · business case et ROI |
| Meriem SABRI | J1 : évaluation de la diffusion (fidélité, test final) · J2 : orchestration Multi-LLM (routing, cascade) · TP09 : SLO, alertes, FinOps et Green AI · rapport final |
| Flavio TAUZIN | J1 : entraînement du DDPM et studio de diffusion · J2 : gardes, contrôle JSON et mini-lab M01 · TP09 : application/API, CI, cache et rollback · intégration du dépôt |

Organisation : les trois membres ont travaillé en parallèle sur J1, J2 et l'industrialisation, chacun prenant une partie de chaque bloc. Cadrage métier, choix des modèles, analyse des résultats et rédaction du rapport et de la fiche de synthèse ont été faits ensemble.

## Où trouver quoi (pour la correction)

| Attendu | Livrable |
|---|---|
| **Rapport de groupe** (démarche scientifique, technique, business) | [`docs/rapport_final.md`](docs/rapport_final.md) · PDF `deliverables/Rapport_final_FraudLab.pdf` |
| **One-pager** | [`docs/one_pager.md`](docs/one_pager.md) · PDF `deliverables/One_pager_FraudLab.pdf` |
| Cadrage métier, AS IS / TO BE, ROI | `deliverables/C2_Cadrage_FraudLab.pdf`, `docs/29_couts_et_processus_detail.md`, `docs/14_business_case_hypothetique.md` |
| **J1** — diffusion, baselines, POC | `deliverables/C3_Preuve_technique_FraudLab.pdf`, `experiments/v1`, `experiments/final_test`, `notebooks/`, `docs/MODEL_CARD.md` |
| **J2** — architecture V1/V2, Multi-LLM, FinOps, Green AI | `deliverables/Architecture_ADR_FraudLab.pdf`, `docs/05_tp04_*`, `docs/06_tp05_*`, `experiments/tp09/quality.json` |
| **TP08/TP09** — industrialisation, monitoring, SLO, incident, optimisation, readiness, runbook | [`docs/industrialisation.md`](docs/industrialisation.md), `experiments/tp09/`, `evidence/` |
| Suivi des exigences | `docs/08_suivi_exigences.md`, `docs/30_matrice_TP_projet_final.md` |

## Installer et lancer

Python **3.14**, vérifié sur Mac Apple M2 / 8 Go (relance complète sur un clone neuf le 17/12/2026). Depuis la racine :

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                    # configuration locale, aucun secret
.venv/bin/python src/prepare_demo.py    # télécharge données OpenML + 2 modèles HF (révisions figées), ~3 min
.venv/bin/python scripts/serve.py       # http://127.0.0.1:8784/
```

- Application : `http://127.0.0.1:8784/` · **tableau de bord opérationnel** : `http://127.0.0.1:8784/ops`
- Santé : `/health` (processus vivant), `/ready` (deux modèles chargés)
- Options : `--port`, `--cache 0|1` (surchargent `.env`). Le serveur écoute uniquement sur 127.0.0.1.
- Les téléchargements initiaux demandent un accès réseau ; l'inférence est ensuite locale (`HF_HUB_OFFLINE=1`). Données brutes, poids (≈ 1,6 Go), SQLite et logs sont exclus de Git.

Parcours de démonstration (5 min) : 1) Analyse d'alertes → rapport LLM et trace ; 2) `/ops` → le tableau de bord évolue avec les requêtes (bouton « Envoyer une requête métier de test ») ; 3) alertes et reprise (`/api/recover`) ; 4) tableau avant/après cache (`docs/industrialisation.md` §8) ; 5) décision GO sous conditions / NO-GO.

## Tests, CI et campagnes

```bash
bash scripts/ci_local.sh                         # CI complète + smoke HTTP réel avec les modèles
python scripts/tp09_campaign.py quality          # jeu gelé × B0/B1/V2 + non-régression du cache
python scripts/tp09_campaign.py load             # charge c=1/c=5, avant/après cache
python scripts/tp09_campaign.py incident         # panne contrôlée, alerte, reprise
python scripts/rollback_test.py --stable v1.0-stable
python src/tp09_report.py                        # tableaux avant/après depuis les preuves brutes
```

La CI GitHub Actions (`.github/workflows/ci.yml`) s'exécute à chaque push/PR : compilation, tests d'observabilité et d'orchestration, quality gate (prompt, modèles et jeu gelé inchangés depuis l'évaluation ; réussite ≥ SLO), recherche de secrets, smoke de la chaîne métier. Les campagnes démarrent leurs propres instances jetables (ports 8791–8793) et ne touchent pas un service déjà lancé. Commandes historiques TP04–TP08 : voir `docs/19_verification_et_reproduction.md`.

## Résultats principaux

| Bloc | Résultat (mesuré sauf mention) |
|---|---|
| J1 diffusion | AP validation : pondération 0,753 > DDPM x4 0,684 > original 0,624 ; test final : DDPM x4 0,755 vs pondération 0,744, écart non significatif (IC bootstrap −0,060 ; +0,084). Supériorité de la diffusion **non démontrée**. |
| J2 Multi-LLM (jeu gelé, 10 cas) | B0 SmolLM2 5/10 · **B1 Qwen 9/10** · V2 routing 7/10 · V2 cascade 6/10 (timeout réel). Le Multi-LLM n'améliore pas la qualité : B1 retenu en production, l'orchestrateur garde gardes, budgets et fallback. |
| Optimisation (cache exact) | À c=1 : débit utile +77 %, appels LLM −50 %, énergie/succès −44 % (estimée), qualité identique ; cache chaud : P95 6,89 s → 0,007 s. Sans effet sur la capacité pour des requêtes nouvelles. |
| Résilience | Panne détectée par alerte en 0,54 s, 503 bornés, reprise en 16,4 s ; rollback vers la version stable en 22,9 s. |
| Décision | **GO sous conditions** (pilote local mono-analyste supervisé) · **NO-GO** 1 000 utilisateurs sur une instance. |

## Limites et sécurité

Scénario métier et ROI hypothétiques ; jeux d'évaluation petits (P95 sur 20 requêtes indicatif) ; annotation humaine des sorties à réaliser ; énergie et coût complet réels non mesurés (estimations explicitées). Accès analyste simulé, pas d'authentification ni TLS : ne jamais exposer le service hors de 127.0.0.1. Aucun prompt brut, sortie libre ou référence client n'est journalisé ; la référence libre est hachée (ce qui ne garantit pas l'anonymat). Les sorties ne doivent pas servir à une décision bancaire réelle.

## Contenu du dépôt

`src/` code (app, orchestrateur, observabilité, expériences) · `app/` interface et tableau de bord · `scripts/` lancement, CI locale, campagnes, rollback · `tests/` · `configs/` modèles, prompts, SLO · `experiments/` résultats bruts · `evidence/` preuves de service · `docs/` rapports · `deliverables/` PDF · `tools/` générateurs PDF (`requirements-reports.txt`) · `archive/` maquette initiale (non mesurée). Manifeste SHA-256 : `MANIFEST.sha256`.
