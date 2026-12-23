# Rapport de recette — Correction transverse : « Faux positif vérifié »

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-faux-positif.recette.md` |
| Type | Recette n° 1 |
| PR | #42 |
| Commit recetté | `a0b44a4` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | Prévu : `CLOUD`. Utilisé : le poste du porteur (WSL, Docker), avec une infrastructure isolée (voir « Écarts ») |
| Secrets utilisés | aucun |
| Agent de recette | Session distincte de celle du développement : oui |
| Durée approximative | 45 min |
| **Verdict** | `REFUSÉE` |

## État à la fin de la session

**Recette REFUSÉE**, pour un seul défaut bloquant (B1). Quand deux escalades d'une même session sont ouvertes, « Faux positif vérifié » répondu à l'ancienne alerte écarte aussi un secret que seule la nouvelle nommait. La session est alors fusionnée avec ce secret. Tout le reste de la checklist passe, et la correction demandée est petite.

## Commandes rejouées

```bash
git clone … && git checkout a0b44a4          # clone neuf
cd backend && uv sync --frozen && make infra-up && make migrer   # projet Compose et ports distincts
uv run ruff check && uv run ruff format --check && uv run lint-imports --no-cache   # propre
uv run mypy                                  # 294 fichiers, aucune erreur
uv run pytest --no-cov <lots en parallèle>   # détail ci-dessous
```

gitleaks 8.30.1, osv-scanner 2.7.1 et promtool 3.13.7 : les versions de la CI.

Résultat de la suite, découpée en lots lancés en parallèle :

| Lot | Réussis | Échecs |
| --- | --- | --- |
| Tests unitaires | 1 545 | 0 |
| Intégration : API, base, contrôles | 150 | 3 |
| Intégration : pilotage (hors LiteLLM) | 154 | 3 |
| Intégration : bac à sable, CLI d'abonnement, moteur neutre | 34 | 0 |
| Intégration : LiteLLM | 0 | 4 erreurs de démarrage |
| Bout en bout (pytest) | 6 | 3 |

La CI est verte (8/8) sur ce même commit, ces tests compris. Les échecs locaux viennent du poste, pas de la PR :

- API (3) : relancés seuls, ils passent 2 fois sur 3, sur la PR comme sur `main`.
- `test_une_autre_reponse_n_ecarte_pas_l_alerte`, ajouté par la PR : 1 échec, puis 12 réussites sur 12. Les trois contrôles y sont, mais dans le désordre : le journal est trié par UUID v7, donc par l'heure, et l'horloge de ce poste recule.
- `test_reprise.py` (2), `test_cloture.py` et `test_budget_epuise_puis_releve` : ils échouent aussi avec le code de `main` sur ce poste.
- `test_recette_refusee_puis_corrigee` : délai dépassé une fois, réussi à la relance.
- LiteLLM (4) : la passerelle ne finit pas de démarrer dans le délai du test ; même erreur avec le code de `main`.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #40 et #41 |
| Périmètre respecté | ✅ | contrôles, pilotage, ADR 0013, tests et documents de la session |
| CI verte, tests rejoués | ✅ | CI 8/8 sur `a0b44a4` ; suite rejouée en local, échecs du poste expliqués ci-dessus |
| Aucun test désactivé | ✅ | aucun `skip` ni `xfail` ; la seule ligne de test retirée est un import, élargi |
| Aucun secret | ✅ | job gitleaks vert, motifs cherchés à la main, historiques décodés |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | « Aucun » |
| Journal de `ROADMAP.md` complet ; la PR ne modifie ni `ROADMAP.md` ni `README.md` | ✅ | passe 1 consignée |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | sans objet | ni table ni écran |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Fusion après un seul « Faux positif vérifié », la ligne restant dans la PR | oui | ✅ | `test_faux_positif_verifie_ne_revient_pas_a_la_passe_suivante`, rejoué 12 fois sur 12 |
| 2 | Contournements | oui | ❌ | **B1**. Les autres essais sont conformes (voir ci-dessous) |
| 3 | Vulnérabilité critique écartée ; une autre, ou une autre version, alerte encore | oui | ✅ | osv-scanner réel, dans un projet piloté : pyyaml 5.3 écarté, puis pyyaml 5.1 alerte, puis pillow 8.0.0 alerte alors que pyyaml 5.3 reste écarté |
| 4 | Aucune valeur de secret dans le journal, les escalades ni les historiques | oui | ✅ | 25 jetons et 2 clés privées factices cherchés dans 12 historiques décodés, toutes les tables, les décisions et les courriels : aucun. Contre-épreuve : le lieu des alertes, lui, est bien trouvé |
| 5 | Rejeu d'historiques de `main` d'avant la PR, alerte en attente comprise | oui | ✅ | 22 historiques produits par `9487747` : aucun écart ; un historique altéré donne `NondeterminismError` |
| 6 | Suite, bout en bout et CI verts ; aucun test affaibli | oui | ✅ | CI 8/8 ; local : voir plus haut |

Essais du critère 2, avec le vrai gitleaks (le texte change, l'alerte doit revenir) :

- Alerte levée dans chaque cas : autre secret sur la même ligne, autre secret dans le même fichier, secret remplacé au même endroit, clé privée dont seul le milieu ou la dernière ligne change, valeur sur la ligne suivante, secret encodé en base64, fichiers de 90 à 605 ko, ligne de 150 000 caractères.
- La ligne rapportée est exacte dans 40 fichiers de 5 000 lignes sur 40.
- 25 secrets : 20 nommés et écartables, les 5 autres sont soumis à la passe suivante.
- Option de même texte proposée par un agent, puis choisie : rien n'est écarté, le même secret alerte à la passe suivante.

Reprise réelle : trois projets arrêtés sur une alerte par le code de `main`, puis repris par celui de la PR sur un vrai serveur Temporal, vont jusqu'à `FUSIONNEE`. L'alerte revient une fois de plus, comme l'annonce le rapport de développement.

## Défauts

| # | Gravité | Description |
| --- | --- | --- |
| B1 | **bloquant** | La réponse à une alerte écarte les alertes d'une **autre** escalade |

### B1 : une réponse écarte des alertes que son escalade ne nommait pas

**Cause.** `SessionWorkflow._recevoir` (`backend/src/cadence/pilotage/session.py:241`) ajoute `_alertes_soumises` aux alertes écartées dès qu'une décision retient « Faux positif vérifié ». Il ne vérifie pas que la décision répond à l'escalade qui a soumis ces alertes. Or une session peut avoir deux escalades ouvertes : un changement de spécification qui arrive pendant le passage à `BLOQUEE` donne « Transition interdite » et une seconde escalade, qui fait reprendre la session. Ce cas est décrit dans `domaine/etats/table.py`, `_sorties_communes`.

**Reproduction** (temps simulé, agent simulé, enregistrement de la transition ralenti de 1,5 s) :

1. La passe 1 pousse un secret dans `module_1.py` : l'alerte A1 s'ouvre et ne nomme que `module_1.py`.
2. Pendant l'enregistrement de cette transition, `ProjetWorkflow` reçoit `mettre_en_attente` pour la session : une escalade Technique s'ouvre à côté de A1.
3. Le porteur répond à l'escalade Technique : la session reprend, A1 reste ouverte.
4. La passe 2 pousse un autre secret dans `module_2.py` : l'alerte A2 nomme les deux fichiers.
5. Le porteur répond « Faux positif vérifié » à **A1**.

**Attendu.** Seule l'alerte de `module_1.py` peut être écartée ; `module_2.py` attend une réponse à A2. C'est la règle écrite dans le code (« Une réponse vaut pour l'escalade ouverte, jamais pour une alerte ultérieure ») et dans l'ADR 0013 § 8 (« seulement les alertes nommées par l'escalade »).

**Obtenu.** Les deux alertes sont écartées, la session finit `FUSIONNEE` avec le secret de `module_2.py`, et A2 passe `ANNULEE` sans réponse.

**Pourquoi c'est bloquant.** La fenêtre est étroite, mais le résultat est un secret fusionné sans décision du porteur, sur le contrôle que cette PR modifie. Sur `main`, la même suite d'événements n'écarte rien. Ce n'est pas un défaut de documentation ou de confort, seul cas où une réserve est permise (`docs/PROCESSUS.md` §4).

**Piste.** `DecisionConsignee` porte déjà `escalade_id` : retenir les alertes soumises par escalade, et n'écarter que celles de l'escalade répondue. Ajouter un test à deux escalades ouvertes.

## Réserves et suites proposées

- R1 (mineur, lisibilité) : dans la question, la liste des alertes déjà écartées s'intercale entre le nombre de secrets et leurs lieux : « 25 secret(s) détecté(s) dans le diff ; 1 alerte(s) écartée(s) […] : cle.txt:1 (private-key) (k.py:1 […]) ». Le porteur peut confondre ce qui est écarté et ce qui est à juger. Placer la mention à la fin.
- R2 (existant, hors PR) : quand une escalade Technique « Transition interdite » fait reprendre la session, l'alerte Sécurité restée ouverte n'est ni annulée ni signalée.

## Écarts par rapport au prompt de session

- Recette menée sur le poste du porteur et non en `CLOUD`. Les services et volumes du projet pilote, présents sur ce poste, n'ont pas été touchés : clone séparé, projet Compose et ports distincts, supprimés à la fin.
- Parcours Playwright et tests de l'interface non rejoués en local : la PR ne touche pas `web/`, et les trois jobs de CI qui les exécutent sont verts.

## Non vérifié / hypothèses

- B1 a été reproduit avec un enregistrement ralenti, pour ouvrir la fenêtre à coup sûr. Sa fréquence en conditions réelles n'est pas mesurée.

## Problèmes rencontrés

- L'horloge de ce poste recule de 0,7 à 1,7 s toutes les 20 s environ (mesuré), ce qui perturbe les tests qui dépendent de l'heure.

## Prochaine étape

Correction de B1 sur la même branche, par un autre agent :

> Récupère la branche de la PR #42 (`git fetch origin && git checkout session/correction-faux-positif && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/correction-faux-positif.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 2 |
| PR | #42 |
| Commit recetté | `3fcce3d` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker, PostgreSQL et Temporal du compose de développement) |
| Secrets utilisés | aucun ; variables `CADENCE_TEST_*` retirées de l'environnement des commandes |
| Agent de recette | Session distincte du développement et de la correction : oui |
| Durée approximative | 35 min |
| **Verdict** | `REFUSÉE` |

