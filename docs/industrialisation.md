# TP09 — Industrialisation, monitoring et optimisation de FraudLab

> État courant : version locale 0.3.0-rc2, rapport `docs/rapport_final.md` et vérification `docs/correctifs_verification.md`.
> Les sections historiques ci-dessous décrivent la campagne de Claude. Les nouvelles mesures, reprises automatiques
> et profils mémoire sont documentés dans le rapport actualisé. Ne pas attribuer les anciennes valeurs à la nouvelle version.

> Correctifs après vérification : voir `docs/correctifs_verification.md` pour les SLO sans données,
> la provenance du code évalué et la reprise automatique après timeout. Les tableaux de mesures
> ci-dessous conservent la campagne historique de Claude ; les nouvelles campagnes et l'échec
> intermédiaire sont archivés séparément dans `experiments/tp09/quality_recheck_timeout.json`,
> `quality_recovery_pass.json` et `quality.json`.

Version du service : `0.3.0-rc1` (candidate) · version stable : tag `v1.0-stable` · branche `tp09-industrialisation`.
Campagne de mesures exécutée le 17 décembre 2026 sur Mac Apple M2 / 8 Go, Python 3.14, CPU uniquement.
Chaque valeur est marquée **mesurée**, **calculée**, **estimée** ou **ND** (non disponible).

## 1. Audit des acquis et priorités du sprint

| Bloc | Preuve existante | Statut |
|---|---|---|
| C1/C2 cadrage, ROI | `deliverables/C2_Cadrage_FraudLab.pdf`, `docs/02_cadrage.md`, `docs/14_business_case_hypothetique.md`, `experiments/roi_scenarios.csv` | disponible (ROI hypothétique) |
| C3 POC V1 | `deliverables/C3_Preuve_technique_FraudLab.pdf`, `src/app.py`, `app/index.html` | disponible |
| C4 comparaison V2 Multi-LLM | `experiments/results/tp04*`, `docs/05_tp04_benchmark.md`, **re-mesuré TP09** `experiments/tp09/quality.json` | disponible |
| C5 FinOps / Green AI | `docs/06_tp05_finops_green_ethique.md`, `experiments/results/tp05_*` | disponible ; énergie réelle ND, estimations actualisées ici |
| C6 traces et panne | `evidence/incident.json` (TP08), **TP09** `experiments/tp09/incident.json` | disponible |
| TP08 charge / déploiement | `outputs/load_c1*`, `outputs/load_c3*`, `docs/deployment_decision.md` | disponible ; paliers rejoués en TP09 |
| J1 diffusion | `experiments/v1`, `experiments/final_test`, notebooks TP01/TP02 | disponible ; **reproduit** sur clone neuf (AP B1 = 0,7532, identique) |
| CI, `.env.example`, health/ready | — avant TP09 | **ajouté** (voir §4) |
| Monitoring, SLO, alerte | — avant TP09 | **ajouté** (voir §5–6) |
| Optimisation avant/après | — avant TP09 | **ajouté** : cache exact (voir §8) |
| Rollback testé | — avant TP09 | **ajouté** (voir §4) |
| Contributions nominatives | `configs/team.json` « à décider » | **à compléter par le groupe** (proposition dans le README) |

Trois priorités du sprint, avec critère de réussite :
1. **Observabilité** — chaque requête IA tracée (request_id/trace_id), tableau de bord alimenté par des requêtes réelles, au moins une alerte déclenchée puis résolue.
2. **Optimisation mesurée** — un levier implémenté, rejoué sur le même protocole, sans perte de qualité sur le jeu gelé.
3. **Livraison** — CI exécutée sur GitHub, version stable taguée, retour arrière testé avec smoke.

## 2. Dimensionnement (scénario TP09 : 1 000 utilisateurs actifs/jour)

Hypothèse TP09 : 1 000 utilisateurs × 10 requêtes/jour, 20 % du trafic dans l'heure de pointe. Adaptation métier : une requête = une note d'aide à la revue d'une alerte de fraude (contrat JSON), rédigée par Qwen2.5-0.5B (`mono_b`).

