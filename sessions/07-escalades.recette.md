# Recette de la session 07 — Escalades, décisions et notifications par courriel

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/07-escalades.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/07-escalades.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Scénario complet : blocage → escalade → relances → réponse → reprise | oui |
| 2 | Lire les courriels capturés par Mailpit : clairs, en français, lien direct | oui |
| 3 | Vérifier le contenu du fichier de décision | oui |
| 4 | Chaque critère d'acceptation de `sessions/07-escalades.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Répondre deux fois à la même escalade : la seconde est refusée ou consignée sans effet.
- Répondre avec une option inexistante : refus explicite.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/07-escalades.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-07] Escalades, décisions et notifications par courriel (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
