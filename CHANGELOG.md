## TP09 — industrialisation, monitoring, optimisation — 17 décembre 2026 (v1.1-rc1)
- Observabilité : logs structurés JSONL + SQLite par requête IA (request_id/trace_id, modèle, prompt, tokens, coût/énergie estimés, cache, erreurs, CPU/RAM), tableau de bord /ops alimenté par les requêtes réelles.
- Quatre SLO figés avant les essais (configs/ops.json) et alertes automatiques horodatées ; alertes réellement déclenchées et résolues (latence, succès, disponibilité).
- Optimisation : cache exact des notes validées ; avant/après sur le même protocole (débit utile +77 %, appels −50 %, énergie/succès −44 % estimée, qualité identique).
- /health et /ready, .env.example, lanceur lisant .env, base et logs configurables.
- CI GitHub Actions + quality gate liée aux versions (prompt, modèles, jeu gelé), CI locale avec smoke HTTP réel ; tags v1.0-stable et v1.1-rc1 ; rollback blue/green testé.
- Campagne TP09 : jeu gelé B0/B1/V2 re-mesuré (1er passage conservé comme incident : timeout worker sans relance), charge c=1/c=5, panne contrôlée avec alerte et reprise.
- Documentation : docs/industrialisation.md (dimensionnement, architecture, SLO, checklist readiness, runbook, décision), rapport final et one-pager (Markdown + PDF), README restructuré.

## Finalisation TP et projet — 23 novembre 2026
- TP01/TP02 complétés et exécutés, sorties/figures et synthèse3pages.
- Ventilation du scénario financier, AS IS/TO BE, model card et ADR1page.
- Dashboard FinOps enrichi, écran TP & livrables et atelier aveugle158sorties.
- Procédure d’import des annotations humaines sans écraser les mesures ; aucune note préremplie.
- Documentation périmée archivée/corrigée et tableau limité au périmètre TP/projet.
- Rapport consolidé7pages ; C2 reste5pages, C3 2pages. Pas de soutenance/PPT.

# Préparation du 23 novembre 2026
- Intégration des TP04/TP05/TP08, du mini-lab M01 et du mini-défi diffusion au même projet.
- Orchestrateur à processus interruptibles, gardes communes, quatre stratégies et budgets.
- Première campagne conservée comme incident : timeout et panne héritée entre stratégies ; confirmation exécutée après vérification de disponibilité avant chaque stratégie.
- API locale de service, charge, reprise, sauvegarde/restauration, journal minimal et références hachées.
- Correction après benchmark : disponibilité seulement après warm-up et fin de récupération ; panne/reprise HTTP retestée avec inférence réelle.
- Analyse descriptive de fidélité/diversité sans réentraînement ni accès au test final.
- PDF C2/C3, rapport consolidé et fiche M01 mis en page. PowerPoint reporté à la demande de l’utilisateur.
- Aucune publication GitHub ni attribution fictive de contributions.

- Publication GitHub réalisée et contenu intégral vérifié : tauzinflavio/GenAI-LLM.
