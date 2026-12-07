# Recette de la session 03 — Modèle de données et journal des événements

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/03-modele-donnees.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/03-modele-donnees.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Migrations montante, descendante, montante sur base vide | oui |
| 2 | Tenter UPDATE/DELETE sur `evenement` en SQL brut : refusé | oui |
| 3 | Créer une table de test sans `organisation_id` : le test échoue | oui |
| 4 | Comparer les tables et colonnes à la spécification § 3.3 ; écarts justifiés dans la PR | oui |
| 5 | Chaque critère d'acceptation de `sessions/03-modele-donnees.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Insérer une session en double (même projet, même numéro) : refusé.
- Supprimer un projet ayant des sessions : comportement explicite (refus ou cascade documentée).

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/03-modele-donnees.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-03] Modèle de données et journal des événements (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
