# Rapport de recette — [S-32] Veille des modèles des fournisseurs

| Champ | Valeur |
| --- | --- |
| Session | `sessions/32-veille-modeles.recette.md` |
| Type | Recette n° 1 |
| PR | #50 |
| Branche | `session/32-veille-modeles` |
| Commit recetté | `3ff97e2` |
| Date | 2026-12-27 |
| Environnement | `CLOUD`, Docker démarré dans la session |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| **Verdict** | `REFUSÉE` |

## État à la fin de la session

Les points 2 et 3 de la checklist, bloquants, ne sont pas tenus. Trois défauts bloquants :

- **D1** : un modèle ajouté est choisi avant que la passerelle sache le servir ; un projet qui marchait peut s'arrêter sans que la cause soit dite.
- **D2** : un modèle au niveau 1 tout juste ajouté reçoit aussi la planification et la vérification finale.
- **D3** : un modèle qui répond toujours sous le nom utilisé est annoncé « retiré », avec un courriel urgent, et peut ne plus être choisi.

Le reste est solide : pannes des fournisseurs, clés, reprise du poste, historiques et écrans.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| `pytest tests/unitaires` (rejeu des historiques compris) | 2 064 réussis |
| `pytest tests/integration/pilotage` (deux parts) | 146 + 147 réussis |
| `pytest tests/integration/api`, `controles`, `test_*.py` | 272 réussis, 1 échec : voir ci-dessous |
| `pytest` bac à sable et passerelle LiteLLM (Docker réel) | 24 réussis |
| `pytest` CLI d'abonnement et moteur neutre (vraies CLI, faux fournisseurs) | 20 réussis |
| `pytest tests/bout_en_bout` | 12 réussis |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | conformes |
| `gitleaks` sur les commits de la PR | aucune fuite |
| Web : client d'API régénéré sans écart, lint, typage, build, `pnpm test` | conformes, 291 réussis |
| `pnpm test:e2e` | 197 réussis |
| `pnpm test:e2e:api` | 101 réussis |
| `pnpm test:e2e:bout-en-bout` | 3 réussis |
| `python -m aides.historiques_veille <ancien à aa0d2d9> <dossier>` | réussi : deux projets à leur terme |

