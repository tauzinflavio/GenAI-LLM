# FraudLab - version locale intégrée

## Ouvrir l'application

Sur ce Mac, double-cliquer sur `Lancer_FraudLab.command`, puis ouvrir `http://127.0.0.1:8785/`.
Le tableau de bord se trouve sur `/ops`, les grilles de relecture sur `/review`.
Un environnement Python persistant et les liens vers les modèles et données déjà préparés sont présents localement.
Le premier chargement prend quelques secondes. L'inférence ne contacte aucun service externe.

Le port 8785 distingue cette version des copies précédentes sur 8784. Le profil recommandé est Qwen seul (`mono_b`).
Les autres stratégies chargent leurs modèles à la demande : un premier refus temporaire peut signaler ce chargement.
La readiness d'une stratégie est consultable sur `/ready?strategy=cascade` (ou `mono_a`, `mono_b`, `routing`).

## Lire le dossier de remise

- `deliverables/Rapport_final_FraudLab.pdf` : rapport actualisé depuis les preuves.
- `deliverables/One_pager_FraudLab.pdf` : synthèse d'une page.
- `docs/rapport_final.md` : source modifiable du rapport.
- `experiments/tp09/` : dernières campagnes qualité, charge et incident.
- `experiments/verification_17dec/` : essais précédents conservés, y compris les échecs.
- `evidence/final_verification.json` : statut précis des vérifications finales lorsqu'elles sont terminées.

La présentation et la vidéo de démonstration sont prêtes. La vidéo est intégrée à la slide 12 du support Canva.

**Validation humaine à terminer.** Les grilles de relecture sont disponibles dans `/review`. Les notes de qualité humaine restent à renseigner par les membres du groupe.

**Données de démonstration.** La base locale contient les essais du parcours, dont des avis simulés pour vérifier leur enregistrement. Ces essais vérifient le fonctionnement de l'application ; ils ne remplacent pas une relecture humaine.

## Périmètre et provenance

Cette copie contient l'ensemble des 260 fichiers de la source GitHub `1819068`, vérifiés avant intégration,
puis les correctifs et mesures locales. Le dépôt d'origine et les anciennes copies sont conservés.
La publication sur la branche principale utilise l'authentification Git du Mac ; les points de mesure et de repli sont conservés par des tags.

L'archive de remise exclut les poids, les données brutes, les bases SQLite et l'environnement Python.
Sur un autre poste, suivre l'installation du README et lancer `src/prepare_demo.py` pour reconstruire les actifs.
Ce projet sert une démonstration pédagogique locale, avec supervision humaine. Aucun usage bancaire réel n'est validé.
