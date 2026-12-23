# Rapport de recette — Correction transverse « essai de livraison »

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-essai-livraison.recette.md` |
| Type | Recette n° 1 (passe 1) |
| PR | #44 |
| Commit recetté | `8d15b64` |
| Date | 2026-12-23 |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Un défaut bloquant, **B1**, introduit par la PR : pendant une itération, une question du planificateur peut disparaître, et un plan inchangé est proposé à la place. Si le porteur l'approuve, ses retours sont perdus. Un défaut majeur, **M1**. Tout le reste est conforme, reprises réelles comprises.

## Défauts

### B1 (bloquant) : un planificateur bloqué avant d'avoir écrit fait proposer l'ancien plan

**Cause.** `PlanificationWorkflow._plan_deja_pousse` (`pilotage/planification.py`) considère que le plan est « déjà poussé » dès que la branche porte un plan valide et que le besoin est `SECRET_OU_ACCES` ou `TECHNIQUE`. Or `plan/vN` est créée depuis `main`, qui contient déjà le plan en vigueur : pour toute itération, ce plan inchangé passe les contrôles. Rien ne vérifie que la passe a écrit quelque chose.

**Reproduction** (temps simulé, base réelle ; le plan v1 est posé sur `main` du faux dépôt, comme après une vraie fusion : `FauxDepot.fusionner` ne le fait pas, ce qui explique que les essais de la PR ne voient rien) :

1. mener un projet jusqu'à « Validez-vous la livraison ? », ajouter deux retours, répondre « Envoyer mes retours » ;
2. la critique se termine ; la passe de plan se déclare bloquée, sans rien écrire : catégorie `SECRET_OU_ACCES`, « Je n'ai pas accès au document cité par vos retours : je n'ai rien planifié. Où est-il ? » ;
3. regarder ce que Cadence demande, puis approuver.

| | `main` | PR |
| --- | --- | --- |
| Question posée | celle du planificateur | « Approuvez-vous le plan proposé dans la PR [PLAN] ? » |
| Contexte | « Le planificateur s'est déclaré bloqué » | « Le plan a passé les contrôles », sessions ajoutées, modifiées, abandonnées : aucune |
| Après approbation | sans objet | livraison 1 `ITEREE`, les deux retours marqués envoyés, aucune session ajoutée |

Même résultat avec la catégorie `TECHNIQUE`. `DECISION_PRODUIT` est bien posée.

**Second effet, même cause.** Ce que le planificateur signale n'est montré que si Cadence ouvre la PR (`_pr_du_plan` rend la main avant de le noter). La nouvelle consigne fait ouvrir la PR dès la critique : dans le cas nominal, le blocage n'apparaît donc nulle part dans la question. Un plan partiel mais valide serait proposé sans avertissement.

**Attendu.** Récupérer le plan seulement si la passe bloquée l'a réellement écrit (par exemple : tête de branche changée par cette passe et différentiel non vide) ; sinon poser la question, comme sur `main`. Montrer dans tous les cas ce que le planificateur a signalé. Essais à ajouter : itération avec le plan en vigueur sur `main`, passe bloquée sans écriture, pour `SECRET_OU_ACCES` et `TECHNIQUE` ; plan écrit, PR déjà ouverte par la critique, signalement visible. Rapprocher `FauxDepot.fusionner` de GitHub (les fichiers fusionnés arrivent sur `main`) éviterait d'autres angles morts.

### M1 (majeur) : une question ordinaire qui cite un fichier perd ses options

`question_au_porteur` (`domaine/perimetre.py`) traite tout fichier cité dans une option, hors des zones, comme un fichier à modifier.

Exemple, sans `fichiers_hors_zones` : options « Suivre le format décrit dans docs/format-a.md » et « … docs/format-b.md ». Le porteur reçoit : « Autoriser ces fichiers pour cette session : `docs/format-a.md`, `docs/format-b.md` » et « Laisser la session bloquée ». Les deux vrais choix sont écartés, la recommandation de l'agent est remplacée, et le contexte affirme « Cette session doit modifier des fichiers hors de ses zones », ce que l'agent n'a pas dit. La réponse libre reste possible.

C'est aussi contraire à l'ADR 0023 § 2 : « Aucun chemin n'est déduit d'un texte libre pour autoriser ». Même effet sur « Garder tests/test_x.py inchangé » quand le fichier est déclaré.

**Attendu.** Ne proposer l'autorisation que pour les fichiers déclarés dans le champ, et n'écarter une option que si elle dit modifier le fichier ; ou garder l'heuristique en la limitant, avec un texte exact et l'ADR accordé.

### Mineurs

| # | Constat |
| --- | --- |
| m1 | Un `AGENTS.md` ou `CLAUDE.md` placé dans un sous-dossier est autorisable, alors que ce sont aussi des règles d'agents. |
| m2 | Un nom de dossier sans `/` final (`tests`) est proposé comme un fichier. Sans danger : l'autorisation ne couvre rien, l'agent serait bloqué de nouveau. |
| m3 | Dans un fichier autorisé, réduire un test paramétré de trois cas à un passe le contrôle si d'autres tests compensent. Seule la recette de session peut le voir. |
| m4 | Un refus 422 de GitHub à l'ouverture de la PR conseille de vérifier la permission de l'App, ce qui n'est pas la cause d'un 422. |

## Checklist spécifique

| # | Vérification | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | DP-12 | oui | ✅ | Cas 08 et 09 rejoués ; seule l'option choisie élargit, pour cette seule session. Une trentaine de chemins essayés : `.github/` refusé sous toutes ses écritures (`./`, `..`, casse, saut de ligne), comme le plan, les rapports, les décisions et la spécification. Test supprimé, renommé ou ignoré dans un fichier autorisé : rejeté, même compensé ailleurs. Voir M1, m1 à m3 |
| 2 | DP-7, DP-8 | oui | ❌ | **B1** : une question bloquante est perdue. L'envoi lui-même est conforme (voir ci-dessous) |
| 3 | DP-6 | oui | ❌ | **B1**. L'ouverture de la PR est conforme (voir ci-dessous) |
| 4 | Autres DP et réserves | oui | ✅ | Essais de la PR rejoués ; code relu |
| 5 | Inventaire du pilote | oui | ✅ | Toutes les lignes du rapport 26 y figurent. Six tirées au sort et retrouvées dans le code : P2-2, P2-3, P2-8, I10, D-P4-1, D-P5-5 |
| 6 | Rejeu et reprises réelles | oui | ✅ | 51 essais de rejeu, dix reprises réelles sur dix (voir ci-dessous) |
| 7 | Bout en bout et CI | oui | ✅ | Scénario présent dans le journal du job de CI (10 réussis) et rejoué ici. CI 8/8. Aucun essai ignoré ni supprimé ; les assertions modifiées suivent la nouvelle règle d'envoi |
| 8 | Écrans | non | ✅ | 114 essais Playwright (axe-core compris) ; escalade et livraison relues, clair 1 440 px et sombre 390 px ; captures à 1 280 px jointes à la PR par le développeur |

### Notifications, avec Mailpit et un vrai serveur Temporal

Sept questions ouvertes ensemble (quatre qui arrêtent le travail, Budget, Sécurité, une non bloquante), worker tué (`SIGKILL`) 4 s après, avant tout envoi, et récapitulatif arrêté pendant la coupure. Au redémarrage : un courriel pour les six urgentes, un pour la septième. Aucune perte, aucun doublon.

### PR du plan, vrai client contre le faux serveur GitHub

| Réponse de GitHub | Résultat |
| --- | --- |
| acceptée | PR ouverte en brouillon, passée en prête, puis fusionnée à l'approbation ; deux passes en tout |
| 403, 422 | question technique avec le motif ; « Réessayer » ouvre la PR sans nouvelle passe |
| 502 puis rétablie | relancée seule, une seule PR |

### Reprises réelles : worker de `main` arrêté net, puis worker de la PR

Serveur Temporal et PostgreSQL réels, agents simulés. Chaque projet est mené jusqu'à sa clôture.

| Attente au moment de l'arrêt | Résultat |
| --- | --- |
| question de planification ; planificateur bloqué ; plan à valider | clôturés |
| session bloquée (question au récapitulatif) ; deux sessions bloquées tour à tour | clôturés |
| alerte Sécurité ouverte | clôturé |
| nom de version ; vérification finale refusée | clôturés |
| essai en cours, puis une itération ; plan d'itération à valider | clôturés, livraison 2 |

Aucune tâche de workflow en échec, aucun workflow resté en cours, aucune question ouverte à la fin. Chaque question posée après la reprise a été annoncée une fois, en 10 s environ.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `pytest tests/unitaires` | 1 676 réussis |
| `pytest tests/integration/pilotage` | 191 réussis |
| `pytest tests/integration/api`, `controles`, `test_*.py` | 158 réussis |
| `pytest tests/bout_en_bout/test_essai_livraison.py` | 1 réussi |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | conformes |
| `pnpm lint`, `typecheck`, `test`, `build`, `test:e2e` | conformes |
| `gitleaks` sur les commits de la PR | aucune fuite |

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #41, #42 |
| Périmètre respecté | ✅ | Ni `ROADMAP.md` ni `README.md` modifiés ; rien de la session 30 |
| CI verte, tests rejoués | ✅ | 8/8 sur `8d15b64` |
| Aucun test désactivé | ✅ | |
| Aucun secret, aucune donnée réelle | ✅ | Historiques d'essai décodés |
| « Non vérifié » listés | ✅ | |
| Journal complet, rapport conforme | ✅ | Le rapport dit DP-6 corrigé : inexact, voir B1 |
| Aucun détail sensible d'infrastructure | ✅ | |
| Ne pas réinventer | ✅ | Minuteries, relances et versions portées par Temporal ; `TexteAgent` justifié (ADR 0020) |
| `organisation_id`, écrans | ✅ | Aucune table nouvelle |

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- Bac à sable, CLI d'abonnement et moteur neutre : images non construites dans ce conteneur. Job `web-api` et autres scénarios de bout en bout non rejoués ici. Tous verts en CI.
- Aucun agent réel, aucun GitHub ni SMTP réel.

## Problèmes rencontrés

Aucun qui touche la PR.

## Pour le poste du porteur

**Ne pas installer cette PR.** Garder `main`, qui n'a pas B1. Le projet en attente peut y rester : Temporal garde son état. Sur `main`, DP-12 et DP-6 se contournent comme pendant l'essai. Procédure à appliquer **une fois la PR fusionnée** : `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste ».

