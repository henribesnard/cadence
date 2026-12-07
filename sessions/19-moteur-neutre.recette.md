# Recette de la session 19 — Adaptateur moteur neutre (OpenHands)

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/19-moteur-neutre.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/19-moteur-neutre.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer le test d'intégration | oui |
| 2 | Si H03 : rejouer l'essai réel et relire la PR produite | non |
| 3 | Chaque critère d'acceptation de `sessions/19-moteur-neutre.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- L'agent ne produit pas de compte rendu : passe en échec technique, relancée une fois.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/19-moteur-neutre.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-19] Adaptateur moteur neutre (OpenHands) (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
