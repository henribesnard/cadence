# Recette de la session 05 — Format du plan et des fichiers de session

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/05-format-plan.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/05-format-plan.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Importer un plan valide de 5 sessions puis régénérer la ROADMAP | oui |
| 2 | Plan avec cycle, dépendance inconnue, numéro en double : trois refus explicites | oui |
| 3 | Relire `docs/FORMAT-PLAN.md` : un humain peut écrire un plan sans lire le code | non |
| 4 | Chaque critère d'acceptation de `sessions/05-format-plan.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- En-tête YAML malformé : message avec numéro de ligne.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/05-format-plan.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-05] Format du plan et des fichiers de session (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
