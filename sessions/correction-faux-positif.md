# Correction transverse — « Faux positif vérifié » qui ne tient pas

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | correction #40 et session 29 (fusionnées) ; aucun jalon |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-faux-positif` |
| Recette | `sessions/correction-faux-positif.recette.md` |

## Objectif

Demande du porteur du 23/12/2026, réserve R2 de `rapports/correction-pilote-passe-5.recette.md` : quand il répond « Faux positif vérifié » à une alerte Sécurité, la même alerte ne doit plus revenir à chaque passe.

## Critères d'acceptation

- [x] Après « Faux positif vérifié », la passe suivante n'est plus arrêtée par la même alerte, même si la ligne s'est déplacée.
- [x] Un nouveau secret, un texte modifié ou un autre fichier lève toujours une alerte.
- [x] Les autres réponses n'écartent rien ; seules les alertes montrées au porteur sont écartées.
- [x] Les alertes écartées restent visibles dans le résultat du contrôle, sans valeur de secret.
- [x] Les historiques du code de `main` se rejouent sans écart.
