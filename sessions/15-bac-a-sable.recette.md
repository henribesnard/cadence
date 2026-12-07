# Recette de la session 15 — Runner de passes et proxy de sortie

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/15-bac-a-sable.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/15-bac-a-sable.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer les scénarios de sécurité | oui |
| 2 | Écrire un scénario d'attaque supplémentaire non prévu par la PR et le lancer | oui |
| 3 | Chaque critère d'acceptation de `sessions/15-bac-a-sable.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Requête vers une adresse IP directe ou un domaine voisin d'un domaine autorisé : refusée.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/15-bac-a-sable.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-15] Runner de passes et proxy de sortie (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