| Grandeur | Calcul | Valeur | Provenance |
|---|---|---|---|
| Trafic journalier | 1 000 × 10 | 10 000 requêtes/j | calculée |
| Trafic mensuel (30 j) | 10 000 × 30 | 300 000 requêtes/mois | calculée |
| Pointe | 20 % × 10 000 / 3 600 s | 2 000 req/h = **0,56 req/s** | calculée |
| Capacité d'une instance (cache désactivé) | 18 succès / 55,2 s (TP09, c=1) ; 12 / 19,9 s (TP08) | **0,33 à 0,60 succès/s** | mesurée |
| Poids SmolLM2-360M (writer) | 0,362 × 10⁹ × 4 o (float32) | ≈ 1,45 Go (bf16 : 0,72 Go ; int8 : 0,36 Go) | calculée |
| Poids Qwen2.5-0.5B (verifier) | 0,494 × 10⁹ × 4 o | ≈ 1,98 Go (bf16 : 0,99 Go ; int8 : 0,49 Go) | calculée |
| KV cache par séquence (Qwen, T ≈ 450 tokens) | 2 × 24 couches × 2 têtes KV × 64 × 450 × 4 o | ≈ 11 Mo | calculée |
| KV cache par séquence (SmolLM2, T ≈ 450) | 2 × 32 × 5 × 64 × 450 × 4 o | ≈ 37 Mo | calculée |
| Mémoire résidente service + 2 modèles | psutil, processus et enfants | ≈ 2,1 Go | mesurée |

Le KV cache est négligeable face aux poids : la concurrence n'est pas limitée par la mémoire mais par le **calcul CPU** (une inférence occupe 4 threads). Le facteur limitant de l'hôte de 8 Go est la RAM totale (OS + 2 modèles en float32), d'où le choix d'une admission de 1 et d'un refus 429 plutôt qu'une file non bornée.

**Goulots identifiés :**
1. **CPU d'inférence** : une seule génération à la fois ; au-delà, 429 immédiats (mesuré au §7).
2. **RAM 8 Go** : deux modèles float32 + OS ; un 3e modèle ou une 2e instance sur le même poste dégraderait la latence (swap).
3. **SQLite** (journal + métriques) : un seul écrivain ; suffisant pour ce volume, à remplacer par une base serveur ou un collecteur (Prometheus/OpenTelemetry) au-delà de quelques dizaines de req/s.
4. **Hôte unique** : point de défaillance unique, pas de haute disponibilité.

**Instances nécessaires** à la pointe, avec 70 % d'utilisation cible : N = 0,56 × (1 − h) / (0,7 × capacité), où h est le taux de hit du cache sur le trafic réel (calculée).

| Hypothèse | Capacité retenue | h | N calculé | Instances |
|---|---|---|---|---|
| Sans cache, mesure TP09 (prudente) | 0,33 succès/s | 0 | 2,4 | 3 |
| Sans cache, mesure TP08 | 0,60 succès/s | 0 | 1,3 | 2 |
| Cache, 45 % de requêtes répétées (taux observé sur la charge figée) | 0,33 succès/s | 0,45 | 1,3 | 2 |

Le taux de répétition réel des consultations d'alertes n'est pas connu (hypothèse à vérifier en pilote).

**Budget mensuel estimé (auto-hébergement CPU)** :

| Poste | Calcul | €/mois | Provenance |
|---|---|---|---|
| Électricité d'inférence | 300 000 × 2,76 s (temps modèle moyen mesuré, c=1) × 25 W = 5,75 kWh × 0,20 €/kWh | ≈ 1,15 € (0,63 € avec h = 0,45) | estimée |
| CO₂e direct | 5,75 kWh × 20 gCO₂e/kWh (RTE 2025) | ≈ 115 g/mois | estimée |
| Matériel | 3 mini-PC CPU 16 Go × 700 € amortis 36 mois | ≈ 58 € | hypothèse |
| Exploitation complète (supervision, maintenance, revue) | scénario central existant 8 000 €/an | ≈ 667 € | hypothèse (C2/TP05) |

Coût marginal par requête réussie (électricité seule) : ≈ 4 × 10⁻⁶ € — négligeable devant le coût humain d'exploitation : le levier économique principal n'est pas l'inférence mais la revue humaine et la supervision.

