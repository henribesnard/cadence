# Recette de la session 04 — Machine à états et règles de gestion (domaine pur)

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/04-machine-etats.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/04-machine-etats.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Lister les transitions de la spécification § 2.2 et vérifier leur présence dans la table | oui |
| 2 | Lancer les tests par propriétés avec un nombre d'exemples augmenté | oui |
| 3 | Vérifier la traçabilité RG-01 à RG-12 → tests | oui |
| 4 | Chaque critère d'acceptation de `sessions/04-machine-etats.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Envoyer un verdict à une session `PLANIFIEE` : erreur explicite.
- Troisième recette refusée : la session part en `BLOQUEE` avec une escalade demandée ; aucune quatrième recette sans décision humaine (lecture de RG-05 précisée le 2026-12-07).

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/04-machine-etats.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-04] Machine à états et règles de gestion (domaine pur) (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
