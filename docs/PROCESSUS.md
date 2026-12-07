# Processus : du prompt de session à la fusion

Chaque session suit le même cycle. Aucune PR n'est fusionnée sans recette `VALIDÉE` par un agent **distinct** de celui qui a développé. **L'agent de recette fusionne lui-même** dès qu'il valide (autorisation permanente de l'utilisateur, 03/12/2026). **`ROADMAP.md` sur `main` est le journal commun** : chaque agent y consigne chaque passe, au moment où elle a lieu.

```
 Utilisateur          Agent de dev / correction          Agent de recette (autre session)
     │  lance session NN    │                                     │
     ├─────────────────────►│ ROADMAP (main) : 🔵 passe N début   │
     │                      │ branche session/NN-nom, PR          │
     │                      │ … travail, tests, CI verte …        │
     │                      │ rapport poussé                      │
     │                      │ ROADMAP (main) : 🟡 passe N fin     │
     │  lance recette NN    │                                     │
     ├──────────────────────┼────────────────────────────────────►│ ROADMAP (main) : recette N début
     │                      │                                     │ checklist, rapport poussé
     │                      │                                     ├─ VALIDÉE : fusion de la PR
     │                      │                                     │   ROADMAP (main) : ✅ + journal
     │                      │◄──── REFUSÉE : ROADMAP 🔴 + journal ┤
     │  lance correction NN │ passe N+1 (même branche)            │
```

## 1. Lancer une session

