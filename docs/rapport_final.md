# FraudLab — rapport final de projet

ECE Paris · MSc2 Artificial Intelligence · 2026–2027 · modules **Generative AI and Diffusion Models** (J1) et **Multi-LLM Architectures and Eco-Responsible AI** (J2).
Groupe : Ahmed FILALI, Meriem SABRI, Flavio TAUZIN (contributions : voir §11). Version : `v1.1-rc1`, 17 décembre 2026.
Convention de preuve : chaque valeur est **mesurée**, **calculée**, **estimée** ou **ND** (non disponible). Le scénario métier et le ROI sont des hypothèses pédagogiques autorisées ; aucun chiffre bancaire réel n'est revendiqué.

## 1. Problématique, cible et hypothèses

**Contexte.** Dans une équipe de lutte contre la fraude carte, un analyste examine des alertes générées par un score. Deux irritants : (1) les fraudes sont **rares** (473 sur 283 726 transactions après dédoublonnage, mesuré), ce qui limite l'apprentissage ; (2) la revue d'une alerte prend du temps (6,25 min dans le scénario AS IS, hypothèse) et la rédaction de la note de revue est répétitive.

**AS IS → TO BE.** AS IS : alerte → consultation manuelle des éléments → rédaction libre → décision. TO BE : alerte → score du détecteur → **note d'aide à la revue générée** (montant, score, pays connu, action `review`/`abstain`) au format JSON strictement contrôlé → décision humaine journalisée. Le système **ne prend aucune décision bancaire** : il prépare une revue.

**Pourquoi l'IA générative, et ce qu'une solution non IA fait déjà.** Une règle déterministe produit déjà une note correcte à partir de champs structurés : c'est notre baseline non IA, conservée comme repli. L'apport testé du LLM est la rédaction et la robustesse à des entrées moins structurées (notes libres, cas complexes) ; l'apport testé de la diffusion est l'augmentation des fraudes rares. Le projet est construit pour **pouvoir conclure négativement** si ces apports ne sont pas démontrés.

**Hypothèses de travail.**
- H1 (J1) : ajouter des fraudes synthétiques DDPM au train améliore l'average precision (AP) du détecteur par rapport aux baselines non génératives.
- H2 (J2) : une architecture Multi-LLM (routing ou cascade) améliore la conformité des notes par rapport au meilleur mono-modèle, à coût et latence acceptables.
- H3 (TP09) : un cache exact des notes validées réduit appels, latence et énergie sans dégrader la qualité.

**Contraintes.** Données publiques anonymisées (PCA), aucune donnée client ; budget nul (pas de cloud/GPU) ; poste Mac M2 8 Go ; confidentialité : aucune donnée ne quitte le poste pendant l'inférence.

## 2. Données

Source : OpenML 1597 v1 (ULB/Worldline, carte de crédit, 284 807 lignes, 492 fraudes brutes ; 1 081 doublons retirés → 283 726 lignes, 473 fraudes). Variables V1–V28 (composantes PCA, non interprétables) et `log1p(Amount)` ; `Time` et `Class` exclus des générations et des faits LLM. Partitions **chronologiques** (horodatages égaux regroupés) : train 170 235 / 342 fraudes, validation 56 745 / 57, test final 56 746 / 74. Transformations apprises sur train. Licence OpenML « Public » (sans droit détaillé de redistribution : les données brutes ne sont pas versionnées, elles sont téléchargées par script avec empreinte). Manifeste : `data/manifest.md`. Jeux LLM : fixtures **fictives** gelées (10 cas TP04 : courants, complexes, source absente, conflit, injection, demande sensible ; 12 tâches M01). La reconstruction sur un clone neuf (17/12/2026) redonne l'AP de validation de B1 à l'identique (0,7532).

## 3. J1 — Diffusion : modèle, protocole, résultats

