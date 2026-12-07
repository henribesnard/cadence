---
numero: "09"
titre: API REST, authentification et flux temps réel
phase: "B"
depend_de: ["06", "07", "08"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 3
fichiers_declares:
  - backend/src/cadence/api/
criteres:
  1: Toute route métier refuse un appel non authentifié (test paramétré sur toutes les routes)
  2: Le client TypeScript généré compile
  3: Un événement de transition arrive sur le flux SSE en moins d'une seconde en test local
  4: L'export CSV du journal respecte les filtres
  5: CI verte ; rapport `rapports/09-api-authentification.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 09 — API REST, authentification et flux temps réel

| Champ | Valeur |
| --- | --- |
| Phase | B — Interface |
| Dépend de | 06, 07, 08 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/09-api-authentification` |
| Recette | `sessions/09-api-authentification.recette.md` |

## Objectif

L'API de la spécification est disponible, documentée en OpenAPI, protégée par une authentification forte, et pousse les événements au tableau de bord en temps réel.

## Entrées

- `spec/SPECIFICATION.md` § 3.10, 2.7 (actions), 2.10 (sécurité)

## Livrables

1. Routes FastAPI : projets, sessions, passes, escalades (réponse), jalons (lever), réglages, pause, reprise, arrêt d'urgence, journal (filtrable, export CSV)
2. Authentification OIDC (connexion GitHub) + second facteur, sessions courtes, liste blanche des comptes autorisés ; journal d'audit des actions humaines
3. Flux SSE par projet (événements typés), reprise après coupure (Last-Event-ID)
4. Schéma OpenAPI publié et client TypeScript généré dans `web/src/api/` (script)
5. Tests : contrats de chaque route, droits, SSE

## Hors périmètre

Webhooks GitHub (14), interface (10 à 13).

## Critères d'acceptation

- [ ] Toute route métier refuse un appel non authentifié (test paramétré sur toutes les routes)
- [ ] Le client TypeScript généré compile
- [ ] Un événement de transition arrive sur le flux SSE en moins d'une seconde en test local
- [ ] L'export CSV du journal respecte les filtres
- [ ] CI verte ; rapport `rapports/09-api-authentification.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucune valeur de secret n'est renvoyée par l'API, même aux administrateurs (`secret_ref` ne renvoie que des noms).

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/09-api-authentification` (correction : `git checkout session/09-api-authentification && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-09]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/09-api-authentification.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
