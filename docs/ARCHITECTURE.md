# Architecture de Cadence

La référence fonctionnelle et technique est [`spec/SPECIFICATION.md`](../spec/SPECIFICATION.md) (§ 3). Ce fichier fixe ce que la spécification laisse ouvert : l'organisation du dépôt, la pile et le vocabulaire du code.

## Organisation du dépôt

```
backend/                 Service Python (uv)
  pyproject.toml
  src/cadence/
    domaine/             Code pur, sans entrée-sortie : machine à états, gardes, règles de gestion,
                         sélection du modèle, budgets, format du plan
    persistance/         SQLAlchemy 2, migrations Alembic, dépôts (repositories)
    pilotage/            Workflows et activités Temporal
    adaptateurs/         Agents : simule, moteur_neutre, cli_abonnement (vibe, claude_code…), humain
    github/              Client GitHub App, webhooks, réconciliation, fusion
    bac_a_sable/         Runner de conteneurs de passe, configuration du proxy de sortie
    passerelle/          Pilotage de la passerelle LLM (clés virtuelles, coûts), appels du dialogue
    controles/           Contrôles après passe (périmètre, tests, secrets, dépendances)
    notifications/       Courriel, webhooks, ntfy, issues GitHub
    api/                 FastAPI : REST, authentification, SSE
    deploiement.py       Réglages d'un serveur : export du poste, un fichier de secrets par service
    mesures_serveur.py   Mémoire et processeur sur plusieurs jours (`sudo cadence mesures`)
    poste_migre.py       Refus de démarrer sur un poste transféré vers un serveur
  tests/                 unitaires/, integration/, bout_en_bout/, serveur/ (vie d'un serveur vierge)
web/                     Interface (React + TypeScript, pnpm) — voir docs/DESIGN.md
prompts/                 Gabarits Jinja2 des passes et modèles de fichiers (AGENTS.md, sessions)
infra/                   docker compose (dev, prod), images de passe, proxy de sortie,
                         serveur/ (préparation, commande `cadence`, façade HTTPS)
docs/  spec/  sessions/  rapports/  templates/
```

## Pile

| Couche | Choix (spécification § 3.1) | Note |
| --- | --- | --- |
| Langage du service | Python 3.12 | Gestion par `uv`, `ruff` (lint et format), `mypy --strict`, `pytest` |
| Workflows | Temporal (SDK Python) | Serveur de dev en conteneur pour les tests d'intégration |
| Base | PostgreSQL 16 | SQLAlchemy 2 (typé), Alembic |
| API | FastAPI + Pydantic v2 | OpenAPI publié, client TypeScript généré pour `web/` |
| Interface | React + TypeScript + Vite | Détail dans `docs/DESIGN.md` |
| Accès aux modèles | Passerelle LiteLLM | Seule détentrice des clés d'API |
| Agents | Adaptateurs derrière une interface commune | `spec/SPECIFICATION.md` § 3.5 |

Les versions exactes sont vérifiées à la source et figées par la session qui introduit chaque outil, avec un ADR dans `docs/adr/` (date de vérification incluse).

## Vocabulaire du code

Identifiants techniques en anglais (`repository`, `client`, `handler`). Les **termes métier** restent en français, sans accent, pour coller à la spécification et au journal : `projet`, `specification`, `plan`, `session`, `passe`, `agent`, `modele`, `verdict`, `defaut`, `escalade`, `decision`, `jalon`, `evenement`, `cout`, `budget`, `compte_rendu`. Les états sont les constantes de la spécification sans accent (`PLANIFIEE`, `PRETE`, `EN_DEVELOPPEMENT`, `EN_RECETTE`, `A_CORRIGER`, `A_FUSIONNER`, `BLOQUEE`, `FUSIONNEE`, `ABANDONNEE`) ; l'interface les affiche avec accents.

## Règles transverses

- Le module `domaine` n'importe rien de `persistance`, `pilotage`, `api` ni d'aucun SDK externe (test d'architecture automatique à partir de la session 04).
- **Clé et accès** (ADR 0033) : `cle_acces` est la clé de l'organisation (coffre, quotas, test, passerelle) ; `acces` est ce qu'un projet en fait (nom, modèles, plafond). Toute lecture des accès d'un projet écarte les accès retirés (`persistance.cles.ACTIF`).
- Toute table porte `organisation_id`, `cree_le`, `maj_le` (UTC) ; identifiants UUID v7 ; `evenement` en ajout seul (règle SQL et test).
- Aucune clé d'API dans un conteneur de passe : la passerelle et le proxy les détiennent ; un conteneur ne reçoit qu'un jeton de passe.
- La base fait foi pour ce que demande le porteur : l'API consigne, puis signale. Un signal perdu ne change rien au résultat, seulement au délai ([ADR 0025](adr/0025-pilotage-de-longue-duree.md)).
- Un projet s'archive et se restaure ; il ne se supprime pas. Archivé, il se lit seulement ([ADR 0026](adr/0026-limites-et-archivage.md)).
- Tout workflow qui peut durer borne son historique par `continue_as_new`, quand Temporal le suggère, ou justifie par une mesure qu'il n'en a pas besoin (même ADR).
- Le modèle du dialogue ne voit jamais à la fois un texte d'agent ou de dépôt et un outil. Il propose ; le code vérifie ; le porteur confirme ; les commandes existantes appliquent ([ADR 0027](adr/0027-dialogue-avec-cadence.md)).
- Les tables de l'assistant ne se lisent que par `espace_assistant`, isolées par organisation par PostgreSQL (même ADR).
- La liste des modèles d'un fournisseur informe, elle ne décide pas : une lecture vide, tronquée ou en erreur ne change rien, et aucun modèle n'entre dans un accès sans l'accord du porteur ([ADR 0028](adr/0028-veille-des-modeles.md)).
- Chaque action automatique produit un `evenement` (déclencheur, acteur, données, coût).
- Configuration par variables d'environnement validées au démarrage (`pydantic-settings`) ; liste complète dans `.env.example`.
