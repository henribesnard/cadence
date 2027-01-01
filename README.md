# Cadence

**Cadence** est un orchestrateur d'agents de développement. À partir d'une spécification, il découpe le travail en sessions, lance des agents de développement puis des agents de recette distincts, fusionne ce qui est validé, suit les budgets et fait remonter au porteur de projet tout ce qui demande une décision humaine, jusqu'à ce que l'application soit livrée de bout en bout.

Cadence est indépendant des fournisseurs : clés d'API (Mistral, OpenRouter…) via une passerelle LiteLLM, ou abonnements via les CLI officielles des éditeurs (Claude Code, Mistral Vibe), avec un choix automatique du modèle selon la complexité de chaque session.

> Cadence pilote des agents ; il ne fournit aucune garantie sur le code produit. Chaque fusion passe par une recette et des contrôles automatiques.

<!-- ETAT:DEBUT -->
## État du projet

| Élément | Valeur |
| --- | --- |
| Phase en cours | F — Mise en service (24, 25, 26, 29, 30, 32, 33, 34, 35, 36, 38 et 39 fusionnées) |
| Dernière session fusionnée | 39 — Corrections en attente, lot 6 (#59), puis correction transverse « intitulés longs du plan » (#62) |
| Prochaine session à lancer | Recette de la 27 (#58), pendant le premier vrai projet |
| Jalons humains ouverts | H04 |
| Mise à jour | 2027-01-01 |
<!-- ETAT:FIN -->

## Documents

| Document | Contenu |
| --- | --- |
| [`docs/MODE-EMPLOI.md`](docs/MODE-EMPLOI.md) | **Commencer ici** : à quoi sert Cadence et comment développer un projet avec |
| [`spec/SPECIFICATION.md`](spec/SPECIFICATION.md) | Spécification fonctionnelle et technique validée |
| [`ROADMAP.md`](ROADMAP.md) | Sessions, dépendances, états, jalons humains et journal des passes |
| [`docs/PROCESSUS.md`](docs/PROCESSUS.md) | Cycle d'une session : développement, recette, correction, fusion |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Organisation du dépôt, pile technique, vocabulaire du code |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Règles de l'interface (professionnelle, intuitive, moderne) |
| [`docs/ENVIRONNEMENTS.md`](docs/ENVIRONNEMENTS.md) | Environnements d'exécution et noms des variables |
| [`docs/JALONS-HUMAINS.md`](docs/JALONS-HUMAINS.md) | Actions réservées au porteur de projet |
| [`docs/EXPLOITATION.md`](docs/EXPLOITATION.md) | Installer Cadence sur un serveur, y transférer un poste, sauvegarder, dépanner |
| [`docs/MIGRATION-SERVEUR.md`](docs/MIGRATION-SERVEUR.md) | Déplacer d'autres applications depuis un ancien serveur |
| [`docs/AUDIT-VPS.md`](docs/AUDIT-VPS.md) | Résumé public de l'audit de la machine d'hébergement |
| [`CLAUDE.md`](CLAUDE.md) | Règles lues automatiquement par chaque agent |

## Lancer une session

1. Ouvrir [`ROADMAP.md`](ROADMAP.md) et prendre une session `⬜ À faire` dont les dépendances sont `✅` et les jalons levés.
2. Démarrer un agent Claude Code dans l'environnement indiqué par la session (`CLOUD`, `CLOUD-SECRETS` ou `HÔTE`, voir [`docs/ENVIRONNEMENTS.md`](docs/ENVIRONNEMENTS.md)) sur le dépôt `henribesnard/cadence`.
3. Lui donner le prompt ci-dessous en remplaçant `NN-nom`.

Développement (ou correction) :

```text
Tu es l'agent de développement de la session sessions/NN-nom.md du dépôt Cadence.
Lis CLAUDE.md, README.md, ROADMAP.md et docs/PROCESSUS.md, puis le fichier de session.
Vérifie les dépendances et les jalons ; ouvre ta passe dans le journal sur main ;
réalise la session dans son périmètre ; pousse ton rapport et ouvre la PR. Ne fusionne pas.
```

Recette (une fois la PR ouverte, par un **autre** agent) :

```text
Tu es l'agent de recette de la session sessions/NN-nom.recette.md du dépôt Cadence.
Lis CLAUDE.md, README.md, ROADMAP.md et docs/PROCESSUS.md, puis le fichier de recette.
Ouvre ta passe dans le journal sur main ; recette la PR sans corriger le code ;
pousse ton rapport sur la branche de la PR et publie ton verdict. Si tu valides et que la CI
est verte, fusionne la PR puis mets à jour ROADMAP.md et l'état du README sur main.
```

## Licence

À définir par le porteur de projet.
