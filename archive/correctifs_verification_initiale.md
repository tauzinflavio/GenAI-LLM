# Vérification et correctifs de la version de Claude

Base examinée : `18190683721ef7689e6d13e13cbf7afacef18bdb` du dépôt `tauzinflavio/GenAI-LLM`.
Les modifications sont préparées dans une copie isolée ; elles ne sont pas publiées sur GitHub.

## Surveillance et alertes

Les SLO dont la valeur est inconnue affichent `insufficient_data`, jamais `ok`.
Le nombre minimum d'observations de latence porte sur les réponses HTTP 200 avec une durée,
et non sur toutes les requêtes reçues. Une fenêtre de 19 rejets et un succès ne certifie plus le P95.
Une absence d'observations ne résout pas une alerte déjà active. Les SLO de succès et de
disponibilité continuent à signaler une panne.

## Résultats de qualité et versions

La campagne enregistre désormais les SHA-256 du code d'orchestration (routage et budgets),
du code de génération, de la configuration complète des modèles, du prompt et du jeu gelé.
Le contrôle de qualité refuse des résultats anciens sans ces empreintes, ou tout changement
de ces fichiers depuis l'évaluation. Les anciens résultats sont conservés sans leur attribuer
rétroactivement une provenance qu'ils n'enregistraient pas.

Tests ciblés : 26 contrôles de monitoring, 14 tests d'orchestration, 11 contrôles de provenance,
et un smoke de la chaîne métier avec doubles. Les deux contrôles de provenance (même version
et refus des changements) sont également exécutés dans les procédures CI locale et GitHub.

## Reprise après timeout

La première nouvelle campagne a obtenu 3/10 en mono-B : T01 a dépassé le délai et arrêté Qwen,
puis les cas suivants ont rencontré un backend indisponible. Cette preuve est conservée dans
`experiments/tp09/quality_recheck_timeout.json` et ne valide pas le seuil de 90 %.
L'API transmet désormais le verrou d'admission à une reprise en arrière-plan quand un worker
est arrêté. La requête échouée n'est jamais rejouée. Une reprise fait une tentative de chargement,
rend le verrou même en cas d'échec, et laisse la readiness indiquer l'état réel du service.
La campagne restaure aussi les workers entre cas indépendants, sans effacer ni rejouer le cas
en échec. La comparaison doit donc distinguer cet essai du protocole historique de Claude.
Le comportement de reprise est testé sur les fonctions réelles de l'API avec des workers doubles.
Le test de la chaîne HTTP en mémoire (ASGI, sans socket réseau, modèles doubles) vérifie
504 au timeout, readiness 503 pendant la reprise, puis readiness 200 et requête suivante conforme.
Le collecteur CPU/RAM supporte aussi un refus d'accès du système : une mesure indisponible
reste inconnue et ne fait plus échouer la réponse métier.

## Limites maintenues

Dernier essai réel du 17 décembre 2026 : mono-A 5/10, mono-B 8/10, routing 6/10,
cascade 9/10. Mono-B manque le seuil de 90 % : timeout de T01 et contrat T03 invalide.
Les reprises avant T02 (mono-B) et T06 (routing) sont enregistrées, sans retry des cas échoués.
Le cache passe les deux contrôles de non-régression. Une campagne intermédiaire avait obtenu
5/10, 9/10, 7/10, 9/10 : la variabilité reste une limite de ce poste partagé.
**Décision du correctif : tests fonctionnels validés, livraison bloquée par le contrôle de qualité.**
Les performances CPU et les délais doivent être stabilisés avant de revendiquer une version validée.
Le champ Git de ces campagnes provient du dossier de travail englobant ; les empreintes des fichiers
évalués identifient le code exact. Il ne faut pas attribuer ces nouvelles mesures au commit GitHub original.

Le jeu gelé reste limité à 10 cas. Réussir un contrat JSON ne démontre pas à lui seul la qualité
métier. Les annotations humaines doivent être réellement remplies par les relecteurs.
Les campagnes de charge, d'incident et de rollback de Claude restent des preuves historiques ;
elles ne sont pas présentées comme rejouées après ces correctifs. Les estimations d'énergie
ne sont pas des mesures électriques. Le périmètre demeure une démonstration locale supervisée.
