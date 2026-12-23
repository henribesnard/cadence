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

Étapes 1 à 8 terminées ; étape 9 : retours envoyés, Q12 répondue (A, position), **Étapes 1 à 10 terminées : projet « Carnet de notes » clôturé** (livraison 2, `v0.2.0`, validée le 2026-12-23 à 20:43). Test des courriels non réalisé (DP-7 confirmé une troisième fois) (accord du porteur pour les étapes 7 à 10, 2026-12-23 08:43).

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

| 7. Ouverture de la livraison | « Préparer la livraison » à 08:46:12 ; `ClotureWorkflow` et `RecapitulatifWorkflow` démarrés ; vérification finale (passe 1, `RECETTE_FINALE`, adaptateur `vibe`, modèle `mistral-large-4-0`) de 08:46:21 à 08:57:03 : **VALIDÉE AVEC RÉSERVES**, 3 défauts, 8 points de guide, 0 critère bloquant en échec ; escalade « Quel nom donner à la livraison 1 du projet ? » (recommandation : tag `v1.0.0` sur `9274fc8`) | la procédure jugeait un refus probable si P1 ou P2 étaient trouvés : les deux le sont, classés « majeur », sans refus (voir DP-3) |

| 8. Tag | Réponse du porteur à 09:00:56 : option B « Poser un autre nom de tag » avec `v0.1.0` en commentaire (choix motivé par DP-4) ; décision consignée dans le bac à sable (`decisions/2026-12-23-quel-nom-donner-a-la-livraison-1-du-projet.md`, commit `583ab16`) ; `tag.pose` à 09:01:06. Contrôle GitHub : `refs/tags/v0.1.0` existe, tag léger, pointe sur `9274fc86bbb75c6d83e6474462aab338b4f300ba` ; aucun `v1.0.0`. Clôture `EN_ESSAI`, escalade « Validez-vous la livraison v0.1.0 ? » ouverte. Le commentaire portant le nom du tag n'est pas devenu un retour : seuls les 3 défauts de la vérification finale sont dans `retour`, origine `RECETTE_FINALE`, non envoyés | aucun ; la suite de la procédure cite `v1.0.0`, lire `v0.1.0` |

| 8. Essais du guide | Notés par le porteur dans l'interface, de 09:10 à 09:11 : T1 à T6 « conforme » (T1 et T5 brièvement marqués « défaut » puis corrigés) ; T7 et T8 non notés | aucun |
| 9. Retours | 4 retours envoyés à 09:14 en répondant B (« Envoyer mes retours : une itération commence ») à « Validez-vous la livraison v0.1.0 ? » : les 3 défauts de la vérification finale et 1 amélioration du porteur (« Pouvoir supprimer une note par son numéro »). `spec/retours-01.md` écrit dans le bac à sable (commit `6a03a43`), avec l'origine de chaque retour ; spécification version 2. Clôture `EN_ITERATION` ; planification démarrée (branche `plan/v2`), passe `PLANIFICATION` confiée à `claude-opus-5-5` (Claude Code) | choix du porteur : P3 à P7 du tableau de la procédure non saisis ; P1 et P2 sont couverts par les retours 1 et 2 |

