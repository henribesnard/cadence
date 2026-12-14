# Rapport de recette — [S-21] Catalogue des modèles et sélection automatique

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/21-selection-modeles.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-14 |
| Agent | Claude Code (session distincte du développement) |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/21-selection-modeles` |
| PR | #25 |
| Commit recetté | `337964d` (dernier commit de la PR au moment de la recette) |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `REFUSÉE` |

### État à la fin de la session

Recette **REFUSÉE** : un défaut bloquant (D1). Quand un même modèle est déclaré par deux accès, un quota épuisé n'est pas appliqué au bon accès. La réserve R2 de S-20 n'est donc traitée qu'en partie, alors que la PR la déclare traitée.

### Commandes rejouées

```bash
# Outils (comme en CI) : uv 0.13.15 ; gitleaks 8.30.1 et osv-scanner 2.7.1,
# sommes SHA-256 de .github/workflows/ci.yml vérifiées (sha256sum --check --strict : OK)
cd backend
uv sync --frozen
make infra-up && make migrer                       # PostgreSQL, Temporal, Mailpit : sains
uv run pytest tests/unitaires --no-cov             # 1172 réussis
uv run pytest tests/integration/pilotage/test_selection.py \
              tests/integration/pilotage/test_catalogue_commande.py --no-cov   # 5 réussis
uv run pytest tests/integration --no-cov -k "not litellm"   # voir « Suite d'intégration » ci-dessous
gitleaks git --redact --log-opts="origin/main..HEAD" .      # no leaks found
# Essais de recette (scripts hors dépôt, code pur du domaine) : voir D1 et la checklist n° 2
```

CI de la PR sur `337964d` : 7/7 jobs verts (pytest, intégration, web, web-api, gitleaks, ruff, mypy). Fusion à blanc avec `origin/main` : sans conflit.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 19 (#19) et 20 (#23) `✅ Fusionnée` |
| Périmètre respecté | ✅ | 31 fichiers, tous dans le périmètre (règle, catalogue, pilotage, API, ADR 0018, rapport) ; ni `ROADMAP.md` ni `README.md` |
| CI verte, tests rejoués | ✅ | CI 7/7 ; tests rejoués localement (ci-dessus) |
| Aucun test désactivé | ✅ | Aucun `skip`/`xfail` ajouté, aucun test supprimé |
| Aucun secret | ✅ | gitleaks sans fuite ; recherche manuelle des motifs `KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `BEGIN PRIVATE` dans le diff : rien |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | H03, tarifs en euros, réponses réelles des API de liste, écart dû à R1 de S-17, seuils |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | Passe 1 de développement consignée ; recette n° 1 ouverte |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | sans objet | Aucune nouvelle table (table `agent` existante) ; aucun écran (affichage de `choix_modele` reporté en suite) |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer les tests de la règle de choix | oui | ✅ | `tests/unitaires/domaine/test_selection.py` (29 cas) et `tests/integration/pilotage/test_selection.py` (3) réussis |
| 2 | Lire trois justifications de choix : compréhensibles par le porteur | oui | ✅ | Trois choix calculés par `choisir_modele` (développement en complexité 2 ; recette après développement par un autre modèle ; correction après recette refusée, complexité rehaussée 2 → 3). Chaque texte dit le modèle retenu, son adaptateur et son fournisseur, la complexité (et sa hausse), le niveau, le coût attendu, l'accès consommé et les modèles écartés avec leur motif. Lisible sans connaître le code. Défaut de forme mineur : « le plus bas des 1 candidat(s) » (R-2) |
| 3 | Chaque critère d'acceptation vérifié, preuve à l'appui | oui | ✅ | Voir le tableau suivant |

#### Critères d'acceptation de `sessions/21-selection-modeles.md`

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Tests de la règle : complexité, exclusion, modèle imposé, budget épuisé, recette différente du développement, aucun candidat | ✅ | Tests unitaires `test_complexite_*`, `test_un_modele_exclu_*`, `test_le_modele_impose_*`, `test_quota_epuise_*`, `test_plafond_atteint_*`, `test_budget_du_projet_epuise_*`, `test_la_recette_prend_un_autre_modele_*`, `test_catalogue_vide`, `test_un_seul_modele_disponible_pour_la_recette_escalade` : rejoués, réussis |
| Un modèle jamais évalué n'obtient que des sessions de complexité 1 | ✅ | `test_un_modele_jamais_evalue_n_obtient_que_la_complexite_1` (paramétré 1 à 3), réussi ; `ModeleCatalogue.niveau` vaut 1 sans niveau mesuré |
| Si H03 : évaluation réelle d'au moins deux modèles | sans objet | H03 non levé (noté `non vérifié` dans la PR) |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI 7/7 ; `rapports/21-selection-modeles.md` présent ; gitleaks propre |

