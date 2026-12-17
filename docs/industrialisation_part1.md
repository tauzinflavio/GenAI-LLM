# TP09 — Industrialisation, monitoring et optimisation de FraudLab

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
| Capacité d'une instance (cache désactivé) | voir §7, palier c=1 | **CAPA_C1** | mesurée |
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

**Instances nécessaires** à la pointe, avec 70 % d'utilisation cible : N = 0,56 × (1 − h) / (0,7 × CAPA_C1), où h est le taux de hit du cache sur le trafic réel. CALC_INSTANCES

**Budget mensuel estimé (auto-hébergement CPU)** : BUDGET_MENSUEL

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
