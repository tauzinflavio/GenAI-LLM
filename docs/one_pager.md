# FraudLab - fiche de synthèse actualisée

**ECE MSc2 IA, 2026-2027.** Ahmed FILALI, Meriem SABRI, Flavio TAUZIN. Version locale 0.3.0-rc2. Mesures du 17 décembre 2026, support de soutenance actualisé le 18 décembre.

**Contributions collectives.** Ahmed FILALI, Meriem SABRI et Flavio TAUZIN ont travaillé ensemble sur le cadrage et le ROI, les données et la diffusion (J1), l'orchestration et l'évaluation Multi-LLM (J2), l'industrialisation et la rédaction. Aucun bloc n'est attribué exclusivement à un membre.

**Objectif.** Préparer une revue d'alerte fraude sous contrôle humain. Tester l'augmentation par diffusion et comparer un mono-LLM à une orchestration Multi-LLM, avec coûts et limites explicites. Aucune décision bancaire automatique.

**J1.** Données publiques anonymisées, partitions chronologiques. La pondération atteint une AP de validation de 0,7532 contre 0,6836 pour DDPM x4. L'écart au test ne prouve pas une supériorité de la diffusion : l'intervalle de confiance contient zéro. Le studio de diffusion reste démontrable.

**J2.** Dernier jeu gelé : mono-B **9/10**, dont trois gardes sans LLM, P95 en processus **8.59 s**, hors chargement. Qwen seul constitue le profil de production. Routing et cascade restent disponibles pour comparaison. Le contrôle automatique ne remplace pas la relecture humaine.

**Industrialisation.** Application et API locales, SQLite, logs corrélés, cache exact, SLO et alertes, reprise automatique des rôles nécessaires. Attention SDPA, quatre threads et un seul modèle chargé pour une baseline. Contrôle de qualité lié aux empreintes du code, du profil et des données. Dossier complet et manifeste de remise.

**Mesures et coût.** Campagnes qualité, charge et panne documentées séparément. Cache validé sans régression. L'énergie et le CO2e sont des estimations sous hypothèses déclarées, pas des mesures électriques. Le ROI central de +13 % est un scénario pédagogique, non un gain bancaire observé.

**Décision.** Contrôle de qualité validé au seuil inchangé de 90 %. GO sous conditions pour la démonstration locale supervisée. NO-GO pour une ouverture bancaire ou 1 000 utilisateurs sur cette instance. Limites : montant zéro, jeu de dix cas, pics de charge et absence d'authentification.

**Reste humain.** Le groupe doit compléter la relecture des 158 sorties préparées, confirmer ses contributions et valider la décision finale. Aucun avis humain n'a été inventé.