API externe (non retenue) : 300 000 requêtes × ≈ 350 tokens d'entrée et ≈ 25 de sortie (mesurés) = 105 M tokens d'entrée et 7,5 M de sortie par mois. Coût = 105 × P_entrée + 7,5 × P_sortie (prix par million de tokens). Aucun tarif fournisseur n'a été relevé et daté par le groupe : **ND**. Les quotas (requêtes/minute) seraient le goulot principal. L'API est écartée pour la confidentialité (aucune donnée de transaction ne doit sortir du poste).

## 3. Architecture actualisée (V2 Multi-LLM instrumentée)

```mermaid
flowchart LR
  U[Analyste local] -->|HTTP 127.0.0.1| UI[Front : app/index.html + tableau de bord /ops]
  UI --> API[FastAPI src/app.py<br/>middleware X-Request-ID, Host/Origin, taille]
  API -->|1| C{Cache exact<br/>clé = faits + stratégie + révisions + prompt}
  C -- hit --> API
  C -- miss --> G[Admission 1 · budgets appels/tokens/délais]
  G --> O[Orchestrateur src/orchestrator.py<br/>mono_a · mono_b · routing · cascade]
  O --> A[Processus SmolLM2-360M<br/>writer, CPU]
  O --> B[Processus Qwen2.5-0.5B<br/>verifier, CPU]
  O --> V[Contrôle strict du contrat JSON<br/>abstention si échec]
  API --> DDPM[Générateur DDPM J1]
  API --> DB[(SQLite : événements, ops_requests, ops_alerts)]
  API --> L[logs/requests.jsonl · logs/alerts.jsonl]
  DB --> M[/api/ops/metrics · /api/ops/alerts · /api/ops/traces/]
  M --> UI
```

Points de collecte : **erreurs** (statut HTTP, `outcome`, `error`) et **latence** (durée totale par requête, durée par appel modèle dans la trace) dans `ops_requests` ; **coût** (tokens, coût et énergie estimés) par requête ; **saturation** (CPU machine, RSS du service et des processus modèles, nombre de 429). Le contenu des prompts et des sorties n'est jamais journalisé.

**Hébergement et scaling envisagé.** Local sur poste (déjà justifié au TP08 : confidentialité des transactions, aucun budget cloud/GPU). Pour le scénario 1 000 utilisateurs : scaling **horizontal** de N instances CPU identiques derrière un reverse proxy (round-robin + contrôle `/ready`), cache partagé (Redis) pour que le taux de hit profite à toutes les instances, journal déporté. Kubernetes n'est pas justifié à ce volume (< 1 req/s en pointe). Docker/Compose n'est pas fourni : la procédure équivalente (venv + dépendances figées + `src/prepare_demo.py`) a été rejouée de bout en bout sur un clone neuf (§4) ; une image Docker n'a pas été construite ni testée, elle n'est donc pas revendiquée.

## 4. Lancement reproductible, CI, versions et rollback

**Relance par un tiers** (procédure équivalente à Compose, vérifiée sur un clone neuf le 17/12/2026, Mac M2) :

```bash
git clone https://github.com/tauzinflavio/GenAI-LLM.git && cd GenAI-LLM
python3.14 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                      # aucun secret requis
.venv/bin/python src/prepare_demo.py      # données OpenML + 2 modèles HF (révisions figées) + artefacts
.venv/bin/python scripts/serve.py         # http://127.0.0.1:8784/  · tableau de bord /ops
```

Résultat sur un clone neuf (dossier vierge, 17/12/2026) : téléchargement des données et des modèles et reconstruction des artefacts sans erreur (`data/local_preparation.json`, non versionné), AP B1 recalculée = 0,7532, identique à l'archive ; service prêt en 19,5–22,5 s selon la version (mesuré, `evidence/rollback.json`). Requête métier réelle et persistance SQLite vérifiées par le smoke (`evidence/ci_smoke.json`). Durée totale d'installation : non chronométrée (dépend du réseau).

**Santé** : `/health` (alias `/healthz`) = processus API vivant ; `/ready` (alias `/readyz`) = les deux processus modèles chargés et vivants (503 sinon). Testés pendant la panne : health 200, ready 503 (`experiments/tp09/incident.json`).

