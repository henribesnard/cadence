# Recette de la session 16 — Contrôles après passe

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/16-controles-apres-passe.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/16-controles-apres-passe.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Construire une PR de test qui viole chaque règle tour à tour | oui |
| 2 | Chaque critère d'acceptation de `sessions/16-controles-apres-passe.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Test renommé (pas supprimé) : ne doit pas compter comme une baisse.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/16-controles-apres-passe.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-16] Contrôles après passe (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
