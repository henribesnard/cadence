# Recette de la session 17 — Passerelle LLM et mesure des coûts

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/17-passerelle-llm.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/17-passerelle-llm.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Rejouer les tests sur faux fournisseur | oui |
| 2 | Si H03 : appel réel de faible coût et vérification du coût enregistré | non |
| 3 | Chaque critère d'acceptation de `sessions/17-passerelle-llm.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Réutiliser une clé virtuelle après la fin de sa passe : refus.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/17-passerelle-llm.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-17] Passerelle LLM et mesure des coûts (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
