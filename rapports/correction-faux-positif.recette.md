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
