# ADR 0035 — Gérer le serveur depuis le navigateur

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 41, en attente de recette) |
| Date | 2027-01-01 |
| Contexte | `sessions/41-gestion-serveur.md` ; ADR 0021, 0032, 0034 |

## Contexte

Mettre à jour, sauvegarder ou revenir demandait une connexion SSH, et une connexion coupée laissait la mise à jour à mi-chemin. L'application, exposée à Internet, n'a aucun droit sur le serveur, et ne doit pas en gagner.

## Décision

1. **L'API demande, le serveur décide.** Elle dépose une ligne sur un socket. systemd lance alors `cadence _recevoir`, qui contrôle la demande et se sert de la commande `cadence` existante. L'API n'a ni sudo, ni Docker, ni clé SSH ; elle ne monte que `/opt/cadence/gestion/public`, en lecture seule.
2. **Une liste fermée, sans argument.** Une demande porte une action, un identifiant, une date, un compte et une signature. Ni commande, ni chemin, ni version, ni adresse. L'action est comparée à la liste dans le contrôle, puis de nouveau dans la commande. La version installée est toujours la tête de `main` du dépôt configuré.
3. **Le contrôle est isolé** : un conteneur sans réseau, sans droit et en lecture seule lit au plus 1024 octets.
4. **Signée, datée, unique.** HMAC-SHA256 avec une clé déduite de `CADENCE_API_CLE_SESSION`, que seule l'API reçoit : pas de secret de plus à régler. Une demande vaut 60 secondes et une fois.
5. **Un rythme borné par le serveur** : 12 actions et 240 lectures de journaux par heure ; 2 connexions à la fois, 15 par demi-minute, une file de 4. Les refus sont gardés sur le serveur et dans le journal de systemd.
6. **L'action ne dépend de personne.** Elle tourne dans sa propre unité systemd, qu'elle vienne de l'écran ou de SSH ; la commande tapée ne fait que la suivre. Le verrou existant refuse une seconde action.
7. **Une coupure laisse une trace.** Un fichier dit quelle opération est en cours et jusqu'où elle est allée. Quand l'unité s'arrête, même tuée, systemd solde son état ; au démarrage du serveur, un service fait de même. Cadence arrêté par une coupure se répare seul : une mise à jour est annulée, un retour ou une sauvegarde est fini. Si la nouvelle version tournait déjà, la mise à jour est finie aussitôt : l'annuler plus tard oublierait le travail fait entre-temps. Sinon le porteur choisit : `reprendre` ou `annuler`.
8. **Le résultat est écrit sur le serveur**, pas en base : revenir à la version d'avant remet la base d'avant et l'effacerait. L'audit de l'API garde la demande ; l'historique du serveur, son résultat.
9. **Ce qui change la version ou donne un droit redemande le code à 6 chiffres** : mise à jour, retour, reprise, annulation, compte ajouté, promu ou réactivé. Cinq codes faux bloquent les essais. Une session volée ne suffit pas.
10. **Les journaux sont masqués sur le serveur**, avant d'atteindre l'API : valeurs de la configuration et des secrets, puis formes connues de clés. 300 lignes au plus, taille bornée.

## Hors du navigateur

`regler`, `restaurer`, `recuperer`, `configurer-sauvegarde`, `donner-cle` et l'installation : ils manipulent des secrets, remplacent toutes les données, ou se lancent quand Cadence ne tourne pas. L'écran le dit et donne la commande.

## Écarté

- **Donner le socket de Docker ou un sudo limité à l'API** : une faille de l'API deviendrait une prise de contrôle du serveur.
- **Un service maison qui écoute ou relit une file** : systemd le fait déjà (socket, unité, minuterie, redémarrage).
- **Temporal** : il s'arrête pendant la mise à jour qu'il devrait conduire.
- **Un dossier de demandes surveillé (`.path`)** : l'API aurait dû écrire sur le disque du serveur, avec les liens symboliques et les fichiers énormes à craindre.

## Conséquences

- Une API compromise peut demander ces actions, à ce rythme, et rien d'autre. Elle peut aussi occuper le socket : l'écran refuse alors quelques instants, la commande SSH marche toujours.
- Le code à 6 chiffres est vérifié par l'API : il protège d'une session volée, pas d'une API compromise.
- Un serveur déjà en service reçoit tout par `sudo cadence mettre-a-jour`. Cette première mise à jour est lancée par l'ancienne commande, puis protégée dès que la nouvelle prend la main.
- Revenir à une version sans cet écran remet aussi sa commande `sudo cadence` : `suivre`, `reprendre` et `annuler` reviennent avec la mise à jour suivante.
- Le masquage reconnaît des valeurs connues et des formes connues. Un secret étranger à Cadence, sans forme reconnaissable, ne le serait pas.

## Vérification

- `backend/tests/unitaires/test_gestion_serveur.py` : lecture des demandes, signature, rejeu, rythme, masquage.
- `backend/tests/integration/api/test_serveur.py` : rôles, session, code, demandes forgées.
- `backend/tests/serveur/test_gestion.py` et `test_coupures.py`, `test_arrets.py` : vraie pile sous systemd, attaquant dans le conteneur de l'API, connexion coupée, action tuée et serveur redémarré à chaque étape longue.
