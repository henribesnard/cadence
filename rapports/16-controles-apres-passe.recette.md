# Rapport de recette — [S-16] Contrôles après passe

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/16-controles-apres-passe.recette.md` |
| Type | Recette n° 1 |
| PR | #15 |
| Commit recetté | `4dfe3b2` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-08 |
| Agent | Claude Code (session distincte de celle du développement : oui) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/16-controles-apres-passe` |
| Commit de départ | `43222e0` (main, passe de recette ouverte) |
| Durée approximative | 1 h 15 |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES : les deux critères bloquants passent (une PR de test par règle violée, chaque critère d'acceptation vérifié par la recette). Quatre réserves deviennent des suites ; R1 est à traiter avant les scénarios de bout en bout (S-24) et le pilote réel (S-26).

## Commandes rejouées

Depuis un environnement neuf (`uv sync --frozen`, base et Temporal relancés) :

```bash
# Outils : uv 0.13.13 (l'environnement fournissait 0.11.32, refusé par pyproject),
# gitleaks 8.30.1 et osv-scanner 2.7.1 téléchargés depuis les pages de publication,
# sommes SHA-256 vérifiées (identiques aux fichiers de sommes officiels, voir plus bas).
# api.osv.dev joignable depuis l'environnement de recette.
cd backend
uv sync --frozen
uv run ruff check                  # All checks passed
uv run ruff format --check         # 209 fichiers déjà formatés
uv run mypy                        # Success: no issues found in 148 source files
uv run lint-imports                # 1 contrat respecté
uv run pytest tests/unitaires --no-cov          # 904 passed
make infra-up && make migrer
uv run pytest tests/integration/controles tests/integration/pilotage/test_controles.py --no-cov
                                   # 7 passed (dont gitleaks et osv-scanner réels, aucun saut)
uv run pytest                      # 1024 passed, 17 errors : tous dans
                                   # tests/integration/bac_a_sable (image cadence-passe-python:test
                                   # non constructible en cloud, apt en HTTP : limite connue R4 de S-15,
                                   # sans lien avec S-16). En CI : 1041 passed, couverture 98 %.
```

CI de la PR sur `4dfe3b2` (run 48040677070) : 6/6 jobs verts (ruff, mypy, pytest, integration, web, gitleaks) ; job d'intégration : 1041 tests passés, 0 sauté, couverture 98,11 % ; artefact `junit` publié.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-14 fusionnée (#14) ; `main` (S-08) intégrée dans la branche |
| Périmètre respecté | ✅ | Contrôles, pilotage, domaine (une transition), client et faux dépôt GitHub, CI, docs, ADR 0013 ; pas de `ROADMAP.md` ni de bloc d'état du `README.md` |
| CI verte, tests rejoués | ✅ | CI 6/6 ; rejoués localement (voir ci-dessus) |
| Aucun test désactivé | ✅ | Aucune fonction `test_` supprimée, aucun `skip`/`xfail` ajouté (diff relu) ; 0 test sauté en CI |
| Aucun secret | ✅ | job gitleaks vert ; `gitleaks git` local sur les commits de la PR : aucune fuite ; jetons factices construits à l'exécution ; recherche manuelle des motifs KEY/SECRET/TOKEN/PASSWORD/BEGIN PRIVATE : noms et commentaires seulement |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | Dans la PR et l'ADR 0013 (osv-scanner, permission Actions, seuil du patch omis) |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ (corrigé) | La fin de passe du développement avait été écrite par erreur sur la ligne de S-09 (07:18) au lieu de celle de S-16 (06:50) ; rétabli par la recette dans son commit d'ouverture (`43222e0`) |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | ✅ / sans objet | Aucune nouvelle table ni migration : bilan dans `evenement` (ajout seul, `organisation_id` porté) ; aucun écran |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Construire une PR de test qui viole chaque règle tour à tour | oui | ✅ | Script de la recette (hors dépôt) : 21 PR sur le faux serveur GitHub du projet, lues par `DepotGitHub` et passées à l'activité réelle `controler_passe` (enregistrement en base neutralisé), gitleaks et osv-scanner réels. Résultats ci-dessous. |
| 2 | Chaque critère d'acceptation vérifié par la recette, preuve à l'appui | oui | ✅ | Voir « Critères d'acceptation » |
| — | Essai négatif : test renommé (pas supprimé) ne compte pas comme une baisse | — | ✅ | `test_c` → `test_c_renomme` : 7/7 contrôles réussis |

PR de test de la recette (une règle violée à la fois, base : 3 tests sur `main`) :

| PR de test | Contrôles en échec | Alerte Sécurité |
| --- | --- | --- |
| Conforme (fichier dans la zone, test ajouté, rapport conforme) | aucun (7/7) | non |
| Fichier hors zone (`web/autre.ts`) | `perimetre` (fichier nommé) | non |
| `ROADMAP.md` / `sessions/02-autre.md` / `rapports/02-autre.md` modifié | `plan_et_journal` (+ `perimetre`) | non |
| Test supprimé, check de CI vert | `nombre_de_tests` seul (`test_c` nommé) | non |
| Test marqué `skipped` | `nombre_de_tests` seul | non |
| Test renommé (essai négatif) | aucun | non |
| Artefact JUnit absent sur la tête (CI en cours) | `nombre_de_tests` | non |
| Clé d'accès AWS factice dans une ligne ajoutée | `secrets` (fichier:ligne:règle, valeur absente du bilan) | oui |
| Même clé + `gitleaks:allow`, `.gitleaks.toml` et `.gitleaksignore` dans la PR | `secrets` | oui |
| Secret dans un fichier dont GitHub n'a pas rendu le patch | `secrets` (bonne ligne : 11) | oui |
| Nouvelle dépendance saine (`six` 1.17.0) | aucun, dépendance listée | non |
| Nouvelle dépendance critique (`pyyaml` 5.3) | `dependances` | oui |
| Nouvelle dépendance vulnérable non critique (`requests` 2.31.0, CVSS 5,3 à 5,6) | `dependances` | non |
| 5 001 lignes ajoutées | `taille_du_diff` seul | non |
| `uv.lock` de 1 000 paquets | taille non comptée (fichier de dépendances exclu) | non |
| Rapport absent / section `## Problèmes rencontrés` absente | `rapport` seul | non |

Contre-épreuves (code modifié localement puis remis en état, rien de poussé) : garde `alerte-securite` neutralisée → `test_secret_factice_declenche_l_escalade_securite` échoue (session restée `EN_DEVELOPPEMENT`) ; comparaison RG-08 neutralisée → 4 tests échouent (dont `test_test_supprime_echoue_au_controle_rg08_malgre_la_ci_verte`).

## Ce qui a été fait

- Passe ouverte sur `main` (et ligne de S-09 rétablie, voir checklist commune).
- Code relu : `cadence.controles` (règles pures, outils, JUnit, diff, présentation), activité `controler_passe`, `PasseWorkflow`, `SessionWorkflow`, table d'états et gardes, client GitHub (`donnees_controles`, `_tests`), CI, ADR 0013.
- Commandes de la PR rejouées, batterie de PR de test, contre-épreuves, essai de stabilité (test de bout en bout du secret lancé 15 fois : 15 verts).
- Sommes SHA-256 de la CI comparées aux fichiers officiels (`gitleaks_8.30.1_checksums.txt`, `osv-scanner_SHA256SUMS`) : identiques.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié par la recette |
| --- | --- | --- |
| Chaque contrôle a un test qui le fait réussir et un test qui le fait échouer | ✅ | `tests/unitaires/controles/test_regles.py` relu (réussite et échec pour les 7 contrôles, plus fait indisponible) ; batterie de la recette : réussite et échec de chaque contrôle sur une PR complète |
| Un test supprimé dans une PR la fait échouer au contrôle RG-08 même si la CI est verte | ✅ | Test d'intégration rejoué ; PR de test de la recette avec check vert ; contre-épreuve |
| Un secret factice dans le diff déclenche l'escalade Sécurité | ✅ | Test de bout en bout rejoué (Temporal, gitleaks réel : session `BLOQUEE`, escalade `SECURITE`, courriel, valeur absente du journal, des escalades et des courriels) ; contre-épreuve |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI 6/6 sur `4dfe3b2` ; `rapports/16-controles-apres-passe.md` conforme au modèle ; gitleaks local et CI |

## Points signalés par le développement, jugés par la recette

1. **osv-scanner vérifié en CI seulement** : levé. L'environnement de recette joint `api.osv.dev` ; le test réel `test_osv_scanner_nouvelle_dependance_critique` passe localement, et quatre PR de test de la recette exercent osv-scanner 2.7.1 réel (saine, critique, non critique, 1 000 paquets inconnus).
2. **Résultats dans `evenement`, sans nouvelle table** : accepté. Le bilan est un fait daté de la passe, en ajout seul, avec `organisation_id` et `passe_id` ; `PasseRepository.controles` le relit filtré par organisation, dans l'ordre des identifiants (uuid7). Justifié par l'ADR 0013 § 7.
3. **Rapport de recette exclu du périmètre sur une correction** : accepté, cohérent avec `evenement_de_fin` (RG-09). Réserve R4 : l'exclusion vaut pour toute passe, pas seulement la correction.
4. **CI en cours → artefact absent → échec → relance** : comportement sûr (une PR non vérifiée n'avance pas) et identique à celui de la CI non verte de `faits_passe`, donc accepté pour cette session. Coûteux en pratique (une passe d'agent entière relancée) : suite R2. Le cas voisin du **commit de base** sans artefact est plus gênant : R1.
5. **Binaires installés en CI avec somme SHA-256** : conforme ; sommes identiques aux fichiers officiels des deux projets.
6. **Transition `EN_DEVELOPPEMENT/PasseTerminee/alerte-securite` → `BLOQUEE`** : conforme. La spécification (§ 2.6) prévoit pour la catégorie Sécurité « PR fermée ou session `BLOQUÉE` », et § 2.2 « à chaque besoin humain, la session passe en `BLOQUÉE` » ; la réponse du porteur ramène à l'état mémorisé (`MEMORISER_ETAT`). Priorité sur `agent-bloque` et `non-conforme` justifiée et testée (tous les états de compte rendu) ; la table reste sans ambiguïté (test de la table).

**Règle « Ne pas réinventer »** : respectée. gitleaks et osv-scanner sont appelés tels quels (configuration imposée, rien de leur détection n'est recodé) ; une seule activité Temporal, reprises et idempotence par Temporal (identifiant d'événement fixé par le workflow) ; aucune file, boucle de relance ni table d'état maison. Les deux petits morceaux écrits à la main (lecture des lignes `+` d'un patch, comptage des `testcase` avec la bibliothèque standard) sont justifiés dans l'ADR 0013 (§ 3 et § 5).

