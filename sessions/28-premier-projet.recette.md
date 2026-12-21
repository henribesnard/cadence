# Recette de la session 28 — Premier vrai projet : Ma petite école

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/28-premier-projet.md` |
| Environnement | identique à la session recettée |
| Secrets | identiques à la session recettée |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/28-premier-projet.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout <branche-de-la-PR> && git pull
```

Puis rejouer depuis zéro les commandes d'installation et de test indiquées dans la PR, dans un environnement propre. Pour `henribesnard/ma-petite-ecole`, lecture seule : tu ne pousses rien sur ce dépôt.

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Les GitHub Apps de production sont installées sur `ma-petite-ecole` seulement, avec les permissions de `docs/GITHUB-APPS.md`, ni plus ni moins | oui |
| 2 | Le rapport de critique de la spécification existe ; chaque question *bloquante* a une réponse du porteur tracée dans le journal des événements de Cadence avant la PR `[PLAN]` | oui |
| 3 | La PR `[PLAN]` de `ma-petite-ecole` a été produite par le planificateur (pas écrite à la main), est valide au format 05 (`docs/FORMAT-PLAN.md`), a été approuvée par le porteur, et aucune session n'a démarré avant son approbation (horodatages du journal) | oui |
| 4 | Le plan chargé dans Cadence est identique à celui de la PR `[PLAN]` fusionnée (sessions, dépendances, jalons) | oui |
| 5 | Au moins une session de `ma-petite-ecole` est `FUSIONNÉE` : passes de développement et de recette par des agents distincts, CI verte au moment de la fusion, fusion par l'Orchestrateur ; le journal des événements le montre de bout en bout | oui |
| 6 | Aucune passe de production n'a utilisé l'adaptateur Vibe tant que H04 n'est pas levé | oui |
| 7 | Le rapport après deux semaines donne sessions menées, coûts, escalades et ajustements, chiffres recoupés avec le tableau de bord | oui |
| 8 | Aucun secret, détail d'infrastructure ni extrait substantiel de la spécification privée de `ma-petite-ecole` dans la PR ou les rapports | oui |
| 9 | Chaque critère d'acceptation de `sessions/28-premier-projet.md` est vérifié par toi-même, preuve à l'appui | oui |

## Essais négatifs

- Vérifier qu'une session de `ma-petite-ecole` ne peut pas démarrer sur un plan non approuvé (journal ou essai sur une copie de plan, sans toucher à la production).
- Chercher au moins un cas limite non couvert par les tests de la PR et le documenter.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° X » du journal dans `ROADMAP.md`, puis récupérer la branche de la PR.
- **Fin** : pousser `rapports/28-premier-projet.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR (squash, `[S-28] Premier vrai projet : Ma petite école (#X)`) puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
