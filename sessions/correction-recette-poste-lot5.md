# Correction transverse — recette sur le poste, lot 5

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | lots 1 à 4, S-32 et S-34 fusionnés |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-recette-poste-lot5` |
| Recette | `sessions/correction-recette-poste-lot5.recette.md` |

## Objectif

Rendre la sauvegarde du poste digne de confiance, puis solder les réserves mineures du lot 4 et de S-34.

## Entrées

- `sessions/correction-recette-poste.md` : RL-28 à RL-41.
- `rapports/34-fournisseurs-cle-api.recette.md` et `rapports/correction-recette-poste-lot4.recette.md`.

## Livrables (par priorité)

1. **RL-36** : sauvegarde, restauration et contrôle d'arrêt sur la base de `CADENCE_DATABASE_URL`, quel que soit son nom ; une adresse hors du conteneur du compose est refusée clairement. Essai : base au nom différent, données relues après restauration, et l'ancienne copie d'une autre base jamais prise pour la bonne.
2. **RL-37** et **RL-40**.
3. **RL-28 à RL-35**, **RL-38**, **RL-39**, **RL-41**.
4. `docs/DEVELOPPEMENT.md` : procédure du poste à jour, y compris avec un fichier d'environnement hors du dépôt.
5. Rapport `rapports/correction-recette-poste-lot5.md`.

## Contraintes

- Composants en place, aucun nouveau style. Aucun test désactivé, ignoré, supprimé ni affaibli.
- Aucun détail exploitable de RL-40 dans le dépôt ni la PR.

## Hors périmètre

Nouvelle fonction, déploiement (S-27).
