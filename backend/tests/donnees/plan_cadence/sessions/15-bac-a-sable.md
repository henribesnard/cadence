---
numero: "15"
titre: Runner de passes et proxy de sortie
phase: "C"
depend_de: ["06"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 3
fichiers_declares:
  - backend/src/cadence/bac_a_sable/
  - infra/
criteres:
  1: Tous les scénarios de sécurité échouent pour l'attaquant (tests)
  2: Une passe de test joint un domaine autorisé avec un en-tête injecté, et le conteneur ne contient que la fausse valeur (test)
  3: Le conteneur est supprimé en fin de passe, y compris après un échec (test)
  4: 'Mode réduit : une seule passe à la fois configurable (spécification, audit VPS)'
  5: CI verte ; rapport `rapports/15-bac-a-sable.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 15 — Runner de passes et proxy de sortie

| Champ | Valeur |
| --- | --- |
| Phase | C — GitHub et bac à sable |
| Dépend de | 06 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/15-bac-a-sable` |
| Recette | `sessions/15-bac-a-sable.recette.md` |

## Objectif

Chaque passe tourne dans un conteneur éphémère isolé, dont la sortie réseau passe par un proxy qui filtre les domaines et injecte les secrets associés à la passe, sans que le conteneur ne voie jamais une vraie clé.

## Entrées

- `spec/SPECIFICATION.md` § 3.7, 3.2
- Résultat du test Vibe du 06/12/2026 (spécification § 4.3) : injection par proxy validée

## Livrables

1. Runner : création, quotas CPU, mémoire, disque, délai ; système de fichiers jetable ; aucun accès au socket Docker de l'hôte ; utilisateur non privilégié ; compatible Docker rootless
2. Images de passe de base (Python, Node) avec git et les CLI d'agents installables
3. Proxy de sortie : liste de domaines par passe, jeton de passe, injection d'en-têtes par passe et par domaine (plusieurs secrets pour un même domaine possibles), journal des requêtes refusées
4. Choix de la technologie du proxy justifié (ADR)
5. Scénarios de sécurité automatisés : domaine interdit, lecture d'une variable de secret, tentative d'accès au socket Docker, dépassement de mémoire

## Hors périmètre

Passerelle LLM (17), adaptateurs réels (19, 20).

## Critères d'acceptation

- [ ] Tous les scénarios de sécurité échouent pour l'attaquant (tests)
- [ ] Une passe de test joint un domaine autorisé avec un en-tête injecté, et le conteneur ne contient que la fausse valeur (test)
- [ ] Le conteneur est supprimé en fin de passe, y compris après un échec (test)
- [ ] Mode réduit : une seule passe à la fois configurable (spécification, audit VPS)
- [ ] CI verte ; rapport `rapports/15-bac-a-sable.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Ne jamais monter le socket Docker dans un conteneur de passe.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/15-bac-a-sable` (correction : `git checkout session/15-bac-a-sable && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-15]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/15-bac-a-sable.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