## Défauts

Aucun défaut bloquant.

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur (à traiter avant S-24/S-26) | Le nombre de tests de référence est lu sur le seul **point de divergence** avec `main`. Si le run de CI de ce commit a été annulé (fréquent : `cancel-in-progress` et commits `[ROADMAP]` rapprochés), il n'y a pas d'artefact et RG-08 échoue « tests de référence illisibles ». Une relance n'y change rien (même base) : passes inutiles puis escalade technique. Sur `main` de Cadence, 10 des 15 derniers runs de `push` sont annulés, dont celui de `f294c7b`, le commit d'où la branche de S-16 est partie. | PR de test de la recette `test_observation_base_sans_artefact` : un commit sur `main` sans artefact, puis la PR | Comptage de référence trouvé (ancêtre le plus proche avec artefact) ou convention documentée pour les dépôts pilotés | `nombre_de_tests` en échec |
| R2 | mineur | CI encore en cours à la fin de la passe : contrôle en échec et **passe d'agent relancée**, au lieu d'attendre la fin de la CI. | Point 4 ci-dessus | Attente bornée (minuterie Temporal) de la fin de la CI avant `faits_passe` et `controler_passe` | Relance (coût d'une passe) |
| R3 | mineur | RG-08 compare des nombres : un test supprimé et un autre ajouté laissent le compte inchangé et le contrôle réussit, sans nommer le test disparu. Conforme à la lettre de RG-08 (« compare le nombre »). | `test_observation_supprime_et_remplace_non_detecte` | Au moins nommer les tests disparus dans les détails même quand le contrôle réussit | Rien n'est signalé |
| R4 | mineur | Le rapport de recette de la session est écarté du périmètre et de RG-09 pour **toute** passe, pas seulement après une recette : un agent de développement peut le créer sans être signalé. Même logique que `evenement_de_fin` existant. | Lecture de `chemins_touches` | Exclusion limitée aux passes qui suivent une recette (ou aux commits de l'identité de recette) | Exclusion systématique |

## Réserves et suites proposées

- R1 : chercher l'artefact sur l'ancêtre de `main` le plus proche qui en a un (premier parent), ou documenter dans `AGENTS.md` et le plan généré (S-22) que la CI des dépôts pilotés ne doit pas annuler les runs de `main`.
- R2 : attendre la fin de la CI par une minuterie Temporal bornée avant de lire les faits et de contrôler (vaut aussi pour `faits_passe`).
- R3 : lister les tests disparus dans les détails de `nombre_de_tests` même en réussite, pour la recette.
- R4 : restreindre l'exclusion du rapport de recette aux passes de correction et de mise à jour.
- Suites de la PR reprises : bilan en commentaire de PR et sur la fiche de session (09, 25) ; contrôle des secrets sur la passe de recette ; comparer les nouvelles dépendances à une liste déclarée par l'agent (spec § 3.7) ; consigne « artefact `junit` » dans `AGENTS.md` (S-22).

## Écarts par rapport au prompt de session

Aucun pour la recette. Le journal de `ROADMAP.md` a été corrigé au début de la passe (ligne de fin du développement déplacée de S-09 vers S-16).

## Non vérifié / hypothèses

- Tests du bac à sable non rejoués localement (image de passe non constructible en cloud, limite connue de S-15) : la CI les passe.
- Essai réel sur GitHub (artefacts, permission Actions en lecture) : avec H01, hors périmètre.

## Problèmes rencontrés

- uv 0.11.32 fourni par l'environnement, 0.13.13 exigé : installé à part (comme pour S-14).
- Pendant une contre-épreuve sans rapport avec les courriels (RG-08 neutralisée), l'assertion « courriel envoyé » du test de bout en bout du secret a échoué une fois ; sans mutation, le test est vert 15 fois sur 15 et en CI. Rien à corriger ; à surveiller si le test devient instable.

## Prochaine étape

Fusion de la PR #15 par l'agent de recette (squash, `[S-16] Contrôles après passe (#15)`), puis mise à jour de `ROADMAP.md` et du bloc d'état du `README.md` sur `main`.

## Conclusion

Fusionnable : les sept contrôles sont faits par l'Orchestrateur avec les outils officiels, chacun réussit et échoue à bon escient sur des PR construites par la recette, le secret et la vulnérabilité critique bloquent la session avec une escalade Sécurité sans valeur de secret ; CI verte, aucun conflit.
