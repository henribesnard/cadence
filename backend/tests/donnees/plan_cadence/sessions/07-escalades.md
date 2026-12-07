---
numero: "07"
titre: Escalades, décisions et notifications par courriel
phase: "A"
depend_de: ["06"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - backend/src/cadence/pilotage/
  - backend/src/cadence/notifications/
  - backend/src/cadence/domaine/
criteres:
  1: Une escalade sans réponse est relancée à 24 h puis 72 h et reste ouverte (test en temps simulé)
  2: Une réponse débloque la session et produit le fichier de décision avant la reprise
  3: Les catégories Sécurité et Budget partent immédiatement, les autres dans le récapitulatif
  4: Aucun courriel ne contient de valeur de secret (test sur les gabarits)
  5: CI verte ; rapport `rapports/07-escalades.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 07 — Escalades, décisions et notifications par courriel

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 06 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/07-escalades` |
| Recette | `sessions/07-escalades.recette.md` |

## Objectif

Une escalade se crée, se notifie, se relance à 24 h et 72 h, se résout par une réponse du porteur, et la décision est consignée en fichier ADR avant d'être réinjectée dans les passes suivantes.

## Entrées

- `spec/SPECIFICATION.md` § 2.6, 2.8

## Livrables

1. `EscaladeWorkflow` : création, notification, relances, attente du signal de réponse, annulation
2. Catégories et effets de la spécification (session bloquée, aucun lancement, etc.)
3. Écriture de la décision `decisions/AAAA-MM-JJ-titre.md` dans le dépôt produit (via le faux dépôt jusqu'à 14)
4. Notifieur courriel (SMTP ; Mailpit en dev) avec gabarits français et lien direct, sans secret
5. Récapitulatif quotidien des escalades non urgentes ; envoi immédiat pour Sécurité et Budget
6. Tests en temps simulé des relances et du regroupement

## Hors périmètre

Réponse par issue GitHub (14), Slack/ntfy (25), écran (12).

## Critères d'acceptation

- [ ] Une escalade sans réponse est relancée à 24 h puis 72 h et reste ouverte (test en temps simulé)
- [ ] Une réponse débloque la session et produit le fichier de décision avant la reprise
- [ ] Les catégories Sécurité et Budget partent immédiatement, les autres dans le récapitulatif
- [ ] Aucun courriel ne contient de valeur de secret (test sur les gabarits)
- [ ] CI verte ; rapport `rapports/07-escalades.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Une décision n'est jamais déduite du silence (spécification § 2.6).

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/07-escalades` (correction : `git checkout session/07-escalades && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-07]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/07-escalades.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
