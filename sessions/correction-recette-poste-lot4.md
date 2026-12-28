# Correction transverse — recette sur le poste, lot 4

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | lot 3 et S-32 fusionnés (mêmes écrans) |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-recette-poste-lot4` |
| Recette | `sessions/correction-recette-poste-lot4.recette.md` |

## Objectif

Rendre chaque écran exact et clair : chiffres justes, libellés français, lecture facile à 1 280 px et sur téléphone.

## Entrées

- `sessions/correction-recette-poste.md` : preuves et attendus de chaque numéro.
- `rapports/31-recette-poste-mission-A.md` (branche `session/31-recette-poste`) : textes exacts relevés écran par écran.
- `docs/DESIGN.md`.

## Livrables (par priorité)

1. **Coûts et mesures** : RP-8, RP-17, RP-26, RP-36, RP-37, et la ligne « Hors sessions » de RP-43. Un abonnement n'affiche jamais « 0,00 € » comme un coût réel.
2. **État du projet** : RP-6 et RP-45 (interrupteur), RP-7, RP-16, RP-52 (vérification finale visible), RP-38.
3. **Plan, sessions, escalades** : RP-14, RP-28, RP-39, RP-49, RP-50.
4. **Téléphone** : RP-27, RP-40.
5. **Journal, recherche, réglages** : RP-31, RP-41, RP-42, le reste de RP-43, séparateurs de milliers (section 3 de la liste).
6. **RP-9 et RP-11** : adresse `127.0.0.1` et avertissement d'installation.
7. **Réserves V1 à V4 de S-32** (`rapports/32-veille-modeles.recette.md`) : modèle d'un nouvel accès mis à l'essai aussi par la commande ; « première session validée » précisé ; écrans qui s'ouvrent sans attendre une passerelle gelée ; modèle renommé puis retiré compté une seule fois.
8. **Réserves A1 à A5 du lot 3** (`rapports/correction-recette-poste-lot3.recette.md`, recette n° 2) : restauration interrompue net, signalée au démarrage avec le remède ; second worker refusé même après un redémarrage de PostgreSQL ; motif d'attente juste quand la limite est relevée worker arrêté ; masquage de « password is » et « passphrase », sans masquer un nom de variable ; un refus de GitHub inscrit une seule fois au Journal.
9. Rapport `rapports/correction-recette-poste-lot4.md` : chaque défaut corrigé avec son essai et ses captures avant et après, ou reporté avec sa raison.

## Contraintes

- Vérifier d'abord ce que les lots précédents et S-32 ont déjà corrigé.
- Composants en place, aucun nouveau style ; thèmes clair et sombre, clavier, axe-core.
- Aucun test désactivé, ignoré, supprimé ni affaibli.

## Hors périmètre

RP-25 (S-32), RP-32 (S-34), déploiement (S-27).