**Modèle et justification.** DDPM gaussien inconditionnel sur la classe fraude (Ho et al., 2020 ; variante tabulaire inspirée de TabDDPM, Kotelnikov et al., 2023). Réseau de débruitage MLP 128–128 SiLU, **100 pas**, schedule bêta linéaire 1e-4 → 0,15, Adam 1e-3, 2 000 mises à jour, échantillonnage ancestral ; entraîné localement (aucun checkpoint pré-entraîné n'existe pour ces variables PCA). Alternatives écartées : GAN (instabilité, mode collapse étudiés au TP02), VAE (TP02), SMOTE (non génératif, couvert par le suréchantillonnage).

**Protocole.** Même détecteur (régression logistique), mêmes partitions ; seeds 17/42/73 ; ratios d'ajout x1 et x4 ; le suréchantillonnage reçoit le même nombre d'ajouts acceptés que le DDPM ; contrôle de validité des sorties (valeurs finies, montant ≥ 0) ; seuil figé sur F1 validation ; **test final évalué une seule fois** (script qui refuse une seconde évaluation).

| Configuration | AP validation (moy. 3 seeds) | AP test (seed 42) |
|---|---|---|
| B0 original | 0,6236 | 0,6946 |
| B1 pondération des classes | **0,7532** | 0,7442 |
| B2 suréchantillonnage x1 / x4 | 0,6934 / 0,7088 | 0,7278 / 0,7535 |
| G1 DDPM x1 / x4 | 0,6720 / 0,6836 | 0,7285 / 0,7551 |

**Résultat.** H1 **non démontrée** : la pondération, choisie sur validation, reste la référence ; sur le test, DDPM x4 dépasse descriptivement la pondération de 0,011 AP, mais l'IC bootstrap à 95 % de l'écart va de −0,060 à +0,084. Fidélité/diversité (seed 42, x4) : 71 rejets sur 1 368 ; KS marginal moyen 0,149 ; Wasserstein standardisé 0,232 ; aucune quasi-copie du train (seuil 1e-6). Coût : entraînement ≈ 1,4 s, échantillonnage de 1 368 lignes ≈ 0,09 s (CPU, mesuré). Le DDPM est exposé dans l'interface (studio de diffusion : seed, nombre d'échantillons, rejets) mais **n'est pas utilisé** pour entraîner le détecteur de production.

## 4. J2 — Architecture et Multi-LLM

**V1 (baseline mono-modèle)** : interface → FastAPI → un LLM → contrôle JSON. **V2 (Multi-LLM)** : interface → FastAPI (validation des entrées, Host/Origin, admission 1, budgets) → **orchestrateur** → deux processus modèles interruptibles → contrôle strict → abstention si échec → SQLite. Schémas : `deliverables/Architecture_ADR_FraudLab.pdf`, `docs/industrialisation.md` §3.

**Modèles et rôles.** A = SmolLM2-360M-Instruct (rapide, « writer ») ; B = Qwen2.5-0.5B-Instruct (meilleur respect des formats, « verifier ») ; révisions Hugging Face figées, licence Apache-2.0, float32 CPU, décodage glouton, 100 tokens. Choix contraint par 8 Go de RAM et l'absence de GPU ; aucune API externe (confidentialité, coût, quotas). Stratégies implémentées (`src/orchestrator.py`) : `mono_a`, `mono_b`, **routing** (B pour les cas complexes ou contenant une note non fiable, A sinon), **cascade** (A puis B seulement si le contrat de A échoue). Contrôles communs : gardes déterministes (source absente, conflit, demande sensible) avant tout appel, 2 appels max, budget de 4 600 tokens, 20 s par appel, 45 s par requête, 0 retry, validation JSON stricte (types, clés, doublons, NaN), abstention en cas d'échec. Il s'agit d'une orchestration de modèles distincts, pas d'un MoE interne.

**Résultats (jeu gelé de 10 cas, re-mesuré au TP09 avec le protocole TP04)** :

| Configuration | Contrats réussis | Appels | Tokens in/out | P50 s | Énergie Wh/succès (est.) |
|---|---|---|---|---|---|
| B0 mono-A | 5/10 | 7 | 2 694 / 298 | 3,15 | 0,033 |
| B1 mono-B | **9/10** | 7 | 2 493 / 169 | 2,84 | **0,021** |
| V2 routing | 7/10 | 7 | 2 605 / 221 | 3,19 | 0,031 |
| V2 cascade | 6/10 (9/10 au TP04) | 12 | 3 044 / 322 | 3,30 | 0,057 |

**Lecture.** H2 **non démontrée** : B1 seul domine (qualité, tokens, énergie). Le routing réussit les cas complexes/injection grâce à B mais échoue sur des cas courants confiés à A ; la cascade égale B au TP04 avec 5 appels de plus, et subit au TP09 un timeout réel qui désactive un worker. Le cas « montant 0 » échoue partout. Mini-lab M01 (12 tâches) : A et B obtiennent 3/12 au contrôle automatique ; aucun ne satisfait le seuil figé. **Décision** : production = orchestrateur avec stratégie `mono_b` (on conserve gardes, budgets, contrôle strict et repli déterministe), routing/cascade gardés pour l'expérimentation. Résultat négatif argumenté : l'architecture Multi-LLM n'est pas justifiée par la qualité sur ce cas d'usage et ce jeu.

## 5. Protocole expérimental commun et baselines

