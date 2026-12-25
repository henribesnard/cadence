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
