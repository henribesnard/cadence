# Rapport de fin de session — [S-27] Déploiement sur l'hôte et exploitation

| Champ | Valeur |
| --- | --- |
| Session | `sessions/27-deploiement.md` |
| Type | Développement |
| Date | 2026-12-30 et 2026-12-31 |
| Agent | Claude Code / HÔTE ; publication et correction finale : Claude Code / CLOUD (pilotage) |
| Environnement | `HÔTE`, sans `sudo` ni écriture sur GitHub |
| Secrets utilisés | aucun lu par l'agent ; tous saisis par le porteur |
| Branche | `session/27-deploiement` |
| Commit de départ | `5fcc739` |
| Dernier commit | voir la PR |
| PR | à ouvrir par le porteur ou le pilotage |
| Durée approximative | deux demi-journées, attentes comprises |

## État à la fin de la session

Cadence est en service sur le serveur, en HTTPS, avec les projets du poste. Partiellement terminé : la reprise d'une passe interrompue par un redémarrage (n° 5) et les mesures sous un vrai travail (n° 9) attendent le premier vrai projet.

## Ce qui a été fait

- Poste mis à jour depuis le lot 5 (`426de17` → `5fcc739`), sauvegardé, puis transféré : 3 projets.
- Importation sur un serveur partagé (version `8a967865459f`) : 31 tables, 1 687 lignes, identiques à la copie.
- Reverse proxy du serveur relié par `cadence relier-caddy`, activation avec l'accord écrit du porteur, copie envoyée effacée.
- Sauvegardes chiffrées vers un stockage compatible S3, clé confirmée hors du serveur, restauration essayée.
- Courriels et alertes réglés, reçus.
- Vibe exclu des modèles pour tous les projets (H04 non levé).
- Correction ajoutée à la publication, par le pilotage : `docs/EXPLOITATION.md` et deux messages de `cadence` désignaient l'App « Orchestrateur » pour l'adresse de retour de la connexion, au lieu de l'application OAuth. Rien d'autre n'est modifié.

## Vérifications sur place

« Porteur » : constaté et rapporté par le porteur. « Agent » : relevé par l'agent sur le serveur.

| # | État | Constat |
| --- | --- | --- |
| 1 | ✅ | Porteur : adresse ouverte dans Edge sans avertissement de certificat. Chrome : voir « Problèmes rencontrés » |
| 2 | ✅ | Porteur : `nmap -Pn -p-` depuis le poste, 22, 80 et 443 seulement |
| 3 | ✅ | Agent : cgroup v2 et contrôleur mémoire présents, plafond commun des passes en place. Limite de chaque passe `non vérifié` : aucune passe n'a encore tourné |
| 4 | ✅ | Agent : `swapon --show`, fichier d'échange actif, avant et après redémarrage |
| 5 | partiel | Porteur : après `sudo reboot`, tout repart sans commande, projets présents. Aucune passe ne tournait : sa reprise est **à faire** au premier vrai projet. Durée de coupure non relevée |
| 6 | ✅ | Porteur : connexion GitHub, abonnement Claude et deux clés d'API valides. Vibe non testé, exclu |
| 7 | ✅ | Porteur : courriel d'essai en boîte de réception ; interface arrêtée, alerte reçue, puis « Rétabli » après redémarrage. Délais non relevés |
| 8 | ✅ | Porteur : `SAUVEGARDE FAITE` (arrêt de 68 s), `RESTAURATION ESSAYÉE AVEC SUCCÈS`. Comptes de la restauration non recopiés |
| 9 | **à faire** | `sudo cadence mesures`, le 2027-01-07 au plus tôt, et après quelques jours de vrai travail. Conclusion pour le porteur : garder ou agrandir |
| 10 | ✅ | Porteur : `make poste` refuse et donne l'adresse du serveur ; rien n'a démarré |

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Interface joignable en HTTPS sur le nom prévu | ✅ | Vérification n° 1 |
| Projets repris, sans passe ni décision en double | ✅ | Comptes identiques à l'importation ; n° 10. Aucun projet n'avait de travail en cours : deux terminés, un jamais planifié |
| Restauration essayée et consignée | ✅ | Vérification n° 8 |
| Un redémarrage ne perd aucun workflow en cours | partiel | Vérification n° 5 : aucun workflow de projet n'était en cours |
| Autres applications ni modifiées ni redémarrées | ✅ | Le porteur les a vues répondre avant et après l'ajout au reverse proxy, seulement rechargé. Exception voulue : le redémarrage du serveur (n° 5), avec son accord |
| Les 10 vérifications sont faites | partiel | Restent n° 9 et la reprise d'une passe (n° 5) |
| Aucune information sensible dans le dépôt | ✅ | Rapport relu |
| CI verte, rapport poussé | à faire | L'agent n'écrit pas sur GitHub : après l'ouverture de la PR |

