---
numero: "27"
titre: Déploiement sur l'hôte et exploitation
phase: "F"
depend_de: ["25", "26"]
jalons: [H02]
environnement: HÔTE
precision_environnement: session à lancer par le porteur, prompt fourni
secrets:
  - fichier `/opt/cadence/.env` sur l'hôte
complexite: 3
fichiers_declares:
  - infra/
  - docs/
criteres:
  1: Interface joignable en HTTPS sur le sous-domaine prévu
  2: Restauration d'une sauvegarde testée et consignée
  3: Un redémarrage de l'hôte ne perd aucun workflow en cours
  4: Aucune information sensible de l'hôte dans le dépôt
  5: CI verte ; rapport `rapports/27-deploiement.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 27 — Déploiement sur l'hôte et exploitation

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 25, 26, H02 |
| Environnement | `HÔTE` (session à lancer par le porteur, prompt fourni) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | fichier `/opt/cadence/.env` sur l'hôte |
| Branche | `session/27-deploiement` |
| Recette | `sessions/27-deploiement.recette.md` |

## Objectif

Cadence tourne en production sur l'hôte choisi, derrière le reverse proxy existant, avec sauvegardes testées, Docker rootless pour les passes et une documentation d'exploitation.

## Entrées

- `docs/AUDIT-VPS.md`
- `spec/SPECIFICATION.md` § 3.12

## Livrables

1. `infra/docker-compose.prod.yml` et procédure d'installation
2. Intégration au reverse proxy existant (aucun second Caddy sur 80/443)
3. Docker rootless pour les conteneurs de passe
4. Sauvegarde quotidienne chiffrée hors site et restauration testée
5. Mise à jour sans perte (versionnement des workers)
6. `docs/EXPLOITATION.md` : démarrage, arrêt, mise à jour, restauration, rotation des secrets
7. Mode réduit documenté et activable

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Interface joignable en HTTPS sur le sous-domaine prévu
- [ ] Restauration d'une sauvegarde testée et consignée
- [ ] Un redémarrage de l'hôte ne perd aucun workflow en cours
- [ ] Aucune information sensible de l'hôte dans le dépôt
- [ ] CI verte ; rapport `rapports/27-deploiement.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Cette session se lance sur l'hôte : l'agent planificateur fournit le prompt au porteur.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/27-deploiement` (correction : `git checkout session/27-deploiement && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-27]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/27-deploiement.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