### État à la fin de la session

**B1 est corrigé** : dans les deux ordres de réponse, aucun secret non nommé par l'escalade répondue n'est écarté. La recette reste **REFUSÉE** pour deux défauts bloquants :

- **B2** : une session est fusionnée alors qu'une alerte Sécurité n'a jamais reçu de réponse (R2 de la recette n° 1). Le comportement existe déjà sur `main`, mais la consigne de cette recette le classe bloquant.
- **B3** : après « Faux positif vérifié », une réponse plus récente « Secret réel » sur la même alerte est ignorée ; le secret est fusionné. Ce défaut vient de la PR.

### Commandes rejouées

gitleaks 8.30.1, osv-scanner 2.7.1, promtool 3.13.7 et uv 0.13.13 : les versions de la CI, sommes de contrôle vérifiées pour les trois premiers.

| Commande (depuis `backend/`) | Résultat |
| --- | --- |
| `uv sync --frozen`, `make infra-up`, `make migrer` | réussis |
| `ruff check`, `ruff format --check`, `lint-imports`, `mypy` | propres (294 fichiers typés) |
| `pytest --ignore=tests/bout_en_bout` (suite complète) | 1 862 réussis, 0 échec, 32 erreurs de préparation : `docker build` refusé derrière le proxy de l'environnement (`docs/DEVELOPPEMENT.md`) |
| Bac à sable, CLI d'abonnement et moteur neutre, images construites selon la procédure documentée | 34 réussis sur 34 ; ils comprennent les 32 en erreur ci-dessus |
| `pytest tests/bout_en_bout` | 9 réussis sur 9 |
| CI de la PR sur `3fcce3d` | 8/8 verts |

