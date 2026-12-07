# Rapport de recette — [S-07] Escalades, décisions et notifications par courriel

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/07-escalades.recette.md` |
| Type | Recette n° 1 |
| PR | #12 (remplace #11) |
| Commit recetté | `350ca42` (dernier commit de la PR) |
| Date | 2026-12-07 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| Agent de recette | Session distincte de celle du développement : oui |
| Durée approximative | 1 h |
| **Verdict** | `REFUSÉE` |

### État à la fin de la session

Recette **REFUSÉE** pour un seul défaut bloquant (B1) : une valeur de secret présente dans la question d'une escalade est écrite **en clair dans le nom du fichier de décision**, commité sur `main` du dépôt produit, puis reprise dans le journal `evenement` et dans le prompt des passes suivantes. Tout le reste est conforme et solide.

### Commandes rejouées

Depuis la branche `session/07-escalades-v2` à jour (`350ca42`), environnement propre (base, Temporal et Mailpit neufs) :

```bash
dockerd &                                    # démon Docker lancé à la main
cd backend
uv sync --frozen                             # uv 0.13.13 (version exigée par pyproject)
make infra-up && make migrer                 # PostgreSQL, Temporal, Mailpit sains ; alembic current = 0003 (head)
uv run ruff check                            # All checks passed
uv run ruff format --check                   # 154 files already formatted
uv run mypy                                  # Success: no issues found in 93 source files
uv run lint-imports --no-cache               # 1 kept, 0 broken
uv run pytest                                # 539 passed en 199 s, couverture 98,76 % (pilotage ≥ 94 %)
```

Plus un essai de recette écrit pour l'occasion (hors dépôt, deux tests, verts) : scénario complet avec envoi SMTP réel vers Mailpit et relecture par son API, essais négatifs, et escalade Sécurité dont la question contient des secrets factices.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-06 fusionnée (#8). |
| Périmètre respecté | ✅ | Pas de réponse par issue, Slack ni écran ; la PR ne touche ni `ROADMAP.md` ni le bloc d'état du `README.md`. |
| CI verte, tests rejoués | ✅ | 6/6 jobs verts sur `350ca42` ; 539 tests rejoués localement. |
| Aucun test désactivé | ✅ | Seuls `test_scenarios.py`, `test_projet_jouet.py` et deux tests de migration sont adaptés (nouveau signal `reponse_humaine`, révision 0003), sans suppression d'assertion de fond. |
| Aucun secret | ✅ | `gitleaks` vert ; recherche manuelle `KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `BEGIN PRIVATE` : uniquement des valeurs factices de test et des motifs de masquage. Voir toutefois le défaut B1 (fuite possible **en production**, pas de secret dans le dépôt Cadence). |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Adresses `exemple.test`, projet jouet. |
| Éléments « non vérifié » listés | ✅ | PR et ADR 0008 : `NOT_FOUND` sur workflow terminé, `zoneinfo` restreint, `REQUEST_CANCEL`, `starttls`/`tls`. |
| Journal de `ROADMAP.md` complet | ✅ | Passe 1 (développement, PR #11 fermée puis #12) présente et fidèle au rapport. |
| Aucun détail sensible d'infrastructure | ✅ | Seulement `127.0.0.1` et ports de développement du compose. |
| `organisation_id` / `evenement` en ajout seul | ✅ | Aucune nouvelle table (migration 0003 : deux colonnes facultatives sur `escalade`) ; `evenement` toujours en ajout seul (test existant vert). |
| « Ne pas réinventer » | ✅ | Relances, attente sans limite et récapitulatif par minuteries Temporal (`wait_condition` avec délai, `workflow.sleep`) ; réponse par *update* Temporal avec validateur ; SMTP par la bibliothèque standard, gabarits Jinja2. Seul code maison : le masquage, justifié dans l'ADR 0008 § 8 (argument recevable). Aucune file, boucle de relance ni table d'état écrite à la main. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Scénario complet : blocage → escalade → relances → réponse → reprise | oui | ✅ | Essai de recette : passe 1 `BLOQUEE` → session `BLOQUEE`, escalade `DECISION_PRODUIT` ouverte ; 1 courriel à 23 h (récapitulatif de 8 h), 2 à 25 h (relance 1), 3 après 72 h (relance 2) ; **13 jours** plus tard escalade toujours `OUVERTE`, session `BLOQUEE`, aucune passe lancée, aucun autre courriel. Réponse « B » + commentaire → `decision.consignee`, puis `BLOQUEE → PRETE`, passe 2, recette, `FUSIONNEE`. |
| 2 | Courriels lus dans Mailpit : clairs, en français, lien direct | oui | ✅ | 3 courriels relus par l'API Mailpit : sujets « [Cadence · Projet jouet] Récapitulatif du 08/12/2026 : 1 question pour vous », « Relance n° 1 : … », « Relance n° 2 : … » ; corps en français, contexte, question, options, recommandation, ce qui est bloqué, échéance en heure de Paris, lien `…/escalades/{id}`, « C'est la dernière relance … rien n'est décidé à votre place ». `Message-ID` déterministe, `Content-Language: fr`. Escalade Sécurité : courriel **immédiat**, valeurs de secret masquées dans le sujet et le corps. |
| 3 | Contenu du fichier de décision | oui | ❌ | Contenu conforme (format ADR : date, statut, catégorie, session, escalade, contexte, question, options, recommandation, décision, conséquences ; valeurs masquées). **Mais le chemin du fichier contient la question non masquée** : défaut B1. |
| 4 | Critères d'acceptation de `sessions/07-escalades.md` vérifiés | oui | ✅ | Voir le tableau ci-dessous. |

#### Critères d'acceptation de la session

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Relance à 24 h puis 72 h, l'escalade reste ouverte (temps simulé) | ✅ | `test_relances_a_24_puis_72_heures_puis_reste_ouverte` vert ; essai de recette à 23 h / 25 h / 73 h / 13 jours. |
| Une réponse débloque la session et produit le fichier de décision avant la reprise | ✅ | Journal du faux dépôt : `commit-main decisions/…` (séquence 2) avant le commit de la passe 2 (séquence 3) ; journal `evenement` : `decision.consignee` avant `session.transition BLOQUEE → PRETE`. Décision réinjectée : prompt des passes 2 et 3 contient « Décisions du porteur à appliquer (RG-11) » et `fichiers_prioritaires` le fichier. |
| Sécurité et Budget immédiats, les autres dans le récapitulatif | ✅ | `test_securite_et_budget_immediats_les_autres_regroupes` vert ; essai : Décision produit partie dans le récapitulatif du lendemain 8 h, Sécurité immédiate. |
| Aucun courriel ne contient de valeur de secret | ✅ | Tests des gabarits verts ; essai : jeton `ghp_…`, mot de passe de configuration, `NOM_SECRET=valeur` et mot de passe d'URL masqués dans le sujet et le corps. |
| CI verte, rapport poussé, aucun secret | ✅ | CI 6/6 ; `rapports/07-escalades.md` présent. |

### Essais négatifs

| Essai | Résultat | Message obtenu |
| --- | --- | --- |
| Option inexistante (`Z`) | ✅ refus explicite, rien d'écrit | « L'option « Z » n'existe pas : choisissez parmi A, B. » |
| Réponse vide (espaces) | ✅ refus explicite | « Réponse vide : choisissez une option ou écrivez votre réponse. » |
| Seconde réponse (workflow encore actif puis terminé) | ✅ refusée, sans effet | « Cette escalade n'attend plus de réponse : déjà répondue, annulée ou inconnue. » ; un seul fichier de décision, une seule `decision.consignee`. |

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| B1 | **bloquant** | Le nom du fichier de décision est calculé à partir de la question **brute** : `activites_escalade.ecrire_decision` appelle `chemin_decision(jour, e.question, …)` sans `masquer`. Une valeur de secret citée par l'agent dans sa question (cas que les tests de la PR prévoient eux-mêmes) part en clair dans un chemin commité sur `main` du dépôt produit — historique Git, donc irréversible — et se propage dans `DecisionConsignee.fichier` : ligne `decision`, événements `decision.consignee` et `session.transition`, prompt et `fichiers_prioritaires` des passes suivantes (envoyés au fournisseur d'IA). Contredit l'ADR 0008 § 8 (« avant tout envoi ou écriture ») et la spécification § 2.8. | `uv run python -c "from datetime import date; from cadence.domaine.escalades import chemin_decision; print(chemin_decision(date(2026,12,7), 'Le mot de passe valeur-secrete-factice-de-recette a fuité ?'))"` ; même constat de bout en bout avec un jeton `ghp_Ab1…` dans la question d'une escalade Sécurité (chemin `decisions/2026-12-07-le-jeton-ghp-ab1ab1…-a-fuite-le.md`). | Chemin calculé sur la question masquée (avec les valeurs de la configuration), ex. `decisions/2026-12-07-le-mot-de-passe-valeur-masquee-a-fuite.md`, et un test qui le prouve. | `decisions/2026-12-07-le-mot-de-passe-valeur-secrete-factice-de-recette-a-fuite.md` |

