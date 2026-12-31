# Session 39 — Corrections en attente (lot 6)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 34, 35, 36 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/39-corrections-lot-6` |
| Recette | `sessions/39-corrections-lot-6.recette.md` |

## Objectif

Corriger les réserves des dernières recettes et les gênes constatées pendant la mise en service du serveur. Aucune ne bloque ; ensemble, elles font hésiter le porteur.

## À corriger (par priorité)

| # | Origine | Défaut | Attendu |
| --- | --- | --- | --- |
| L6-1 | S-35, suites | RG-02 compare des noms : un même modèle sous deux noms peut développer et recetter la même session | Comparer le modèle réel, avec les équivalences de l'ADR 0031 |
| L6-2 | Mise en service | L'image du moteur neutre n'a ni `uv` ni Node.js : l'agent ne peut pas lancer les tests d'un projet qui s'en sert | Mêmes outils que l'image Claude Code, mêmes versions épinglées ; image Vibe : Node.js aussi |
| L6-3 | S-35, R1 | Passerelle arrêtée : l'assistant dit encore quel modèle répond | Dire que rien ne répond, et pourquoi |
| L6-4 | S-35, R2 | « En service » et « Clé manquante » affichés ensemble sur un abonnement | Un seul état |
| L6-5 | S-35, R3 | Nom de tête d'un modèle différent selon l'écran | Le même partout |
| L6-6 | S-35, R4 | Répétitions, « Enregistrée » pour un abonnement, avertissement de prix loin de sa ligne, liste au bord droit à 390 px | Corrigés, captures à l'appui |
| L6-7 | Mise en service | Après un transfert, les lignes de courriel à remplir manquent dans les réglages du serveur | Posées vides et commentées, sans jamais écraser une valeur |
| L6-8 | Mise en service | `cadence confirmer-cle` : une réponse vide donne « ce n'est pas la fin de la clé » et envoie tout recommencer | Réponse vide ou de mauvaise longueur : reposer la question, avec la commande qui lit ces 6 caractères sous Windows, macOS et Linux |
| L6-9 | S-36, R1 | `shellcheck` récent : `SC2337`, `SC2336`, `SC2329` dans les scripts du serveur | Corrigés à la source, sans exception ajoutée |
| L6-10 | S-36, R2 | Sur le poste, le compte de la passerelle réutilise le mot de passe de la base principale | Séparé, ou justifié si le coût dépasse le gain ; un poste existant continue de démarrer |
| L6-11 | Lot 5, réserves | `docs/DEVELOPPEMENT.md` ne dit pas qu'une API lancée avec `--port` est à arrêter avant une copie ; le renvoi de `127.0.0.1` vers `localhost` avec l'écran demandé n'a pas d'essai | Une ligne et un essai |
| L6-12 | S-32, R1 à R3 et V1 à V4 | Réserves mineures | Vérifier lesquelles subsistent, corriger celles-là, le dire pour les autres |
| L6-13 | Mise en service | `docs/EXPLOITATION.md` : clé SSH du côté Windows quand le poste est sous WSL ; poste déjà arrêté avant la mise en pause | Décrits, avec des commandes sur une seule ligne |

Pour chaque défaut : le reproduire d'abord, puis un essai qui échoue avant et passe après, quand c'est possible.

## Contraintes

- **Aucune migration de base** : S-38 en ajoute une en parallèle. Un défaut qui en demanderait une est reporté et signalé.
- S-38 travaille en même temps sur l'ajout d'un accès, la création d'un projet et le démarrage : ne modifier ces écrans que pour les points ci-dessus, au plus près.
- La PR #58 (S-27) corrige déjà l'adresse de retour de la connexion GitHub dans `docs/EXPLOITATION.md` et `infra/serveur/cadence.sh` : ne pas la refaire.
- Un serveur en service se met à jour sans action manuelle ; images reconstruites par la commande habituelle, taille et durée relevées.
- Aucun test désactivé, ignoré, supprimé ni affaibli.

## Critères d'acceptation

1. Chaque ligne du tableau est corrigée et prouvée, ou reportée avec sa raison.
2. Dans chaque image d'agent, `uv`, `node` et `npm` répondent sous le compte de la passe, sur un système en lecture seule.
3. Deux noms d'un même modèle ne peuvent plus développer et recetter la même session, y compris pour des accès déjà enregistrés.
4. Mise à jour d'un serveur en service essayée ; rapport `rapports/39-corrections-lot-6.md`.
