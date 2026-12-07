# Recette de la session 06 — Workflows de pilotage et agent simulé

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/06-workflows-simulation.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/06-workflows-simulation.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer le test du projet jouet simulé trois fois | oui |
| 2 | Tuer le worker au milieu du test puis le relancer : fin correcte, pas de doublon de passe | oui |
| 3 | Lire le journal `evenement` d'une exécution : histoire complète et compréhensible | oui |
| 4 | Chaque critère d'acceptation de `sessions/06-workflows-simulation.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Scénario où l'agent de recette tente un commit de code : la recette est invalidée et relancée (RG-03).

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/06-workflows-simulation.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-06] Workflows de pilotage et agent simulé (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