### Réserves et suites proposées

- **R1 (non bloquant, coordination)** : la migration `0003_escalade_contexte` porte le même numéro de révision que `0003_prompt_de_passe` de la PR #9 (S-18, en recette). La seconde PR fusionnée devra renuméroter sa migration (`0004`, `down_revision` ajusté) pour éviter deux têtes Alembic.
- **R2 (mineur)** : la question brute est aussi stockée dans `escalade.question` et l'événement `escalade.creee` ; c'est la base interne, mais il serait cohérent de masquer avant d'écrire en base également (défense en profondeur, à arbitrer par le porteur).
- Suites de la PR reprises telles quelles (API 09, écran 12, issue 14, budgets 08, gabarit 18, `continue_as_new` du récapitulatif, liste blanche d'auteurs).

### Problèmes rencontrés

- Clone de travail ancien : `main` locale réalignée sur `origin/main` avant d'ouvrir la passe.
- `uv` 0.11 installé dans l'image alors que le projet exige `>=0.13.13,<0.14` : `uv` 0.13.13 installé par `pip`.

### Conclusion

Non fusionnable en l'état : un seul défaut bloquant, B1, simple à corriger (masquer la question avant `chemin_decision`, plus un test). Le reste — workflows Temporal, relances, récapitulatif, validateur de réponse, consignation avant reprise, courriels — est conforme et a été vérifié de bout en bout.

### Prochaine étape

Session de correction n° 1 sur `session/07-escalades-v2` :

> Récupère la branche de la PR #12 (`git fetch origin && git checkout session/07-escalades-v2 && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/07-escalades.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/07-escalades.recette.md` |
| Type | Recette n° 2 (recette de la correction n° 1) |
| PR | #12 |
| Commit recetté | `b7887f1` (dernier commit de la PR ; dernier commit de code : `ed4c248`) |
| Date | 2026-12-07 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main, infrastructure recréée à neuf, volumes supprimés) |
| Secrets utilisés | aucun |
| Agent de recette | N'a ni développé ni corrigé cette session : oui |
| **Verdict** | `VALIDÉE` |

