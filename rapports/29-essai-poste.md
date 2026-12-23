# Rapport d'essai — [S-29] Clôture d'un projet, sur le poste du porteur

| Champ | Valeur |
| --- | --- |
| Session | `sessions/29-cloture-projet.md` (essai réel, « Procédure définitive pour le poste du porteur » de `rapports/29-cloture-projet.recette.md`) |
| Type | Essai réel (pilote) |
| Date | 2026-12-23 |
| Agent | Claude Code (Opus 5.5) |
| Environnement | `POSTE` (WSL2 + Docker Desktop) |
| Secrets utilisés | noms seulement : `CADENCE_CLAUDE_CODE_JETON`, `CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO`, `CADENCE_VIBE_CLE`, `CADENCE_GITHUB_ORCH_PRIVATE_KEY`, `CADENCE_GITHUB_AGENTS_PRIVATE_KEY`, `CADENCE_GITHUB_WEBHOOK_SECRET`, `CADENCE_COFFRE_CLE`, `CADENCE_PASSERELLE_FICHIER_CLES` |
| Branche | `essai/29-cloture-poste` |
| Commit de départ | `d73c57b` (main après `git pull`) |
| Projet | « Carnet de notes » (base `cadence_pilote3`, file `pilote-s26-p3`), non recréé |

## État

En cours : étapes 1 à 6 de la procédure ; étapes 7 à 10 après accord du porteur.

## Déroulé

| Étape | Résultat | Écart |
| --- | --- | --- |
| 1. Arrêt et sauvegarde | Volumes copiés hors du dépôt : postgres 2 884 fichiers, temporal 2 fichiers, archives lisibles par le seul porteur | aucun |
| 2. Secrets | Remplacés par le porteur (deux fois : des valeurs étaient visibles sur une capture). Contrôle : seuls des fichiers de `~/cadence-secrets` listés ; nouvelles valeurs identiques dans tous les fichiers, comparées par empreinte sans affichage. Clé Vibe renouvelée aussi | aucun |
| 3. Code et images | `main` en `d73c57b`, images Claude Code et Vibe reconstruites, Python 3.12.16 et uv 0.13.13 | aucun |
| 4. État | « Carnet de notes » `EXECUTION`, 01 à 05 `FUSIONNEE`, R1 et R2 `ABANDONNEE`, 0 escalade ouverte, aucun workflow en cours, passerelle TLS 200 | aucun |
| 5. Migration et coffre | `alembic_version` = `0012` ; coffre : les trois accès « mise à jour » (`mistral-vibe` aussi, car sa clé a été renouvelée) | attendu « déjà à jour » pour Vibe, expliqué |

## Changements de quotas (décision du porteur, 2026-12-23 08:31 heure de Paris)

| Accès | Avant | Après | Motif |
| --- | --- | --- | --- |
| `mistral-vibe` | 15 `usd_cli`, `SEMAINE` | **50 000 000 `jetons`, `MOIS`** | Un quota `usd_cli` ne compte plus les passes Vibe (procédure, étape 5). Limite **provisoire** : à réajuster d'après la consommation réelle de la première passe Vibe |
| `claude-abonnement` | 15 `usd_cli`, `SEMAINE` | **30 `usd_cli`, `SEMAINE`** | La passe 5 de S-26 a enregistré 9,5901 `usd_cli` (14 lignes de `cout`, du 2026-12-22 08:44 au 21:17, heure de Paris), encore comptés dans la fenêtre glissante de 7 jours jusqu'au 2026-12-29 |

Chiffre vérifié en base avant la modification : `SUM(cout.quantite)` = 9,5901 pour l'accès `claude-abonnement`, entièrement dans les 7 derniers jours. L'accès `mistral-vibe` a 5 lignes de `cout` à 0 `usd_cli` (D-P5-2) ; elles ne comptent pas dans la nouvelle limite en jetons.

## Horloge de WSL

| Heure (Paris) | Écart WSL − référence HTTP | Gênant |
| --- | --- | --- |
| 08:20 | ≈ +1 s | non |
| 08:27 | ≈ +1,5 s (mesure sur trois requêtes) | non |

## Défauts et remarques

- Remarque : `~/cadence-secrets/.env.save`, copie laissée par un éditeur, contient les nouvelles valeurs ; à supprimer par le porteur.

## Prochaine étape

Étape 6 (démarrage, test des clés dans Réglages), puis point avec le porteur avant l'étape 7.