## Prochaine étape

Correction n° 1 sur la même branche (B1 et M1 ; m1 à m4 si possible), puis nouvelle recette :

> Récupère la branche de la PR #44 (`git fetch origin && git checkout session/correction-essai-livraison && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/correction-essai-livraison.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

---

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 2 (passe 2), après la correction n° 1 |
| PR | #44 |
| Commit recetté | `67787db` |
| Date | 2026-12-23 |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, même session que la recette n° 1, distincte du développement et de la correction |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

### État à la fin de la session

B1 et M1 sont corrigés, m1 et m4 aussi, m2 pour les cas courants. Aucune régression trouvée depuis `8d15b64`. Il reste cinq réserves mineures ; aucune ne fait perdre une question, un retour ou un contrôle.

### Défauts de la recette n° 1

| Réf. | Résultat | Preuve |
| --- | --- | --- |
| B1, itération | ✅ | Mon scénario d'origine, pour `SECRET_OU_ACCES`, `TECHNIQUE` et `DECISION_PRODUIT` : la question du planificateur est posée ; après la réponse, les deux retours deviennent les sessions 05 et 06, fusionnées, et la livraison 2 est demandée |
| B1, cas voisins | ✅ | Rejoués avec le **vrai client** contre le faux serveur GitHub, alors que les essais de la PR n'utilisent que le faux dépôt : plan déjà sur `main`, ancienne branche `plan/v1`, passe sans écriture, plan écrit puis blocage |
| B1, plan inchangé | ✅ | Six essais de la PR (deux catégories ; rien, critique seule, plan recopié) |
| B1, signalement | ✅ | Montré avec le plan, PR déjà ouverte ou non ; la seconde question d'un même compte rendu apparaît aussi |
| M1 | ✅ | Options et recommandation conservées ; rien n'est déduit d'un fichier cité ; « Garder … inchangé » reste un choix ; ADR 0023 accordé |
| m1 | ✅ | `AGENTS.md` et `CLAUDE.md` refusés dans tout sous-dossier, quelles que soient la casse et l'écriture essayées |
| m2 | ✅ en partie | `tests`, `docs`, parent d'une zone : refusés. Voir R3 |
| m3 | reporté | Raison recevable, voir R1 |
| m4 | ✅ | Le message d'un 422 n'accuse plus les droits |

