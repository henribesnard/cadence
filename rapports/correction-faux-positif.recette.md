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
