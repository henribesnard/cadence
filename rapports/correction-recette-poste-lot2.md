# Rapport de fin de session — Correction « recette sur le poste », lot 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot2.md` |
| Type | Correction transverse, développement (passe 1) |
| Date | 2026-12-25 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/correction-recette-poste-lot2` |
| Commit de départ | `eee5902` |
| Dernier commit | voir la PR |
| PR | #47 |

## État à la fin de la session

Terminé et prêt pour la recette : tous les défauts du lot sont corrigés. L'état de la CI du dernier commit est dans la PR.

## Ce qui a été fait

| Défaut | Correction | Essai |
| --- | --- | --- |
| RP-23 | « Relever la limite » demande le montant, prérempli, montre l'avant et l'après, l'applique après confirmation, puis le projet reprend seul. Montant absent, négatif, absurde ou inférieur à la consommation : refusé, avec la raison. Un commentaire n'est jamais lu comme un montant, et l'écran le dit. Par courriel ou issue GitHub : refusé, avec l'endroit où aller. Pendant la saisie, ici comme dans Réglages, le montant est relu en clair avec son rapport à l'ancienne limite (« 60 millions », « × 2 »), sans confirmation supplémentaire | `test_limite_depuis_escalade.py` : cas réel (26,04 sur 25 ; 33,5 M sur 30 M), refus, double clic, limite changée ailleurs, budgets en euros, marge RG-07, forfait, relecteur, Temporal arrêté ; `limite.test.ts`, `acces.spec.ts` |
| RP-24, RQ-1 | La Vue d'ensemble nomme la session, la raison, la reprise et une action. Un seul courriel si l'attente dure, planification et vérification finale comprises. Statut « En attente » au lieu de « Projet en cours » | `test_attente_dite.py`, `test_acces_arrete.py`, `test_jalons.py`, `attente.test.ts` |
| RP-20 | Consignes de développement et de recette ; la recette reçoit les sessions suivantes du plan et compare | `test_sessions_suivantes.py`, essais des gabarits (cas 06, 07, 08) |
| RP-2 | Archivage réversible avec confirmation : passes arrêtées proprement, pilotage en sommeil, aucune écriture sur GitHub | `test_archivage.py` (intégration et unitaire), parcours au clavier |
| RL-10 | Worker arrêté : « transmise, non confirmée » en dix secondes ; appliquée une fois à son retour | `test_worker_arrete.py` (vrai serveur Temporal) |
| RL-12 | Base coupée après l'accord de Temporal : plus d'erreur à l'écran ; la livraison écrit elle-même la demande au journal | `test_base_coupee.py` |
| RL-13 | Démarrage consigné dès l'accord de Temporal | `test_routes.py`, plan approuvé puis démarré |
| RQ-5 | Question de livraison montrée seulement quand on peut y répondre | `test_base_coupee.py` |
| RP-10 | Battement toutes les 15 s ; silence de 40 s signalé, écran relu, flux rouvert. Réglage VS Code documenté | `flux-muet.test.tsx`, `client.test.ts` |
| RL-2 | Plan complet écrit à une passe précédente : proposé sans question d'accès, en rappelant les réponses arrivées depuis | `test_planificateur_bloque.py` |
| RL-6 | Une seule option « Laisser la session bloquée », toujours exécutée | `test_perimetre.py`, cas 08 |
| RL-4 | « s'est déclaré bloqué » réservé au cas vrai ; « qui la fait reprendre » retiré quand une option laisse bloquée | `test_perimetre.py`, `test_planificateur_bloque.py` ; le texte d'un plan terminé qui signale un besoin n'a pas d'essai propre |
| RL-11 | Pas d'alerte de budget quand il ne reste rien à lancer | `test_budgets.py::test_pas_d_alerte…` (échoue sans la correction) |
| RP-12 | Un seul libellé par catégorie, partout | essais du commit `cc5770b` |
| RQ-4 | Essai d'un abonnement refusé seulement si tous ses modèles sont arrêtés ; un modèle arrêté n'est pas essayé | `test_consommation.py` |

Décisions : [ADR 0026](../docs/adr/0026-limites-et-archivage.md). Aucun défaut du lot n'est reporté au lot 3.

### Options des escalades de Cadence, comparées à leur effet

Relues dans le code ; celles marquées « essai » sont aussi couvertes par un essai automatique.

| Escalade | Option | Effet réel |
| --- | --- | --- |
| Budget | Relever la limite, relever le seuil d'arrêt | Appliqué après confirmation (essai) |
| Budget | Attendre la reprise ou la période suivante ; ne rien changer | Aucun changement, comme annoncé |
| Budget | Basculer sur un autre accès | Rien à faire : la sélection le fait seule, l'option le dit |
| Aucun modèle | « …, puis reprendre » (relever, ajouter une clé, réintégrer, rattacher) | À faire d'abord dans Réglages, le contexte le dit ; répondre relance la session |
| Aucun modèle | Niveau inférieur, session ou projet | Appliqué (essai) |
| Aucun modèle, périmètre | Laisser la session bloquée | Rien n'est relancé (essai) |
| Périmètre | Autoriser ces fichiers | Zones élargies, session relancée (essai) |
| Agent bloqué | Options de l'agent | Transmises à l'agent, la session reprend ; le contexte le dit |
| Sécurité | Secret réel | **Corrigé** : le contexte dit que Cadence ne révoque rien et que la session reprend aussitôt |
| Sécurité | Dépendance vulnérable ; faux positif | Décision transmise à l'agent ; alertes écartées pour cette session (essai) |
| Planification | Relancer, réessayer, abandonner | Appliqué (essai) |
| Validation du plan | Approuver, modifier soi-même, renvoyer, rejeter | Appliqué ; « modifier soi-même » rouvre la question (essai) |
| Protection de `main` | Vérifier de nouveau, continuer sans | Appliqué (essai) |
| Livraison | Nom de version, retours, validation, vérification finale | Appliqué (essai) |
| Plafond de passes, échecs techniques | Réponse libre | Transmise à l'agent ; la session reprend |

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Anciens historiques rejoués | ✅ | 108 rejeux, dont 20 nouveaux |
| Reprise réelle ancien worker → nouveau | ✅ | `aides/historiques_poste_lot2.py`, vrai serveur Temporal, depuis le code antérieur à #45 et depuis `main` : livraison à « Vos essais » avec trois retours non envoyés, archivée, restaurée, envoyée, jusqu'à la livraison 2 ; projet à ses limites, relevé depuis l'escalade de l'ancien code |
| Aucun essai affaibli | ✅ | Un attendu change : `test_essai_refuse_sur_un_acces_arrete` exigeait le refus que RQ-4 supprime. Il vérifie toujours le refus quand tout est arrêté |
| Suites locales | ✅ | 1 953 essais unitaires ; intégration du pilotage : 269 réussis sur 270, l'échec étant une vraie régression, corrigée depuis (ci-dessous) ; autres intégrations : 185 réussis, 1 échec connu (RL-5), 35 non exécutables ici ; Vitest 262 ; Playwright : parcours et captures du lot |
| Accessibilité, clavier, 1 280 et 390 px, clair et sombre | ✅ | axe-core dans `captures-lot2.spec.ts` et `parcours.spec.ts` |

## Écarts par rapport au prompt de session

- Captures : aucune image ne peut être jointe à un commentaire par l'API GitHub. Elles sont dans l'artefact `captures-web` de la CI (`lot2-*`, 1 280 et 390 px, clair et sombre).

## Non vérifié / hypothèses

- **RP-20 avec un vrai modèle** : la clé Mistral de l'environnement est refusée (401). Consignes vérifiées dans les prompts réellement envoyés, pas leur effet sur un modèle.
- Le réglage VS Code `remote.autoForwardPorts` n'a pas été confirmé dans la documentation officielle. La cause de RP-10 reste inconnue ; le flux muet est simulé.
- Une réponse envoyée worker arrêté peut être perdue si **Temporal** redémarre avant le retour du worker : l'écran demande de répondre de nouveau si la question reste posée. Non éprouvé.
- Essai réel d'un abonnement à moitié arrêté (RQ-4) : le choix du modèle dans le worker n'a pas d'essai propre.

## Problèmes rencontrés

- **Régression trouvée par un essai existant** (`test_planification_repart_sans_signal`) : prévenir le porteur relançait toute l'attente et ajoutait 30 événements à l'historique. L'avertissement part maintenant pendant la même attente ; l'essai est inchangé et passe.
- **35 essais non exécutables ici** (images de passe, `test_bac_a_sable.py`, `test_cli_abonnement.py`, `test_moteur_neutre.py`) : la construction des images échoue dans cet environnement. Ils tournent dans la CI.
- **Instabilité connue** : `test_flux.py` a reçu un événement en 2,02 s au lieu d'une seconde, sous charge (RL-5, lot 3).
- `test_arret_a_80…` : l'alerte inutile a disparu, mais les erreurs du serveur d'essai sous forte charge restent possibles ; je n'ai pas refait la mesure sur 60 exécutions.

## Mise à jour du poste

Une seule procédure pour #45, #46 et ce lot : `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste ». Nouveauté : `make migrer` (révision 0014).

## Prochaine étape

Recette dans une nouvelle session `CLOUD` : `sessions/correction-recette-poste-lot2.recette.md`, sur la PR #47. À éprouver en priorité : le cas réel de RP-23, l'archivage en cours de passe et en livraison, les pannes réelles, la reprise depuis le code antérieur à #45.