**CI** : `.github/workflows/ci.yml` (GitHub Actions, à chaque push/PR) — installation, compilation, 22 tests d'observabilité, 14 tests d'orchestration (timeouts, budgets, fallback, injection), 75 contrôles de versions + **quality gate**, smoke de la chaîne métier. La quality gate échoue si le prompt, une révision de modèle ou le jeu gelé change sans nouvelle évaluation, ou si le taux de réussite de la configuration de production passe sous le SLO : les changements de prompt/routage passent par les tests comme le code. Les poids (1,6 Go) ne sont pas téléchargés en CI : le smoke HTTP avec vrais modèles est exécuté par `scripts/ci_local.sh` (journal `evidence/ci_local.log` : SUCCÈS).

**Versions** : code (Git), modèles (révisions Hugging Face de 40 caractères), prompt (`configs/prompts/report_v2.txt`, SHA-256 dans chaque trace), politique de routage/budgets (`Policy`, incluse dans la clé de cache), SLO (`configs/ops.json`, versionné `ops-1.0`), jeu d'évaluation (`experiments/test_cases_tp04.jsonl`, SHA-256 dans `quality.json`).

**Stable / candidate et stratégie** : stable = tag `v1.0-stable` (POC TP01–TP08), candidate = tag `v1.1-rc1` (TP09). Stratégie **blue/green locale** : une seule version active sur le port, bascule = arrêt de l'une et démarrage de l'autre après `/ready`. Choisie car un poste de 8 Go ne peut pas faire tourner deux instances complètes en parallèle (canary/rolling exigeraient 2 instances simultanées) et parce que la bascule complète est simple à vérifier.

**Rollback testé** (`scripts/rollback_test.py`, `evidence/rollback.json`) : candidate 0.3.0-rc1 prête en 22,5 s, inférence conforme → retour à `v1.0-stable` (0.2) prête en 19,5 s, smoke après rollback : health 200, ready 200, inférence réelle conforme (trace `4f6718ab…`). Durée totale de bascule, chargement des modèles compris : **22,9 s** (mesurée). Effet du rollback : perte temporaire du monitoring TP09 (`/api/ops` → 404), service métier conservé. Note de traçabilité : `rollback.json` cite le commit candidat `85fdb1e`, antérieur à une correction locale de l'historique (retrait de fichiers de travail commis par erreur, avant tout push) ; son code de service est identique à celui du commit `4f24cde` publié.

## 5. Observabilité : traces, logs, tableau de bord

