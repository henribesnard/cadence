# ADR 0029 — Une réponse envoyée worker arrêté survit à tout redémarrage

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (correction « recette sur le poste, lot 3 », en attente de recette) |
| Date | 2026-12-27 |
| Contexte | `spec/SPECIFICATION.md` § 2.6, RG-11 ; ADR 0025, 0026 ; défaut RL-16. Remplace les points 11 et 12 de l'ADR 0026 |

## Contexte

- Une réponse part par une mise à jour (*update*) Temporal. Tant que le worker ne l'a pas acceptée, le serveur ne la garde qu'en mémoire. Constaté : worker arrêté, réponse envoyée, Temporal redémarré, et la question est toujours posée au retour du worker.
- L'écran disait pourtant « Inutile de la renvoyer ». Une approbation de plan se perdait de la même façon.

## Décisions

1. **Un signal double la mise à jour restée sans accord.** Temporal écrit un signal dans l'historique dès sa réception : il survit à son redémarrage. Au bout de dix secondes sans accord, l'API envoie `reponse_transmise` (question) ou `approbation_transmise` (plan) au même workflow.
2. **Un seul effet.** Si la mise à jour et le signal arrivent tous les deux, la première traitée est consignée ; l'autre ne fait rien. Un second envoi depuis l'écran est refusé (409) tant que le premier attend. Deux réponses parties au même instant sont départagées par un verrou PostgreSQL sur l'escalade, avant tout envoi à Temporal : la seconde reçoit 409, et l'écran montre celle qui s'applique.
3. **La base sert à dire, pas à rejouer.** `escalade.reponse_en_attente` (migration 0018) garde ce que le porteur a répondu, pour l'afficher. Temporal seul rattrape la réponse : aucune boucle de relance n'est écrite.
4. **Un refus tardif se voit.** Une réponse gardée qui ne convient plus est écartée au retour du worker : la question reste posée, l'écran et le Journal disent pourquoi.
5. **Temporal arrêté : rien n'est enregistré**, et l'écran demande de recommencer. Comme avant.

## Compatibilité

- Un historique antérieur ne contient aucun de ces signaux : il se rejoue à l'identique, sans `workflow.patched`.
- L'API et le worker se mettent à jour ensemble. Un ancien worker ignore le signal et le garde dans l'historique ; le nouveau le traite.

## Écarté

- **Consigner la réponse en base et la faire relire par un balayage** : ce serait une file et une boucle de relance écrites à la main, alors que Temporal sait garder un message.
- **Remplacer la mise à jour par le signal seul** : l'écran ne pourrait plus dire tout de suite qu'une réponse est refusée.
