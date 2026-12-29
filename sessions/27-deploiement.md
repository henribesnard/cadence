# Session 27 — Déploiement sur l'hôte et exploitation

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 25, 26, 36, H02 |
| Environnement | `HÔTE` (session à lancer par le porteur, prompt fourni) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | `/opt/cadence/.env` sur l'hôte, saisis par le porteur, jamais lus par l'agent |
| Branche | `session/27-deploiement` |
| Recette | `sessions/27-deploiement.recette.md` |

> **Modifiée le 2026-12-29 par [S-36](36-preparation-deploiement.md)** : tout est écrit et essayé dans le cloud ([ADR 0032](../docs/adr/0032-production-sur-un-serveur.md)). S-27 le déroule sur le vrai serveur, vérifie ce que le cloud ne permettait pas, puis migre le poste du porteur.

## Objectif

Cadence tourne sur le serveur du porteur, en HTTPS, avec ses projets repris du poste, des sauvegardes dont la restauration a été essayée, et des alertes qui arrivent.

## Entrées

- `docs/EXPLOITATION.md` : la procédure, à suivre à la lettre
- `docs/adr/0032-production-sur-un-serveur.md`, `rapports/36-preparation-deploiement.md` (« Non vérifié »)
- `spec/SPECIFICATION.md` § 3.12

## Réservé au porteur

L'agent ne fait jamais ces gestes et ne demande jamais ces valeurs :

1. Louer le serveur (Ubuntu 24.04 LTS, 12 Go de mémoire au moins, 60 Go de disque libres), y migrer d'abord ses autres applications (`docs/MIGRATION-SERVEUR.md`), et créer l'enregistrement DNS A, sans AAAA.
2. Taper toute commande `sudo`, dans sa propre fenêtre. L'agent les donne une à une et lit ce que le porteur recopie.
3. Saisir les réglages (`sudo cadence regler`), les clés, les mots de passe, l'accès au stockage des sauvegardes.
4. Changer l'adresse de retour de l'App GitHub « Orchestrateur ».
5. Garder `cadence-recuperation.env` dans son gestionnaire de mots de passe.
6. Décider `sudo cadence activer` : après, le poste ne reprend plus ses projets.

## Livrables

1. Serveur préparé, SSH par clé seulement, Cadence installé et migré, sauvegardes réglées et alertes reçues
2. Vérifications ci-dessous, consignées une à une
3. Corrections des scripts ou de la documentation, s'il en faut, avec leurs essais
4. Rapport sans aucun détail du serveur

## À vérifier sur place (impossible dans le cloud)

| # | Vérification | Comment |
| --- | --- | --- |
| 1 | Certificat public obtenu seul | Le navigateur ouvre l'adresse sans avertissement |
| 2 | Seuls 22, 80 et 443 répondent d'Internet | Depuis le poste : `nmap -Pn -p- <adresse>` |
| 3 | Mémoire de chaque passe bornée | La préparation n'a pas dit « cgroup v2 absent » |
| 4 | Fichier d'échange actif | `swapon --show` |
| 5 | Redémarrage du serveur pendant une passe | `sudo reboot`, puis `sudo cadence etat` : tout repart, la passe est relancée une fois |
| 6 | Connexion GitHub, clés d'API, abonnements | Connexion, puis « Tester » sur chaque accès des Réglages |
| 7 | Un courriel arrive | `sudo cadence essayer-courriel`, puis arrêter un service avec le porteur, attendre le courriel, redémarrer |
| 8 | Sauvegarde sur le vrai stockage | `sudo cadence sauvegarder`, puis `sudo cadence essayer-restauration` |
| 9 | Mémoire et disque sous un vrai travail | `sudo cadence mesures` après quelques jours, comparé à `docs/EXPLOITATION.md` ; conclusion pour le porteur : garder ou agrandir |
| 10 | Le poste relancé ne pilote rien | `make poste` : il s'arrête et donne l'adresse du serveur |

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Interface joignable en HTTPS sur le nom prévu
- [ ] Les projets du poste ont repris, sans passe ni décision en double
- [ ] Restauration d'une sauvegarde essayée et consignée
- [ ] Un redémarrage du serveur ne perd aucun workflow en cours
- [ ] Les autres applications du serveur n'ont été ni modifiées ni redémarrées
- [ ] Les 10 vérifications ci-dessus sont faites
- [ ] Aucune information sensible du serveur dans le dépôt
- [ ] CI verte ; rapport `rapports/27-deploiement.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- **L'agent n'a pas `sudo`** : il tourne sous le compte ordinaire du porteur (`cadence` sur un serveur vierge) et ne connaît pas son mot de passe. Il ne peut donc lire aucun secret.
- Essayer tout sauf l'activation avant de migrer : `sudo cadence importer`, regarder, puis au besoin `sudo cadence abandonner`.
- Une étape qui n'affiche pas ce que dit `docs/EXPLOITATION.md` arrête la session. On ne contourne pas un refus.

## Prompt à coller

Une fois l'étape 2 d'« Installer » terminée (`docs/EXPLOITATION.md`), ouvrir Claude Code sur le serveur, dans une copie du dépôt appartenant au compte `cadence` (`git clone https://github.com/henribesnard/cadence.git ~/cadence`), garder une seconde fenêtre pour les commandes `sudo`, et coller :

```text
Tu es l'agent de DÉVELOPPEMENT de la session 27 « Déploiement sur l'hôte et exploitation » de Cadence. Tu es sur le serveur de production, sous un compte sans droits d'administration.

Lis CLAUDE.md, docs/PROCESSUS.md, sessions/27-deploiement.md (ton seul périmètre), docs/EXPLOITATION.md, docs/adr/0032-production-sur-un-serveur.md et rapports/36-preparation-deploiement.md. Vérifie que S-36 est fusionnée et que H02 est levé ; sinon arrête-toi.

Méthode :
- Suis docs/EXPLOITATION.md à la lettre, à partir d'« Installer », étape 3, cas « Migrer le poste ».
- Une seule commande à la fois. Dis-moi où la taper (poste ou serveur), ce que je dois voir, puis attends ma réponse. Je ne suis pas administrateur système.
- Toute commande sudo, c'est moi qui la tape dans l'autre fenêtre. Ne demande jamais mon mot de passe, une clé, un jeton, ni le contenu de /opt/cadence/.env, de /opt/cadence/secrets ou de cadence-recuperation.env. Si j'en colle un par erreur, dis-le-moi aussitôt : il faudra le renouveler.
- Si le résultat n'est pas celui annoncé, arrête-toi, explique en une phrase, propose un seul geste. Ne contourne jamais un refus.
- Avant « sudo cadence activer », rappelle-moi que le poste ne pourra plus reprendre mes projets, et attends mon accord écrit.
- Fais ensuite les 10 vérifications de la fiche, une par une.
- Dépôt public : ni adresse, ni nom de domaine, ni détail de ce serveur dans un commit, une PR ou un rapport. Une faille se dit à moi seul.
- Une correction du code ou de la documentation passe par la branche session/27-deploiement, avec ses essais, puis une PR que tu ne fusionnes pas.

Commence par me demander ce qu'affiche « sudo cadence etat ».
```

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/27-deploiement` (correction : `git checkout session/27-deploiement && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-27]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/27-deploiement.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
