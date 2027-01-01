# Recette de la session 41 — Gérer le serveur depuis le navigateur

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/41-gestion-serveur.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/41-gestion-serveur.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4). Une faille trouvée n'est décrite que de façon neutre dans le dépôt ; son détail est transmis à la session pilote.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Parcours complet sur une pile de production réelle, sans SSH : voir, mettre à jour, sauvegarder, essayer une restauration, journaux, comptes, revenir. | oui |
| 2 | Se placer dans le conteneur de l'API comme un attaquant : aucune commande, option, version, adresse ni aucun chemin de son choix n'atteint l'exécuteur ; ni lien symbolique, ni fichier énorme, ni demande rejouée, ni course entre lecture et exécution. | oui |
| 3 | Aucun nouveau droit : ni `sudo`, ni socket Docker, ni port, ni secret ajouté à l'API ou au web. | oui |
| 4 | Droits : relecteur, session expirée, code absent, faux ou déjà utilisé ; requête forgée depuis un autre site. | oui |
| 5 | Couper réellement la connexion SSH, puis le processus, à chaque étape longue de la mise à jour : fin normale, ou rattrapage en une commande ; aucune donnée perdue. | oui |
| 6 | Redémarrage de la machine pendant une action ; mise à jour volontairement défectueuse ; disque presque plein ; GitHub injoignable. | oui |
| 7 | Écran ouvert pendant l'arrêt court : message exact, retour automatique, résultat affiché. | oui |
| 8 | Journaux affichés : poser de faux secrets de chaque type connu, aucun ne sort. | oui |
| 9 | Serveur déjà en service, seul et partagé : installé par la mise à jour seule, autres applications intactes. | oui |
| 10 | Clavier, 390 px, clair et sombre ; textes compréhensibles sans connaître Docker ; documentation exacte. | oui |
| 11 | Suites et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Si la fusion t'est refusée par les permissions de ta session, ne contourne rien : dis-le à la session pilote. Refusée : `🔴 À corriger` et journal.