Les essais propres à cette recette ont été faits hors dépôt, dans des copies de travail séparées de `3fcce3d` et de `9487747` (`main` d'avant la PR).

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #40 et #41 |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | voir ci-dessus |
| Aucun test désactivé | ✅ | aucun `skip` ni `xfail` ajouté |
| Aucun secret | ✅ | job gitleaks vert, motifs cherchés dans le diff |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | « Aucun » |
| Journal de `ROADMAP.md` complet ; la PR ne modifie ni `ROADMAP.md` ni `README.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | sans objet | ni table ni écran |
| Ne pas réinventer | ✅ | condensat de la bibliothèque standard ; raison de ne pas utiliser `.gitleaksignore` donnée dans l'ADR 0013 § 8 |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Fusion après un seul « Faux positif vérifié » | oui | ✅ | test de la PR dans la suite complète, et essai « ligne décalée » |
| 2 | Contournements | oui | ❌ | **B2** et **B3** ; les autres essais sont conformes, sauf **M1** (mineur) |
| 3 | Vulnérabilités | oui | ✅ | osv-scanner réel : pyyaml 5.3 écarté ; pyyaml 5.1 alerte ; pillow 8.0.0 ajouté alerte, pyyaml 5.3 restant écarté |
| 4 | Aucune valeur de secret | oui | ✅ | jetons factices cherchés dans 31 historiques décodés produits par la PR : aucun, alors que le lieu des alertes est trouvé dans 21. Journal et escalades : test existant, plus la recette n° 1 (code inchangé depuis) |
| 5 | Rejeu d'historiques de `main` | oui | ✅ | 31 historiques produits par `9487747` (alerte en attente, deux escalades ouvertes, deux alertes ouvertes, session terminée, cas simple) et les 26 du dépôt : aucun écart. Contre-épreuve : un historique altéré est refusé |
| 6 | Suite, bout en bout et CI ; aucun test affaibli | oui | ✅ | voir « Commandes rejouées » |

#### B1 : deux escalades ouvertes

A1 nomme le premier secret ; une autre réponse fait reprendre la session ; A2 nomme les deux. Chaque ligne est essayée avec deux fichiers différents, puis dans le même fichier, sauf la dernière (fichiers différents).

| Réponses | Obtenu | Conforme |
| --- | --- | --- |
| A1 « Faux positif » d'abord | nouvelle alerte A3 sur le seul second secret ; A2 reste ouverte | ✅ |
| puis A2 « Faux positif », tardive | les deux sont écartés : A2 les nommait tous les deux | ✅ |
| A2 « Secret réel », puis A1 « Faux positif » | le second secret alerte encore | ✅ |
| A2 « Faux positif » d'abord | fusion ; A1 finit `ANNULEE`, son secret était nommé par A2 | ✅ pour B1 |
| A1 « Faux positif » pendant la passe 2, qui ajoute un secret | l'alerte suivante nomme les deux, puis le second seul | ✅ |

#### Portée d'un écart

| Même secret… | Nouvelle alerte |
| --- | --- |
| déplacé ou copié dans un autre fichier | oui |
| ligne modifiée (commentaire, indentation, autre secret à côté), remplacé | oui |
| clé privée : milieu ou dernière ligne changés ; secret ajouté en base64 | oui |
| même ligne et même fichier dans une autre session | oui |
| décalé dans son fichier | non, exigé par la session (« même si la ligne s'est déplacée ») |
| ligne identique **copiée** une seconde fois dans le même fichier | **non** : M1 |

25 secrets : 20 nommés et écartables, les 5 autres sont soumis ensuite.

### Défauts

| # | Gravité | Description |
| --- | --- | --- |
| B2 | **bloquant** | Une session est fusionnée avec une alerte Sécurité sans réponse |
| B3 | **bloquant** | « Secret réel » ne revient pas sur un « Faux positif vérifié » antérieur : le secret est fusionné |
| M1 | mineur | Une copie identique dans le même fichier ne lève pas de nouvelle alerte |

#### B2 : fusion avec une alerte sans réponse

**Reproduction** (reproduit par le signal `blocage`, et par `ProjetWorkflow.mettre_en_attente` avec l'enregistrement de la transition ralenti de 1,5 s) :

1. La passe 1 pousse un secret dans `a.py` : l'alerte A1 s'ouvre.
2. Un changement de spécification arrive pendant le passage à `BLOQUEE` : une escalade Technique s'ouvre à côté.
3. Le porteur répond à l'escalade Technique ; la session reprend.
4. La passe 2 retire la ligne : les contrôles passent, la recette valide.

**Attendu.** Pas de fusion tant que A1 attend une réponse. L'alerte dit elle-même : « La PR ne peut pas avancer tant que ce n'est pas traité », et la spécification § 2.6 : « Une décision n'est jamais déduite du silence […] reste ouverte ».

**Obtenu.** Session `FUSIONNEE`, A1 `ANNULEE` sans réponse. Même résultat pour une seconde alerte A2 dont le secret est retiré après une réponse à A1.

**Portée.** Les contrôles relisent tout le diff à chaque passe de développement : le secret sans réponse n'est pas dans `main`. Mais il reste dans l'historique de la branche, et le porteur n'a jamais dit s'il fallait le révoquer. `9487747` se comporte de la même façon.

**Piste.** Ne pas fusionner tant qu'une escalade Sécurité de la session est ouverte, et le signaler ; ou ne pas reprendre la session sur une autre réponse tant que l'alerte est ouverte. Tout changement de commande de workflow demande une version (`workflow.patched`) et un rejeu. Prévoir le cas où une alerte plus récente, déjà répondue, nommait les mêmes secrets.

#### B3 : « Secret réel » sans effet sur une alerte déjà écartée

**Reproduction :**

1. A1 nomme `a.py` ; une autre réponse fait reprendre la session ; la passe 2 ajoute un secret dans `b.py` ; A2 nomme `a.py` et `b.py`.
2. Le porteur répond « Faux positif vérifié » à A1, puis « Secret réel » à A2.
3. L'agent retire le secret de `b.py`, pas celui de `a.py`.

**Attendu.** La dernière réponse du porteur sur `a.py` est « Secret réel » : l'alerte revient tant que la ligne est là.

**Obtenu.** Session `FUSIONNEE`, le secret de `a.py` est dans `main`.

**Cause.** `SessionWorkflow._recevoir` retire les alertes de A2 de `_alertes_soumises`, mais ne les retire pas de `_alertes_ecartees`. Sur `9487747`, rien n'est jamais écarté : le secret alerterait encore.

**Piste.** Toute autre réponse à une alerte Sécurité retire de `_alertes_ecartees` les alertes que son escalade nommait. Ajouter un test.

#### M1 : copie identique dans le même fichier

L'empreinte porte sur la règle, le fichier et le texte, sans compter les occurrences. La même ligne copiée une seconde fois dans le fichier est donc écartée aussi. Les deux lieux sont nommés dans le résultat du contrôle, et il s'agit de la même valeur que celle que le porteur a jugée. Piste : écarter au plus autant d'occurrences que l'escalade en nommait, ou assumer ce choix dans l'ADR 0013 § 8.

### `test_escalade_budget_suspend_les_lancements`

**La PR n'y est pour rien** : l'échec se reproduit avec le code de `main`.

| Essai | PR | `main` |
| --- | --- | --- |
| Suite complète | réussi | non rejouée |
| Test seul, en boucle, suite complète en parallèle | 12/12 | 12/12 |
| Test seul, processeur partagé avec deux boucles actives | 4/4 | 4/4 |
| Fichier `test_escalades.py`, six boucles et le bout en bout en parallèle | 10/12 | 11/12 |

Les trois échecs sont au même endroit : attente de la fin du projet, 60 s dépassées (ligne 425).

**Où ça bloque.** L'historique d'un échec montre que la réponse arrive à 12 h de temps simulé, 2 ms avant l'expiration de la minuterie de garde du projet. Le test saute 12 h et cette minuterie est de 6 h : la seconde tombe au même instant. La tâche de workflow est alors « démarrée » et ne finit jamais.

**Cause probable** : une course du serveur de test à temps accéléré, pas du code de Cadence. Contrôle : avec un saut de 11 h, 0 échec sur 180 ; avec 12 h, 1 sur 180. L'écart est trop faible pour le prouver. Suite proposée, hors PR : sauter une durée qui ne tombe pas sur un multiple de 6 h.

### Réserves et suites proposées

- Test de budget : voir ci-dessus.
- R1 de la recette n° 1 : corrigée, les alertes déjà écartées sont nommées à la fin.

### Écarts par rapport au prompt de session

- Suite complète non rejouée sur `main` pour le test de budget ; la comparaison porte sur le test et son fichier.
- Parcours Playwright et tests de l'interface non rejoués en local : la PR ne touche pas `web/` et les trois jobs de CI sont verts.

### Non vérifié / hypothèses

- Fréquence réelle de B2 et B3 : il faut deux escalades ouvertes, fenêtre étroite déjà décrite pour B1.
- Défaut du serveur de test Temporal : hypothèse, non confirmée à la source.

### Prochaine étape

Correction de B2 et B3 (et M1 ou sa justification) sur la même branche, par un autre agent :

> Récupère la branche de la PR #42 (`git fetch origin && git checkout session/correction-faux-positif && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après la recette n° 2 de `rapports/correction-faux-positif.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

## Recette n° 3

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 3 |
| PR | #42 |
| Commit recetté | `aec7ad3` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker, PostgreSQL et Temporal du compose de développement) |
| Secrets utilisés | aucun ; variables `CADENCE_TEST_*` retirées de l'environnement des commandes |
| Agent de recette | Session distincte du développement et des corrections : oui |
| Durée approximative | 40 min |
| **Verdict** | `REFUSÉE` |

### État à la fin de la session

B2, B3 et M1, tels que décrits par la recette n° 2, sont corrigés, et le test de budget est stable. La recette reste **REFUSÉE** pour deux défauts nouveaux, tous deux reproduits et absents de `main` :

- **B4 (bloquant)** : une session démarrée avec le code de `main` peut rester figée pour toujours après la mise à jour. Ni la réponse du porteur ni l'abandon n'ont plus d'effet.
- **B5 (majeur)** : un secret déclaré « Secret réel » arrive sur `main` si la même valeur avait été écartée ailleurs sur une ligne écrite autrement.

### Commandes rejouées

gitleaks 8.30.1, osv-scanner 2.7.1, promtool 3.13.7 (sommes de contrôle vérifiées) et uv 0.13.13 : les versions de la CI. Copies de travail séparées pour `aec7ad3` et `main`.

| Commande (depuis `backend/`) | Résultat |
| --- | --- |
| `uv sync --frozen`, `make infra-up`, `make migrer` | réussis |
| `ruff check`, `ruff format --check`, `lint-imports`, `mypy` | propres (296 fichiers typés) |
| `pytest tests/unitaires` | 1 560 réussis |
| `pytest tests/integration/pilotage` | 167 réussis |
| `pytest` API, contrôles et base | 152 réussis, 1 échec : `test_transition_recue_en_moins_d_une_seconde`, test de délai, avec trois autres lots en parallèle ; relancé seul, 3 réussites sur 3 |
| `pytest` bac à sable, CLI d'abonnement, moteur neutre | 34 réussis (les 10 essais des CLI relancés une fois leur image construite selon `docs/DEVELOPPEMENT.md`) |
| `pytest tests/bout_en_bout` | 9 réussis |
| CI de la PR sur `aec7ad3` | 8/8 verts |

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #40 et #41 |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | voir ci-dessus |
| Aucun test désactivé | ✅ | aucun `skip` ni `xfail` ajouté |
| Aucun secret | ✅ | gitleaks sur les 6 commits ; historiques d'essai décodés : aucun jeton |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` complet ; la PR ne modifie ni `ROADMAP.md` ni `README.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | sans objet | ni table ni écran |
| Ne pas réinventer | ✅ | règles propres au métier ; attentes et versions portées par Temporal |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Fusion après un seul « Faux positif vérifié » | oui | ✅ | test de la PR |
| 2 | Contournements | oui | ❌ | **B5** ; M1 et les autres essais de portée conformes |
| 3 | Vulnérabilités | oui | ✅ | tests de la PR et osv-scanner réel dans la suite ; essais de la recette n° 2 non refaits (règle inchangée) |
| 4 | Aucune valeur de secret | oui | ✅ | test existant (journal, escalades, courriels) et historiques du dépôt décodés |
| 5 | Rejeu d'historiques de `main`, alerte en attente comprise | oui | ❌ | **B4** |
| 6 | Suite, bout en bout et CI ; aucun test affaibli | oui | ✅ | voir « Commandes rejouées » et « Essai modifié » |

### Défauts

| # | Gravité | Description |
| --- | --- | --- |
| B4 | **bloquant** | Une session de `main` en attente de fusion signalée, alerte ouverte, ne se rejoue pas : elle est figée |
| B5 | **majeur** | « Secret réel » ne vaut pas pour la même valeur écrite sur une ligne différente : le secret est fusionné |

#### B4 : session figée après la mise à jour

**Reproduction** (vrai serveur Temporal, worker de `main` arrêté puis remplacé par celui de la PR) :

1. Avec le code de `main`, la passe 1 pousse un secret : l'alerte A1 s'ouvre. Une autre réponse fait reprendre la session et la ligne est retirée.
2. La recette valide, mais la CI passe au rouge : la session attend en `A_FUSIONNER`. L'attente dépasse `delai_alerte_fusion` (1 h par défaut) : elle est signalée au porteur, puis les conditions sont relues au moins une fois.
3. Le worker de la PR prend la suite. La CI repasse au vert et le porteur répond « Secret réel » à A1.

**Attendu.** La session est fusionnée. C'est ce qu'on obtient si le worker de `main` reprend la même situation.

**Obtenu.** `Nondeterminism error: No command scheduled for event … TimerStarted`, à chaque tentative. La session reste `A_FUSIONNER`, l'escalade est `REPONDUE` et rien n'indique la panne au porteur. Un abandon envoyé ensuite est sans effet. Revenir au code de `main` débloque la session (abandon alors appliqué).

**Cause.** Dans `SessionWorkflow._traiter`, le rappel de fusion n'est plus lancé quand `_attente_signalee` est vrai et qu'une alerte est sans réponse. Une minuterie est une commande : l'ancien code l'avait lancée. Cette condition n'est pas sous `workflow.patched`, contrairement à ce qu'annoncent le rapport de développement et l'ADR 0013 § 8.

**Pourquoi les essais ne l'ont pas vu.** `session_01_fusion_en_attente.json` s'arrête à la première lecture des conditions, avant le signalement.

**Portée.** Il faut une alerte sans réponse et une fusion retenue plus d'une heure par une autre cause, au moment de la mise à jour. C'est rare, mais un projet réel tourne avec le code de `main`, et la session n'a alors plus d'issue.

**Historiques rejoués.** 18 historiques neufs de `main` (9 sessions et leurs projets) : 16 sans écart. Les deux écarts sont ceux de ce cas, y compris quand la réponse a été donnée avant la mise à jour.

**Piste.** Ne supprimer la minuterie que sous `workflow.patched`, demandé quand la règle change la suite et numéroté par occurrence comme les autres ; ou toujours la lancer. Ajouter un historique pris après le signalement et une relecture.

#### B5 : la même valeur, sur une ligne différente

**Reproduction** (vrai gitleaks, agent simulé, une seule alerte ouverte à la fois) :

1. La passe 1 pousse `JETON = "<jeton factice>"` dans `a.py`. Le porteur répond « Faux positif vérifié ».
2. La passe 2 ajoute la **même valeur** dans `b.py`, sous un autre nom de variable, ou simplement indentée. Une alerte nomme `b.py`. Le porteur répond « Secret réel ».
3. L'agent retire la ligne de `b.py`.

| Ligne de `b.py` | Obtenu | Conforme |
| --- | --- | --- |
| identique à celle de `a.py` | session bloquée, `a.py` alerte de nouveau | ✅ |
| même ligne, indentée | session `FUSIONNEE`, le jeton de `a.py` est sur `main` | ❌ |
| autre nom de variable, même jeton | session `FUSIONNEE`, le jeton de `a.py` est sur `main` | ❌ |

**Attendu.** « Secret réel » l'emporte pour le même secret et ses copies ; aucun secret déclaré réel n'arrive sur `main`.

**Cause.** L'objet d'une alerte est le condensat du texte de la **ligne**, pas de la valeur. Deux lignes différentes qui portent le même secret sont deux objets sans lien.

**Pourquoi c'est majeur.** Le résultat est celui de B3, sans course ni double escalade. La question posée à l'étape 2 cite `a.py` comme déjà écarté, sans dire qu'il s'agit de la même valeur : le porteur ne peut pas le savoir. L'ADR 0013 § 8 promet l'effet sur « le secret et ses copies dans tous les fichiers » et ne cite pas cette limite. Sur `main`, `a.py` alerterait encore.

**Piste.** Rapprocher les alertes par la valeur trouvée : condensat à clé de la valeur, calculé là où gitleaks est lancé, sans jamais l'écrire en clair. À défaut, « Secret réel » peut annuler tous les écarts de secrets de la session : le porteur les juge de nouveau, sachant ce qu'il vient de confirmer. Garder l'identité par ligne pour l'écart lui-même. Ajouter un test avec deux lignes différentes.

### Points d'attention demandés

| Point | Constat |
| --- | --- |
| B3, deux ordres, réponse tardive | ✅ pour une ligne identique (tests de la PR, code relu) ; ❌ pour une ligne différente : **B5** |
| B2, alerte sans réponse | ✅ ouverte, visible, fusion retenue, cause écrite dans l'escalade d'attente. Répondre à cette escalade-là ne débloque pas la fusion, l'alerte reste ouverte. Abandon : session `ABANDONNEE`, alerte close avec son motif |
| Aucune session bloquée sans issue | ✅ pour une session démarrée avec la PR ; ❌ à la mise à jour : **B4** |
| M1 | ✅ copie au-dessous, au-dessus, dans un autre fichier : alerte ; ligne décalée de 30 lignes : pas d'alerte |
| Reprise réelle, session bloquée sur l'alerte | ✅ l'alerte revient une fois, comme annoncé, puis la session est fusionnée |

**Essai modifié.** `test_une_autre_reponse_n_ecarte_pas_l_alerte` répondait « Secret réel » puis « Faux positif vérifié » et attendait la fusion : B3 l'interdit. La nouvelle version vérifie la même question répétée, l'option retirée et une fusion seulement après le retrait de la ligne. Rien d'autre n'est affaibli.

**Limites de l'ADR 0013 § 8.**

| Limite | Avis |
| --- | --- |
| Copie identique restante après suppression de l'original écarté | Acceptable et claire : même texte, même fichier, une seule occurrence comme lors du jugement |
| « Secret réel » choisi par erreur ne s'annule pas | Acceptable : va dans le sens de la prudence |
| Réponse reçue pendant l'appel de fusion | Acceptable, mais incomplète : voir R1 |
| Alerte de l'ancien code qui revient une fois | Acceptable, constatée |

### `test_escalade_budget_suspend_les_lancements`

150 exécutions, 6 processus en parallèle sur 4 cœurs, avec le bout en bout et d'autres essais en même temps : **150 réussites, 0 échec**. Seul le saut de temps simulé passe de 12 h à 15 h ; assertions et délais sont inchangés.

### Réserves (non bloquantes)

- R1 : l'activité de fusion est relancée sans limite de durée (`RELANCES`). Si GitHub est indisponible, la fenêtre où « Secret réel » arrive trop tard peut durer autant que la panne, et rien ne dit au porteur que sa réponse n'a pas été appliquée. Lu dans le code, non reproduit. Le dire dans l'ADR et, si possible, dans le journal.
- R2 : « Faux positif vérifié » répondu pendant une passe déjà lancée n'atteint pas ses contrôles : la même question est reposée une fois. Lu dans le code et prévu par un test de la PR. À écrire dans l'ADR.

### Écarts par rapport au prompt de session

- Parcours Playwright et tests de l'interface non rejoués en local : la PR ne touche pas `web/` et les jobs de CI sont verts.
- Pour produire les historiques de `main`, l'agent simulé de la PR (`adaptateurs/simule.py`, comportement `SECRET_RETIRE`) a été posé sur la copie de `main`. Aucun code de workflow n'a été changé.

### Non vérifié / hypothèses

- B4 n'a pas été cherché sur le projet réel du porteur.

### Prochaine étape

Tant que la PR n'est pas corrigée, garder le code de `main` sur le poste du porteur. Correction de B4 et B5 sur la même branche, par un autre agent :

> Récupère la branche de la PR #42 (`git fetch origin && git checkout session/correction-faux-positif && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après la recette n° 3 de `rapports/correction-faux-positif.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

## Recette n° 4

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 4 |
| PR | #42 |
| Commit recetté | `1807e9d` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker, PostgreSQL et Temporal du compose de développement) |
| Secrets utilisés | aucun ; variables `CADENCE_*` retirées de l'environnement des commandes |
| Agent de recette | Session distincte du développement et des corrections : oui |
| Durée approximative | 20 min |
| **Verdict** | `REFUSÉE` |

### État à la fin de la session

**B4 est corrigé**, sans réserve. **B5 est corrigé pour les secrets d'une seule ligne**, pas pour les clés privées :

- **B6 (majeur)** : une clé privée déclarée « Secret réel » arrive sur `main` si la même clé, **indentée autrement**, avait été écartée ailleurs. C'est le résultat de B5, limité aux secrets de plusieurs lignes.

C'est le seul défaut qui motive le refus. La correction attendue est courte. R1 est à traiter dans la même passe.

### Commandes rejouées

gitleaks 8.30.1, osv-scanner 2.7.1, promtool 3.13.7 (sommes de contrôle vérifiées) et uv 0.13.13 : les versions de la CI.

| Commande (depuis `backend/`) | Résultat |
| --- | --- |
| `uv sync --frozen`, `make infra-up`, `make migrer` | réussis |
| `ruff check`, `ruff format --check`, `lint-imports`, `mypy` | propres (296 fichiers typés) |
| `pytest tests/unitaires` | 1 565 réussis |
| `pytest tests/integration/pilotage tests/integration/controles` | 175 réussis |
| `pytest tests/integration/api` | 87 réussis ; un premier passage, lancé pendant d'autres essais sur la même base, avait eu 1 échec (`test_remplacer_tester_et_revoquer_une_cle`), non reproduit |
| `pytest tests/integration/test_*.py` | 61 réussis |
| `pytest tests/bout_en_bout` | 9 réussis |
| CI de la PR sur `1807e9d` | 8/8 verts |

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #40 et #41 |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | voir ci-dessus |
| Aucun test désactivé | ✅ | aucun `skip` ni `xfail` ajouté |
| Aucun secret | ✅ | gitleaks sur les 8 commits ; historiques d'essai décodés |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` complet ; la PR ne modifie ni `ROADMAP.md` ni `README.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | sans objet | ni table ni écran |
| Ne pas réinventer | ✅ | `hmac` de la bibliothèque standard ; versions, attentes et reprises portées par Temporal |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Fusion après un seul « Faux positif vérifié » | oui | ✅ | test de la PR |
| 2 | Contournements | oui | ❌ | **B6** ; portée d'un écart conforme (voir plus bas) |
| 3 | Vulnérabilités | oui | ✅ | tests de la PR et osv-scanner réel dans la suite ; règle inchangée depuis la recette n° 2 |
| 4 | Aucune valeur de secret | oui | ✅ | 260 historiques décodés, base entière et courriels : aucune valeur ; le lieu, lui, est trouvé dans 106 historiques |
| 5 | Rejeu d'historiques de `main` | oui | ✅ | 117 historiques neufs, aucun écart |
| 6 | Suite, bout en bout et CI ; aucun test affaibli | oui | ✅ | voir « Commandes rejouées » et « Essai modifié » |

### B4 : reprise réelle de sessions de `main`

Vrai serveur Temporal, deux processus : le worker de `main` (`9487747`) est arrêté, celui de la PR prend la suite. « Signalée » : l'attente de fusion a dépassé son délai d'alerte et les conditions ont été relues au moins trois fois. Les délais (1 h, 5 min) sont raccourcis à quelques secondes.

| Situation à l'arrêt du worker de `main` | Ensuite, avec la PR | Obtenu |
| --- | --- | --- |
| Signalée, alerte ouverte | CI verte, puis « Secret réel » | retenue sans réponse, puis `FUSIONNEE` |
| idem | CI verte, puis « Faux positif vérifié » | retenue sans réponse, puis `FUSIONNEE` |
| idem | réponse, CI encore rouge, puis verte sans signal | relectures reprises, `FUSIONNEE` |
| idem | CI verte puis abandon ; abandon direct | `ABANDONNEE`, alerte close (2 cas) |
| idem | réponse ou abandon envoyés pendant l'absence de worker | `FUSIONNEE` ; `ABANDONNEE` |
| Signalée, réponse déjà donnée (les deux options) | CI verte | `FUSIONNEE` (2 cas) |
| Signalée, réponse déjà donnée | abandon | `ABANDONNEE` |
| Attente non signalée, alerte ouverte | CI verte, puis réponse | retenue, puis `FUSIONNEE` |
| Attente signalée, sans alerte | CI verte | `FUSIONNEE` |
| Bloquée sur l'alerte | « Faux positif », ou « Faux positif » puis « Secret réel » | alerte reposée une fois, puis `FUSIONNEE` (2 cas) |

**Commandes de workflow**, relues par rapport à `main` : `passe.py` n'ajoute qu'un argument. Dans `session.py`, chaque commande ajoutée ou retirée est sous `workflow.patched` (fusion retenue, réponse tardive, rappel retiré, clôture motivée, réponse trop tardive). Le retour en correction n'est pas protégé, mais il exige une alerte écartée, que l'ancien code ne produit pas. `EscaladeWorkflow` n'est pas modifié.

**Relances 24 h et 72 h** : avec des délais raccourcis de la même façon dans les deux processus, la relance n° 1 part du worker de `main` et la n° 2 de celui de la PR, une seule fois chacune.

### B5 et B6 : même valeur, écrite autrement

Une seule alerte ouverte à la fois. Le premier fichier est déclaré « Faux positif vérifié », le second « Secret réel », et l'agent ne retire que le second ; puis l'ordre inverse. Vrai gitleaks, session menée par Temporal.

| Même valeur… | Faux positif puis réel | Réel puis faux positif |
| --- | --- | --- |
| jeton : ligne indentée ; autre variable et commentaire | ✅ alerte de nouveau | ✅ |
| secret générique : `.env` puis YAML | ✅ | ✅ |
| clé privée identique, dans un autre fichier | ✅ | ✅ |
| clé privée nue, puis indentée dans un YAML | ❌ **fusionnée** | ❌ le second fichier est écarté |
| clé privée indentée dans un YAML, puis nue | ❌ **fusionnée** | ❌ le second fichier est écarté |

Neuf écritures d'un jeton et huit d'un secret générique (JSON, URL, `.env`, CRLF, commentaire…) donnent toutes la même valeur.

#### B6 : reproduction

1. La passe 1 pousse une clé privée factice dans `module_1.py`. Le porteur répond « Faux positif vérifié ».
2. La passe 2 ajoute la **même clé** dans un bloc YAML, donc indentée. L'alerte ne nomme que ce second fichier. Le porteur répond « Secret réel ».
3. L'agent retire la clé du second fichier.

**Attendu.** « Secret réel » annule tout écart de la même valeur, « dans tous les fichiers et quelle que soit la ligne » (ADR 0013 § 8) : le premier fichier alerte de nouveau.

**Obtenu.** Session `FUSIONNEE`, la clé déclarée réelle est sur `main` dans le premier fichier.

**Cause.** Pour la règle `private-key`, le champ `Secret` de gitleaks contient toutes les lignes, avec leur indentation et leurs fins de ligne. `fuites_du_rapport` (`controles/outils.py`) en calcule l'empreinte telle quelle.

**Pourquoi c'est majeur.** Même résultat que B5, sur la catégorie de secret la plus sensible, et l'indentation est la forme normale d'une clé dans un YAML. La limite n'est pas dans l'ADR, qui ne cite que les valeurs encodées ou coupées. Sur `main`, rien n'est écarté : la clé alerterait encore. Le cas est plus rare que B5 : il faut deux réponses différentes pour la même clé.

**Piste.** Retirer les blancs (espaces, tabulations, `\r`, `\n`) de la valeur avant de calculer son empreinte ; l'emplacement garde le texte exact. Traiter au même endroit les `\n` littéraux d'une clé dans une chaîne JSON, qui donnent aussi une autre valeur, ou écrire cette limite dans l'ADR. Ajouter un essai avec le vrai gitleaks : clé nue, indentée, CRLF.

### Portée de « Faux positif vérifié »

Toujours écartée : la ligne décalée de 30 lignes. Nouvelle alerte : copie au-dessus ou au-dessous, autre fichier, ligne indentée, commentaire ajouté, autre variable, autre valeur, valeur répétée sur la même ligne. Conforme.

### Retrait de `--redact`

| Cas | Valeur visible (exception, trace, échec Temporal, journaux) | Dossier temporaire |
| --- | --- | --- |
| gitleaks réussit | non | effacé |
| échec (code 1), valeur écrite sur les deux sorties | non | effacé |
| rapport tronqué au milieu | non (`JSONDecodeError`, position seulement) | effacé |
| rapport absent | non | sans rapport |
| délai dépassé | non | effacé, processus tué |
| annulation | non | effacé, rien ne réapparaît ensuite |

Le dossier est en `0700` et le rapport en `0644` à l'intérieur : lisible du seul compte du worker. Après un arrêt brutal (`SIGKILL`), le dossier peut rester, comme sur `main`, où les lignes analysées y étaient déjà en clair.

### Clé des empreintes

- **Séparation d'usage** : préfixe propre à cet usage, et ce HMAC est le seul usage de cette clé en dehors de la signature des jetons de l'App. La clé n'apparaît pas dans la représentation de `ParametresControles`.
- **Clé changée** : une alerte écartée est reposée et la fusion attend. Une exception étroite : R1.
- **Clé absente** : clé tirée au hasard au démarrage du worker, la question est reposée après un redémarrage. Sans clé du tout, aucune empreinte : jamais écartable.

### Réserves et suites proposées

- **R1 (à corriger avec B6)** : « Secret réel » répondu à une alerte **sans empreinte** (levée par `main`) ou calculée avec une ancienne clé n'annule pas un « Faux positif vérifié » donné à une alerte plus récente pour la même ligne. Reproduit : session de `main` bloquée sur A1 ; mise à jour ; un changement de spécification fait reprendre la session sans réponse à A1 ; A2 est déclarée fausse ; la fusion attend bien A1 ; « Secret réel » sur A1 déclenche alors la fusion, le secret est sur `main`. Il faut une alerte ouverte au moment de la mise à jour, une autre escalade et deux réponses contraires : seul, ce cas n'aurait pas motivé un refus. Piste : « Secret réel » sur une alerte sans empreinte connue du dernier contrôle annule tous les écarts de secrets de la session.
- **R2 (mineur)** : `securite.reponse_trop_tardive` est aussi écrit quand la réponse arrive pendant la lecture des conditions de fusion. Elle est pourtant prise en compte avant la fusion : le journal dit le contraire de ce qui s'est passé.
- **R3 (mineur, antérieur à la PR)** : à l'annulation de l'activité, gitleaks n'est pas arrêté et finit seul, sans rien laisser.

**Essai modifié.** `test_gitleaks_arguments_imposes_et_fuites_lues` n'exige plus `--redact` et vérifie que la valeur ne sort pas du module : justifié.

**Limites de l'ADR 0013 § 8** : exactes, sauf B6 et R1, qui n'y sont pas.

### Écarts par rapport au prompt de session

- Suites du bac à sable, des CLI d'abonnement et du moteur neutre non rejouées en local : la PR n'y touche pas, elles sont vertes en CI et l'étaient en recette n° 3.
- Parcours Playwright et tests de l'interface non rejoués en local : la PR ne touche pas `web/`, jobs de CI verts.

### Non vérifié / hypothèses

- Reprise après un vrai délai d'une heure, et relances à 24 h et 72 h réelles : durées raccourcies.

### Prochaine étape

Garder le code de `main` sur le poste du porteur. Correction de B6 et R1 sur la même branche, par un autre agent :

> Récupère la branche de la PR #42 (`git fetch origin && git checkout session/correction-faux-positif && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après la recette n° 4 de `rapports/correction-faux-positif.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

## Recette n° 5

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 5, ciblée sur la différence `444cd98..94c0b38` |
| PR | #42 |
| Commit recetté | `94c0b38` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker, PostgreSQL et Temporal du compose de développement) |
| Secrets utilisés | aucun ; variables `CADENCE_*` retirées de l'environnement des commandes |
| Agent de recette | Même session que la recette n° 4 ; elle n'a ni développé ni corrigé |
| Durée approximative | 20 min |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la session

B6 et R1 sont corrigés, reproduits en échec sur `1807e9d` et conformes sur `94c0b38`. Aucune régression sur B1 à B5 ni M1. Les réserves sont des limites écrites dans l'ADR 0013 § 8 et deux textes à préciser.

### Commandes rejouées

| Commande (depuis `backend/`) | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `lint-imports`, `mypy` | propres (297 fichiers typés) |
| `pytest tests/unitaires` | 1 577 réussis, dont les 32 historiques |
| `pytest` pilotage et contrôles, en trois lots | 183 réussis (28, 80 et 75) |
| `pytest tests/bout_en_bout` | 9 réussis |
| gitleaks 8.30.1 sur les commits de la PR | aucune fuite |
| CI de la PR sur `94c0b38` | 8/8 verts |

Checklist commune : inchangée depuis la recette n° 4, conforme. Aucun essai retiré ni affaibli : la différence n'en ajoute que de nouveaux. La PR ne modifie ni `ROADMAP.md` ni `README.md`.

### B6 : même clé privée, présentée autrement

Vrai gitleaks, clé privée factice tirée à chaque essai.

| Vérification | Résultat |
| --- | --- |
| Nue, indentée (2 formes), CRLF, JSON, JSON échappé deux fois, `.env` (`\n` et `\r\n`), chaîne à triples guillemets | une seule valeur |
| Autre clé ; même clé avec un seul caractère changé | autre valeur, jamais écartée |
| Même fichier : clé réindentée, passée en CRLF | nouvelle alerte : « Faux positif » reste limité au texte exact |
| Même fichier : clé seulement décalée | toujours écartée, exigé par la session |

De bout en bout, dans les deux ordres de réponse : nue et YAML, YAML et nue, JSON et nue, CRLF et `.env`, plus les jetons et secrets génériques de la recette n° 4, soit 16 sessions. Après « Secret réel », l'autre fichier alerte de nouveau à chaque fois et « Faux positif vérifié » n'est plus proposé. Aucune fusion avec la valeur.

Le retrait des blancs ne peut pas faire écarter un autre secret : l'écart porte sur l'emplacement, calculé sur le texte exact. Deux valeurs confondues par ce retrait ne feraient qu'étendre un « Secret réel ».

### R1 : « Secret réel » sur une alerte sans empreinte

Session bloquée par le worker de `main`, reprise par celui de la PR, vrai serveur Temporal.

| Ordre | Obtenu |
| --- | --- |
| « Faux positif » sur l'alerte récente, puis « Secret réel » sur l'ancienne | la PR repart en correction ; tant que la ligne est là, l'alerte revient ; fusion une fois la ligne retirée |
| « Secret réel » sur l'ancienne, puis « Faux positif » sur la récente | l'alerte revient ; fusion une fois la ligne retirée |

**Issue pour le porteur** : retirer la ligne ou abandonner. L'escalade dit pourquoi l'option n'est plus proposée et nomme le fichier. Elle est claire, sauf après une escalade de plus de 20 alertes (réserve R1 ci-dessous).

### Non-régression

- **Workflows** : la différence ne touche dans `session.py` que le texte d'une escalade. Aucune commande ajoutée, retirée ou déplacée.
- **Reprises réelles** : les 14 situations de la recette n° 4, refaites, finissent de la même façon ; avec les deux de R1, 16 sur 16.
- **Rejeu** : 127 historiques neufs de `main`, aucun écart.
- **Valeurs** : 307 historiques décodés, base entière et courriels, aucune valeur de secret.
- **Portée de « Faux positif vérifié »** (B1, M1) : neuf cas de la recette n° 4, mêmes résultats.

### Limites de l'ADR 0013 § 8

| Limite | Avis |
| --- | --- |
| Clé de l'App changée pendant qu'une alerte est ouverte | acceptable : geste rare du porteur, et la question est reposée ; il faut en plus deux réponses contraires pour qu'un secret passe |
| Valeur encodée, découpée, concaténée ou commentée ligne à ligne | acceptable : chaque forme lève sa propre alerte ; seul le lien entre elles manque |
| Escalade de plus de 20 alertes | acceptable : l'effet est trop prudent, jamais trop permissif |
| `securite.reponse_trop_tardive` parfois écrit à tort | acceptable : la réponse est bien appliquée, seul le journal est inexact |

Aucune fusion silencieuse reproduite dans un usage ordinaire.

### Réserves et suites proposées

- **R1 (mineur)** : après « Secret réel » à une escalade de plus de 20 alertes, l'explication parle à tort d'une alerte « antérieure à une mise à jour de Cadence ». Lu dans le code. Suite : un texte propre à ce cas, ou ne pas étendre l'effet aux alertes que la passe suivante nommera de toute façon.
- **R2 (mineur)** : ne pas écrire `securite.reponse_trop_tardive` pour une réponse déjà prise en compte.
- **R3 (mineur, antérieur à la PR)** : gitleaks n'est pas arrêté quand l'activité est annulée.
- **R4 (documentation)** : rappeler dans la procédure de renouvellement de la clé de l'App « Orchestrateur » de répondre d'abord aux alertes Sécurité ouvertes.
- Suites déjà proposées : compléter RG-04 dans la spécification ; libellés des nouveaux événements dans le journal de l'interface.

### Écarts par rapport au prompt de session

- Suites API, base, bac à sable, CLI d'abonnement, moteur neutre et interface non rejouées en local : la différence n'y touche pas, elles sont vertes en CI (les deux premières l'étaient aussi en local à la recette n° 4).

### Non vérifié / hypothèses

- Durées réelles (1 h, 24 h, 72 h) : raccourcies dans les reprises.

### Prochaine étape

Fusion de la PR. **Au porteur** : le poste peut être mis à jour avec `main` ; une alerte Sécurité ouverte à ce moment-là sera reposée une fois.
