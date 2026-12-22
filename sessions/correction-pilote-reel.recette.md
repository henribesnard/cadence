# Recette de la correction transverse — défauts du pilote réel (pilotage et API)

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-pilote-reel.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-pilote-reel.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | D-P3-4 : un essai fait conclure une passe de planification (critique puis plan) à un adaptateur réel (CLI d'abonnement et moteur neutre, CLI ou modèle factices) ; il échoue sur l'ancien code (contre-épreuve). | oui |
| 2 | Compatibilité Temporal : si le code d'un workflow a changé, `workflow.patched` (ou équivalent du SDK) et un test de rejeu d'un historique antérieur ; sinon, aucun changement de workflow (lecture du diff). | oui |
| 3 | D-P3-3 : échec permanent au démarrage → pas de relance infinie, passe en échec, escalade Technique explicite ; mécanisme de relance de Temporal, pas de boucle maison. | oui |
| 4 | D-P3-5 : planification possible sur un dépôt qui ne contient que `spec/`. | oui |
| 5 | R1 : `simule` absent du worker de production ; une ligne `simule` ne contourne ni accès ni budget. | oui |
| 6 | Chaque défaut de la liste de la session est corrigé avec un test ou reporté avec une raison (rapport) ; le recetteur vérifie la liste contre le récapitulatif de `rapports/26-pilote-reel.md` (PR #33). | oui |
| 7 | Suite complète et bout en bout verts en local ; CI verte ; aucun test désactivé, ignoré ni affaibli. | oui |
| 8 | Procédure de reprise de la passe 4 de S-26 présente et cohérente. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