| 9. Planification | Critique (passe 1, `claude-opus-5-5`, 0,8057 `usd_cli`) terminée à 09:17 : 10 manques, 6 hypothèses, 4 contradictions ; Q12 bloquante, Q13 à Q19 à réponse par défaut. Escalade Q12 (décision produit, retour 4 : position ou identifiant stable) : réponse A du porteur à 09:53 (position dans l'ordre de saisie, recalculée, sans migration), décision consignée (commit `3b033cc`). Rédaction du plan (passe 2, `claude-opus-5-5`) lancée à 09:53:39 | aucun |

| 9. Plan v2 | Passe 2 (`claude-opus-5-5`, 1,7987 `usd_cli`) terminée `BLOQUEE` à 09:59:48 : plan complet poussé sur `plan/v2` (`680d03f`), mais PR `[PLAN]` non ouverte (« Le conteneur n'a ni gh ni jeton d'API GitHub (GET /user : 403) »). Escalade « Qui ouvre la PR ? » : A l'orchestrateur ou le porteur ouvre la PR ; B une nouvelle passe ouvre la PR | **écart** : blocage déjà vu en passe 5 (D-P5-5), corrigé par #40 pour les sessions seulement (DP-6) |

| 9. PR du plan | Réponse B du porteur à 10:36:06, avec une consigne en commentaire : accès déjà posé, ne pas utiliser `/user`, vérifier `GET /repos/…` (200), ne pas réécrire le plan, ouvrir la PR par `curl -X POST …/pulls`, garder une PR existante, poster le compte rendu par `…/issues/NUMERO/comments`. Passe 3 (`claude-opus-5-5`, 0,3092 `usd_cli`) terminée à 10:37:51 ; contrôle du plan valide (9 sessions, 06 à 09 ajoutées, aucune modifiée ni abandonnée) ; PR #9 « [PLAN] Carnet de notes (version 2) » ouverte par l'App « Agents », tête `680d03f` (plan non réécrit), compte rendu posté, CI verte ; escalade « Approuvez-vous le plan proposé dans la PR [PLAN] #9 ? » | contournement de DP-6 par la consigne du porteur : une passe de plus |

| 9. Approbation | Option A « Approuver le plan tel qu'il est dans la PR [PLAN] », sans commentaire, à 10:41:47 ; décision consignée (commit `e0d8832`) ; contrôle du plan valide | aucun |

### Sessions de l'itération

| Session | Passes | Agents / modèles | Consommation | Issue |
| --- | --- | --- | --- | --- |
| 06 Refus d'un export vers le carnet | 2 : développement 10:42–10:48, recette 10:48–10:53 | Claude Code `claude-opus-5-5` ; Vibe `mistral-large-4-0` | 1,0265 `usd_cli` ; 1 196 641 jetons | **fusionnée** à 10:53:51, VALIDÉE AVEC RÉSERVES ; réserve : fenêtre non atomique entre le contrôle du refus et l'écriture (risque N1 du développeur confirmé). Aucune escalade |
| 07 Écriture atomique de l'export | 2 : développement 10:53–11:16, recette 11:18–11:29 | Claude Code `claude-opus-5-5` ; Vibe `mistral-large-4-0` | 1,5022 `usd_cli` ; 1 292 837 jetons | **fusionnée** à 11:29:18 (PR #11, `873ea78`), VALIDÉE AVEC RÉSERVES ; réserves : export refusé vers un fichier inscriptible dans un dossier non inscriptible (risque N2 confirmé), fichier temporaire caché restant après SIGKILL en pleine écriture. Escalade « Aucun modèle disponible pour la passe de recette » à 11:16:58 (complexité 2, modèles non évalués de niveau 1, `claude-opus-5-5` écarté par RG-02) : réponse C « Accepter un modèle de niveau inférieur pour tout le projet » à 11:18:14 (procédure, étape 9.4), 1 min 16 s de blocage |
| 08 Verrou pour les ajouts simultanés | 3 : développement 11:29–11:38 (`BLOQUEE`), développement 11:45–11:58, recette 11:58–12:13 | Claude Code `claude-opus-5-5` ; Vibe `mistral-large-4-0` | 1,7948 `usd_cli` (1,2818 + 0,5130) ; 1 785 559 jetons | **fusionnée** à 12:13:53 (PR #12, `0961710`), VALIDÉE AVEC RÉSERVES ; réserve : la partie système (`strerror`) des messages d'erreur suit la langue du système, pas le français (risque N3 confirmé). Escalade de la passe 1 (DP-12) : réponse libre du porteur à 11:45:41 après l'intervention manuelle sur `main` ; passe 2 : contrôles tous réussis, périmètre « 5 fichier(s), tous dans les zones », `tests/test_exporter.py` absent du diff, 199 → 224 tests. Blocage : 7 min |
| 09 Numérotation de `lister` et `supprimer` | 4 : développement 12:14–12:23 (`BLOQUEE`), 12:48–12:55 (`BLOQUEE`), 12:56–13:06, recette 13:06–13:14 | Claude Code `claude-opus-5-5` ; Vibe `mistral-large-4-0` | 2,8656 `usd_cli` (1,7648 + 0,5312 + 0,5696) ; 1 576 423 jetons | **fusionnée** à 13:14:27 (PR #13, `fe60f44`), VALIDÉE AVEC RÉSERVES ; réserve : suppression sans confirmation, perte irréversible d'une note sur une faute de frappe (risque N2 confirmé, réponse par défaut de Q14). Deux escalades (DP-12, second cas) ; passe 3 : contrôles tous réussis, périmètre 11 fichiers, 224 → 278 tests. Blocage : 42 min |

**Bilan de l'itération** (plan approuvé à 10:41, dernière fusion à 13:14, 2 h 33) : 4 sessions fusionnées sur 4, 11 passes de session (dont 3 bloquées), 5 escalades (1 « Aucun modèle disponible », 4 conflits de plan DP-12, dont une due au décalage entre la réponse et la poussée), 2 interventions manuelles sur `main` du bac à sable, aucune session de réparation, aucune alerte de secret, aucun `TMPRL1100`. `projet.termine` à 13:14:28 ; livraison 2 ouverte automatiquement à 13:14:29 sur `fe60f44`, vérification finale lancée à 13:14:35 (Vibe `mistral-large-4-0`).

Consommation de la livraison 2 : vérification finale 1 135 353 jetons Vibe, 0 `usd_cli`. Consommation de l'itération (de l'approbation du plan à la dernière fusion) : `claude-abonnement` 7,1891 `usd_cli` (10,1027 depuis l'envoi des retours, planification comprise) ; `mistral-vibe` 5 851 460 jetons. Fenêtres à 13:15 : `claude-abonnement` 19,6928 / 30 `usd_cli` sur 7 jours ; `mistral-vibe` 8 227 846 / 50 000 000 jetons sur le mois.

### Plan v2 (lu sur `plan/v2`, avant la PR)

Trois commits d'avance sur `main` ; seules des sessions ajoutées (`06` à `09`, avec leur fichier de recette), `sessions/plan.yaml` et `sessions/critique.yaml` modifiés ; sessions 01 à 05 intactes. Phase D « Retours sur la livraison 1 ».

| Session | Retour couvert | Dépend de | Points saillants |
| --- | --- | --- | --- |
| 06 Refus d'un export vers le fichier du carnet | 1 | 04, 05 | refus code 1, carnet intact, liens symboliques et physiques reconnus |
| 07 Écriture atomique de l'export | 3 | 06 | temporaire + `os.replace`, lien symbolique conservé, destination non ordinaire refusée |
| 08 Verrou du carnet pour les ajouts simultanés | 2 | 07 | `fcntl.flock` sur `.<carnet>.lock`, attente 10 s puis code 1, POSIX seulement |
| 09 Numérotation de lister et suppression d'une note | 4 | 08 | `lister` → `N. texte`, `supprimer N`, version `0.2.0` |

Couverture : les 4 retours, chacun par une session et une seule, sans doublon ; chaque session exige un test qui échoue sur `9274fc8`. Sessions en chaîne (06 → 07 → 08 → 09). Suites proposées par le planificateur : verrou sous Windows, numéro dans `chercher`, guide de test de la livraison 2 (sortie de `lister` changée), mise à jour de la spécification pour le retour 4, entre autres.

Questions à réponse par défaut de la critique (Q13 à Q19) :

| Question | Réponse par défaut | Change le comportement |
| --- | --- | --- |
| Q13 forme du numéro dans `lister` | `N. texte` ; note multiligne : seule la 1re ligne numérotée | **oui** : la sortie de `lister` n'est plus le texte seul (scripts, guide T3, spécification E2) |
| Q14 codes de `supprimer`, confirmation | sans confirmation ; « Note N supprimée. » code 0 ; hors bornes code 1 ; argument invalide code 2 | **oui** (nouvelle commande, suppression immédiate sans confirmation) |
| Q15 numéro dans `chercher` | non, `chercher` inchangé (suite proposée) | non |
| Q16 export vers le carnet | refus code 1, chemin résolu ou `samefile` | **oui** (voulu : retour 1) |
| Q17 ajouts simultanés | attente sous verrou `fcntl.flock`, fichier `.<carnet>.lock` permanent, 10 s puis code 1 ; POSIX seulement | **oui** : nouveau fichier caché, attente possible, Windows hors périmètre |
| Q18 export atomique | temporaire dans le dossier de la cible, lien conservé, droits `0666 − umask`, destination non ordinaire refusée code 1 | **oui** : un export vers un tube ou un périphérique (ex. `/dev/stdout`) devient refusé |
| Q19 version | `0.2.0` par la session 09 | **oui** : `carnet --version` affiche `carnet 0.2.0` |

### Consommation par accès (09:15)

| Accès | Quota | Consommé dans la fenêtre | Euros |
| --- | --- | --- | --- |
| `claude-abonnement` | 30 `usd_cli` / 7 jours glissants | 9,5901 à 09:15 ; 12,1945 à 10:00 (critique 0,8057 + plan bloqué 1,7987) ; 12,5037 à 10:38 (+ ouverture de la PR 0,3092) | 0 |
| `mistral-vibe` | 50 000 000 `jetons` / mois civil | 2 376 386 (vérification finale) | 0 |
| `mistral-studio` | plafond 15 € / mois | 0 | 0 |

| 10. Livraison 2 | Ouverte automatiquement à 13:14:29 à la fin du projet, sur `fe60f44`. Vérification finale (Vibe `mistral-large-4-0`, 13:14:35–13:24:05) : **VALIDÉE**, 0 défaut, 10 points de guide, 1 135 353 jetons. Escalade « Quel nom donner à la livraison 2 du projet ? », recommandation `v0.2.0` (cohérente avec la version 0.2.0 du produit) : réponse A à 15:34:36 ; `tag.pose` à 15:34:48. Contrôle GitHub : `v0.2.0` → `fe60f44e8fae957baa7ba5597359d6ec2b1bbe63` ; `v0.1.0` inchangé → `9274fc8`. Clôture `EN_ESSAI` ; escalade « Validez-vous la livraison v0.2.0 ? » ouverte | test des courriels pas fait avant la réponse au tag (heure du récapitulatif non changée) ; toujours possible tant que la validation attend |

| 10. Essais de la livraison 2 | Clone d'essai du porteur (`~/essai-carnet`) passé sur `v0.2.0` et réinstallé (`uv pip install -e`, le venv n'a pas `pip`) : `carnet 0.2.0`, fichier non suivi du porteur intact. Script d'essai des 4 retours dans un carnet jetable (`CARNET_FICHIER` vers un dossier `mktemp`), rejoué par l'agent : retour 1 refus code 1 (chemin direct et lien symbolique), notes lisibles ; retour 2 30 notes sur 30, `.notes.json.lock` créé ; retour 3 écriture coupée par `ulimit -f 4` : code 1, destination intacte, aucun temporaire ; retour 4 `1. a / 2. b / 3. c`, `supprimer 2` → `1. a / 2. c`, numéro 9 code 1, `abc` code 2, carnet inchangé. Restes en anglais : « File too large » (réserve N3 de la 08) et `usage:` / `error:` d'`argparse` | aucun écart aux retours |
| 10. Validation | Réponse A « Valider la livraison : le projet est clôturé », sans commentaire, à 20:43:24 ; décision consignée (commit `635a46b`) ; `projet.cloture` à 20:43:36, état `CLOTUREE`, tag `v0.2.0` ; projet `CLOTURE` en base ; `ClotureWorkflow` terminé ; aucune escalade ouverte, aucun workflow en cours, aucun `TMPRL1100` | aucun |
| Test des courriels | Heure du récapitulatif jamais changée dans Réglages (toujours 08:00, aucun événement de réglage) ; le récapitulatif de la clôture portait les deux escalades de la livraison 2 (tag et validation) et a été **annulé** à 20:43:37 avec la clôture, sans envoi. Bilan : 0 événement `notification.*` et 0 message dans Mailpit depuis le 22/12, pour 19 escalades | **test non réalisé** ; troisième annulation constatée (DP-7) ; la chaîne SMTP réelle reste non vérifiée |

### Vérification finale (étape 7)

Défauts relevés par l'agent :

| Défaut | Gravité | Correspond à |
| --- | --- | --- |
| Export vers le fichier de stockage lui-même : perte silencieuse de toutes les notes | majeur | P1 |
| Ajouts simultanés : perte silencieuse de notes (pas de verrou), 23 à 28 notes sur 30 | majeur | P2 |
| Écriture de l'export non atomique : destination tronquée si l'écriture est interrompue | mineur | nouveau (P8) |

Non vérifié par l'agent : contenu XML de l'artefact `junit` de la CI (hôte de téléchargement des artefacts injoignable depuis le conteneur) ; présence et taille vérifiées par l'API, suite rejouée localement (167 tests, 0 échec).

Consommation : **2 376 386 jetons** (`cout` : unité `jetons`, source `ESTIME`), 0 €, en 10 min 42 s. D-P5-2 corrigé : la consommation Vibe n'est plus enregistrée à 0.

### Contrôles hors Cadence (étape 6 bis)

Faits parce que Réglages ne peut pas éprouver un accès par abonnement (DP-2). Secrets passés par nom de variable, aucune valeur ni environnement affiché, seuls des champs choisis des sorties lus.

| Contrôle | Commande (résumé) | Résultat |
| --- | --- | --- |
| Jeton Claude (`CADENCE_CLAUDE_CODE_JETON`) | Image `passe-claude-code` (Claude Code 2.1.346) : `claude -p --output-format json --max-turns 1`, ordre « Réponds seulement : OK » | valide : `success`, réponse « OK », modèle par défaut `claude-sonnet-5-5`, 0,0245 `usd_cli` |
| Clé Vibe (`CADENCE_VIBE_CLE`) | Image `passe-vibe` (Vibe 3.2.3) : `vibe --prompt-file … --max-turns 1 --output json --output-dir …`, même ordre | valide : `finished`, réponse « OK », modèle par défaut `mistral-5-0-flash`, `cost_usd` 0,0, **8 542 jetons** (8 492 en entrée, 50 en sortie) |
| App « Orchestrateur » | Jeton d'installation demandé avec la clé lue par `charger_configuration()` | valide |
| App « Agents » | Idem | valide |

Mesure d'appui de Vibe : un appel d'un seul tour coûte déjà environ 8 500 jetons, presque tous pour le prompt système de la CLI. Ce n'est pas une passe : la première passe réelle, la vérification finale, a consommé 2 376 386 jetons. Proposition au porteur : garder 50 000 000 jetons par mois (environ 21 passes de cette taille ; itération estimée à 10–20 M), à réajuster après l'itération ; plafond de l'abonnement Vibe non vérifié. Ces appels ne sont pas enregistrés dans `cout` : ils n'entrent pas dans les quotas de Cadence.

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
| 20:43 | ≈ +0,6 s (WSL démarré à 08:14:50, sans interruption) | non |

## Défauts et remarques

| # | Nature | Gravité | Description | Suggestion |
| --- | --- | --- | --- | --- |
| DP-1 | Procédure | mineur | L'étape 6 de la « Procédure définitive » (`rapports/29-cloture-projet.recette.md`) demande « Tester la clé » pour `claude-abonnement`. Un accès par abonnement répond toujours `NON_TESTABLE` (« Sans test possible »), par construction (`adaptateurs/verification_acces.py`) : le résultat attendu est impossible, et le porteur croit à une clé en échec | Ne demander le test que pour les clés d'API ; pour les abonnements, annoncer « Sans test possible » comme attendu et renvoyer à DP-2 |
| DP-3 | Procédure | mineur | L'étape 7 annonce un refus probable si l'agent trouve P1 ou P2 ; il les trouve, les classe « majeur » et valide avec réserves. Rien d'anormal dans Cadence (aucun critère bloquant en échec), mais l'attendu de la procédure était faux | Décrire l'issue selon les critères bloquants, pas selon les défauts attendus |
| DP-4 | Produit | mineur | « Livraison » propose le tag `v1.0.0` alors que le produit annonce la version `0.1.0` (`carnet --version` → `carnet 0.1.0`, constaté par la vérification finale). `proposer_tag` (`backend/src/cadence/domaine/cloture.py`) renvoie `v1.0.0` dès qu'aucun tag n'existe, sans lire la version déclarée par le projet (constaté par le porteur) | Partir de la version déclarée par le projet (`pyproject.toml`, `package.json`…), ou au moins signaler l'écart sur l'écran et dans la question |
| DP-5 | Produit (interface) | mineur | Le guide de test et les escalades affichent les accents graves du Markdown. Guide de test : les accents graves du Markdown (`` `carnet --version` ``) au lieu de les mettre en forme comme du code : les champs « préparation » et « attendu » sont rendus en texte brut (`web/src/composants/metier/livraison.tsx`) (constaté par le porteur). **Même défaut dans les escalades** : le titre, la question et les options affichent les accents graves (ex. Q12, `` `carnet lister` ``, `` `## Note N` ``), rendus en texte brut (`web/src/composants/metier/escalades.tsx`) (constaté par le porteur) | Rendre le code en ligne (sous-ensemble Markdown sûr, sans HTML) partout où un texte d'agent est affiché : guide de test, titre, question et options des escalades |
| DP-6 | Produit | **bloquant pour l'itération** | La passe de planification ne sait pas ouvrir sa PR `[PLAN]` : `prompts/planification.md.j2` demande « Pousse la branche et ouvre une pull request » mais n'inclut pas la consigne GitHub de `prompts/_session.md.j2` (« `gh` n'est pas installé », commande `curl` d'ouverture, « n'utilise pas `/user` : 403 »). La correction de D-P5-5 (#40) ne couvre que les gabarits de session ; le planificateur teste `GET /user`, obtient 403 et se déclare bloqué. Coût : une passe bloquée (1,80 `usd_cli`) et une escalade | Inclure la consigne GitHub (ou un équivalent) dans le gabarit de planification, avec un test comme `test_ouverture_de_la_pr_avec_les_outils_de_l_image` pour `Gabarit.PLANIFICATION` ; ou faire ouvrir la PR du plan par l'Orchestrateur |
| DP-7 | Produit | majeur | **Le récapitulatif est annulé à chaque changement de phase, et ses escalades en attente ne sont jamais notifiées.** `RecapitulatifWorkflow` envoie une fois par jour, à l'heure du récapitulatif (08:00 par défaut), les escalades en mode `RECAPITULATIF` ; il est annulé avec son lot en attente, sans envoi final : `recapitulatif-…` du 22/12 15:47 au 22/12 21:28 (fin du projet), `recapitulatif-cloture-…` du 23/12 08:46 au 23/12 10:42 (approbation du plan). Aucun n'a atteint 08:00. Constat : 17 escalades depuis le 22/12, 0 événement `notification.*`, 0 message dans Mailpit. Configuration du worker hors de cause : `CADENCE_SMTP_HOST`, `CADENCE_SMTP_PORT`, `CADENCE_SMTP_SECURITY` (`aucune`) et `CADENCE_EMAIL_TO` présentes et conformes à Mailpit (comparées sans affichage) | Envoyer le lot en attente quand le workflow s'arrête, ou le transmettre au workflow suivant ; test : changement de phase avant l'heure du récapitulatif, escalade notifiée quand même |
| DP-8 | Produit | majeur | **Une escalade qui arrête le travail attend le récapitulatif du lendemain au lieu d'être notifiée tout de suite.** Seules « Budget » et « Sécurité » sont en mode `IMMEDIAT` (`domaine/escalades.py`) ; une question bloquante du planificateur, une session bloquée, un plan ou une livraison à valider sont en `RECAPITULATIF` alors que plus rien n'avance sans réponse (ici : Q12 répondue 36 min après sa création, l'escalade « Qui ouvre la PR ? » 36 min après, sans aucun courriel) | Envoi immédiat pour toute escalade dont l'effet suspend le projet ou une session (`SESSION_BLOQUEE`, `AUCUN_NOUVEAU_LANCEMENT`, planification suspendue, livraison en attente) ; récapitulatif réservé aux escalades non bloquantes |
| DP-9 | Produit (interface) | mineur | L'écran d'une escalade ne dit pas quand ni comment le porteur sera prévenu (canal, envoi immédiat ou récapitulatif de HH:MM) ; seul Réglages précise « regroupé dans le récapitulatif quotidien », et la procédure du poste n'en parle pas | Afficher sur l'escalade le canal et le moment de la notification (« Courriel envoyé à HH:MM » ou « prévu dans le récapitulatif de HH:MM ») ; le dire dans la procédure |
| DP-10 | Produit (interface) | majeur | Sur la **Vue d'ensemble**, l'encart Budget reste à 0,00 € quand le projet n'utilise que des abonnements : il n'affiche ni leur consommation (ici 13,53 `usd_cli` Claude et 3,57 M de jetons Vibe) ni leur quota (30 `usd_cli` par semaine, 50 M de jetons par mois). Le porteur ne voit pas l'usage réel de l'itération (constaté par le porteur) | À traiter avec l'évolution des quotas par accès : consommation et quota de chaque accès par abonnement, dans leur unité et leur fenêtre, à côté des euros |
| DP-11 | Produit (interface) | mineur | Le même écran affiche « Aucune décision en attente. Cadence vous préviendra dès qu'un agent aura besoin de vous. » (`web/src/ecrans/vue-ensemble.tsx`) : faux tant que DP-7 et DP-8 ne sont pas corrigés, aucune escalade n'ayant été notifiée (constaté par le porteur) | Corriger DP-7 et DP-8, ou dire la vérité : canal et moment de la notification selon Réglages |
| DP-12 | Produit | majeur | **Session 08 bloquée par un conflit entre sessions du plan, sans issue praticable dans Cadence.** Le test `test_lien_symbolique_conserve_et_cible_remplacee` de la session 07 (`tests/test_exporter.py:715`) fige le contenu exact du dossier du carnet ; le critère 4 de la session 08 y impose `.notes.json.lock` ; `tests/test_exporter.py` n'est pas dans les fichiers déclarés de la 08. Passe 1 terminée `BLOQUEE` à 11:38:44 (1,2818 `usd_cli`). Les trois options de l'escalade échouent : A et B mettent `tests/test_exporter.py` dans le diff de la PR, que le contrôle de périmètre compare entièrement à `main` (`controles/regles.py`, `github/client.py`) et rejette ; C contredit le critère 4. Le porteur ne peut pas étendre les fichiers déclarés d'une session, et l'Orchestrateur n'exécute aucune option **Intervention manuelle nécessaire** (décision du porteur, 11:45) : une ligne de `tests/test_exporter.py` posée directement sur `main` du bac à sable, hors de Cadence (commit `69d663f`) : `assert sorted(set(os.listdir(tmp_path)) - {".notes.json.lock"}) == ["ailleurs", "lien.md", "notes.json"]`, aucune autre vérification retirée ; suite complète rejouée avant (198 réussis, 1 ignoré déjà présent) ; CI de `main` verte ; aucune session de réparation créée. Réponse B à l'escalade, avec la consigne de fusionner `origin/main` dans la branche sans toucher ce fichier, pour qu'il sorte du diff de la PR. **Second cas, session 09** (12:23:17) : `tests/test_verrou.py:228` (session 08) attend `une note\n` de `lister`, le critère 1 de la 09 impose `1. une note\n` ; fichier hors des zones de la 09. L'option recommandée par l'agent (poser `"1. une note\n"` sur `main`) aurait rendu `main` rouge, donc créé une session de réparation (RG-12). Réponse libre du porteur à 12:48:37, envoyée avant la poussée de la correction ; l'agent (passe 2, lancée à 12:48:50) a fusionné `main` sans elle et noté « correction annoncée absente de main » (commit `44e0d0d` de sa branche). Correction tolérante poussée à 12:53:45 sur `main` du bac à sable (commit `7cb1d70`) : `assert lister.returncode == 0 and lister.stdout in ("une note\n".encode(), "1. une note\n".encode())`, ligne de `chercher` inchangée ; suite complète rejouée avant (223 réussis, 1 ignoré déjà présent) ; CI de `main` verte ; aucune session de réparation. Le défaut est systématique : chaque session qui change un comportement bute sur les tests des sessions précédentes | Au plan : la critique repère qu'un test d'une session fige un état qu'une session suivante doit changer (ou déclare le fichier dans les deux). Dans Cadence : une option d'escalade, exécutée par l'Orchestrateur, qui ajoute un fichier aux zones d'une session ; les options proposées par un agent sont vérifiées contre les contrôles avant d'être montrées |
| DP-2 | Produit | majeur | Réglages ne permet pas de vérifier un accès par abonnement (Claude Code, Vibe) avant la première passe : une clé mal recopiée n'apparaît qu'en pleine passe, par exemple pendant la vérification finale d'une livraison | Un test volontaire, déclenché par le porteur, par un appel minimal de la CLI dans son image officielle, avec sa consommation annoncée avant (ici environ 0,02 `usd_cli` pour Claude Code, environ 8 500 jetons pour Vibe) et enregistrée dans `cout` |

- Remarque : `~/cadence-secrets/.env.save`, copie laissée par un éditeur, contient les nouvelles valeurs ; à supprimer par le porteur.

## Test des courriels (prévu)

Décision du porteur (10:50) : la reconfiguration SMTP prévue est remplacée par un test réel, sans changement de code ni redémarrage. Quand la livraison 2 attendra sa réponse (la phase ne change pas avant), le porteur réglera dans Réglages l'« Heure du récapitulatif quotidien » quelques minutes plus tard ; contrôle attendu : un événement `notification.envoyee` (canal courriel) et un message dans Mailpit, avant sa réponse.

## Fin de l'essai

Contrôle final le 2026-12-23 à 20:46 : projet « Carnet de notes » `CLOTURE` ; aucune escalade ouverte ; aucune passe en cours ; aucun workflow en cours dans Temporal (toutes files confondues) ; aucun événement après `projet.cloture`. Test des courriels : **non réalisé** (heure du récapitulatif jamais changée, récapitulatif annulé avec la clôture) ; 0 événement `notification.*` et 0 message dans Mailpit sur tout l'essai. Worker, API, interface et infrastructure laissés démarrés, sans changement.

## Prochaine étape

Procédure terminée. Non vérifié : l'envoi réel d'un courriel d'escalade (DP-7) ; à refaire quand DP-7 et DP-8 seront corrigés. Suites : défauts DP-1 à DP-12 ; suites proposées par le planificateur (verrou sous Windows, numéro dans `chercher`, guide de test de la livraison 2, spécification à jour pour le retour 4) ; réserves des sessions 06 à 09 (N1, N2 de la 07 et de la 09, N3).