### État à la fin de la session

Recette **VALIDÉE** : B1 est levé sur chaque sortie, chaque nouveau test échoue bien sans la correction, et rien n'a régressé.

### Ce qui a été vérifié

- **Lecture de la correction** (`ed4c248`) : un point unique, `ActivitesEscalade._masquer`, appelé sur toutes les sorties d'une escalade :
  - les colonnes de `escalade` (question, contexte, ce qui est bloqué, options, recommandation, réponse) ;
  - les événements `escalade.creee`, `decision.consignee` et `escalade.annulee` ;
  - le texte de la décision et le **nom** du fichier de décision.
  - `FichierDecision.texte` transporte le texte masqué : c'est lui que reçoivent `consigner_decision`, la `DecisionConsignee` envoyée à la session, puis le prompt.
  - L'ADR 0008 § 8 est complété en conséquence. Aucun mécanisme nouveau, aucun test modifié ni supprimé : un fichier de tests ajouté.
- **Les nouveaux tests échouent bien sans la correction** : j'ai remis le code de `ed4c248~1` (`activites_escalade.py`, `escalade.py`, `types.py`) en gardant les nouveaux tests. Résultat : 4 échecs sur 7 (`test_nom_du_fichier_de_decision_sans_secret`, `test_base_sans_secret`, `test_journal_sans_secret`, `test_decision_et_prompt_de_la_passe_suivante_sans_secret`). Les 3 autres portent sur des sorties déjà masquées en passe 1 (courriels, contenu du fichier). Avec la correction : 7 sur 7.
- **Mon essai de bout en bout** (hors dépôt), rejoué : une escalade Sécurité dont la question et le contexte contiennent un jeton `ghp_…`, le mot de passe SMTP de la configuration et un mot de passe d'URL. Le jeton n'apparaît nulle part, ni tel quel ni sous sa forme réduite du nom de fichier (`ghp-ab1…`), et le mot de passe non plus. Sorties contrôlées : sujet et corps du courriel (Mailpit), contenu et **chemin** du fichier (`decisions/2026-12-07-le-jeton-valeur-masquee-a-fuite-le-mot-de-passe-valeur.md`), `DecisionConsignee`, colonnes `escalade`, ligne `decision`, événements.
- **Aucune régression.** Mon scénario complet de la recette n° 1 a été rejoué à l'identique :
  - récapitulatif puis relances à 24 h et 72 h ;
  - escalade toujours ouverte au bout de 13 jours, sans passe lancée ;
  - refus explicites (option inexistante, réponse vide, seconde réponse) ;
  - décision consignée avant `BLOQUEE → PRETE` et réinjectée dans le prompt, puis `FUSIONNEE`.

