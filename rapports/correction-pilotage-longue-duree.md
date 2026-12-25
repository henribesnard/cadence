# Rapport de fin de session — Correction « pilotage de longue durée et pannes de Temporal »

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilotage-longue-duree.md` |
| Type | Correction transverse |
| Date | 2026-12-25 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Branche | `session/correction-pilotage-longue-duree` |
| Commit de départ | `d8b59bc` |
| Dernier commit | le dernier de la PR |
| PR | #46 |
| Durée approximative | voir le journal de `ROADMAP.md` |

## État à la fin de la session

Terminé et prêt pour la recette : RP-21, RP-22, RL-7, RL-8 et RL-9 sont corrigés.

## Ce qui a été fait

| Défaut | Correction | Tests |
| --- | --- | --- |
| RP-21 | Le projet renouvelle son historique quand Temporal le suggère (4 096 événements, limite à 51 200). Passes, questions et récapitulatif continuent sans être relancés. Une session qui attend une fusion se renouvelle aussi | `integration/pilotage/test_renouvellement.py` |
| RP-21, projet déjà en cours | Chaque session démarrée par l'ancien code rend son état entre deux passes et repart sous le même identifiant, puis le projet se renouvelle | `tests/aides/historiques_longue_duree.py`, `unitaires/pilotage/test_rejeu_historiques.py` |
| RP-21, croissance | 17 événements par tour au lieu de 23 quand un jalon retient une session ; planification et livraison en attente : 60 par jour au plus au lieu de 360 | mesures ci-dessous |
| RP-22 | Le pilotage relit en base, à chaque tour, pause, réglages, jalons, abandons et reprises. L'arrêt est relu avant chaque lancement et juste avant chaque fusion | `integration/pilotage/test_signaux_perdus.py`, `bout_en_bout/test_demandes_pendant_panne.py` |
| RP-22, API et écrans | Plus de 500 : demande enregistrée (200, `moteur_joignable: false`) ou refusée en clair (503). L'écran dit ce qui se passera | `integration/api/test_routes.py`, `web/e2e-api/9-moteur-injoignable.spec.ts` |
| RL-8 | Projet en pause : le message dit que la session partira à la reprise | `jalons.test.ts`, `composants.test.tsx`, `9-moteur-injoignable.spec.ts` |
| RL-7 | Le récapitulatif arrêté pendant l'envoi du courriel du jour en lançait un second. Il attend maintenant l'issue du premier | `test_essai_livraison.py::test_recapitulatif_arrete_pendant_l_envoi_un_seul_courriel`, rejeu d'un historique de `main` |
| RL-9 | Essais : annulation d'un workflow au repos seulement. CI : délai de 300 s par test, qui nomme le test bloqué, et délai par job | `test_essai_livraison.py` répété sous charge |
| Documentation | ADR 0025 (décisions, mesures, sources), ADR 0002, 0007, 0008 et 0014, architecture, exploitation et mise à jour du poste | — |

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| RP-21 reproduit avant correction | ✅ | Code de `main`, vrai serveur à la limite abaissée : projet « Terminated » en 18 s |
| RP-22 reproduit avant correction | ✅ | Code de `main`, Temporal arrêté : trois actions, trois erreurs 500 ; au retour, trois passes sont parties malgré l'arrêt d'urgence |
| Projet complet à travers plusieurs renouvellements | ✅ | `test_renouvellement.py`, vrai serveur : passe en cours, question ouverte, jalon, pause, accès épuisé, CI lente, rafale de signaux |
| Rien de relancé ni en double | ✅ | Même test : passes, fusions, courriels et questions comptés |
| Longue durée | ✅ | Seuils réels de Temporal : 9 renouvellements avec une fusion en attente, 6 avec un jalon, 5 en pause, 4 119 événements au plus par exécution. Seuil abaissé à 200 : 65 renouvellements avec un jalon, soit ce que feraient environ 54 jours. Chaque projet est ensuite allé au bout, sans passe en double |
| Reprise réelle ancien → nouveau worker | ✅ | Projet long de `main` (644 événements, seuil abaissé à 150) repris par le nouveau code : quatre exécutions, aucune passe relancée, aucun doublon |
| Rejeu des historiques de `main` | ✅ | 88 rejeux, dont 15 nouveaux historiques |
| Demandes pendant une vraie panne | ✅ | Arrêt d'urgence, réglages, abandon, reprise : appliqués au retour, aucune passe entre-temps |
| RL-7 et RL-9 : cause établie | ✅ | Voir « RL-7 et RL-9 » |
| Aucun test affaibli | ✅ | Voir « Tests existants modifiés » |
| CI allongée de moins de deux minutes | à lire sur la PR | Tests ajoutés mesurés ici : 55 s dans `integration`, 52 s dans `bout-en-bout`, 1 min dans `web-api`, trois jobs parallèles |

## Mesures

- **Croissance** : tableau de l'ADR 0025. Projet : 4 896 événements par jour, contre 6 624 sur `main` quand un jalon est attendu. Sans correction, limite atteinte en 8 à 10 jours.
- **Délai après une panne** : première décision du projet moins de 3 s après le retour si un tour était dû, cinq minutes au plus sinon. Une activité coupée en plein appel attend une minute de plus : c'est son délai maximal chez Temporal.

## RL-7 et RL-9

Même situation de départ : un workflow est annulé pendant qu'il envoie un courriel.

- **RL-7 touche le produit.** Le doublon est réel pour le porteur, dans un cas rare : le projet change de phase ou se termine à la seconde où part le courriel du jour. Reproduit à coup sûr sur `main` (2 courriels), corrigé (1).
- **RL-9 ne touche que les essais.** Le serveur de test du SDK perd la tâche quand l'activité se termine à l'instant de l'annulation. Un vrai serveur la représente : 500 annulations sur 500 menées à leur terme. Deux tests de `test_essai_livraison.py` se bloquaient ainsi ; les autres essais qui annulent un workflow suivent maintenant la même règle.

| `test_essai_livraison.py`, 12 exécutions en parallèle | `main` | PR |
| --- | --- | --- |
| Blocages | 5 sur 48 | 0 sur 60 |
| Deux courriels | 4 sur 48 | 0 sur 60 |

Délai par test : éprouvé sur les vrais blocages de `main`, avec un délai abaissé à 30 s. Trois sur trois coupés, test nommé. Conséquence : la suite s'arrête au test bloqué, sans rapport JUnit ni couverture.

## Tests existants modifiés

- Sept fichiers d'essais du pilotage : `handle.cancel()` devient `banc.annuler(handle)`, qui attend le repos ; vérifications inchangées. La course de RL-7 a désormais son propre essai, déterministe.
- `test_api_pilotage.py` et `test_pilote_e2e.py` : la réponse porte un champ de plus, `moteur_joignable`.
- `test_changement_specification.py` : le projet était figé par un parallélisme de 0, valeur que la base interdit et que le pilotage relit désormais. Il est figé par la pause ; les vérifications sont inchangées.
- `test_protection_depot.py` et les aides : une pause ou un réglage est écrit en base avant d'être signalé, comme le fait l'API.
- `test_jalons.py` : l'essai comptait un marqueur Temporal par exécution pour la lecture des jalons. Elle passe maintenant par `etat_budget`, sans marqueur : il en attend zéro.

## Écarts par rapport au prompt de session

- Réponse à une question, approbation du plan et livraison restent impossibles pendant une panne : refus en clair, rien n'est perdu ni fait à moitié. Raison dans l'ADR 0025.

## Non vérifié / hypothèses

- Le seuil de 4 096 événements vient du code du serveur Temporal ; aucune page de documentation lue ne le donne.
- `bout_en_bout/test_succes` n'a tourné qu'en CI : son image ne se construit pas dans cet environnement.
- Le poste n'a pas été mis à jour.

## Limites connues

- Pause demandée dans l'instant entre la dernière lecture et le lancement ou la fusion : trop tard, comme sans panne.
- Planification ou livraison déjà en attente au moment de la mise à jour : ancienne attente jusqu'à son prochain réveil.
- Une planification déjà lancée ne tient pas compte de la pause (comportement antérieur).
- Projet de l'ancien code : le premier renouvellement attend la fin des passes en cours.
- Une fois un projet renouvelé, l'ancien code ne sait plus le reprendre.

## Problèmes rencontrés

- Deux tests de `test_reglages.py` échouent si d'autres suites tournent en même temps sur la même base : le journal attend la fin des transactions ouvertes. Seuls, ils passent.

## Prochaine étape

Recette par une nouvelle session (`sessions/correction-pilotage-longue-duree.recette.md`). À éprouver en priorité :

1. Limite abaissée : baisser ensemble `limit.historyCount.suggestContinueAsNew` et `limit.historyCount.error`, sinon Temporal arrête le projet avant de suggérer le renouvellement.
2. Reprise d'un projet long de l'ancien code pendant qu'une passe tourne.
3. Arrêt d'urgence demandé pendant une panne alors qu'une fusion est prête.
4. Panne longue, puis plusieurs demandes contradictoires (pause, reprise, pause) : la dernière doit gagner.
5. Renouvellement pendant qu'une session attend une zone occupée par une autre : aucun essai dédié.
6. Annulation d'une session après un renouvellement du projet (modification du plan).

---

## Correction n° 1 (2026-12-25)

Demandée par la recette n° 1 (`rapports/correction-pilotage-longue-duree.recette.md`), refusée pour B1.

**État : terminé et prêt pour la recette n° 2.** B1, R2, R3 et R4 sont corrigés. R1 est hors de cette passe.

### B1 — seconde cause de RL-9 (essais seulement)

- **Cause confirmée.** `handle.result()`, sur la poignée rendue par `start_workflow`, laisse l'horloge simulée courir. Elle peut sauter à la minuterie d'un autre workflow ; si celle-ci se déclenche pendant une annulation, le serveur d'essai perd la tâche.
- **Correction dans l'aide commune**, pas dans le seul essai signalé : `Banc.annuler` attend maintenant la fin du workflow annulé, horloge arrêtée (`Banc.fin`). Les 30 essais environ qui annulent un workflow en profitent. Trois autres annulaient directement puis attendaient `result()` : même correction.
- **Aucun essai affaibli.** Une fin autre qu'une annulation reste une erreur. L'essai signalé vérifie en plus que l'horloge n'a pas bougé et qu'aucun courriel n'est parti.
- Relus et laissés tels quels : les essais qui attendent un résultat puis appellent `terminate()`. Un arrêt forcé ne demande aucune réponse au workflow.
- **Défaut sans rattrapage possible.** Après ce refus, l'état interne du serveur d'essai reste abîmé : même un nouveau signal ne débloque pas le workflow (6 fois sur 6). Il faut donc éviter la coïncidence.

| Mesure, 12 en parallèle, machine de 4 cœurs | Avant | Après |
| --- | --- | --- |
| L'horloge saute pendant l'essai signalé | 23 sur 96 | 0 sur 96 |
| La même chose à l'attente du récapitulatif, plus loin dans l'essai (deux variantes) | 42 sur 96 | 0 sur 96 |
| `test_essai_livraison.py` entier, échec ou blocage | 1 sur 96 (recette) | 0 sur 204 (`558c64d`) |

**Une première version de cette correction était incomplète.** Sur `f7974aa`, la série a donné 203 réussites et un échec : la variante `[False]` attendait encore le récapitulatif horloge libre, avant d'annuler le projet. Corrigé dans `558c64d`, puis série entière refaite. Une recherche automatique dans tous les essais ne trouve plus de `result()` suivi d'une annulation.

**Même défaut dans d'autres essais.** Trois passages de toute la suite du pilotage, quatre lots en parallèle, ont montré 5 pertes, là où c'est le produit qui annule. Aucun effet sur un vrai serveur, qui représente la tâche.

| Essai, 12 en parallèle | `main` | PR recettée | Après | Cause et correction, dans les essais |
| --- | --- | --- | --- | --- |
| `test_fusion_en_attente_reverifiee_par_minuterie` | 1 sur 84 | 8 sur 84 | 0 sur 84 | **Aggravé par la PR.** Relecture de fusion et tour de garde, cinq minutes chacun, échus au même instant simulé. Tour de garde simulé porté à 7 minutes |
| `test_specification_modifiee_deux_fois…` | 4 sur 84 | 7 sur 84 (mesuré avec B1 corrigé) | 0 sur 84 | Question annulée pendant qu'elle s'ouvrait. L'essai attend qu'elle soit ouverte |
| `test_acces_arrete.py` (deux essais) | non mesuré à part | 2 pertes vues | 0 en trois passages | L'horloge s'arrêtait pile sur une relecture de cinq minutes. Elle s'arrête maintenant deux minutes après |

Aussi corrigé : `test_acces_epuise_rafale_de_signaux_et_ci_lente` a échoué une fois (273 événements pour une borne de 270). La borne oubliait les 120 signaux que l'essai envoie d'un coup ; elle les compte maintenant, et reste sous la limite de 600.

**CI de `ce14720`** (rapport de recette seul, même code que `d9b5d60`) : deux échecs intermittents, antérieurs à la PR.

- `integration` : `test_specification_modifiee_deux_fois…`, la perte de tâche corrigée ci-dessus.
- `bout-en-bout` : `test_de_la_specification_a_la_cloture…` répondait à la livraison quelques instants avant que sa question soit écrite en base, et recevait un 409 exact. L'essai attend maintenant que la question soit ouverte.

### Réserves

| # | Constat reproduit | Correction | Vérification |
| --- | --- | --- | --- |
| R2 | Planification, protection, livraison et essai d'un accès laissaient une trace malgré le 503 | Ces quatre demandes ne sont consignées qu'après l'accord de Temporal | Journal **et** audit comparés avant et après chaque refus ; échec constaté avant la correction |
| R3 | Deux chiffres de l'ADR 0025 | 82 à 86 événements par jour, environ 1 an et 7 mois | Mesure de la recette ; 51 200 / 86 = 595 jours |
| R4 | Réel : l'API savait démarrer le projet, mais l'écran cachait le bouton | L'API dit que le projet reste à démarrer (`a_demarrer`) ; l'écran du plan le dit et propose « Démarrer le projet » | Vrai Temporal arrêté entre l'approbation et le démarrage, puis relancé : projet démarré une seule fois. Parcours dans le navigateur, captures dans la PR |

Pour R4, la règle s'appuie sur le journal : approbation du porteur présente, démarrage absent. Aucune table ni colonne nouvelle.

### Contrôles rejoués

| Suite | Résultat |
| --- | --- |
| `test_essai_livraison.py`, 17 passages × 12 en parallèle | 204 réussis sur 204 sur `558c64d` (203 sur 204 sur `f7974aa`, voir B1) |
| Pilotage entier (297 essais), trois passages, quatre lots en parallèle, avant les deux derniers ajustements d'essais | 890 réussis sur 891. Restant : `test_arret_a_80…`, voir « Limites » |
| Intégration API ; unitaires | 113 et 1 902 réussis |
| Vitest ; Playwright `9-moteur-injoignable` | 251 et 7 réussis |
| ruff, mypy, lint-imports, schéma OpenAPI, lint et typage de l'interface | sans erreur |

Non rejoués ici : `moteur_neutre` (image absente de cet environnement) et le bout en bout, laissés à la CI. Exception : les deux essais de clôture du bout en bout, réussis ici.

### Limites

- **Un essai peut encore perdre sa tâche sous forte charge** : `test_arret_a_80_pour_cent_puis_reprise_seule_a_l_heure_annoncee`, 4 échecs sur 60 ici (2 tâches perdues, chacune suivie d'un second échec dans le même processus), 1 sur 30 sur `main`. Une relance de la CI peut donc être nécessaire si cet essai, et lui seul, échoue avec `ACTIVITY_UNKNOWN`. Le produit y ouvre une question et l'annule deux millisecondes plus tard. Antérieur à la PR. **Suite proposée** : comprendre pourquoi cette question s'ouvre pour rien.
- Si l'écriture au journal échoue juste après l'accord de Temporal, la demande est faite sans trace humaine. Le workflow consigne de toute façon son propre démarrage ou son résultat.
- Le serveur d'essai garde son défaut : un nouvel essai qui annule un workflow doit passer par `Banc.annuler` (ADR 0002).

### Prochaine étape

Recette n° 2 par une nouvelle session, limitée à B1, à R2, R3 et R4, et à la CI.

## Correction n° 2 (2026-12-25)

Demandée par la recette n° 2, refusée pour B2. **Essais seulement : aucun code produit modifié.**

**État : terminé et prêt pour la recette n° 3.**

### B2 — l'essai de la reprise à l'heure annoncée ne voyait plus une reprise en retard

- **Cause.** Ma correction n° 1 a porté le tour de garde simulé de 5 à 7 min pour tous les essais. Un tour tombait alors à 301 min, dans la minute de tolérance de cet essai, dont la fenêtre dure 300 min. Une reprise en retard passait donc pour une reprise à l'heure. Je n'avais pas rejoué les essais avec le défaut qu'ils gardent.
- **Correction.** L'essai a son propre tour de garde, 3 h (`GARDE_ESPACEE`) : les tours tombent 3 h et 6 h après l'arrêt, la reprise est attendue à 5 h. Une reprise manquée arrive une heure trop tard, quel que soit le départ. L'essai ne dépend plus d'une coïncidence, ni de la valeur commune.
- **Pourquoi pas 8 min pour tous.** Cette valeur ne ferait que déplacer la coïncidence. La valeur commune reste donc à 7 min, déjà éprouvée par la recette n° 2.

| Preuve | Résultat |
| --- | --- |
| Défaut remis dans une copie (`_attente()` renvoie `garde`) | Détecté 12 fois sur 12, sur la vérification de l'heure |
| Même essai, code sain, mêmes conditions | Réussi 12 fois sur 12 |

### R10 — borne de `test_renouvellement.py`

La borne de 390 événements ne vaut plus que pour le projet, qui reçoit la rafale de 120 signaux. La session garde 270.

### Contrôles rejoués

| Suite | Résultat |
| --- | --- |
| Pilotage entier (297 essais), trois passages, quatre lots en parallèle | 890 réussis sur 891 ; l'échec est décrit sous « Limites » |
| Relecture d'une fusion, 12 en parallèle | 96 réussis sur 96 |
| `test_acces_epuise_rafale…`, 12 en parallèle | 24 réussis sur 24 |
| `test_arret_a_80…`, 12 en parallèle, deux séries | 116 réussis sur 120 |
| ruff, mypy | sans erreur |

### Limites

- **R6 reste ouverte**, moins fréquente ici : 4 échecs sur 120, contre 8 sur 60 dans la recette n° 2 (machine et charge différentes, à ne pas comparer de trop près). Tous sont des délais dépassés. Traces gardées pour la seconde série seulement : même endroit (`laisser_tourner`), `ACTIVITY_UNKNOWN` pour l'un, « Activity not found on completion » pour l'autre.
- **Autre essai instable, vu une fois** : `test_session_fermee_pendant_la_passe_passe_annulee_et_cle_revoquee` (`KeyError`). D'après le code, il ferme la session dès que la clé est ouverte, parfois avant que l'agent simulé démarre, puis cherche une passe jamais lancée. Course non reproduite. Fichier non modifié par la PR, donc laissé tel quel. **Suite proposée** : attendre aussi le lancement de l'agent.
- Les autres réserves de la recette n° 2 sont hors de cette passe.

### Prochaine étape

Recette n° 3 par une nouvelle session, limitée à B2, à R10 et à la CI.