## Écarts par rapport au prompt de session

- **Projets non mis en pause avant le transfert** : Cadence était déjà arrêté sur le poste, et le relancer aurait pu faire repartir du travail. Contrôlé à la place : aucune passe, aucun conteneur de passe, aucun workflow de projet en cours.
- **Copie envoyée depuis PowerShell** et non depuis WSL : la clé SSH est du côté Windows. La copie est allée de WSL au serveur, sans fichier intermédiaire.
- `uv sync` et `pnpm install` non lancés à la mise à jour du poste : fichiers de verrouillage inchangés entre les deux versions.
- Vérification n° 7 faite avant la n° 5.

## Non vérifié / hypothèses

- Cause de l'alerte de Chrome.
- Limite de mémoire d'une passe réelle, et sa reprise après un redémarrage.
- `CADENCE_SURVEILLANCE_URL` : non abordée avec le porteur. Sans elle, rien ne prévient si le serveur entier s'éteint.

## Problèmes rencontrés

- **Chrome affiche « Site dangereux »** sur l'adresse de Cadence, pas dans Edge. Le porteur pense à une fausse alerte et l'a signalée à Google. Cause `non vérifié`, à suivre.
- **« Vérifier de nouveau » (Protection de main) cliqué par erreur** avant l'activation, sur le projet jamais planifié. La demande part à l'activation ; elle ne lance aucun agent, mais peut ajouter les règles de protection au dépôt. Relevé ensuite par le porteur : GitHub a refusé, le dépôt n'est pas dans l'installation de l'App. Rien n'a été ajouté.
- **Réglages de courriel absents après un transfert** : ceux du poste (Mailpit) sont écartés, et les lignes vides à remplir ne sont posées que sur une installation neuve. Le porteur les a ajoutées à la main.
- **Connexion GitHub refusée au premier essai** (« redirect_uri is not associated ») : la procédure désignait la mauvaise application. Corrigé dans cette PR.
- Confirmation de la clé des sauvegardes : premier essai refusé sur une réponse vide, second réussi.

## Suites proposées

- Après un transfert, poser aussi les lignes `CADENCE_SMTP_*` et `CADENCE_EMAIL_*` vides dans `.env` (`cadence.deploiement.initialiser`).
- `docs/EXPLOITATION.md` : décrire l'envoi de la copie quand la clé SSH est du côté Windows, et le cas d'un poste déjà arrêté avant la mise en pause.
- Régler une surveillance extérieure (`CADENCE_SURVEILLANCE_URL`).

## Prochaine étape

1. Le porteur récupère ce commit, le pousse sur `session/27-deploiement` et ouvre la PR `[S-27] Déploiement sur l'hôte et exploitation`.
2. Le pilotage complète la passe 1 dans `ROADMAP.md`, sur `main` : l'agent n'a pas pu le faire.
3. Recette `sessions/27-deploiement.recette.md` par une nouvelle session, à qui il revient de juger si les points 5 et 9 peuvent rester ouverts.
4. Au premier vrai projet : redémarrage pendant une passe, puis mesures.