#### Essai négatif

Un seul modèle et une recette à lancer : `choisir_modele` rend `AucunCandidat` (« aucun modèle distinct de ceux qui ont développé la session pour la recette (RG-02) »). L'escalade propose « Ajouter une clé d'API ou un abonnement (autre fournisseur de préférence) » ou « Laisser la session bloquée ». Le test d'intégration `test_un_seul_modele_pour_la_recette_escalade_puis_reprise` (vrai Temporal, vraie base) montre la session `BLOQUEE`, aucune recette par le même modèle, puis la reprise avec un second modèle. ✅

#### Vérifications demandées par le pilote

**Champs des API de liste des modèles, vérifiés à la source.**

- **OpenRouter** : vrai appel à `GET https://openrouter.ai/api/v1/models` (sans clé, réponse 200, 469 modèles). La réponse est un objet `data` ; chaque modèle porte `id`, `context_length` (entier pour les 469), `supported_parameters` (413 contiennent `tools`) et `expiration_date`. Tous les champs lus par `lire_openrouter` existent bien. Écart mineur : la docstring dit l'authentification « exigée par le schéma publié », alors que la liste répond sans clé. C'est sans effet, puisque le code envoie quand même la clé (R-3).
- **Mistral** : le vrai appel à `GET https://api.mistral.ai/v1/models` a été refusé (401, la clé fournie par l'environnement est refusée par Mistral). Les champs ont donc été vérifiés dans la documentation officielle (`docs.mistral.ai/api/endpoint/models`) :
  - le schéma est un objet `{object: "list", data: [...]}`, mais l'exemple montre un tableau nu ; les deux formes sont acceptées, comme le dit la PR ;
  - `id` et `capabilities` sont requis ;
  - `max_context_length` et `deprecation` sont présents ; `archived` n'existe que sur les modèles affinés ;
  - `capabilities.completion_chat` et `capabilities.function_calling` sont des booléens.

  Conforme à `lire_mistral`. La réponse réelle de Mistral reste `non vérifié`, comme la PR l'indique.
- Les prix d'OpenRouter, en dollars, ne sont jamais repris : vérifié dans le code et par `test_lire_openrouter_ne_reprend_pas_les_prix_en_dollars`.

**Réserve R2 de S-20 (un quota épuisé s'applique toujours).**

- *Cas traités.* Un modèle rattaché à aucun accès est bien écarté (`SANS_ACCES`), ce qui supprime le cas d'origine de R2 (`acces: null`). Un quota épuisé sur l'unique accès d'un modèle écarte ce modèle (`QUOTA_EPUISE`) et bascule sur un autre accès s'il en existe un. Sinon, la règle est rejouée sans le budget : la session garde un modèle prévu, et la garde RG-07 du projet retient la passe. Le test d'intégration S-20 `test_quota_epuise_signale_par_la_cli_bloque_l_acces_jusqu_a_la_reprise` le confirme : aucune passe pendant l'attente, reprise ensuite.
- *Cas non traité.* Quand un même modèle est déclaré par deux accès, le quota épuisé n'est plus appliqué au bon accès : c'est le défaut D1 ci-dessous.

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | L'accès d'un modèle se déduit de son **seul nom** (`acces_du_modele(nom)`, premier accès qui contient ce nom). Or le catalogue crée exprès une entrée par adaptateur et par type d'accès : la contrainte d'unicité de `agent` porte sur (organisation, adaptateur, fournisseur, modèle, type d'accès). Un même modèle Mistral peut donc être déclaré à la fois par un abonnement Vibe et par une clé Studio. C'est justement le cas de la bascule que propose l'escalade de quota de S-20. Dans ce cas, (a) la sélection rattache les deux entrées au même accès, celui qui vient en premier ; (b) l'évènement `acces.quota_epuise` est rattaché par `_acces_de_l_agent` (`pilotage/activites.py`) au premier accès que renvoie la base, qui contient ce nom, sans ordre garanti ; (c) le coût de la passe est rattaché de la même façon. Le quota épuisé ne s'applique donc pas toujours à l'accès qui l'a subi, contrairement à ce qu'annonce la PR pour R2. | Accès `studio` (clé API, Mistral, modèles `{devstral-2}`) et `vibe-abo` (abonnement, Mistral, `{devstral-2}`) ; catalogue `devstral-2`/`vibe` et `devstral-2`/`moteur_neutre` ; enveloppe `QUOTA_EPUISE` sur `vibe-abo` ; `choisir_modele` pour un développement. | La passe part sur `devstral-2` par le moteur neutre avec l'accès `studio`. L'entrée Vibe est écartée (`QUOTA_EPUISE`). | Accès `studio` listé en premier : **Vibe est retenu** (`adaptateur=vibe acces=studio`), donc relancé sur un abonnement épuisé, et le coût ou le quota suivant est imputé à `studio`. Accès `vibe-abo` listé en premier : **aucun candidat** (« budget ou quota épuisé »), la bascule sur `studio` ne se fait pas et la session attend la reprise. |

Piste de correction (à l'appréciation de la session de correction) :

- rattacher chaque entrée du catalogue à son accès, par le type d'accès et le fournisseur, au lieu de passer par le seul nom ;
- reprendre l'accès retenu par la sélection (`ChoixModele.acces`) pour imputer le coût et le quota de la passe ;
- ajouter un test unitaire et un test d'intégration avec le même modèle déclaré par deux accès.

### Réserves et suites proposées (mineures, non bloquantes)

- **R-1** : `SessionWorkflow._lancer` lance la passe même quand le choix revient avec `en_attente_budget` (règle rejouée sans le budget). En pratique, la garde RG-07 du projet a déjà retenu le créneau. Il reste une fenêtre étroite : un quota épuisé entre la lecture du budget par le projet et le choix au lancement. Il suffirait de ne pas lancer, ou de ne pas transformer le créneau en lancement, quand `en_attente_budget` est vrai.
- **R-2** : texte « le plus bas des 1 candidat(s) » ; préférer « seul candidat » ou accorder le nombre.
- **R-3** : docstring de `catalogue/sources.py` : la liste d'OpenRouter répond sans clé (constaté le 2026-12-14), contrairement à « authentification exigée ».
- Suites de la PR reprises sans changement : références de complexité 2 et 3, évaluateur réel, affichage de `choix_modele`, tarifs en euros, R1 de S-17, `contexte_requis` (S-22).

### Suite d'intégration

`uv run pytest tests/integration --no-cov -k "not litellm"` : **195 réussis, 0 échec, 30 erreurs d'environnement**. Les 30 erreurs (17 bac à sable, 8 CLI d'abonnement, 5 moteur neutre) viennent toutes des images de passe : leur construction échoue à l'étape `apt-get` dans le conteneur de recette (`BuildError`, puis `ImageNotFound`), sans rapport avec le code de la PR. Ces trois familles passent dans le job « integration » de la CI sur `337964d`. Tout le pilotage, dont les budgets et le quota S-20, et la sélection passent localement.

### Non vérifié / hypothèses

- Réponse réelle de `GET /v1/models` chez Mistral : appel refusé (401) depuis l'environnement de recette. Les champs ont été vérifiés dans la documentation officielle seulement.
- Évaluation réelle (H03 non levé).

### Problèmes rencontrés

- uv 0.11 installé par défaut, alors que le projet exige `>=0.13.13,<0.14` : uv 0.13.15 a été installé avec pip.
- Démon Docker lancé à la main.

### Prochaine étape

Session de correction sur la même branche (`docs/PROCESSUS.md` §6), pour D1, et pour R-1 à R-3 si possible :

> Récupère la branche de la PR #25 (`git fetch origin && git checkout session/21-selection-modeles && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/21-selection-modeles.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

Puis une nouvelle recette par un agent distinct.

### Conclusion

Non fusionnable en l'état. La règle de choix, les justifications, l'escalade « aucun candidat » et la lecture des listes de modèles sont conformes. En revanche, l'accès d'un modèle est déduit de son seul nom. Le quota épuisé, et donc la bascule automatique, est alors faux dès qu'un même modèle est déclaré par deux accès, une configuration que le catalogue prévoit explicitement.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/21-selection-modeles.recette.md` |
| Type | Recette n° 2 (après la correction n° 1) |
| Date | 2026-12-14 |
| Agent | Claude Code (n'a ni développé ni corrigé la session) |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/21-selection-modeles` |
| PR | #25 |
| Commit recetté | `5ca02b5` |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la session

Recette **VALIDÉE AVEC RÉSERVES**. D1 est corrigé de bout en bout et R-1 à R-3 sont traités. Il reste une réserve cosmétique (R-4).

### Commandes rejouées

```bash
cd backend && uv sync --frozen && make infra-up && make migrer
uv run pytest tests/unitaires --no-cov                                   # 1180 réussis
uv run pytest tests/integration/pilotage --no-cov -k "not litellm"       # 83 réussis
uv run python -I <essai D1 de la recette n° 1>                           # voir ci-dessous
gitleaks git --redact --log-opts="origin/main..HEAD" .                   # no leaks found
```

CI sur `5ca02b5` : 7/7 jobs verts (dont « integration », qui couvre le bac à sable, les CLI d'abonnement et le moteur neutre, non constructibles dans le conteneur de recette). La PR ne modifie ni `ROADMAP.md` ni le `README.md`.

### Vérification de la correction

| Point | Résultat | Preuve |
| --- | --- | --- |
| D1 : règle pure | ✅ | Essai de la recette n° 1 rejoué sans changement : même modèle sur `studio` (clé d'API) et `vibe-abo` (abonnement épuisé). **Dans les deux ordres**, le choix est `moteur_neutre` avec l'accès `studio`, et l'entrée Vibe est écartée avec « quota de l'accès « vibe-abo » épuisé ». Tests `test_meme_modele_sur_deux_acces_*` (4) |
| D1 : de bout en bout | ✅ | Le catalogue porte le type d'accès de sa ligne `agent`. `etat_budget` reprend l'accès du choix (`ChoixModele.acces`). La clôture impute le coût et `acces.quota_epuise` au couple (modèle, type d'accès de l'adaptateur de la passe), dans un ordre déterministe (`order_by(nom)`). Tests d'intégration `test_meme_modele_deux_acces_quota_epuise_bascule_sur_la_cle` et `test_cout_et_quota_imputes_a_l_acces_de_l_adaptateur` réussis |
| Invariant de S-08 affiné | ✅ | `verifier_plafonds` accepte une clé d'API et un abonnement pour le même modèle, mais refuse toujours deux accès du même type. Les tests de S-08 ne sont pas modifiés (diff : ajouts seulement) ; `test_meme_modele_cle_api_et_abonnement_accepte` réussi |
| R-1 : pas de lancement en attente de budget | ✅ | Le créneau est rendu sans transition, avec l'événement `modele.lancement_differe`. La vue notifiée libère l'engagement du projet (`session_changee` : pas de passe en cours, donc l'engagement est retiré). `test_pas_de_lancement_si_le_budget_manque_au_lancement` réussi |
| R-2 : texte | ✅ | « seul candidat » ou « le plus bas des N candidats ». Quand un modèle a deux entrées, l'adaptateur est précisé : « devstral-2 par vibe » |
| R-3 : docstring OpenRouter | ✅ | Corrigée |
| ADR 0018, § 5 bis et 5 ter | ✅ | Fidèles au code : couple (accès, modèle), invariant par type, imputation, affichage, tests ; lancement différé et reprise par la garde RG-07 |
| Non-régression | ✅ | Pilotage complet (budgets S-08, quota S-20, sélection) : 83/83 |

### Checklist spécifique

| # | Critère | Bloquant | Résultat |
| --- | --- | --- | --- |
| 1 | Tests de la règle de choix rejoués | oui | ✅ 1180 tests unitaires, 83 tests d'intégration du pilotage |
| 2 | Justifications compréhensibles | oui | ✅ Celles de la recette n° 1 restent valables, et le cas à deux entrées est clair |
| 3 | Critères d'acceptation vérifiés | oui | ✅ Inchangés depuis la recette n° 1. L'essai négatif (un seul modèle pour la recette : escalade) est toujours vert |

### Réserves et suites proposées

- **R-4 (cosmétique)** : dans `domaine/selection.py`, la docstring de `ADAPTATEURS_AVEC_OUTILS` s'est retrouvée isolée après `type_acces_de`. C'est une chaîne sans effet, à remettre sous la constante à la prochaine occasion.
- Suites de la PR inchangées : références de complexité 2 et 3, évaluateur réel (H03), affichage de `choix_modele`, tarifs en euros, R1 de S-17, `contexte_requis` (S-22).

### Non vérifié / hypothèses

Inchangé : réponse réelle de Mistral (`GET /v1/models`) ; évaluation réelle (H03).

### Conclusion

Fusionnable : D1 est corrigé et testé de bout en bout, la CI est verte et la PR n'a pas de conflit avec `main`.