1. Vérifier dans [`ROADMAP.md`](../ROADMAP.md) que la session est `⬜ À faire`, que ses dépendances sont `✅` et ses jalons `H..` levés.
2. Ouvrir une session Claude Code dans l'**environnement** indiqué en tête du fichier de session (voir [`ENVIRONNEMENTS.md`](ENVIRONNEMENTS.md)) ou sur le **poste** de l'utilisateur (environnement `POSTE`, quand la session l'exige ; l'agent planificateur prévient alors l'utilisateur et lui fournit le prompt). Vérifier que les secrets demandés sont disponibles.
3. Donner ce prompt, et rien d'autre :

   > Synchronise le dépôt (`git checkout main && git pull origin main`), lis `CLAUDE.md`, puis exécute la session décrite dans `sessions/NN-nom.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main` au début et à la fin, et pousse ton rapport `rapports/NN-nom.md`.

   En cloud, la synchronisation est sans effet (le dépôt est déjà à jour) mais ne gêne pas.

## 2. Pendant la session de développement

- **Synchronisation** : la session commence par `git checkout main && git pull origin main`.
- **Début de passe** : avant tout travail, mise à jour de `ROADMAP.md` sur `main` (§5) : ligne de la session à `🔵 En cours`, nouvelle ligne de passe dans le journal avec le résultat « en cours ».
- **Branche** : `session/NN-nom` (ex. `session/02-infrastructure-locale`), créée depuis `main` à jour. Si l'environnement impose un autre nom de branche (Claude Code web impose parfois `claude/...`), l'utiliser et préfixer le titre de PR par `[S-NN]`.
- **PR brouillon dès le premier commit** : titre `[S-NN] Nom de la session`, label `session:en-cours`.
- **La PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`** : ces fichiers vivent sur `main` (§5), ce qui évite les conflits entre sessions parallèles.
- **Commits** : petits, en français, au présent (`Ajoute le schéma des mesures`).
- **CI** : à partir de la session 01, la CI doit être verte. Elle exécute lint, typage, tests et, dès qu'ils existent, build de l'interface et tests de bout en bout.
- Si un **prérequis manque** (secret, accès réseau, jalon humain, dépendance non fusionnée) : s'arrêter, le décrire dans la PR, ne pas contourner avec des données inventées, et consigner la passe comme « bloquée » dans le journal (ligne de la session à `⏸ Bloquée`).

## 3. Fin de la session de développement

L'agent de développement :

1. Vérifie lui-même **chaque critère d'acceptation** de son fichier de session et coche ceux qui sont atteints dans la PR.
2. Écrit son **rapport de fin de session** `rapports/NN-nom.md` d'après [`rapports/MODELE.md`](../rapports/MODELE.md), le commite et le pousse sur la branche de la session. Si la session s'arrête avant la fin, le rapport est quand même poussé, avec l'état « bloqué » et ce qu'il faut pour continuer.
3. Remplit la PR selon [`.github/pull_request_template.md`](../.github/pull_request_template.md).
4. Passe la PR en « prête pour revue », remplace le label par `session:en-recette`.
5. **Fin de passe** sur `main` (§5) : ligne de la session à `🟡 En recette` avec le numéro de PR, ligne de passe du journal complétée (commits, résultat, résumé en une ou deux phrases, lien vers le rapport).
6. Termine en donnant à l'utilisateur la phrase de lancement de la recette :

   > Récupère la branche de la PR #X (`git fetch origin && git checkout <branche> && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/NN-nom.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/NN-nom.recette.md`, et fusionne la PR si tu la valides.

## 4. Recette par un agent distinct

L'agent de recette est lancé dans une **nouvelle session**, jamais celle du développement ni d'une correction, dans le **même environnement** que la session recettée.

Il :

1. **Début de passe** sur `main` (§5) : nouvelle ligne « Recette n° X » dans le journal, résultat « en cours ».
2. Récupère la branche de la PR à jour (`git fetch origin && git checkout <branche> && git pull`).
3. Rejoue **depuis zéro** les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.
4. Déroule la **checklist commune** ci-dessous, puis la **checklist spécifique** de `sessions/NN-nom.recette.md`.
5. Rédige son rapport `rapports/NN-nom.recette.md` d'après [`rapports/MODELE.md`](../rapports/MODELE.md), en y reprenant les tableaux de [`templates/rapport-recette.md`](../templates/rapport-recette.md). Une nouvelle recette **ajoute** une section « Recette n° X » au fichier existant.
6. **Commite et pousse ce seul fichier** sur la branche de la PR, puis publie le verdict et un résumé **en commentaire de la PR** (`gh api repos/{owner}/{repo}/issues/{n}/comments`). Si la poussée sur la branche de la PR lui est refusée, il publie le rapport complet en commentaire et le signale dans le journal.
7. Selon le verdict :
   - `VALIDÉE` ou `VALIDÉE AVEC RÉSERVES` : il **fusionne la PR lui-même** (§7), puis met à jour `main` (§5) : ligne à `✅ Fusionnée`, ligne de passe complétée, ligne « Fusion » dans le journal, sessions débloquées, bloc d'état du `README.md`. Label `recette:validee`.
   - `REFUSÉE` : ligne à `🔴 À corriger`, ligne de passe complétée avec les défauts bloquants en une phrase. Label `session:a-corriger`.

**Il ne modifie jamais le code recetté** : sur la branche de la PR, le seul fichier qu'il pousse est son rapport ; sur `main`, il ne touche qu'à `ROADMAP.md` et au bloc d'état du `README.md`. Un défaut trouvé est décrit (étapes de reproduction, attendu, obtenu), pas corrigé.

### Verdicts

| Verdict | Condition | Suite |
| --- | --- | --- |
| `VALIDÉE` | Tous les critères bloquants passent | L'agent de recette fusionne |
| `VALIDÉE AVEC RÉSERVES` | Seuls des défauts mineurs (documentation, confort) ; chacun devient une suite proposée, notée dans le journal | L'agent de recette fusionne |
| `REFUSÉE` | Au moins un critère bloquant échoue, ou la CI est rouge, ou un secret / une donnée réelle est présent | Session de correction |

### Checklist commune (toutes les recettes)

- [ ] La session recettée avait toutes ses dépendances fusionnées.
- [ ] La PR ne touche que le périmètre de la session, et ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- [ ] CI verte sur le dernier commit ; les tests ont été rejoués localement par la recette.
- [ ] Aucun test désactivé, ignoré ou supprimé sans justification acceptée.
- [ ] Aucun secret, jeton, mot de passe ou clé (job `gitleaks` de la CI à partir de la session 01, et recherche manuelle des motifs `KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `BEGIN PRIVATE`).
- [ ] Aucune donnée réelle de personne ou d'entreprise ; aucun document tiers de licence non confirmée.
- [ ] Les éléments `non vérifié` sont listés dans la PR.
- [ ] Le journal de `ROADMAP.md` sur `main` contient toutes les passes précédentes de la session (développement, corrections, recettes), fidèles aux rapports.
- [ ] Le rapport de fin de session `rapports/NN-nom.md` est poussé, conforme au modèle, et fidèle à ce qui a été constaté.
- [ ] Aucun détail sensible d'infrastructure (nom d'hôte, adresse IP, configuration SSH, faille) dans le dépôt public.
- [ ] À partir de la session 03 : toute nouvelle table porte `organisation_id` ; la table `evenement` reste en ajout seul (test automatique).
- [ ] À partir de la session 10 : tout écran respecte `docs/DESIGN.md` (composants du système de design, thèmes clair et sombre, accessibilité AA vérifiée par le test automatique).

## 5. ROADMAP.md, journal commun tenu sur `main`

**Principe** : `ROADMAP.md` sur `main` reflète l'état **réel** du projet à tout moment, quel que soit l'état des branches et des PR. Il n'est jamais modifié dans une PR de session : chaque agent le met à jour **directement sur `main`**, par des commits qui ne touchent que `ROADMAP.md` (et, à la fusion, le bloc d'état du `README.md`).

### Quand

| Moment | Qui | Tableau des sessions | Journal des passes |
| --- | --- | --- | --- |
| Début d'un développement ou d'une correction | Agent de dev / correction | `🔵 En cours` | Nouvelle ligne, résultat « en cours » |
| Fin d'un développement ou d'une correction | Agent de dev / correction | `🟡 En recette` + `#PR` | Ligne complétée |
| Début d'une recette | Agent de recette | (inchangé) | Nouvelle ligne, résultat « en cours » |
| Recette refusée | Agent de recette | `🔴 À corriger` | Ligne complétée (défauts bloquants) |
| Recette validée et PR fusionnée | Agent de recette | `✅ Fusionnée` ; sessions débloquées à `⬜` ; bloc d'état du `README.md` | Ligne complétée + ligne « Fusion » |
| Blocage | L'agent concerné | `⏸ Bloquée` | Ligne complétée (« bloquée » et ce qu'il faut) |
| Jalon humain levé | L'utilisateur (ou un agent sur sa demande explicite) | Jalon `✅` ; sessions débloquées | Ligne « Jalon » |