### Tests adaptés et faux dépôt : aucun affaiblissement

- `FauxDepot.fusionner` porte les fichiers sur `main`, comme GitHub. C'est l'écart qui cachait B1.
- `test_faux_depot_fusion_porte_les_fichiers_sur_main` figeait cet écart ; il vérifie maintenant le contraire.
- `test_contenu_du_fichier_de_decision_sans_secret` cherche toujours les secrets dans **tous** les fichiers. L'exigence du masque n'est levée que pour les fichiers fusionnés par la session, et le test vérifie qu'aucun fichier de décision n'en fait partie.
- Un test de `test_perimetre.py` est remplacé : il figeait M1.
- Aucun test ignoré ni retiré sans remplaçant.
- **Mutations** : chaque partie de la correction de B1 retirée du code fait échouer au moins un nouvel essai (preuve d'écriture ; plan inchangé ; signalement).

### Régressions depuis `8d15b64`

| Vérification | Résultat |
| --- | --- |
| Reprises réelles, worker de `main` arrêté net puis worker de la PR (mêmes dix attentes qu'à la recette n° 1) | dix sur dix jusqu'à la clôture ; aucune erreur de workflow, aucun doublon, aucune question ouverte ; nouvelles questions annoncées en 10 s |
| `pytest tests/unitaires` (rejeu des historiques compris) | 1 693 réussis |
| `pytest tests/integration/pilotage` | 201 réussis |
| `pytest tests/integration/api`, `controles`, `test_*.py` | 157 réussis, 1 échec non reproduit : voir R5 |
| `pytest tests/bout_en_bout/test_essai_livraison.py` | 1 réussi |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | conformes |
| `gitleaks` sur les commits de la PR | aucune fuite |
| Interface | aucun fichier de `web/` modifié depuis la recette n° 1 |
| CI sur `67787db` | 8/8 |

### Réserves

| # | Constat | Suite proposée |
| --- | --- | --- |
| R1 (m3) | Un cas retiré d'un `parametrize`, dans un fichier autorisé, passe le contrôle automatique s'il est compensé ailleurs. Le report est recevable : le total du projet ne permet pas de trancher, et une réduction peut être légitime. La consigne de recette demande maintenant de comparer les cas de chaque fichier autorisé, mais cela repose sur un agent | Compter les tests par fichier dans l'artefact JUnit |
| R2 | Plan complet écrit pendant une passe, question de produit posée, puis passe suivante bloquée par un accès sans rien réécrire : la question d'accès est posée au lieu d'ouvrir la PR. Même comportement que `main`, rien n'est perdu, une réponse de plus | Tenir compte des passes précédentes de la même version du plan |
| R3 (m2) | `Tests`, `fixtures`, `tests/unit` sans `/` final sont encore proposés comme des fichiers. L'autorisation ne couvre rien, l'agent serait bloqué de nouveau | Vérifier l'existence et la nature du chemin dans le dépôt |
| R4 | Textes : « s'est déclaré bloqué » s'affiche aussi pour une passe terminée qui signale un besoin ; « Élargir le périmètre à … » reste proposé à côté de « Autoriser ces fichiers » | Ajuster les libellés |
| R5 (hors PR) | `test_flux.py::test_transition_recue_en_moins_d_une_seconde` a échoué une fois : un événement sur cinq reçu en 2,016 s, pendant que d'autres lots chargeaient la machine. Le code du flux et ce test sont identiques à `main`. Non reproduit : cinq passages du fichier et six passages du test sous charge, tous verts. Cause non établie | À examiner : le délai fait penser à une notification manquée puis rattrapée |

### Checklist

Points 2 et 3, refusés à la recette n° 1 : ✅. Les autres points de la checklist spécifique et de la checklist commune restent ✅ ; `ROADMAP.md` et `README.md` ne sont pas modifiés par la PR.

### Non vérifié

- Aucun agent, GitHub ou SMTP réel.
- Bac à sable, CLI d'abonnement, moteur neutre, `web-api`, Playwright et autres scénarios de bout en bout : non rejoués à cette passe, verts en CI.
- Arrêt brutal pendant l'envoi des courriels et chemins protégés : éprouvés à la recette n° 1 ; seuls les chemins l'ont été de nouveau, en partie.

### Problèmes rencontrés

La session a été interrompue puis reprise : Docker s'était arrêté pendant le lot `pilotage`, relancé en entier.

### Pour le poste du porteur

Mise à jour possible une fois la PR fusionnée, projet en attente compris : `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste ».