### Commandes rejouées

```bash
cd backend
make infra-up && make migrer                  # infrastructure neuve
uv run ruff check && uv run ruff format --check && uv run mypy && uv run lint-imports --no-cache   # verts
uv run pytest                                 # 546 passed (539 + 7), couverture 98,74 %
uv run pytest tests/integration/pilotage/test_escalades_masquage.py --no-cov   # 7 passed ; 4 failed sans la correction
```

### Checklist commune (points changés depuis la recette n° 1)

| Point | Résultat | Commentaire |
| --- | --- | --- |
| CI verte, tests rejoués | ✅ | 6/6 jobs verts sur `b7887f1` ; 546 tests rejoués localement. |
| Aucun test désactivé | ✅ | Diff `4e8e83f..b7887f1` : uniquement des ajouts côté tests. |
| Aucun secret | ✅ | `gitleaks` vert ; valeurs factices seulement. |
| Périmètre | ✅ | Correction limitée à B1 ; ni `ROADMAP.md` ni `README.md` modifiés. |
| Journal | ✅ | Passe 2 (correction n° 1) consignée sur `main`, fidèle au rapport. |
| Fusionnable | ✅ | `mergeable_state: clean` ; `git merge-tree` sans conflit avec `main`. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Scénario complet | oui | ✅ | Essai rejoué, identique à la recette n° 1. |
| 2 | Courriels Mailpit | oui | ✅ | 3 courriels du scénario et courriel Sécurité relus, masqués. |
| 3 | Fichier de décision | oui | ✅ | Contenu **et chemin** sans valeur de secret (B1 levé). |
| 4 | Critères d'acceptation | oui | ✅ | Inchangés depuis la recette n° 1, toujours atteints. |

### Réserves et suites proposées

- R1 (recette n° 1) : la migration `0003` et l'ADR `0008` de cette PR gardent leur numéro, puisqu'elle est fusionnée la première (décision du pilote). S-18 (#9) et S-15 (#10) devront renuméroter les leurs.
- R2 (recette n° 1) levée : la question est désormais masquée en base.
- Hors périmètre, à noter : les arguments des workflows et activités (historique Temporal) contiennent encore la question brute. C'est un stockage interne, comme la base ; on pourra masquer dès la création de l'escalade si le porteur le souhaite.

### Conclusion

Fusionnable : tous les critères bloquants passent, la CI est verte et la PR n'a pas de conflit avec `main`.
