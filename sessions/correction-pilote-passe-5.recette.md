# Recette de la correction transverse — défauts de la passe 5 du pilote réel

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-pilote-passe-5.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-pilote-passe-5.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | D-P5-4 : avec le catalogue du pilote jamais évalué, un projet de 5 sessions demande **une** décision de niveau, pas une par recette ; révocation effective ; aucun abaissement automatique. | oui |
| 2 | D-P5-1 : chaque option de chaque escalade fait ce que dit son texte ; le recetteur refait le tableau lui-même. | oui |
| 3 | I12 : activité → pas de déconnexion ; inactivité et durée maximale → déconnexion ; annonce avant l'expiration. | oui |
| 4 | D-P5-5, D-P5-2, D-P5-3, D-P5-6, R2, R3, R4, I13, I14 : corrigés avec test, ou reportés avec une raison recevable. | oui |
| 4 bis | Consigne de recette : risques déclarés par le développeur transmis et éprouvés, essais hors checklist exigés ; une recette sans ces essais est rejetée avec un motif ; aucune recette correcte d'un agent réel qui formule autrement n'est rejetée (piège de D-P4-2). | oui |
| 5 | RG-02 et RG-10 non affaiblies. | oui |
| 6 | Rejeu d'historiques produits par le code de `main` d'avant la PR, sans écart. | oui |
| 7 | Suite complète, bout en bout et CI verts ; aucun test désactivé, ignoré ni affaibli. | oui |
| 8 | Interface lisible et conforme à la charte, à 1 280 px et sur mobile. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
