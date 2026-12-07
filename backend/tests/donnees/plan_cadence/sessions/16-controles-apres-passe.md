---
numero: "16"
titre: Contrôles après passe
phase: "C"
depend_de: ["14"]
environnement: CLOUD
secrets: []
complexite: 2
fichiers_declares:
  - backend/src/cadence/controles/
criteres:
  1: Chaque contrôle a un test qui le fait réussir et un test qui le fait échouer
  2: Un test supprimé dans une PR la fait échouer au contrôle RG-08 même si la CI est verte
  3: Un secret factice dans le diff déclenche l'escalade Sécurité
  4: CI verte ; rapport `rapports/16-controles-apres-passe.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 16 — Contrôles après passe

| Champ | Valeur |
| --- | --- |
| Phase | C — GitHub et bac à sable |
| Dépend de | 14 |
| Environnement | `CLOUD` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/16-controles-apres-passe` |
| Recette | `sessions/16-controles-apres-passe.recette.md` |

## Objectif

Après chaque passe, Cadence vérifie lui-même, sans faire confiance à l'agent, que la PR respecte le périmètre et les règles avant de la laisser avancer.

## Entrées

- `spec/SPECIFICATION.md` § 3.5 (contrôles après passe), 2.9 (RG-03, RG-08, RG-09)

## Livrables

1. Contrôles : fichiers autorisés (zones déclarées), aucun fichier de plan ou de journal modifié, nombre de tests non décroissant (artefact JUnit de la CI), recherche de secrets sur le diff, nouvelles dépendances listées et vérifiées (`osv-scanner`), taille du diff, rapport présent et conforme au modèle
2. Résultat structuré par contrôle (réussi, échec, motif) enregistré et affichable
3. Escalade Sécurité automatique en cas de secret détecté ou de vulnérabilité critique

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Chaque contrôle a un test qui le fait réussir et un test qui le fait échouer
- [ ] Un test supprimé dans une PR la fait échouer au contrôle RG-08 même si la CI est verte
- [ ] Un secret factice dans le diff déclenche l'escalade Sécurité
- [ ] CI verte ; rapport `rapports/16-controles-apres-passe.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/16-controles-apres-passe` (correction : `git checkout session/16-controles-apres-passe && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-16]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/16-controles-apres-passe.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