### Numérotation des passes

Les passes d'une session sont numérotées dans l'ordre : `Passe 1 — Développement`, `Passe 1 — Recette n° 1`, `Passe 2 — Correction n° 1`, `Passe 2 — Recette n° 2`, etc. Une passe de recette porte le numéro de la passe de développement ou de correction qu'elle recette. Aucune ligne n'est jamais effacée : une passe refusée reste visible.

### Format d'une ligne de journal

```
| Passe | Date et heure (Paris) | Type | Agent / environnement | Commits / PR | Résultat | Récapitulatif | Rapport |
| 2 | 2026-12-09 17:38 | Correction n° 1 | Claude Code / CLOUD | ea7811f, #3 | terminée | CI réparée : version de uv en double supprimée. | rapports/01-socle-python.md |
```

Résultats possibles : `en cours`, `terminée`, `bloquée`, `VALIDÉE`, `VALIDÉE AVEC RÉSERVES`, `REFUSÉE`, `fusionnée`. Le récapitulatif tient en une ou deux phrases ; le détail est dans le rapport.

### Comment pousser sur `main` sans quitter sa branche

```bash
git fetch origin main
git worktree add ../roadmap-main origin/main      # copie de travail de main, à côté du dépôt
cd ../roadmap-main
# … modifier ROADMAP.md (et le bloc d'état du README.md à la fusion) …
git commit -am "[ROADMAP] S-NN passe X : <résultat>"
git push origin HEAD:main || (git pull --rebase origin main && git push origin HEAD:main)
cd - && git worktree remove ../roadmap-main
```

En cas de conflit lors du `pull --rebase` (deux agents en parallèle), garder les deux modifications : chaque agent ne touche que la ligne de sa session et ajoute ses propres lignes de journal.

**Si la poussée sur `main` est impossible** (environnement qui n'autorise que sa propre branche, protection de branche) : l'agent met la mise à jour dans sa PR et le signale dans son rapport ; l'agent de recette la reporte sur `main` à la fusion. Si l'utilisateur active une protection de `main`, il doit autoriser ces commits `[ROADMAP]` directs, sinon ce repli s'applique.

**Jalons humains** : l'utilisateur met à jour leur état lui-même (commit direct ou en le signalant à la prochaine session, qui le consigne).

## 6. Session de correction

Après un verdict `REFUSÉE` :

> Récupère la branche de la PR #X (`git fetch origin && git checkout <branche> && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/NN-nom.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

La correction se fait **sur la même branche**, par de nouveaux commits (pas de réécriture d'historique). C'est une nouvelle passe (début et fin consignés sur `main`, §5). L'agent de correction **ajoute** une section « Correction n° X » à `rapports/NN-nom.md` et la pousse. Puis une **nouvelle** recette, par un agent qui n'a ni développé ni corrigé, rejoue la checklist complète.

## 7. Fusion

- Faite par **l'agent de recette** qui a validé, sans attendre d'accord supplémentaire (autorisation permanente de l'utilisateur), ou par l'utilisateur.
- Conditions, vérifiées juste avant : verdict `VALIDÉE` ou `VALIDÉE AVEC RÉSERVES` sur le dernier commit **de code** de la PR (le commit du rapport de recette qui suit ne compte pas) ; CI verte sur la tête de la PR ; aucun conflit avec `main` ; `rapports/NN-nom.md` et `rapports/NN-nom.recette.md` présents dans la PR. Si l'une manque, ne pas fusionner et le consigner.
- Fusion par **squash**, titre `[S-NN] Nom de la session (#X)` :

  ```bash
  gh api -X PUT repos/henribesnard/cadence/pulls/X/merge -f merge_method=squash -f commit_title="[S-NN] Nom de la session (#X)"
  ```

- Juste après : mise à jour de `main` (§5), puis `git checkout main && git pull`.
- Un agent de développement ou de correction ne fusionne **jamais**.

## 8. Labels GitHub

`session:en-cours`, `session:en-recette`, `session:a-corriger`, `recette:validee` (créés). Ils complètent le journal, ils ne le remplacent pas.

## 9. Ajouter ou découper une session

Copier [`templates/session-dev.md`](../templates/session-dev.md) et [`templates/session-recette.md`](../templates/session-recette.md), choisir un numéro libre (ex. `15b`), ajouter la ligne dans `ROADMAP.md`. Une session trop grosse pour être terminée en une session d'agent est découpée **avant** de commencer.

## 10. Rapports de fin de session

Chaque passe laisse un rapport détaillé dans [`rapports/`](../rapports/README.md) : `NN-nom.md` (développement et corrections) et `NN-nom.recette.md` (recettes). Le journal de `ROADMAP.md` en donne le récapitulatif et le lien ; les rapports arrivent sur `main` avec la fusion de la PR.
