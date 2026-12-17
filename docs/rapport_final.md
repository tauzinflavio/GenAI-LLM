# FraudLab - rapport final actualisé

ECE MSc2 Intelligence artificielle, 2026-2027. Ahmed FILALI, Meriem SABRI, Flavio TAUZIN.
Version locale intégrée `0.3.0-rc2`, dérivée de la source GitHub `1819068`. Code, sources et preuves intégrés au dépôt GenAI-LLM.
Dernière campagne qualité : **17/12/2026 à 20:15 UTC**. Chaque résultat est mesuré, calculé, estimé ou ND. Les gains bancaires sont hypothétiques.
Les résultats J1 proviennent des archives d'expérience déjà présentes. Les campagnes J2/TP09 et les parcours applicatifs sont vérifiés séparément sur la version locale.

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

## 4. J2 - modèles et protocole actualisé

A : SmolLM2-360M-Instruct, B : Qwen2.5-0.5B-Instruct. Révisions figées dans `configs/llm_models.json`, licence Apache-2.0. CPU float32, décodage glouton, 100 tokens maximum, attention SDPA et 4 threads. Aucune API externe.

Production recommandée : `mono_b`. Un seul modèle réside en mémoire pour chaque baseline mono-modèle. Routing et cascade chargent les deux rôles. Le changement de stratégie peut retourner 503 pendant le chargement, puis le client peut soumettre une nouvelle requête. La readiness peut cibler une stratégie. Aucune inférence échouée n'est rejouée automatiquement.

Même jeu gelé de 10 cas, mêmes attentes exactes, 20 s par appel, 45 s par requête et 2 appels maximum. Trois cas réussissent grâce aux gardes avant tout LLM. Les latences du tableau portent sur les cas avec appel en processus, hors chargement. Les workers nécessaires sont restaurés entre cas indépendants, sans effacer le cas échoué.

| Stratégie | Contrats exacts | Appels LLM | P50 s | P95 s | Wh/succès estimés |
|---|---|---|---|---|---|
| mono_a | 5/10 | 7 | 1.96 | 2.72 | 0.0210 |
| mono_b | 9/10 | 7 | 1.87 | 8.59 | 0.0212 |
| routing | 7/10 | 7 | 1.80 | 5.95 | 0.0197 |
| cascade | 9/10 | 12 | 10.62 | 23.89 | 0.0715 |

Le contrôle de qualité mono-B est **validé** au seuil inchangé de 90 %. Le cache conserve les rapports validés identiques. Le cas du montant zéro reste une limite connue. Ce score ne démontre ni une qualité sémantique humaine ni la performance sur toutes les transactions.

La cascade ne démontre pas de supériorité justifiant ses appels supplémentaires sur ce jeu. Le routage pénalise les cas courants confiés au plus petit modèle. L'orchestrateur reste utile pour les gardes, les budgets, le contrôle du JSON et l'abstention.

## 5. Industrialisation et corrections vérifiées

- Reconstruction : les 260 fichiers de la version de Claude ont été vérifiés par empreinte Git avant intégration. Dépendances figées, préparation reproductible, Git local et procédure de lancement fournis.
- Surveillance : les valeurs non calculables restent inconnues. Le volume minimal du P95 compte les observations de latence, pas les refus. Une absence de données ne résout plus une alerte.
- Provenance : SHA-256 du prompt, des modèles, du code d'orchestration et de génération, du profil d'inférence, des rôles et du jeu gelé. Une modification invalide le contrôle de qualité jusqu'à une nouvelle mesure.
- Reprise : chargement en arrière-plan des seuls rôles requis, verrou d'admission libéré même en cas d'échec. Pas de boucle de retry. Les réponses déjà validées restent accessibles par cache.
- HTTP et traces : `/health`, `/ready`, `/ops`, identifiants de corrélation, journaux minimaux, refus des entrées invalides et de toute décision bancaire automatique.
- Les tests unitaires, le test ASGI avec doubles et les tests HTTP avec vrais modèles sont séparés dans les preuves. Une CI GitHub ancienne ne vaut pas exécution de la nouvelle version locale.

Panne réelle de cette version : alerte déclenchée, résolue. Première inférence non cachée après reprise : 11.47 s après la panne. La reprise est automatique, sans rejouer la requête échouée.

Le retour arrière est testé séparément vers un état rc1 avec les premiers correctifs, identifié par le tag local `rollback-safe-rc1`. La copie originale de Claude a produit une erreur HTTP 500 liée à une permission système et ne sert donc pas de repli validé. Cet échec est conservé. Les données et poids locaux sont partagés en lecture. Les preuves historiques originales ne sont pas attribuées à la nouvelle version.

Retour arrière validé vers `rollback-safe-rc1` en 84.28 s, chargement des modèles inclus.

## 6. Charge, cache et limites de capacité

Protocole HTTP : 20 requêtes par palier, concurrence 1 puis 5, même séquence de dix entrées fictives répétée deux fois, une chauffe exclue. Froid signifie un premier passage avec répétitions, pas vingt cache misses distincts. La colonne P95 porte sur les réponses HTTP 200 ; avec un seul succès à c=5, elle ne permet aucune conclusion statistique.

| Configuration | Concurrence | Succès métier | Refus 429 | P95 HTTP 200 s | Appels LLM | Hits cache |
|---|---|---|---|---|---|---|
| Sans cache | 1 | 18/20 | 0 | 2.069 | 20 | 0 |
| Sans cache | 5 | 1/20 | 19 | 2.094 | 1 | 0 |
| Cache froid | 1 | 18/20 | 0 | 1.580 | 11 | 9 |
| Cache froid | 5 | 1/20 | 19 | 1.625 | 1 | 0 |
| Cache chaud | 1 | 18/20 | 0 | 0.006 | 2 | 18 |
| Cache chaud | 5 | 18/20 | 1 | 0.026 | 1 | 18 |

