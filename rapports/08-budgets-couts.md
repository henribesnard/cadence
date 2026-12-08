# Rapport de fin de session — [S-08] Budgets, coûts et seuils d'alerte

| Champ | Valeur |
| --- | --- |
| Session | `sessions/08-budgets-couts.md` |
| Type | Développement |
| Date | 2026-12-08 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/08-budgets-couts` |
| Commit de départ | `d9a7874` (main) |
| Dernier commit | voir la PR (dernier commit de code : `559466c`) |
| PR | voir le journal de `ROADMAP.md` |
| Durée approximative | 3 h (dont une reprise après redémarrage du worker de session) |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- **Domaine** `cadence.domaine.budgets` (pur, `Decimal`) : réglages et leur validation (plafonds, seuils par défaut 80 % et 100 %, accès `cle_api` en euros et `abonnement` en quotas : allocation, requêtes, limites horaires ou hebdomadaires glissantes, mois civil) ; enveloppes et consommation ; enveloppe bloquante (RG-07 et « à 100 % ») ; réservation du coût estimé ; seuils franchis et nouveaux (clé stable par période) ; estimation avant lancement (médiane du même type et du même modèle, sinon défaut du modèle, sinon défaut de la grille) ; grille tarifaire et coût en jetons ; texte et options de l'escalade Budget.
- **Garde RG-07** : `budget_suffisant` bloque aussi à 100 % (même une passe à 0 €) ; l'ordonnancement du domaine vérifie toutes les enveloppes concernées (`ContexteProjet.enveloppes`, `SessionPlan.acces`). `type_prochaine_passe` ajouté à la table d'états.
- **Pilotage** : activité `etat_budget` à chaque tour de `ProjetWorkflow` ; coût estimé engagé jusqu'à la fin de la passe ; une escalade Budget par seuil nouvellement franchi (journal `budget.seuil_franchi` / `budget.seuil_retabli`, non suspensive : la suspension découle des plafonds) ; `budget.lancements_refuses` journalisé. `PasseWorkflow` arrête net une passe qui dépasse son plafond (activité `cout_courant_passe`, capacité facultative `MesureCoutCourant`) et la clôt en échec ; contrôle aussi à la fin. `clore_passe` écrit une ligne `cout` par passe (accès, fournisseur, quantité, unité, source).
- **Données** : migration `0005` (`projet.plafond_passe_eur`, `projet.seuils_alerte`, table `acces`, `cout.acces_id`), `alembic check` propre, montée/descente testées.
- **Grille tarifaire datée** `config/grille-tarifaire.yaml` (variable `CADENCE_GRILLE_TARIFAIRE`, ajoutée à `.env.example`), lue en `Decimal` par un modèle Pydantic strict ; flottants refusés. Aucun tarif de fournisseur réel inventé.
- **Agent simulé** : coût par passe dans le scénario, coût courant, consommation de quota.
- **ADR 0011** `docs/adr/0011-budgets-et-couts.md`.
- **Tests** : `tests/unitaires/domaine/test_budgets.py` (dont une propriété Hypothesis : un seuil n'est jamais signalé deux fois), `tests/unitaires/test_grille_tarifaire.py`, `tests/integration/pilotage/test_budgets.py` (4 essais en temps simulé).

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| À 100 % d'un plafond, aucune nouvelle passe ne démarre sur le périmètre concerné | ✅ | `test_plafond_total_atteint_aucun_lancement_et_une_escalade_par_seuil` (plafond total atteint, 2 h de boucles sans lancement, reprise après relèvement) ; `test_quota_d_abonnement_et_budget_en_euros_coexistent` (accès épuisé seul bloqué) ; unitaires `test_a_100_pourcent_aucune_passe_meme_gratuite`, `test_perimetre_concerne_seulement` |
| Une passe qui dépasse son plafond est arrêtée et comptée en échec | ✅ | `test_passe_au_dela_de_son_plafond_arretee_et_en_echec` : passe en cours arrêtée net (agent annulé), passe terminée au-delà du plafond, toutes deux `ECHEC` avec leur coût, puis relance RG-06 |
| Chaque seuil franchi crée une seule escalade | ✅ | essai d'intégration (80 % puis 100 % : 2 escalades malgré des dizaines de tours) ; propriété `test_chaque_seuil_signale_au_plus_une_fois` |
| Quotas d'abonnement et budgets en euros coexistent | ✅ | `test_quota_d_abonnement_et_budget_en_euros_coexistent` ; `test_enveloppes_euros_et_quotas_coexistent` ; `test_ordonnancement_quota_et_euros_dans_le_meme_projet` |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ (CI : voir la PR) | `ruff`, `mypy`, `lint-imports`, 744 tests verts en local ; couverture `pilotage` 97 %, `domaine/etats` 99 % |

## Écarts par rapport au prompt de session

- Les escalades Budget créées par les seuils sont **non suspensives** : la suspension « à 100 % » est appliquée par les enveloppes, sur le seul périmètre concerné (un accès épuisé ne bloque pas les autres). Une escalade suspensive aurait tout bloqué, y compris à 80 %.
- Pas d'escalade Budget pour une passe arrêtée à son plafond : elle suit le chemin des échecs techniques (RG-06), qui escalade au 3e échec.
- `EntreeProjet.budget_eur` (valeur fixe de la session 06) est supprimé : les plafonds viennent de la base.
- Deux tests existants ajustés pour la nouvelle règle (et non désactivés) : `test_rg07_budget` (un budget nul, ou atteint, ne laisse plus partir une passe à 0 €) et la propriété RG-07 ; `test_modeles` compte la table `acces` ; révision Alembic attendue `0005`.

## Non vérifié / hypothèses

- Unités et fenêtres réelles des quotas de chaque abonnement (Vibe, Claude, Copilot) : `non vérifié`, à relever en session 20.
- Aucun tarif de fournisseur réel dans la grille : à relever à la source en sessions 17 et 21.
- `cout_defaut_passe_eur` de la grille (1,00 €) est un réglage prudent, pas un tarif : à ajuster par le porteur.

## Problèmes rencontrés

- Le worker de la session a redémarré en cours de route : travail repris depuis les fichiers locaux, Docker relancé.
- Après intégration de `main` (S-15 fusionnée), les 18 tests du bac à sable de S-15 échouent **localement** : Docker Hub répond « 429 Too Many Requests » à la construction des images. Sans lien avec cette session ; la CI les joue.
- Limite connue (ADR 0011) : la consommation d'un quota n'est pas estimée avant lancement ; deux passes lancées dans le même tour peuvent dépasser un quota presque épuisé.

## Numérotation

Sur indication du pilote : migration `0005`, chaînée après la `0004` de S-18 (#9, `0004_prompt_de_passe`), et ADR `0011` (S-15 a pris 0009, S-18 prend 0010). **Dépendance de chaîne** : tant que S-18 n'est pas fusionnée, la migration `0005` n'a pas de précédente sur `main` et les tests d'intégration de cette PR échouent ; la recette fusionne S-18 d'abord, puis intègre `main` dans cette branche. Vérifié localement sur une branche d'essai (non poussée) qui fusionne S-18 dans S-08 : conflits de simple juxtaposition dans `pilotage/types.py` (`EntreePasse` : garder `plafond_passe_eur` **et** `session_nom`, `decisions`, `DemandePrompt`), `pilotage/session.py` (`OrdreDePasse` : garder `budget_max_eur` et `modele` ; `EntreePasse` : garder les deux côtés), `pilotage/activites.py` (garder `rendre_prompt` et `cout_courant_passe`) et révision attendue `0005` dans `test_migrations.py` et `test_base_de_donnees.py`. Résultat : `ruff`, `mypy` propres, `alembic check` propre, 827 tests verts hors bac à sable (Docker Hub 429).

## Suites proposées

- Estimer la consommation de quota avant lancement (médiane de `cout.quantite` par type et modèle).
- Appliquer « basculer sur un autre accès » dans la sélection automatique (session 21).
- Agréger les dépenses en SQL si le nombre de lignes `cout` grandit.

## Prochaine étape

Lancer la recette : « Lis `CLAUDE.md`, puis recette la PR de `sessions/08-budgets-couts.recette.md` en suivant `docs/PROCESSUS.md` §4. »

## Mise à jour (correction n° 1) — intégration de S-18

| Champ | Valeur |
| --- | --- |
| Date | 2026-12-08 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Commit de départ | `b33f786` |
| Commit de fusion | `68b27eb` (`main` à `5f93739`, S-18 fusionnée en `a859021`) |

**Fait.** `main` intégrée par un merge, sans réécriture d'historique. Les conflits sont ceux prévus plus haut (§ Numérotation) et ont été résolus de la même façon :

- `pilotage/types.py` : `EntreePasse` garde `plafond_passe_eur` ainsi que `session_nom`, `decisions` et `DemandePrompt` ;
- `pilotage/session.py` : `OrdreDePasse` garde `budget_max_eur` et `modele`, `EntreePasse` garde les deux côtés ;
- `pilotage/activites.py` : `rendre_prompt` et `cout_courant_passe` sont tous deux enregistrés ;
- `test_migrations.py` et `test_base_de_donnees.py` attendent la révision `0005`.

**Vérifié.**

- Une seule tête Alembic : `0005 (head)`, chaînée sur `0004_prompt_de_passe`. `alembic check` est propre.
- `ruff`, `ruff format --check`, `mypy` (121 fichiers) et `lint-imports` passent.
- 827 tests verts en local, couverture totale 96 % et `pilotage` 97 %. Les 19 tests du bac à sable n'ont pas été joués : Docker Hub répond 429 dans cet environnement. La CI les joue.
- CI de la PR : voir le journal.

**Écarts.** Aucun : aucune ligne de code de S-08 n'a changé au-delà de la résolution des conflits.
