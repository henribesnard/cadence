# Rapport d'essai — [S-29] Clôture d'un projet, sur le poste du porteur

| Champ | Valeur |
| --- | --- |
| Session | `sessions/29-cloture-projet.md` (essai réel, « Procédure définitive pour le poste du porteur » de `rapports/29-cloture-projet.recette.md`) |
| Type | Essai réel (pilote) |
| Date | 2026-12-23 |
| Agent | Claude Code (Opus 5.5) |
| Environnement | `POSTE` (WSL2 + Docker Desktop) |
| Secrets utilisés | noms seulement : `CADENCE_CLAUDE_CODE_JETON`, `CADENCE_PASSERELLE_CLE_MISTRAL_STUDIO`, `CADENCE_VIBE_CLE`, `CADENCE_GITHUB_ORCH_PRIVATE_KEY`, `CADENCE_GITHUB_AGENTS_PRIVATE_KEY`, `CADENCE_GITHUB_WEBHOOK_SECRET`, `CADENCE_COFFRE_CLE`, `CADENCE_PASSERELLE_FICHIER_CLES` |
| Branche | `session/29-essai-poste` |
| Commit de départ | `d73c57b` (main après `git pull`) |
| Projet | « Carnet de notes » (base `cadence_pilote3`, file `pilote-s26-p3`), non recréé |

## État

Étapes 1 à 6 terminées ; étapes 7 à 10 après accord du porteur.

## Déroulé

| Étape | Résultat | Écart |
| --- | --- | --- |
| 1. Arrêt et sauvegarde | Volumes copiés hors du dépôt : postgres 2 884 fichiers, temporal 2 fichiers, archives lisibles par le seul porteur | aucun |
| 2. Secrets | Remplacés par le porteur (deux fois : des valeurs étaient visibles sur une capture). Contrôle : seuls des fichiers de `~/cadence-secrets` listés ; nouvelles valeurs identiques dans tous les fichiers, comparées par empreinte sans affichage. Clé Vibe renouvelée aussi | aucun |
| 3. Code et images | `main` en `d73c57b`, images Claude Code et Vibe reconstruites, Python 3.12.16 et uv 0.13.13 | aucun |
| 4. État | « Carnet de notes » `EXECUTION`, 01 à 05 `FUSIONNEE`, R1 et R2 `ABANDONNEE`, 0 escalade ouverte, aucun workflow en cours, passerelle TLS 200 | aucun |
| 5. Migration et coffre | `alembic_version` = `0012` ; coffre : les trois accès « mise à jour » (`mistral-vibe` aussi, car sa clé a été renouvelée) | attendu « déjà à jour » pour Vibe, expliqué |
| 6. Démarrage | Worker : « Worker de pilotage démarré (file de tâches pilote-s26-p3). », aucun `TMPRL1100` ; API et interface démarrées ; porteur reconnecté | aucun |
| 6. Test des clés dans Réglages | `mistral-studio` `VALIDE` ; `claude-abonnement` et `mistral-vibe` `NON_TESTABLE` (« Sans test possible ») | **écart** : la procédure demande « Tester la clé » pour `claude-abonnement` (voir DP-1) |
| 6 bis. Contrôles hors Cadence (accord du porteur) | Jeton Claude : appel minimal valide. Clé Vibe : appel minimal valide. Clés privées des Apps « Orchestrateur » et « Agents » : jeton d'installation obtenu pour chacune, valide | aucun |

### Contrôles hors Cadence (étape 6 bis)

Faits parce que Réglages ne peut pas éprouver un accès par abonnement (DP-2). Secrets passés par nom de variable, aucune valeur ni environnement affiché, seuls des champs choisis des sorties lus.

| Contrôle | Commande (résumé) | Résultat |
| --- | --- | --- |
| Jeton Claude (`CADENCE_CLAUDE_CODE_JETON`) | Image `passe-claude-code` (Claude Code 2.1.346) : `claude -p --output-format json --max-turns 1`, ordre « Réponds seulement : OK » | valide : `success`, réponse « OK », modèle par défaut `claude-sonnet-5-5`, 0,0245 `usd_cli` |
| Clé Vibe (`CADENCE_VIBE_CLE`) | Image `passe-vibe` (Vibe 3.2.3) : `vibe --prompt-file … --max-turns 1 --output json --output-dir …`, même ordre | valide : `finished`, réponse « OK », modèle par défaut `mistral-5-0-flash`, `cost_usd` 0,0, **8 542 jetons** (8 492 en entrée, 50 en sortie) |
| App « Orchestrateur » | Jeton d'installation demandé avec la clé lue par `charger_configuration()` | valide |
| App « Agents » | Idem | valide |

Première mesure réelle de Vibe : un appel d'un seul tour coûte déjà environ 8 500 jetons, presque tous pour le prompt système de la CLI. Ce n'est pas une passe : la limite de 50 000 000 jetons reste à ajuster après la première passe Vibe réelle. Ces appels ne sont pas enregistrés dans `cout` : ils n'entrent pas dans les quotas de Cadence.

Note : un premier essai des clés des Apps a échoué (`MalformedFraming`) parce que la variable contient la clé PEM en base64 sur une ligne, forme admise et normalisée par la configuration de Cadence (`docs/GITHUB-APPS.md` § 5) ; refait avec `charger_configuration()`. Ce n'est pas un défaut de Cadence.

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
| 08:41 | ≈ −0,3 s | non |

## Défauts et remarques

| # | Nature | Gravité | Description | Suggestion |
| --- | --- | --- | --- | --- |
| DP-1 | Procédure | mineur | L'étape 6 de la « Procédure définitive » (`rapports/29-cloture-projet.recette.md`) demande « Tester la clé » pour `claude-abonnement`. Un accès par abonnement répond toujours `NON_TESTABLE` (« Sans test possible »), par construction (`adaptateurs/verification_acces.py`) : le résultat attendu est impossible, et le porteur croit à une clé en échec | Ne demander le test que pour les clés d'API ; pour les abonnements, annoncer « Sans test possible » comme attendu et renvoyer à DP-2 |
| DP-2 | Produit | majeur | Réglages ne permet pas de vérifier un accès par abonnement (Claude Code, Vibe) avant la première passe : une clé mal recopiée n'apparaît qu'en pleine passe, par exemple pendant la vérification finale d'une livraison | Un test volontaire, déclenché par le porteur, par un appel minimal de la CLI dans son image officielle, avec sa consommation annoncée avant (ici environ 0,02 `usd_cli` pour Claude Code, environ 8 500 jetons pour Vibe) et enregistrée dans `cout` |

- Remarque : `~/cadence-secrets/.env.save`, copie laissée par un éditeur, contient les nouvelles valeurs ; à supprimer par le porteur.

## Prochaine étape

Point avec le porteur avant l'étape 7, puis étapes 7 à 10 après son accord.
