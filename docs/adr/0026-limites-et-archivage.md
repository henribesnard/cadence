# ADR 0026 — Relever une limite depuis l'escalade, archiver un projet

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (correction « recette sur le poste, lot 2 », en attente de recette) |
| Date | 2026-12-25 |
| Contexte | `spec/SPECIFICATION.md` § 2.6, 3.9, 4.4, RG-07, RG-11 ; ADR 0011, 0014, 0025 ; défauts RP-2, RP-23, RP-24, RL-10, RL-12 |

## Contexte

- **RP-23.** L'option « Relever la limite » d'une escalade Budget n'exécutait rien. Le porteur a répondu « relève les limites à 2 fois plus » : réponse acceptée, limite inchangée, projet arrêté.
- **RP-2.** Un projet créé par erreur restait dans les listes, sans moyen de l'en sortir.
- **RL-10, RL-12.** Worker arrêté, ou base coupée juste après l'accord de Temporal : l'écran attendait sans fin, ou annonçait un échec alors que la demande était partie.

## Décisions : relever une limite

1. **Le montant est un champ, jamais un texte.** La réponse porte `nouvelle_limite` et `limite_vue` (la limite affichée au porteur). L'option « Relever » sans montant est refusée. Un commentaire n'est jamais interprété, et l'écran le dit.
2. **La même règle que Réglages.** L'API essaie d'abord le changement à blanc avec la validation de Réglages. Elle refuse un montant qui laisserait l'accès arrêté, qui dépasse cent fois la limite actuelle, ou qui part d'une limite changée entre-temps.
3. **`EscaladeWorkflow` applique et consigne.** La limite change dans la même transaction que la décision (RG-11). Un double envoi n'a qu'un effet. Temporal arrêté : rien n'est changé, l'escalade reste ouverte.
4. **La reprise est celle de l'ADR 0011.** Le projet relit ses limites en base : il repart seul.
5. **Administrateur seulement**, comme dans Réglages. Un relecteur délégué garde les autres options.
6. **Courriel et issue GitHub.** Ces canaux n'ont ni avant et après, ni confirmation : l'option y est refusée, avec l'endroit où aller.

## Décisions : archiver

7. **Passes arrêtées, pilotage en sommeil.** `ArchivageWorkflow` demande l'arrêt des passes en cours : conteneur, clé de passe et workflow de la passe sont fermés comme pour une annulation. Les workflows du projet, de la livraison et des questions ne sont pas terminés : ils attendent la restauration, sans rien lancer. Les terminer rendrait l'archivage irréversible.
8. **Rien n'est supprimé, rien n'est écrit sur GitHub.** Une écriture GitHub déjà en route échoue dans son activité ; Temporal la relance jusqu'à la restauration.
9. **Un projet archivé se lit et se restaure.** Toute autre action est refusée (409). Il quitte les listes et n'envoie plus aucun message.
10. `projet.archive_le` fait foi (migration 0014) ; le signal ne fait qu'accélérer, comme dans l'ADR 0025.

## Décisions : réponse sans confirmation

> Les points 11 et 12 sont remplacés par l'[ADR 0029](0029-reponse-gardee-par-temporal.md).

11. **Délai borné.** L'API attend dix secondes l'accord du worker. Au-delà, elle demande à Temporal s'il répond. Oui : la réponse est chez lui, et l'écran dit « transmise, non confirmée ». Non : 503, rien n'est parti.
12. **Constaté** sur le serveur du projet : une mise à jour abandonnée par son client est appliquée au retour du worker. Elle n'est durable qu'une fois acceptée : si Temporal redémarre avant, elle peut être perdue. L'écran demande donc de répondre de nouveau si la question est encore posée.
13. **Après l'accord de Temporal, une base coupée n'est plus une erreur.** La demande de livraison passe en entrée du workflow, qui l'écrit au journal sous le même identifiant que l'API : une seule ligne, quoi qu'il arrive.

## Écarté

- **Interpréter le commentaire** (« deux fois plus ») : une décision laissée à un modèle, contraire au § 1.4.
- **Arrêter tous les workflows à l'archivage** : restaurer demanderait de recréer leur état.
- **Identifiant de mise à jour fixe** : un second envoi recevrait l'ancien refus.

## Conséquences

- Migration 0014 : deux colonnes facultatives sur `projet`.
- Commandes nouvelles derrière `workflow.patched`, ou portées par un champ absent des anciens historiques.
- `tests/aides/historiques_poste_lot2.py` rejoue la mise à jour réelle, depuis le code antérieur à #45 et depuis `main`.
