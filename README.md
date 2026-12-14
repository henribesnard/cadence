# Cadence

**Cadence** est un orchestrateur d'agents de développement. À partir d'une spécification, il découpe le travail en sessions, lance des agents de développement puis des agents de recette distincts, fusionne ce qui est validé, suit les budgets et fait remonter au porteur de projet tout ce qui demande une décision humaine, jusqu'à ce que l'application soit livrée de bout en bout.

Cadence est indépendant des fournisseurs : clés d'API (Mistral, OpenRouter…) via une passerelle LiteLLM, ou abonnements via les CLI officielles des éditeurs (Claude Code, Mistral Vibe), avec un choix automatique du modèle selon la complexité de chaque session.

> Cadence pilote des agents ; il ne fournit aucune garantie sur le code produit. Chaque fusion passe par une recette et des contrôles automatiques.

<!-- ETAT:DEBUT -->
## État du projet

| Élément | Valeur |
| --- | --- |
| Phase en cours | B — Interface (phases A et C terminées) ; D en parallèle |
| Dernière session fusionnée | 11 — Écrans branchés : vue d'ensemble et plan |
| Prochaine session à lancer | 20 — Adaptateurs CLI d'abonnement (débloque 21) ; en parallèle possible : 25 (observabilité) ; 12 (écrans sessions, escalades et journal) débloquée |
| Jalons humains ouverts | H01, H02, H03, H04 |
| Mise à jour | 2026-12-14 |
<!-- ETAT:FIN -->

## Documents

| Document | Contenu |
| --- | --- |
| [`spec/SPECIFICATION.md`](spec/SPECIFICATION.md) | Spécification fonctionnelle et technique validée |
| [`ROADMAP.md`](ROADMAP.md) | Sessions, dépendances, états, jalons humains et journal des passes |
| [`docs/PROCESSUS.md`](docs/PROCESSUS.md) | Cycle d'une session : développement, recette, correction, fusion |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Organisation du dépôt, pile technique, vocabulaire du code |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Règles de l'interface (professionnelle, intuitive, moderne) |
| [`docs/ENVIRONNEMENTS.md`](docs/ENVIRONNEMENTS.md) | Environnements d'exécution et noms des variables |
| [`docs/JALONS-HUMAINS.md`](docs/JALONS-HUMAINS.md) | Actions réservées au porteur de projet |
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
