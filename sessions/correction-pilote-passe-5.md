# Correction transverse — défauts de la passe 5 du pilote réel (S-26)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | correction #39 (fusionnée) ; aucun jalon |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-pilote-passe-5` |
| Recette | `sessions/correction-pilote-passe-5.recette.md` |

## Objectif

Le pilote a mené 5 sessions sur 5 à la fusion. Corriger ce qui a coûté des interventions inutiles au porteur ou faussé une information.

## Entrées

- `rapports/26-pilote-reel.md` sur la branche `session/26-pilote-reel` (PR #33) : tableau « Pilote réel, passe 5 » et section « Passe 5 ». **Le rapport fait foi.** Si la PR #33 est déjà fusionnée, le lire sur `main`.
- `rapports/correction-pilote-passe-4.recette.md` : réserves R2, R3, R4.
- `spec/SPECIFICATION.md` (§ 2.6, 3.5, RG-02, RG-06), ADR 0014 si elle traite des sessions de l'API, ADR 0018.

## Livrables (par priorité)

1. **D-P5-4** : une seule décision du porteur suffit pour un projet. L'escalade « Aucun modèle disponible » propose aussi « Accepter un niveau inférieur **pour tout le projet** », appliquée aux sessions suivantes, visible et révocable dans Réglages. Pas d'abaissement automatique (§ 3.5). Si le niveau en recette doit monter par les résultats réels (§ 3.5, point 2), la mesure doit être fiable : cinq verdicts « validée » ne prouvent pas à eux seuls qu'un recetteur est bon. Sinon, reporter avec la raison. ADR 0018 à jour.
2. **D-P5-1** : « Laisser la session bloquée » la laisse bloquée. Vérifier **toutes** les options de **toutes** les escalades : chacune fait ce que dit son texte (tableau dans le rapport). Une session laissée bloquée peut être reprise plus tard par le porteur.
3. **I12** : la session de l'interface est prolongée par l'activité, avec une durée maximale absolue, et une expiration proche est annoncée. Choix justifié du point de vue de la sécurité ; aucun mécanisme maison si la bibliothèque en place le couvre.
4. **D-P5-5** : la consigne dit comment ouvrir la PR avec les outils présents dans chaque image, et comment vérifier son accès.
5. **D-P5-2** : consommation de Vibe mesurée si la CLI officielle la publie (à vérifier à la source) ; sinon affichée « non mesurée », jamais 0.
6. **D-P5-3** : le commentaire « non vérifié » ne répète pas ce que la PR liste déjà à l'identique ; RG-10 reste entière. **D-P5-6** : consigne de reprise fondée sur l'état lu.
7. **R2** de #39 : le prompt de recette ne liste plus de fichiers modifiables autres que le rapport. **R3** : colonne « Mise à jour » à 1 280 px. **R4** : `uv` dans l'image Vibe.
8. **I13** (capture du porteur, 22/12) : l'écran Sessions n'affiche que le modèle de la dernière passe (celui de la recette) à côté du coût total, ce qui attribue à Vibe la consommation de Claude. Montrer le modèle du développement et celui de la recette. **I14** : « 0,5 $ » au lieu de « 0,50 $ ».
9. **R3 de la recette de S-26** (`rapports/26-pilote-reel.recette.md`, ajouté le 22/12) : cinq recettes sans réserve ont manqué deux pertes de données (P1, P2). La consigne de recette transmet les risques, limites et « non vérifié » déclarés par le développeur, et demande de les éprouver un par un ; elle exige des essais hors checklist, en visant d'abord la perte de données et les entrées inattendues. Le compte rendu de recette porte ces essais ; leur absence est traitée comme une recette incomplète, par du code. Conséquence pour D-P5-4 : ces cinq verdicts ne justifient pas de relever le niveau de Vibe.
10. Rapport `rapports/correction-pilote-passe-5.md` : chaque défaut corrigé (avec test) ou reporté (avec raison).

## Contraintes

- Toute modification d'un workflow qui change une décision ou une commande passe par `workflow.patched`, avec un test de rejeu d'historiques produits par le code de `main`.
- « Ne pas réinventer » : Temporal et les bibliothèques en place. Aucun test désactivé, ignoré ni affaibli.

## Hors périmètre

- Clôture d'un projet (session 29) ; exigences du porteur sur les quotas (session d'évolution à venir).
