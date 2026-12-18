# Vérification finale et correctifs intégrés

La version locale `0.3.0-rc2` intègre les correctifs sur les 260 fichiers vérifiés de la source GitHub `1819068`.
Le rapport actualisé et `evidence/final_verification.json` constituent les points d'entrée pour le résultat courant.

## Corrections

- Les SLO sans valeur calculable restent en données insuffisantes. Le minimum du P95 compte les observations de latence.
- Le contrôle de qualité lie ses résultats au code d'inférence, au routage, aux budgets, aux modèles, au prompt, au profil CPU et au jeu gelé.
- Une reprise en arrière-plan restaure les rôles requis sans rejouer l'inférence échouée. Le verrou est libéré même si le chargement échoue.
- Le profil recommandé ne charge que Qwen ; chaque baseline utilise un modèle et le Multi-LLM en utilise deux. Les rôles inutilisés sont déchargés.
- Le collecteur de ressources accepte les refus d'accès du système et conserve les valeurs inconnues, sans faire échouer le métier.
- Les réponses en erreur exposent aussi les compteurs d'appels et tokens connus. Les inférences échouées sont incluses dans les mesures de coûts.
- La readiness peut cibler une stratégie. Les traces d'analyse utilisent le statut HTTP réellement retourné.

## Preuves

Les tests distinguent la logique avec doubles, le test ASGI sans réseau, la qualité des vrais modèles,
le parcours HTTP réel, les bornes de sécurité, la charge et la panne contrôlée. La CI locale complète réussit.
La dernière qualité mono-B atteint 9/10, avec un cas du montant zéro encore non conforme.
Les grilles humaines restent vides : aucune note humaine n'a été créée automatiquement.

L'alerte de panne est réellement déclenchée puis résolue ; une inférence non cachée réussit environ
11,5 secondes après la panne. La copie originale de Claude échoue comme cible de rollback sur ce système.
Cet essai est conservé. Le point de repli corrigé `rollback-safe-rc1` est testé avec succès, en environ
84 secondes chargement inclus. Ces mesures ne sont pas celles de la campagne historique de Claude.

La charge séquentielle sans cache atteint 18/20 succès avec une P95 HTTP d'environ 2,07 s.
Les mesures en processus montrent encore des pics plus élevés ; aucune garantie de latence générale n'est donnée.
La concurrence sur des entrées nouvelles provoque des refus d'admission. Le cache sert les seules réponses validées.

## Livraison et limites

Les échecs et essais intermédiaires sont dans `experiments/verification_17dec` ; l'ancien état de cette note
est dans `archive/correctifs_verification_initiale.md`. Le rapport ne sélectionne pas uniquement le meilleur essai.
Le scénario reste pédagogique et local, avec supervision humaine. Le connecteur GitHub a refusé l'écriture (403),
mais l'authentification Git du Mac permet la publication demandée sur la branche principale.
La présentation et la vidéo de démonstration sont prêtes. La relecture des 158 sorties et la vérification des
contributions déclarées restent à terminer par le groupe.
