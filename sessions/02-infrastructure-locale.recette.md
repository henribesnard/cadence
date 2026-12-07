# Recette de la session 02 — Infrastructure locale : PostgreSQL, Temporal et configuration

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/02-infrastructure-locale.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/02-infrastructure-locale.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer le premier critère depuis un clone propre, infra arrêtée au départ | oui |
| 2 | Rejouer le test de reprise trois fois de suite : stable | oui |
| 3 | Supprimer une variable obligatoire : message explicite | oui |
| 4 | `docker compose config` : aucun port sur 0.0.0.0, noms préfixés `cadence` | oui |
| 5 | Chaque critère d'acceptation de `sessions/02-infrastructure-locale.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Arrêter PostgreSQL pendant le test : l'erreur est claire, pas de blocage silencieux.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/02-infrastructure-locale.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-02] Infrastructure locale : PostgreSQL, Temporal et configuration (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