- **Instrumentation** : middleware `X-Request-ID` (toutes les réponses) + journalisation de chaque requête IA (`/v1/generate`, `/api/analyze`) dans `src/ops.py` : `request_id`, `trace_id`, horodatage, endpoint, stratégie, statut HTTP, résultat métier, durée totale, nombre d'appels, fallback, tokens entrée/sortie, modèles, empreinte du prompt, version de configuration, cache hit/miss, erreur, CPU, RAM, énergie/coût/CO₂e estimés. La trace détaillée par appel modèle (rôle, révision, durée, statut) est renvoyée et persistée par l'orchestrateur. Une liste blanche de champs refuse tout champ `prompt`/sortie libre (test unitaire).
- **Stockage** : `logs/requests.jsonl`, `logs/alerts.jsonl` (JSON Lines) + tables SQLite `ops_requests`, `ops_alerts`.
- **Tableau de bord** : `http://127.0.0.1:8784/ops` (lien « Monitoring (TP09) » dans l'application), rafraîchi toutes les 2 s, alimenté uniquement par les requêtes réelles : trafic, débit, succès métier, erreurs/429/504 ; P50/P95 (P99 si ≥ 100 échantillons) ; tokens, appels par modèle, taux de fallback, hit rate du cache, coût/succès estimé ; CPU, RAM, énergie et CO₂e estimés ; SLO et historique des alertes ; qualité hors ligne du jeu gelé (datée, reliée au commit) ; 25 dernières traces. Bouton « Envoyer une requête métier de test » pour la démonstration.
- **Exemple de trace réelle** (première ligne réussie de `experiments/tp09/incident_requests.jsonl`) : `{"request_id": "7f236f88-fdcb-4867-ac89-d043521860eb", "trace_id": "b7fe9053-73e1-44d1-85ba-cf77e4229758", "timestamp_utc": "2026-12-17T15:24:37.690496+00:00", "endpoint": "/v1/generate", "strategy": "mono_b", "http_status": 200, "outcome": "success", "seconds": 3.4653590000234544, "calls": 1, "input_tokens": 349, "output_tokens": 25, "models": ["Qwen/Qwen2.5-0.5B-Instruct"], "cache": "miss", "prompt_sha256": "9b1f3b4e903434f1d7c6c6a624e77ce40d096eb83767b36b21fa1d14dd1db995", "config_version": "ops-1.0"}`

Instantanés du tableau de bord à la fin des paliers (mesurés, `load_raw.json`) : AVANT (cache désactivé) 42 requêtes, succès 50 %, 19 rejets 429, P95 6,65 s ; APRÈS (cache) 50 requêtes, succès 90 %, 1 rejet 429, P95 1,69 s, hit rate 71 %, RSS service + modèles ≈ 2,1 Go.

## 6. SLI, SLO et alertes

Seuils fixés **avant** les essais : `configs/ops.json` committé à 15:09 UTC (commit `febc6ec`), campagne démarrée à 15:13 UTC. SLA contractuel : non requis, aucun.

| SLO | SLI (mesure) | Objectif | Fenêtre / volume min. | Action |
|---|---|---|---|---|
| succes_metier | part des requêtes reçues avec contrat JSON exact (429/503 = échec) | ≥ 90 % | 20 requêtes / 10 | traces → 429 : réduire charge/cache ; invalid_output : revenir au prompt stable |
| latence_p95 | P95 des réponses HTTP 200 | ≤ 3 s | 20 / 10 | CPU/RAM, concurrence ; admission 1 ; cache |
| disponibilite | part des requêtes non 503 | ≥ 95 % | 10 / 3 | runbook : `/ready` puis `/api/recover` |
| cout_par_succes | coût électrique estimé / succès | ≤ 0,01 € | 20 / 10 | répartition par modèle, fallback |

Error budget du SLO de succès : 10 % des requêtes de la fenêtre (2 requêtes sur 20).

**Alerte automatique** : à chaque requête, `Ops.evaluate_alerts()` compare les SLI aux seuils ; chaque transition `ok→firing` / `firing→ok` est écrite horodatée dans la console du service (`[ALERTE …]`), `logs/alerts.jsonl`, SQLite et `/api/ops/alerts` (tableau de bord). Alertes **réellement déclenchées** pendant la campagne (mesuré) :

| Horodatage UTC | Alerte | Transition | Valeur | Seuil | Contexte |
|---|---|---|---|---|---|
| 15:18:11 | latence_p95 | ok → firing | 7,56 s | 3 s | palier c=1 sans cache (pics de latence CPU) |
| 15:18:18 | succes_metier | ok → firing | 0,857 | 0,90 | échecs de contrat sur le cas « montant 0 » |
| 15:18:42 | latence_p95 | firing → ok | 1,87 s | 3 s | retour à la normale |
| 15:24:57.604 | disponibilite | ok → firing | 0,90 | 0,95 | panne contrôlée Qwen, 0,54 s après l'injection |
| 15:25:21.603 | disponibilite | firing → ok | 1,00 | 0,95 | après `/api/recover` et 12 requêtes |

Détails : `experiments/tp09/*_alerts.jsonl` et `experiments/tp09/incident.json`.

## 7. Baseline, charge et résilience

**Protocole figé** (`scripts/tp09_campaign.py`, constantes `PROTOCOL`/`WORKLOAD`) : 10 requêtes métier fictives distinctes × 2 = 20 requêtes par palier, même ordre ; concurrence 1 puis 5 ; stratégie de production `mono_b` ; décodage glouton, 100 tokens max, 0 retry ; admission 1 (429 au-delà) ; 1 requête de chauffe exclue ; instance jetable dédiée (port 8791, SQLite et logs propres) ; Mac M2 8 Go partagé (une autre instance FraudLab inactive présente) ; 17/12/2026. P95 sur 20 requêtes = indicatif.

**Qualité sur le jeu gelé TP04** (10 cas : 4 courants, 2 complexes, source absente, conflit, injection, sensible ; en processus, vrais modèles ; `experiments/tp09/quality.json`, `frozen_set_comparison.csv`) :

| Configuration | Contrats réussis | Appels | P50 s | P95 s | Tokens in/out | Énergie Wh/succès (est.) |
|---|---|---|---|---|---|---|
| B0 mono-A (SmolLM2-360M) | 5/10 | 7 | 3,15 | 5,31 | 2 694 / 298 | 0,033 |
| B1 mono-B (Qwen2.5-0.5B) | **9/10** | 7 | 2,84 | 8,34 | 2 493 / 169 | 0,021 |
| V2 routing | 7/10 | 7 | 3,19 | 9,71 | 2 605 / 221 | 0,031 |
| V2 cascade (A puis B) | 6/10 | 12 | 3,30 | 20,18 | 3 044 / 322 | 0,057 |
| B1 + cache, 2e passage | 9/10 (rapports identiques) | 1 | — | — | — | 0,003 |

Lecture : B0, B1 et routing reproduisent exactement les scores TP04 (5, 9, 7). B1 domine : meilleur taux, moins de tokens. Le Multi-LLM n'apporte pas de gain de qualité sur ce jeu ; le routing gagne sur T06/T09 (complexes/injection) mais perd sur les cas courants écrits par SmolLM2. La cascade est pénalisée par un **timeout réel** (T03, 25,8 s) : le processus Qwen est alors arrêté par le contrôle de délai et n'est pas relancé, d'où 3 `backend_error`. Le premier passage de campagne (`quality_run1_incident.json`) avait révélé le même mécanisme côté SmolLM2 ; il est conservé comme incident. **Constat de résilience : un timeout désactive un worker jusqu'à une reprise manuelle** (action n° 1 ci-dessous). Échec commun : le cas « montant 0 » (T03), déjà en échec au TP04.

**Charge HTTP — baseline (cache désactivé)** :

| Palier | Succès | 429 | P50 s | P95 s | Débit utile succès/s | Appels LLM | CPU s (mesuré) |
|---|---|---|---|---|---|---|---|
| c=1 | 18/20 | 0 | 1,81 | 6,89 | 0,33 | 18 | 59,5 |
| c=5 | 1/20 | 19 | 1,88 | 1,88 | 0,53 | 1 | 2,3 |

Goulot identifié au tableau de bord : la capacité d'inférence (1 génération à la fois, ≈ 1,7–2 s, pics à 6–8 s sur ce poste) ; à c=5, 95 % des requêtes sont refusées immédiatement (429), sans saturation mémoire (RSS stable ≈ 2,1 Go). Les 2 échecs du palier c=1 sont le cas « montant 0 » envoyé deux fois.

**Panne contrôlée** (`experiments/tp09/incident.json`, instance jetable, cache actif) : arrêt SIGTERM du processus Qwen après 10 requêtes normales → `/health` 200, `/ready` 503 ; 5 requêtes nouvelles → **503 en 7–25 ms** (timeout borné, refus explicite, aucune file, aucun appel externe) ; **alerte `disponibilite` déclenchée** 0,54 s après l'injection ; une requête déjà validée reste servie par le cache (mode dégradé) ; `POST /api/recover` → `/ready` 200 en 10,1 s ; première inférence réelle conforme **16,4 s** après la panne ; alerte **résolue** à 15:25:21. Le TP08 avait mesuré 18,6 s avec un redémarrage complet du service.

## 8. Optimisation : cache exact applicatif

**Choix selon le goulot** : le goulot est le calcul CPU d'une génération (≈ 2 s) avec admission 1. Un même cas d'alerte est consulté plusieurs fois (réouverture par l'analyste, second avis, rafraîchissement) : servir une réponse **déjà validée** évite une génération complète. Quantification/batching non retenus pour ce sprint (CPU Apple sans gain garanti, risque qualité) ; le routage adaptatif était déjà mesuré (pas de gain).

**Implémentation** (`src/ops.py::ResponseCache`, `src/app.py`) : LRU 256 entrées, TTL 1 h ; clé SHA-256 = faits + stratégie + révisions des deux modèles + SHA du prompt + politique + version du service (tout changement de version invalide le cache) ; **seuls les rapports ayant passé le contrat strict sont mis en cache** ; un hit ne prend pas le verrou d'admission. Accès local mono-analyste : pas de périmètre multi-utilisateur à isoler (à ajouter dans la clé en multi-tenant pour éviter toute fuite inter-utilisateurs). Une seule variable modifiée : `FRAUDLAB_CACHE` 0 → 1.

**Avant / après (même protocole, `experiments/tp09/before_after.csv`)** — gain relatif = (avant − après) / avant × 100 :

| Palier | Configuration | Succès | P95 s | Débit utile/s | Appels LLM | Tokens in/out | Hits | Wh/succès (est.) | Gain P95 | Gain Wh/succès | Débit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c=1 | Avant (cache off) | 18/20 | 6,89 | 0,33 | 18 | 6 316 / 464 | 0 | 0,0213 | — | — | — |
| c=1 | Après, cache froid | 18/20 | 6,17 | 0,58 | 9 | 3 158 / 232 | 9 | 0,0120 | −10 % | **−44 %** | **+77 %** |
| c=1 | Après, cache chaud | 18/20 | 0,007 | 5,67 | 0 | 0 / 0 | 18 | 0,0012 | −99,9 % | −94 % | ×17 |
| c=5 | Avant (cache off) | 1/20 | 1,88 | 0,53 | 1 | 352 / 26 | 0 | 0,0131 | — | — | — |
| c=5 | Après, cache froid | 1/20 | 5,86 | 0,17 | 1 | 350 / 26 | 0 | 0,0407 | n=1, non interprétable | | |
| c=5 | Après, cache chaud | 18/20 | 0,036 | 10,98 | 0 | 0 / 0 | 18 | 0,0006 | −98 % | −95 % | ×21 |

Qualité / non-régression : rapports identiques (9/9) entre passage froid et chaud sur le jeu gelé ; succès inchangé (18/20) à c=1 ; aucune réponse invalide servie (seuls les contrats validés sont mis en cache). Coût par succès estimé : 4,3 × 10⁻⁶ € avant, 2,4 × 10⁻⁶ € après froid (estimé, électricité seule).

**Interprétation et compromis.** Le gain est réel et proportionnel au taux de répétition de la charge : 50 % de requêtes répétées → −50 % d'appels et de tokens, −44 % d'énergie estimée par succès, +77 % de débit utile. Le P95 froid ne baisse que de 10 % : il est dominé par les pics de latence des générations non cachées. Le cache **ne règle pas** la capacité sous concurrence quand les requêtes sont nouvelles (c=5 froid : toujours 19 × 429) : il faut une file bornée ou plusieurs instances. Risques : réponse périmée si les faits changent (la clé contient tous les faits ; TTL 1 h) ; fuite inter-utilisateurs en multi-tenant (périmètre à ajouter dans la clé). **Décision : modification conservée** (`FRAUDLAB_CACHE=1` dans `.env.example`), qualité non dégradée et gains mesurés ; le bénéfice en production dépendra du taux de répétition réel, à mesurer en pilote via le hit rate du tableau de bord.

**Green AI** : énergie et CO₂e **estimés** = temps de traitement modèle mesuré × 25 W supposés (scénarios TP05 10/25/50 W ; sans wattmètre) × 20 gCO₂e/kWh (RTE 2025, émissions directes). Le temps CPU mesuré par psutil (service + processus modèles) suit la même tendance (59,5 s → 32,5 s → 3,7 s à c=1). Périmètre : inférence seule ; exclus chargement des modèles, entraînement, fabrication du matériel, réseau, veille. Énergie réelle : ND.

## 9. Production Readiness Checklist

| Critère | Seuil (fixé avant) | Résultat observé | Fenêtre / échantillon | Provenance | Statut | Action corrective |
|---|---|---|---|---|---|---|
| Qualité métier | ≥ 90 % de contrats sur le jeu gelé, pas de régression | B1 : 9/10 (IC Wilson 95 % ≈ 60–98 %) ; cache : rapports identiques | 10 cas TP04, 17/12/2026 | mesuré | **OK sous conditions** (n petit) | élargir le jeu gelé (≥ 50 cas) + annotation humaine |
| Latence et charge | P95 ≤ 3 s à c=1 ; débit utile ≥ 0,56 req/s (pointe du scénario) | P95 6,89 s (avant), 6,17 s (cache froid), 0,007 s (chaud) ; c=5 : 19/20 rejets sans cache chaud ; débit 0,33 → 0,58 succès/s | 20 req × 2 paliers × 3 configurations | mesuré | **Non atteint** sans cache chaud | 2–3 instances + cache partagé ; file bornée courte ; tester bf16/int8 |
| Fiabilité et reprise | succès ≥ 90 % ; reprise < 60 s | 90 % à c=1 ; panne détectée (alerte 0,54 s) ; reprise 16,4 s ; rollback 22,9 s | 1 panne, 1 rollback | mesuré | **OK** (1 seul essai) | relance automatique du worker après timeout |
| Coût et Green AI | coût/succès ≤ 0,01 € | 4,3 × 10⁻⁶ € → 2,4 × 10⁻⁶ € ; 0,021 → 0,012 Wh/succès ; API 0 € | campagne c=1 | estimé (électricité) ; API mesuré | **OK** | coût complet réel ND : mesurer au wattmètre, chiffrer l'exploitation |
| Observabilité | dashboard réel, traces corrélées, alerte déclenchée | `/ops` alimenté ; request_id/trace_id ; 3 alertes déclenchées et résolues | 3 instances de campagne | mesuré | **OK** | collecteur central (Prometheus/OpenTelemetry) si multi-instances |
| Livraison et sécurité | CI exécutée, santé, versions, secrets, rollback | CI GitHub + CI locale SUCCÈS ; /health /ready ; tags v1.0-stable / v1.1-rc1 ; 0 secret ; rollback OK | commit de la PR | mesuré | **OK** | authentification/TLS absents : interdit hors 127.0.0.1 |

**Décision : GO sous conditions** pour le scénario testé — démonstration et pilote local mono-analyste, ≤ 0,3 req/s, cache activé, données fictives/benchmark, supervision humaine, aucune action bancaire automatique. **NO-GO** pour le scénario 1 000 utilisateurs sur une instance unique : P95 et capacité non conformes, aucune authentification, qualité évaluée sur 10 cas seulement.

**Trois actions restantes**
1. **Résilience des workers** : relance automatique d'un processus modèle après timeout ou arrêt (backoff), puis rejouer routing/cascade.
2. **Capacité** : 2–3 instances derrière un reverse proxy avec `/ready`, cache partagé, file bornée courte ; rejouer c=5 et vérifier P95 ≤ 3 s.
3. **Qualité et gouvernance** : jeu gelé ≥ 50 cas annoté par deux relecteurs humains ; responsable d'exploitation nommé ; authentification avant toute ouverture réseau.

## 10. Mini-runbook

| Symptôme | Métrique / trace à consulter | Action | Vérification de reprise |
|---|---|---|---|
| Alerte `disponibilite` (503) | `/ready` (modèle `alive=false`), `/api/ops/traces` (`error=backend_unavailable`) | `POST /api/recover` (bouton « Réactiver l'analyse locale ») ; si échec, redémarrer `scripts/serve.py` | `/ready` 200, une requête réelle `contract_pass=true`, alerte `firing→ok` |
| Alerte `latence_p95` | tableau de bord : P95, CPU %, RSS ; traces lentes (`seconds`) | réduire la charge, fermer les applications concurrentes, vérifier le hit rate du cache | P95 ≤ 3 s sur 20 requêtes, alerte résolue |
| Alerte `succes_metier`, beaucoup de 429 | `rejected_429`, concurrence | répartir la charge, activer le cache, ajouter une instance | succès ≥ 90 % sur 20 requêtes |
| Alerte `succes_metier`, `invalid_contract` | traces : `outcome`, `models`, `prompt_sha256`, `config_version` | si un prompt/config a changé : rollback vers `v1.0-stable` (`scripts/rollback_test.py`) ; sinon analyser les cas | quality gate CI verte, succès ≥ 90 % |
| Worker arrêté après timeout (`backend_error` en série) | traces : `error=timeout` puis `backend_error` | `/api/recover` | `/ready` 200, requête réelle conforme |

## 11. Preuves

`experiments/tp09/` (quality, load, load_raw, incident, before_after.csv, frozen_set_comparison.csv, journaux JSONL anonymisés des requêtes et alertes), `evidence/rollback.json`, `evidence/ci_local.log`, `evidence/ci_smoke.json`, `evidence/tp09_dashboard.png`, `configs/ops.json`, `.github/workflows/ci.yml`, scripts `scripts/tp09_campaign.py`, `scripts/rollback_test.py`, `scripts/ci_local.sh`, `src/tp09_report.py`. Aucune clé API ni donnée sensible dans Git ou les logs ; les données sont fictives (charge) ou publiques anonymisées (OpenML 1597).