Cette campagne correspond aux empreintes du code actuel.
Le cache bénéficie aux consultations répétées. Il ne garantit pas la capacité pour des requêtes toutes nouvelles sous concurrence. Le poste partagé de 8 Go et les petits échantillons limitent la généralisation des latences.

## 7. FinOps, énergie et confidentialité

API payante : aucun appel, coût externe nul. Estimation d'énergie : durée d'inférence mesurée multipliée par 25 W supposés, avec sensibilité 10/25/50 W. CO2e : kWh multipliés par 20 gCO2e/kWh, hypothèse RTE 2025 utilisée dans le projet. Électricité : 0,20 euro/kWh supposé.

Il ne s'agit pas d'une mesure électrique. Le chargement, la fabrication, le réseau et la veille sont exclus. Les temps CPU/RAM impossibles à lire sur le système restent ND. On ne déduit pas le CO2e du seul nombre d'appels. Les rôles inutilisés sont déchargés et seuls les rapports validés sont mis en cache.

Les transactions sont publiques et anonymisées, les cas LLM fictifs. L'écoute est locale, les références libres sont hachées, les journaux opérationnels excluent les prompts et sorties libres. L'absence d'authentification interdit une ouverture à des utilisateurs distants.

## 8. Valeur métier, business case et ROI

**Valeur attendue (hypothèse métier, non démontrée).** Scénario central : 24 000 alertes/an ; 2 min brutes gagnées par alerte grâce à la note préparée, 0,5 min de revue ajoutée (contrôle de la note) ; coût analyste 45 €/h. **Bénéfice démontré** : uniquement technique (notes conformes à 90 % sur le jeu gelé, coût d'inférence quasi nul, service observable et résilient). Aucun gain de temps bancaire n'a été observé.

**Coûts et ROI année 1** (`experiments/results/financial_breakdown.csv`) : investissement initial 15 000 € (cadrage, données, diffusion, LLM, UI/API, qualification) ; exploitation 10 000 / 8 000 / 7 000 €/an.

| Scénario | Gain net opérationnel/an | Coût année 1 | ROI année 1 = (bénéfices − coûts) / coûts |
|---|---|---|---|
| Pessimiste | −5 500 € | 25 000 € | −122 % |
| Central | 26 000 € | 23 000 € | **+13 %** |
| Optimiste | 39 500 € | 22 000 € | +80 % |

**Sensibilité et seuils (calculé, scénario central).** Chaque minute brute gagnée par alerte vaut 18 000 €/an (24 000 × 45 €/60). Seuil de rentabilité année 1 : **1,83 min** gagnée par alerte ; à partir de l'année 2 (sans investissement initial) : **1,0 min**. Conditions de réussite : mesurer en pilote le temps réellement gagné, un taux de notes conformes ≥ 90 % sur un jeu plus large annoté humainement, et une revue ajoutée ≤ 0,5 min. Acheteur : direction fraude / opérations d'une banque ; modèle : outil interne (pas de prix de vente).

## 9. Décision et actions du groupe

GO sous conditions pour une démonstration locale, supervisée et à faible concurrence. NO-GO pour une décision bancaire réelle ou 1 000 utilisateurs sur une seule instance. Le résultat négatif sur l'utilité de la diffusion et du Multi-LLM fait partie du projet.

La relecture humaine reste obligatoire : 158 sorties et grilles sont préparées dans `/review`. Aucun score humain n'a été créé automatiquement. Les membres doivent remplir et importer leur relecture, puis confirmer les contributions et la décision finale. La présentation est reportée à la demande de Flavio.

Les premiers essais après vérification ont échoué à cause de timeouts (3/10 puis 8/10 en mono-B), et sont conservés dans `experiments/verification_17dec`. Le profil mémoire et SDPA répondent à ce diagnostic. Un succès sur dix cas ne supprime pas l'incertitude sur d'autres entrées.


## 10. Contributions et références

Répartition indiquée dans la version de Claude, à confirmer par les membres.


| Membre | Contributions (J1 · J2 · TP09 · livrables) |
|---|---|
| Ahmed FILALI | J1 : préparation des données et baselines · J2 : jeu d'évaluation gelé et benchmarks · TP09 : tests de charge et panne contrôlée · business case et ROI |
| Meriem SABRI | J1 : évaluation de la diffusion (fidélité, test final) · J2 : orchestration Multi-LLM (routing, cascade) · TP09 : SLO, alertes, FinOps et Green AI · rapport final |
| Flavio TAUZIN | J1 : entraînement du DDPM et studio de diffusion · J2 : gardes, contrôle JSON et mini-lab M01 · TP09 : application/API, CI, cache et rollback · intégration du dépôt |

Organisation : les trois membres ont travaillé en parallèle sur J1, J2 et l'industrialisation, chacun prenant une partie de chaque bloc. Cadrage métier, choix des modèles, analyse des résultats et rédaction du rapport et de la fiche de synthèse ont été faits ensemble.

Références : Ho, Jain, Abbeel, *Denoising Diffusion Probabilistic Models*, NeurIPS 2020 ; Kotelnikov et al., *TabDDPM*, ICML 2023 ; OpenML 1597 ; RTE, Bilan électrique 2025 (émissions) ; supports ECE (syllabi, TP04–TP09).