Mêmes entrées (fixtures gelées et hachées), mêmes révisions, mêmes paramètres de décodage, même matériel (Mac M2 8 Go, 4 threads), chauffe exclue, nombre d'essais et seuils fixés avant exécution (`configs/ops.json` committé avant la campagne TP09). Baselines : règle déterministe (non IA), B0 et B1 mono-modèles, V2 routing/cascade. Indicateurs : taux de contrats exacts, P50/P95, débit, erreurs/429/timeouts, tokens, appels, coût et énergie estimés, robustesse (panne, fallback). Limites : petits N (10 cas, 20 requêtes par palier : P95 indicatif) ; contrôle automatique ≠ jugement humain (relecture en aveugle préparée dans `/review`, non réalisée).

## 6. Industrialisation (TP08 → TP09)

Détails, chiffres et preuves : **`docs/industrialisation.md`**.
- **Déploiement reproductible** : venv + dépendances figées + `.env.example` + `src/prepare_demo.py`, rejoué sur clone neuf ; Docker non fourni (procédure équivalente justifiée).
- **Santé** : `/health`, `/ready` testés pendant la panne (200 / 503).
- **CI/CD** : GitHub Actions (tests, quality gate liée aux versions du prompt/modèles/jeu gelé, secrets, smoke) + CI locale avec smoke HTTP réel ; tags `v1.0-stable` / `v1.1-rc1` ; stratégie blue/green locale ; **rollback testé** en 22,9 s avec smoke conforme.
- **Monitoring / LLMOps** : logs JSONL et SQLite par requête corrélés par `request_id`/`trace_id` (modèle, prompt, tokens, coût, fallback, cache, erreurs, CPU/RAM), tableau de bord `/ops` alimenté par les requêtes réelles.
- **SLO et alertes** : succès ≥ 90 %, P95 ≤ 3 s, disponibilité ≥ 95 %, coût/succès ≤ 0,01 € ; alertes automatiques réellement déclenchées puis résolues (latence 7,56 s ; succès 0,857 ; disponibilité 0,90 pendant la panne).
- **Scalabilité** : deux paliers (c=1, c=5) ; capacité ≈ 0,33–0,60 succès/s par instance ; scénario 1 000 utilisateurs (0,56 req/s en pointe) → 2 à 3 instances CPU ; goulots : CPU d'inférence, RAM 8 Go, SQLite, hôte unique.
- **Résilience** : arrêt contrôlé du modèle → alerte en 0,54 s, 503 bornés, réponses validées servies par le cache, reprise en 16,4 s.
- **Sécurité / éthique** : écoute 127.0.0.1, contrôle Host/Origin et tailles, aucune clé ni donnée sensible dans Git/logs, prompts et sorties non journalisés, gardes contre injection et demandes sensibles (le cas d'injection est réussi par B), modèles Apache-2.0, données publiques anonymisées ; risques résiduels : hallucination (d'où le contrôle strict et l'abstention), absence d'authentification, biais non étudiés sur des données PCA.

## 7. Optimisation, coûts et impact environnemental

**Levier mesuré : cache exact applicatif** des notes validées (clé = faits + stratégie + révisions + prompt + politique). Même protocole, une seule variable modifiée :

| Palier c=1 | P95 s | Débit utile/s | Appels LLM | Énergie Wh/succès (est.) |
|---|---|---|---|---|
| Avant (sans cache) | 6,89 | 0,33 | 18 | 0,0213 |
| Après, cache froid (50 % de répétitions) | 6,17 (−10 %) | 0,58 (+77 %) | 9 (−50 %) | 0,0120 (−44 %) |
| Après, cache chaud | 0,007 (−99,9 %) | 5,67 | 0 | 0,0012 (−94 %) |

Qualité : identique (rapports 9/9 identiques sur le jeu gelé ; 18/20 succès avant et après). Limite : aucun gain de capacité pour des requêtes nouvelles sous concurrence (c=5 froid : 19 rejets sur 20 avant et après). H3 **validée** sous l'hypothèse d'un taux de répétition des consultations, à mesurer en pilote. Modification conservée.

**Coûts.** API : 0 € (mesuré, aucun appel payant). Électricité d'inférence : ≈ 4 × 10⁻⁶ €/succès (estimé : temps mesuré × 25 W supposés × 0,20 €/kWh). Pour 300 000 requêtes/mois : ≈ 5,75 kWh, ≈ 1,15 €/mois (estimé) ; matériel 3 mini-PC amortis ≈ 58 €/mois (hypothèse) ; exploitation complète du scénario central 8 000 €/an (hypothèse C2). Le coût dominant est humain (revue, supervision), pas l'inférence.

**Green AI.** Mesuré : temps de traitement et temps CPU (psutil) par palier (59,5 s → 32,5 s → 3,7 s CPU à c=1). Estimé : énergie = durée × 25 W (sensibilité 10/25/50 W au TP05), CO₂e = énergie × 20 gCO₂e/kWh (RTE 2025, émissions directes, moyenne annuelle) → ≈ 0,43 mg CO₂e par note avant cache, 0,24 mg après. Périmètre : inférence seule ; exclus entraînement, chargement, fabrication, réseau. Énergie réelle : ND (pas de wattmètre). Sobriété : choix de B seul (−42 % d'appels par rapport à la cascade), modèles < 0,5 Md de paramètres sur CPU, cache.

## 8. Valeur métier, business case et ROI

**Valeur attendue (hypothèse métier, non démontrée).** Scénario central : 24 000 alertes/an ; 2 min brutes gagnées par alerte grâce à la note préparée, 0,5 min de revue ajoutée (contrôle de la note) ; coût analyste 45 €/h. **Bénéfice démontré** : uniquement technique (notes conformes à 90 % sur le jeu gelé, coût d'inférence quasi nul, service observable et résilient). Aucun gain de temps bancaire n'a été observé.

**Coûts et ROI année 1** (`experiments/results/financial_breakdown.csv`) : investissement initial 15 000 € (cadrage, données, diffusion, LLM, UI/API, qualification) ; exploitation 10 000 / 8 000 / 7 000 €/an.

| Scénario | Gain net opérationnel/an | Coût année 1 | ROI année 1 = (bénéfices − coûts) / coûts |
|---|---|---|---|
| Pessimiste | −5 500 € | 25 000 € | −122 % |
| Central | 26 000 € | 23 000 € | **+13 %** |
| Optimiste | 39 500 € | 22 000 € | +80 % |

**Sensibilité et seuils (calculé, scénario central).** Chaque minute brute gagnée par alerte vaut 18 000 €/an (24 000 × 45 €/60). Seuil de rentabilité année 1 : **1,83 min** gagnée par alerte ; à partir de l'année 2 (sans investissement initial) : **1,0 min**. Conditions de réussite : mesurer en pilote le temps réellement gagné, un taux de notes conformes ≥ 90 % sur un jeu plus large annoté humainement, et une revue ajoutée ≤ 0,5 min. Acheteur : direction fraude / opérations d'une banque ; modèle : outil interne (pas de prix de vente).

## 9. Limites et risques

Jeux d'évaluation petits ; contrôle automatique de format plutôt que jugement sémantique humain ; données PCA (aucune explication métier des variables) ; latences de queue élevées sur un poste 8 Go (pics 6–25 s) et worker désactivé après timeout ; capacité d'une instance inférieure à la pointe du scénario 1 000 utilisateurs ; énergie et coût complet non mesurés ; scénario métier hypothétique ; accès analyste simulé sans authentification. Aucun usage pour une décision bancaire réelle.

## 10. Conclusion et décision

J1 : la diffusion tabulaire fonctionne (échantillons valides, diversifiés, sans copie) mais **n'améliore pas** significativement la détection : la pondération des classes reste le choix de production. J2 : **le meilleur mono-modèle (Qwen2.5-0.5B) bat les architectures Multi-LLM** testées ; l'orchestrateur reste utile pour ses contrôles (gardes, budgets, abstention). TP09 : le service est relançable, observable, alerté, testé en panne, optimisé par un cache mesuré et réversible par rollback. **Décision : GO sous conditions** pour un pilote local mono-analyste supervisé ; **NO-GO** pour 1 000 utilisateurs sur une instance. Prochaines actions : relance automatique des workers, 2–3 instances avec cache partagé, jeu gelé élargi et annoté humainement, responsable d'exploitation nommé.

## 11. Contributions

| Membre | Contributions (J1 · J2 · TP09 · livrables) |
|---|---|
| Ahmed FILALI | J1 : préparation des données et baselines · J2 : jeu d'évaluation gelé et benchmarks · TP09 : tests de charge et panne contrôlée · business case et ROI |
| Meriem SABRI | J1 : évaluation de la diffusion (fidélité, test final) · J2 : orchestration Multi-LLM (routing, cascade) · TP09 : SLO, alertes, FinOps et Green AI · rapport final |
| Flavio TAUZIN | J1 : entraînement du DDPM et studio de diffusion · J2 : gardes, contrôle JSON et mini-lab M01 · TP09 : application/API, CI, cache et rollback · intégration du dépôt |

Organisation : les trois membres ont travaillé en parallèle sur J1, J2 et l'industrialisation, chacun prenant une partie de chaque bloc. Cadrage métier, choix des modèles, analyse des résultats et rédaction du rapport et de la fiche de synthèse ont été faits ensemble.

Références : Ho, Jain, Abbeel, *Denoising Diffusion Probabilistic Models*, NeurIPS 2020 ; Kotelnikov et al., *TabDDPM*, ICML 2023 ; OpenML 1597 ; RTE, Bilan électrique 2025 (émissions) ; supports ECE (syllabi, TP04–TP09).
