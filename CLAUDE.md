# Règles pour tout agent travaillant sur Cadence

Ce fichier est lu automatiquement par Claude Code. Il s'applique à **toutes** les sessions, de développement comme de recette. Cadence est développé **uniquement par des agents Claude Code**, en sessions cloud sauf mention contraire.

## Avant de commencer

0. **Synchronise le dépôt.** En cloud, vérifie-le avec `git fetch origin main && git status`. Sur le poste ou l'hôte : `git checkout main && git pull origin main` (pour une recette : `git fetch origin` puis `git checkout <branche-de-la-PR> && git pull`).
1. Lis `README.md` (état du projet), `ROADMAP.md` (sessions, dépendances, journal) et `docs/PROCESSUS.md` (cycle d'une session).
2. Lis le fichier de session qu'on t'a confié (`sessions/NN-nom.md` ou `sessions/NN-nom.recette.md`). C'est ton seul périmètre. Les sections de `spec/SPECIFICATION.md` qu'il cite font foi pour le fond.
3. Vérifie que **toutes les dépendances** de ta session sont `✅ Fusionnée` dans `ROADMAP.md` et que les jalons humains bloquants sont levés. Sinon, arrête-toi et signale-le, sans rien coder.
4. **Ouvre ta passe dans le journal** : sur `main`, passe la ligne de ta session à l'état voulu et ajoute ta ligne dans « Journal des passes » de `ROADMAP.md`, résultat « en cours » (`docs/PROCESSUS.md` §5). Lis d'abord les passes précédentes de ta session.
5. Vérifie que ton environnement correspond à celui exigé (`docs/ENVIRONNEMENTS.md`) : variables présentes (sans jamais afficher leur valeur), accès réseau, Docker. S'il manque quelque chose, arrête-toi et dis précisément quoi.

## Règles de travail

- **Périmètre** : ne fais que ce que décrit ta session. Le reste va dans « Suites proposées » de la PR.
- **Langue** : documentation, messages de commit, PR et interface en français. Identifiants de code en anglais, sauf les termes métier listés dans `docs/ARCHITECTURE.md` (§ Vocabulaire).
- **Secrets** : jamais de valeur de secret dans le dépôt, les logs, les PR ou les commentaires. Seuls les **noms** de variables apparaissent (`.env.example`).
- **Dépôt public** : aucun détail sensible d'infrastructure (nom d'hôte, adresse IP, configuration SSH, faille constatée, adresse de contact). Les rapports d'audit détaillés restent hors dépôt.
- **Ne rien inventer** : versions de bibliothèques, options de CLI, champs d'API et conditions d'utilisation des fournisseurs se vérifient à la source (documentation officielle). Tout ce qui n'a pas pu être vérifié est marqué `non vérifié` et listé dans la PR.
- **Tests** : tout code livré est couvert par des tests automatisés exécutés en CI. On ne désactive, n'ignore ni ne supprime jamais un test pour obtenir une CI verte.
- **Déterminisme** : les transitions d'état et les choix (agent, modèle, fusion) sont du code testé, jamais une décision laissée à un LLM (`spec/SPECIFICATION.md` § 1.4, principe 3).
- **Données** : toute nouvelle table porte `organisation_id` ; la table `evenement` est en ajout seul.
- **Interface** : tout écran suit `docs/DESIGN.md` (système de design, thèmes clair et sombre, accessibilité AA, textes en français clair). Une PR qui touche l'interface joint des captures (clair et sombre) en commentaire.
- **Ne pas réinventer** : on s'appuie sur les briques retenues par la spécification et `docs/ARCHITECTURE.md` au lieu de les recoder. **Temporal** porte toute l'orchestration durable : workflows, activités, minuteries, signaux, reprises, attentes de décision humaine. Pas de file d'attente, d'ordonnanceur, de boucle de relance ni de table d'état de workflow écrits à la main. De même : SQLAlchemy et Alembic pour la base, FastAPI et Pydantic pour l'API, LiteLLM pour la passerelle, OpenHands et les CLI officielles pour les agents, l'API GitHub pour la fusion, shadcn/ui pour les composants. Avant d'écrire un mécanisme générique (relance, cache, verrou, file, analyseur, client HTTP…), vérifie qu'une bibliothèque déjà présente ou reconnue ne le fournit pas. Si tu dois quand même le coder, justifie-le dans un ADR (`docs/adr/`) et signale-le dans la PR. La recette refuse un code maison qui duplique sans justification une brique disponible.
- **Indépendance des fournisseurs** : aucun code applicatif ne dépend d'un fournisseur d'IA en dehors des adaptateurs (`spec/SPECIFICATION.md` § 3.5).

## Fin de session

- **Rapport obligatoire** : écris un rapport selon `rapports/MODELE.md` et **pousse-le** avant de terminer, même si la session est bloquée : `rapports/NN-nom.md` (développement, corrections) ou `rapports/NN-nom.recette.md` (recette).
- **Journal obligatoire** : chaque passe est consignée dans le « Journal des passes » de `ROADMAP.md`, **directement sur `main`**, au début et à la fin. Une PR de session ne modifie jamais `ROADMAP.md` ni le bloc d'état du `README.md` (`docs/PROCESSUS.md` §5).
- Développement et correction : `docs/PROCESSUS.md` §3 et §6. **Ne fusionne jamais.**
- Recette : `docs/PROCESSUS.md` §4. **L'agent de recette ne corrige jamais le code** qu'il recette. **S'il valide (`VALIDÉE` ou `VALIDÉE AVEC RÉSERVES`), il fusionne lui-même la PR** (autorisation permanente du porteur), si la CI est verte et sans conflit, puis met à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main` (`docs/PROCESSUS.md` §7).