**Échec** : `test_flux.py::test_transition_recue_en_moins_d_une_seconde` a mis 2,02 s au lieu de moins de 1 s, plusieurs suites tournant en même temps. Rejoué seul une fois, machine au repos : réussi. Instabilité déjà connue avant cette PR (R5 de la recette de #44).

Les suites locales ont tourné sans mesure de couverture : la CI (8/8 verte sur `3ff97e2`) la mesure.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 21, 30 et lot 2 |
| Périmètre respecté | ✅ | ni `ROADMAP.md` ni `README.md` |
| CI verte, tests rejoués | ✅ | voir l'échec expliqué ci-dessus |
| Aucun test désactivé | ✅ | lignes retirées des tests relues : révision et imports adaptés |
| Aucun secret | ✅ | `gitleaks` et recherche manuelle |
| Aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal et rapport de développement fidèles | ✅ | sauf « choisi seulement pour une complexité 1 » (D2) |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur les nouvelles tables ; `docs/DESIGN.md` | ✅ | `liste_modeles`, `annonce_modele` ; `evenement` toujours en ajout seul |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Listes réelles, formats à la source | oui | ✅ | OpenRouter lu en direct : 496 modèles, prix, contexte et outils conformes sur 4 modèles tirés, seconde lecture sans annonce. Mistral : champs conformes à son OpenAPI officiel ; liste réelle `non vérifié` (401) |
| 2 | Nouveau modèle : une annonce, un clic, niveau 1, session simple seulement | oui | ❌ | Annonce, clic et niveau 1 conformes. Choix : D1 et D2 |
| 3 | Modèle retiré, obsolète, tarif modifié ou absent | oui | ❌ | Vrai retrait, tarif modifié et tarif absent conformes. Faux retraits : D3 |
| 4 | Pannes : rien retiré à tort, projets non gênés | oui | ✅ | Vide, `{}`, HTML, tronquée, 401, 403, 429, 500, délai, réseau : aucun retrait, l'autre fournisseur est lu. Vraie disparition confirmée le lendemain. Voir D7 pour une réponse sans fin |
| 5 | Modifier les modèles sans toucher à la clé ni aux limites | oui | ✅ | essais d'API et parcours web rejoués |
| 6 | Abonnement : confirmé par la CLI, aucun appel facturé sans accord | oui | ✅ | vraies CLI, aucun message envoyé au modèle ; un test demande une confirmation. Vrai abonnement `non vérifié` |
| 7 | Aucune clé visible, organisations étanches | oui | ✅ | base, histoires Temporal, messages et journaux contrôlés, y compris avec une clé mal formée |
| 8 | Rejeu et reprise réelle | oui | ✅ | worker `aa0d2d9` (0015), puis migration 0016 et nouveau worker ; projet en pause et session bloquée compris |
| 9 | Suite et CI vertes, aucun test affaibli | oui | ✅ | ci-dessus |
| 10 | Écrans 1 280 et 390 px, clair, sombre, clavier, axe-core | oui | ✅ | parcours rejoués et captures relues ; textes à corriger avec D1, D2 et D4 |

## Défauts

### D1 — Un modèle ajouté est choisi avant que la passerelle sache le servir (bloquant)

- **Étapes** : projet qui fonctionne avec un accès par clé d'API. Ajouter à un accès un modèle dont le tarif est déjà dans la grille, par exemple parce qu'un autre accès le sert. Ne pas régénérer la passerelle. Laisser le projet continuer.
- **Attendu** : le modèle n'est pas candidat tant que la passerelle ne le sert pas.
- **Constaté** : s'il est le moins cher, il est choisi. Deux passes échouent, puis :
  - si les autres modèles sont au niveau 1, la session est **bloquée** ; la question ne parle jamais de la passerelle et conseille d'ajouter une clé ;
  - si d'autres ont un niveau plus élevé, la session repart après deux passes perdues ;
  - en planification, « Relancer » reprend chaque fois le même modèle.
- **Preuve** : essais sur de vrais workflows. Avec une vraie passerelle LiteLLM, la clé de passe est créée, puis chaque appel reçoit 400 « Invalid model name ».
- **Jugement** : l'avertissement affiché avant l'ajout ne suffit pas en attendant S-34. Un ajout ne doit pas pouvoir arrêter un projet qui marche.
- **Piste** : ne rendre candidat qu'un modèle réellement servi par la passerelle, et dire à l'écran « En attente de la passerelle ».

### D2 — Un modèle au niveau 1 ne reçoit pas « que les sessions les plus simples » (bloquant)

- **Étapes** : catalogue où tous les modèles sont au niveau 1, cas courant puisque l'évaluation n'existe pas encore. Ajouter un modèle moins cher, servi par la passerelle.
- **Attendu** : critère 1 de la fiche, « choisi seulement pour une session de complexité 1 », et texte de l'écran, « Cadence ne lui confiera que les sessions les plus simples ».
- **Constaté** : il est choisi pour la **planification** du projet et pour la **vérification finale**. Il l'est aussi pour une session de complexité 3 si le porteur a accepté un niveau inférieur pour tout le projet, avant même l'ajout du modèle. Sans cette acceptation, le développement de complexité 3 lui est bien refusé.
- **Preuve** : essais de choix sur la base et le catalogue réels de la PR.
- **Piste** : écarter un modèle ajouté et jamais mesuré de ces rôles tant qu'un autre candidat existe. Si le porteur préfère garder la règle de choix actuelle, corriger la fiche, l'ADR 0028 et les textes.

### D3 — Un modèle toujours servi est annoncé « retiré » (bloquant)

Trois cas reproduits avec les activités réelles :

| Cas | Constaté |
| --- | --- |
| Accès par clé qui utilise `grand-latest` ; ce nom passe de `grand-1` à `grand-2` et reste servi | « grand-1 : retiré par Mistral », marqué « utilisé », courriel urgent |
| Abonnement qui utilise `sonnet` ; ce nom passe à la version suivante | « plus annoncé », marqué « utilisé », courriel urgent |
| `grand` était listé, puis n'est plus publié que comme autre nom de `grand-2512` | `grand` est marqué retiré au catalogue : **il n'est plus jamais choisi** alors qu'il répond encore |

- **Attendu** : un nom utilisé et toujours publié, comme nom principal ou comme autre nom, n'est ni menacé ni retiré.
- **Cause probable** : `catalogue/veille.py:242-262` compte l'absence du nom principal sans regarder les autres noms de la nouvelle liste ; `activites_veille.py` (`noms_suivis`) attribue ensuite la menace d'après les anciens noms.
- **Gravité** : ce changement est la vie normale d'un nom « latest ». Le troisième cas peut arrêter un projet, à l'inverse de la règle « aucun modèle retiré à tort ».

### Défauts mineurs, à corriger dans la même passe

| # | Description et reproduction | Attendu | Obtenu |
| --- | --- | --- | --- |
| D4 | Ajouter un modèle sans tarif, puis lancer `cadence-passerelle configurer` | L'accès concerné est signalé, les autres sont configurés ; ou l'écran prévient | La commande échoue pour **tous** les accès et n'écrit rien. Ni l'écran ni la documentation ne le disent. La passerelle en service n'est pas touchée |
| D5 | Exclure `grand-latest`, puis recevoir `grand-2` qui porte aussi ce nom | Le modèle exclu n'est pas proposé sous un autre nom | `grand-2` est annoncé et ajoutable |
| D6 | Clé enregistrée, mais worker sans `CADENCE_COFFRE_CLE`, ou avec une autre valeur | « Le worker ne peut pas lire le coffre », avec le nom de la variable | « Aucune clé lisible par Cadence : enregistrez-la dans l'accès » : le porteur la ressaisit pour rien. Aucun projet bloqué, aucune valeur affichée |
| D7 | Fournisseur qui envoie sa réponse au compte-gouttes, sans fin | Lecture arrêtée au délai prévu, panne notée | Toujours en lecture après 45 s pour un délai de 30 s : il ne vaut qu'entre deux morceaux. Par lecture du code : arrêt à 4 minutes, trois essais, et l'écran garde l'ancien état. Les autres fournisseurs continuent |

## Points particuliers demandés

- **Modèle retiré, avec un autre candidat** : l'autre est pris. **Sans autre candidat** : question avec la raison, en planification, en recette et en vérification finale ; reprise réussie après ajout. Pendant une passe : elle se termine normalement.
- **Modèles exclus** : ajout, test et choix refusés sous le nom exclu ; voir D5 pour un autre nom.
- **Projet existant après la mise à jour** : la règle « sans tarif » n'arrête pas un projet qui fonctionnait, car la passerelle refusait déjà toute configuration sans tarif. Elle ne touche pas les abonnements Claude et Vibe, dont les modèles ne sont jamais marqués retirés. Établi par lecture du code et par la reprise réelle, `non vérifié` sur le poste.
- **Coffre absent** : aucun blocage, aucune valeur affichée ni journalisée ; message à corriger (D6).

## Réserves et suites proposées

| # | Gravité | Preuve | Proposition |
| --- | --- | --- | --- |
| R1 | mineure | Planification sans candidat : la question propose seulement « Relancer » ou « Abandonner » | Ajouter le remède « Ajouter un autre modèle à un accès », comme en recette |
| R2 | mineure | `openrouter/free`, qui choisit lui-même un modèle, reste proposé à l'ajout | L'écarter comme les autres routeurs |
| R3 | mineure | L'écran « Modèles de… » d'un abonnement parle de « La clé », et un modèle exclu renvoie à « Réglages » alors qu'on y est | Adapter ces deux textes |
| R4 | mineure, hors périmètre | `test_flux.py`, instable sous charge | Déjà connue ; à traiter au lot 3 |

## Non vérifié / hypothèses

- Liste réelle de Mistral : 401 depuis cet environnement.
- Modèles annoncés par un vrai abonnement Claude ou Vibe.
- Durée exacte de D7 au-delà de 45 s ; lecteur d'écran.

## Mise à jour du poste

**Garder la version actuelle de `main` sur le poste** : ne pas installer cette branche. La procédure de `docs/DEVELOPPEMENT.md` (« Mettre à jour et exploiter un poste ») est juste dans son déroulé et a été éprouvée depuis `aa0d2d9`. À compléter pendant la correction :

1. Avant de relancer, vérifier que le worker a `CADENCE_COFFRE_CLE`, avec la même valeur que l'API ; dire ce qui s'affiche sinon.
2. Après l'ajout d'un modèle à une clé d'API : relever d'abord son tarif dans la grille, **puis** lancer `cadence-passerelle configurer`, puis redémarrer la passerelle. Sans tarif, la commande échoue pour tous les accès (D4).
3. Ne pas ajouter de modèle à une clé pendant qu'un projet tourne tant que D1 n'est pas corrigé.

## Problèmes rencontrés

Aucun blocage. Les essais propres à cette recette sont restés hors du dépôt.

## Conclusion

Non fusionnable : D1, D2 et D3 touchent des critères bloquants. PR non fusionnée, aucun code modifié.

## Prochaine étape

Correction n° 1 sur la même branche, puis nouvelle recette par un autre agent :

> Récupère la branche de la PR #50 (`git fetch origin && git checkout session/32-veille-modeles && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/32-veille-modeles.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

---

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 2, après la correction n° 1 |
| PR | #50 |
| Commit recetté | `18047b5` |
| Date | 2026-12-28 |
| Environnement | `CLOUD`, Docker démarré dans la session |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, distinct des agents de développement et de correction : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

## État à la fin de la recette n° 2

D1 à D7 et R1 à R3 sont corrigés. J'ai rejoué D1 à D5, D7 et R2 avec mes propres essais ; D6, R1 et R3 par ceux du dépôt, relus. Aucun défaut bloquant. Cinq réserves mineures (V1 à V5).

## Défauts de la recette n° 1, rejoués

| Point | Résultat | Constaté |
| --- | --- | --- |
| D1, passerelle pas mise à jour | ✅ | Vraie LiteLLM. Modèle ajouté par l'API, vingt fois moins cher : écarté pour les quatre rôles, affiché en attente. Un projet de deux sessions va à son terme, sans passe perdue ni appel refusé |
| D1, passerelle mise à jour | ✅ | Le modèle prend la session simple, ses appels passent |
| D1, passerelle gelée, puis arrêtée | ✅ | Sa dernière réponse vaut encore ; choix rendu en 5 s, puis 0,1 s |
| D1, premier démarrage sans réponse | ✅ | Le modèle non servi est choisi une fois ; la passe échoue avant tout appel, avec la vraie raison. La suivante prend un modèle servi et les deux sessions sont fusionnées (V5) |
| D1, plus aucun modèle servi | ✅ | La question nomme le modèle et la passerelle, et conseille de la mettre à jour, pour une session, la planification et la vérification finale |
| D2, modèle éprouvé disponible | ✅ | Il garde la planification et la vérification finale, même moins bon marché. Si sa limite est atteinte, Cadence attend et le dit |
| D2, seul modèle à l'essai | ✅ | Question au porteur ; après son accord, plan proposé et vérification faite |
| D2, modèles déjà en service | ✅ | `claude-sonnet-5-5`, niveau 1, sans aucune session : tous ses rôles, avant et après l'ajout d'un autre modèle |
| D2, fin de l'essai | ✅ | Après une session réelle validée, le modèle reçoit la planification (voir V2) |
| Niveau inférieur accepté avant l'ajout, complexité 3 | ✅ | Refusé en développement, correction et recette ; l'ancien modèle continue. Seul restant, il fait l'objet d'une question |
| D3, trois cas | ✅ | Aucun retrait, aucun courriel, plusieurs jours de suite et deux changements de version |
| D3, vrai retrait ensuite | ✅ | Annoncé, courriel immédiat, plus choisi. Une version figée retirée l'est aussi, pendant que « latest » reste en service |
| D4 | ✅ | Vraie commande, trois accès : les modèles sans tarif sont nommés avec leur accès et laissés de côté, les autres sont configurés |
| D5 | ✅ | Ni annoncé, ni ajoutable, ni testable sous un autre nom |
| D6 | ✅ | Le message nomme `CADENCE_COFFRE_CLE`, clé absente ou différente |
| D7 | ✅ | Vrai serveur au compte-gouttes : arrêt au délai prévu, panne notée |
| R1, R3 | ✅ | Remèdes dans la question ; textes propres aux abonnements |
| R2 | ✅ | Vraie liste d'OpenRouter (496 modèles) : aucun routeur proposé |

## Mise à jour et reprise

- **Migrations 0016 et 0017** depuis 0015, avec des données : modèles, exclusions, taux et pause identiques avant et après ; `ajoute_le` vide partout. Retour arrière, puis remontée : conformes.
- **Reprise réelle** depuis `aa0d2d9` : les deux projets, dont celui en pause, vont à leur terme.
- **Aucun `workflow.patched` nécessaire : confirmé.** Les historiques du dépôt et les douze de cette reprise se rejouent sans écart. J'ai ajouté le cas le plus exposé : une planification et une vérification finale arrêtées « aucun modèle » sous `aa0d2d9`, puis relancées. Sans écart non plus. Les nouvelles options ne viennent que d'une réponse d'activité, absente des anciens historiques.
- **Essais existants modifiés** : relus, aucun affaiblissement. La mise de côté des accès dans `test_passerelle_configurer.py` est justifiée, et `test_tarif_manquant_code_1` vérifie toujours l'échec.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| `pytest tests/unitaires` (rejeu des historiques compris) | 2 074 réussis |
| `pytest tests/integration/pilotage` (deux parts, vraie LiteLLM comprise) | 172 + 147 réussis |
| `pytest tests/integration/api`, `controles`, `test_*.py` | 277 réussis |
| `pytest` bac à sable, moteur neutre, CLI d'abonnement (Docker réel) | 19 + 5 + 15 réussis |
| `pytest tests/bout_en_bout` | 12 réussis |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | conformes |
| `gitleaks` sur les commits de la PR | aucune fuite |
| Web : client d'API régénéré sans écart, lint, typage, build, `pnpm test` | conformes, 291 réussis |
| `pnpm test:e2e` | 202 réussis |
| `pnpm test:e2e:api` | 101 réussis |
| `pnpm test:e2e:bout-en-bout` | 3 réussis |
| `python -m aides.historiques_veille <ancien à aa0d2d9> <dossier>` | réussi |

Aucun essai de ces suites n'a échoué, aucun n'a été relancé. Les deux dernières suites Web n'avaient pas démarré la première fois, avant tout essai : Vite refuse deux serveurs dans le même dossier. Je les ai lancées depuis une autre copie. Suites locales sans mesure de couverture : la CI la mesure.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 21, 30 et lot 2 |
| Périmètre respecté | ✅ | ni `ROADMAP.md` ni `README.md` |
| CI verte, tests rejoués | ✅ | 8/8 sur `18047b5` |
| Aucun test désactivé ou affaibli | ✅ | lignes retirées relues une à une |
| Aucun secret, aucune donnée réelle, aucun détail d'infrastructure | ✅ | `gitleaks` et recherche manuelle |
| Éléments « non vérifié » listés | ✅ | |
| Journal et rapport de développement fidèles | ✅ | le rapport corrige son affirmation fausse de la passe 1 |
| `organisation_id`, `evenement` en ajout seul, `docs/DESIGN.md` | ✅ | |

## Checklist spécifique

| # | Critère | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Listes réelles, formats à la source | ✅ | OpenRouter relu en direct ; Mistral `non vérifié` (401 à la recette n° 1) |
| 2 | Nouveau modèle : une annonce, un clic, niveau 1, session simple seulement | ✅ | D1, D2 ci-dessus |
| 3 | Modèle retiré, obsolète, tarif modifié ou absent | ✅ | D3, D4 et essais du dépôt |
| 4 | Pannes : rien retiré à tort | ✅ | essais du dépôt, D7 |
| 5 | Modèles d'un accès modifiés sans toucher à la clé ni aux limites | ✅ | essais d'API et parcours Web |
| 6 | Abonnement : confirmé par la CLI, aucun appel facturé sans accord | ✅ | vraies CLI, faux fournisseurs |
| 7 | Aucune clé visible, organisations étanches | ✅ | essais du dépôt ; la correction n'ajoute aucune sortie de clé |
| 8 | Rejeu et reprise réelle | ✅ | ci-dessus |
| 9 | Suite et CI vertes, aucun test affaibli | ✅ | ci-dessus |
| 10 | Écrans 1 280 et 390 px, clair, sombre, clavier, axe-core | ✅ | parcours rejoués ; captures 2, 3, 5, 6 et 7 relues |

## Réserves

Toutes mineures ; aucune n'arrête un projet.

| # | Constaté | Attendu ou proposé |
| --- | --- | --- |
| V1 | Un modèle déclaré avec un **nouvel accès**, puis entré au catalogue par la commande `cadence-catalogue construire`, n'est pas à l'essai : au niveau 1 et moins cher, il reçoit aussitôt la planification et la vérification finale. Ce chemin existait avant cette session et demande une commande sur le serveur ; l'ajout en un clic n'est pas touché | Le mettre à l'essai si un modèle éprouvé existe déjà, ou le dire dans la documentation |
| V2 | « Première session validée » veut dire validée **dès sa première recette**. Refusée puis corrigée et fusionnée, la session ne met pas fin à l'essai. Règle prudente, texte imprécis | Préciser la documentation et l'ADR 0028 |
| V3 | Passerelle gelée (et non arrêtée) : « Agents et modèles » et « Modèles de… » s'ouvrent en 5 s, sans la mention « en attente » pendant ce temps. L'API ne garde pas la dernière réponse, contrairement au worker | Garder la dernière réponse côté API |
| V4 | Un modèle retiré après avoir changé de nom compte double : « 2 modèles que vous utilisez vont disparaître » pour `grand` et `grand-2512` | Une seule annonce par modèle |
| V5 | Worker démarré pendant que la passerelle est muette : une passe peut être perdue avant le bon choix. Assumé par l'auteur, cause affichée, projet non bloqué | Aucune action nécessaire ; S-34 change ce point |

## Non vérifié

- Liste réelle de Mistral ; modèles annoncés par un vrai abonnement Claude ou Vibe.
- Mise à jour sur le poste lui-même ; lecteur d'écran.

## Mise à jour du poste

Procédure relue dans `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste » : juste et complète. Sauvegarder la base d'abord, la procédure ne le rappelle pas.

1. Répondre aux alertes Sécurité, noter l'état des projets, sauvegarder PostgreSQL.
2. Mettre en pause, attendre la fin de la passe, arrêter interface, API et worker. Laisser PostgreSQL et Temporal démarrés. Jamais deux workers de versions différentes.
3. `git checkout main && git pull origin main` ; dans `backend/`, `uv sync --frozen` puis `make migrer` (révision finale 0017) ; dans `web/`, `pnpm install --frozen-lockfile`. Images de passe à reconstruire seulement depuis une version antérieure à la session 30.
4. Vérifier que le worker reçoit `CADENCE_COFFRE_CLE`, la même valeur que l'API, sans l'afficher.
5. Relancer API et worker avec le même fichier d'environnement, puis l'interface.
6. Relire l'état, contrôler « Protection de main », reprendre le projet.

Après l'ajout d'un modèle à une **clé d'API** : prix dans la grille, `cadence-passerelle configurer`, redémarrage de la passerelle entre deux passes, puis relance de l'API et du worker. D'ici là, le projet continue avec ses autres modèles. Rien de tout cela pour un abonnement.

Pas de retour à l'ancien code une fois un projet renouvelé ou archivé : corriger en avant.

## Conclusion

Fusionnable. V1 à V4 sont des suites proposées. Mes essais sont restés hors du dépôt, aucun code n'a été modifié.
