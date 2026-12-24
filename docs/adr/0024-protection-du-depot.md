# ADR 0024 — Protéger le dépôt d'un projet et le vérifier

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (correction « recette sur le poste, lot 1 », en attente de recette) |
| Date | 2026-12-24 |
| Contexte | `spec/SPECIFICATION.md` § 3.6, RG-01 ; ADR 0002, 0007, 0012 ; défaut RP-3 |

## Contexte

`creer_rulesets` existait depuis la session 14, mais aucun code ne l'appelait : `main` n'était protégée nulle part. Ses règles auraient en plus arrêté le planificateur, dont la branche `plan/vN` était fermée à l'App Agents, et le porteur, sans aucun contournement.

## Décisions

1. **Quand.** Au lancement de la planification, avant le premier agent. Le pilotage revérifie à son premier tour, ce qui rattrape un projet déjà en cours, puis après chaque fusion tant que la protection est incomplète ou que les noms des checks sont inconnus. Le porteur peut aussi le demander (`POST /projets/{id}/protection`).
2. **Créer sans modifier.** Un ruleset absent est créé ; un ruleset du même nom est laissé tel quel, même désactivé. Les règles du porteur ne sont pas touchées.
3. **Relire l'effet.** L'état vient des règles actives que GitHub rend par branche, pour `main` et des noms témoins de `session/*`, `plan/*` et d'une autre branche. Un écart est signalé dans les deux sens : `main` mal protégée, ou règle qui gênerait Cadence ou les agents.
4. **Le porteur passe par une PR.** Son rôle admin contourne `cadence-main` et `cadence-checks` en mode `pull_request` : il fusionne ses PR (CI, spécification) sans pouvoir pousser par mégarde. L'interface et la documentation le disent.
5. **Checks à part.** Un nom de check inventé bloquerait toute fusion. `cadence-checks` n'est créé qu'avec les noms vus sur une CI réelle.
6. **Un échec n'arrête rien.** Droit manquant, offre insuffisante ou règle gênante donnent un état affiché, une action et une escalade non suspensive. Un refus définitif est un résultat, jamais une erreur relancée sans fin ; une panne reste une panne.
7. **La question se ferme seule.** Dès qu'une vérification réussit, demandée par le porteur ou faite par le pilotage, l'escalade encore ouverte est annulée comme « sans objet ».

## Écarté

- Protéger à la création du projet : le porteur y pose encore sa spécification et sa CI par poussée directe.
- Corriger les règles existantes : ce serait défaire un choix du porteur.
- Bloquer le projet sans protection : une offre gratuite sur dépôt privé l'empêcherait de travailler.

## Conséquences

- Aucune table ni migration : l'état est le dernier événement `depot.protege` ou `depot.protection_incomplete`.
- Les commandes nouvelles sont derrière `workflow.patched`, avec un identifiant **par tour** : `patched` mémorise sa réponse pour toute la vie d'un workflow, et un identifiant unique, lu pendant le rejeu d'un projet en cours, l'aurait privé de protection pour toujours.
- `GITHUB_TOKEN` et Dependabot ne peuvent plus créer de branche hors `session/*` et `plan/*` sans être ajoutés au contournement.
