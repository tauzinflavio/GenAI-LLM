# FraudLab — fiche de synthèse

**Projet** : FraudLab — génération de fraudes synthétiques et notes d'aide à la revue Multi-LLM · ECE MSc2 IA 2026–2027 · dépôt `github.com/tauzinflavio/GenAI-LLM` (tag `v1.1-rc1`)

**Équipe et rôles** (travail en parallèle sur tous les blocs) : **Ahmed FILALI** — données et baselines (J1), jeu gelé et benchmarks (J2), charge et panne (TP09), business case · **Meriem SABRI** — évaluation de la diffusion (J1), orchestration Multi-LLM (J2), SLO, alertes, FinOps et Green AI (TP09) · **Flavio TAUZIN** — entraînement DDPM (J1), gardes et contrôle JSON (J2), application, CI, cache et rollback (TP09). Cadrage, analyse et rapport faits ensemble.

**Problématique.** Un analyste fraude traite des alertes carte : les fraudes sont rares (473 / 283 726 transactions) et la revue d'une alerte est longue et répétitive. Peut-on (J1) enrichir les fraudes rares par diffusion pour mieux détecter, et (J2) préparer automatiquement une note de revue fiable, sobre et contrôlée, sans faire sortir de données du poste ?

**Enjeux.** Métier : temps de revue (hypothèse 6,25 min/alerte), qualité et traçabilité, aucune décision automatique. Techniques : données déséquilibrées et anonymisées (PCA), hallucination et injection de prompt, budget nul (CPU, 8 Go), confidentialité (inférence locale), mesure honnête coût/énergie.

**Solution.** Application locale FastAPI + interface : détecteur pondéré → note JSON générée par un orchestrateur de deux LLM locaux (SmolLM2-360M, Qwen2.5-0.5B : mono, routing, cascade) avec gardes, budgets, contrôle strict et abstention → décision humaine journalisée (SQLite). Studio DDPM tabulaire (J1). Industrialisation TP09 : CI GitHub Actions + quality gate, `/health` `/ready`, logs corrélés, tableau de bord `/ops`, 4 SLO et alertes, cache exact, rollback blue/green.

**Principaux résultats (mesurés sauf mention).**
- **J1** : AP validation pondération 0,753 > DDPM x4 0,684 > original 0,624 ; au test, écart DDPM–pondération non significatif (IC −0,060 ; +0,084) → diffusion non retenue pour la production.
- **J2** : jeu gelé de 10 cas : Qwen seul **9/10**, SmolLM2 5/10, routing 7/10, cascade 6/10 → le meilleur mono-modèle bat le Multi-LLM ; l'orchestrateur est conservé pour ses contrôles.
- **Optimisation** : cache des notes validées → débit utile +77 %, appels LLM −50 %, énergie/succès −44 % (estimée), qualité identique ; P95 0,007 s à chaud.
- **Exploitation** : alerte de panne en 0,54 s, reprise en 16,4 s, rollback en 22,9 s ; coût d'inférence ≈ 0,000 004 €/note, ≈ 0,4 mg CO₂e/note (estimés) ; API 0 €.
- **Valeur** (hypothétique) : ROI année 1 de −122 % / +13 % / +80 % (pessimiste / central / optimiste) ; rentable dès 1,83 min gagnée par alerte.

**Décision** : GO sous conditions pour un pilote local mono-analyste supervisé ; NO-GO pour 1 000 utilisateurs sur une instance (latence et capacité). Suite : relance automatique des workers, 2–3 instances avec cache partagé, jeu gelé élargi et annoté humainement.
