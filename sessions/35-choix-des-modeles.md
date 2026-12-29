# Session 35 — Choix des modèles : clair et sans doublon

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 32, 33, 34, lot 5 des corrections de la recette sur le poste |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/35-choix-des-modeles` |
| Recette | `sessions/35-choix-des-modeles.recette.md` |

## Objectif

Le porteur choisit un modèle en comprenant ce qu'il choisit : son niveau, son prix, son accès, et sans voir deux fois le même.

## Constats du porteur sur son poste (2026-12-29)

- La liste « Modèle de l'assistant » ne montre que des noms.
- `mistral-5-flash` et `mistral-5-0-flash`, `mistral-large-4` et `mistral-large-4-0` sont proposés séparément. Six modèles ajoutés d'un coup, alors qu'il en voulait un ou deux.
- « En service » ne s'affiche que sur l'accès par clé d'API : le porteur a cru que ses abonnements ne servaient pas.
- « Rien de nouveau » ne dit pas où voir les modèles déjà publiés, alors que « Gérer », « Modifier les modèles » les montre.
- Prix saisis en euros à la place de dollars, à côté de prix déjà convertis : rien ne l'a signalé.
- Un modèle ajouté pour l'assistant est aussitôt autorisé pour les agents, sans que ce soit dit.

## Livrables (par priorité)

1. **Modèle de l'assistant** : pour chaque modèle, le niveau, le prix indicatif d'une question et l'accès ; « Automatique » nomme celui qu'il prendrait. Un modèle qui ne peut pas répondre dit pourquoi. Liste d'un seul modèle : comment en ajouter un.
2. **Un modèle, une ligne** : les noms que le fournisseur déclare équivalents sont regroupés à l'ajout, dans Réglages et dans le choix de l'assistant, avec les autres noms en petit. Seules les équivalences publiées par le fournisseur comptent, jamais une ressemblance de nom. Les noms déjà ajoutés, leurs exclusions, tarifs, dépenses et mesures restent justes ; aucune suppression silencieuse.
3. **À l'ajout** : dire que le modèle servira aussi aux agents, et proposer « pour l'assistant seulement » (exclu des agents dès l'ajout).
4. **État des accès** : un abonnement et une clé d'API disent tous deux clairement s'ils sont utilisables, d'après ce que Cadence sait vraiment.
5. **« Nouveautés des fournisseurs »** : un lien vers les modèles déjà publiés de chaque accès.
6. **Tarifs** : devise proposée d'après la source du fournisseur quand elle est connue, équivalent en euros affiché pendant la saisie, et avertissement non bloquant si deux noms du même modèle ont des prix différents.
7. **Documentation** : `docs/DEVELOPPEMENT.md` dit que la sauvegarde ne reconnaît une API seule que sur le port 8000 (réserve du lot 5).
8. Rapport `rapports/35-choix-des-modeles.md`, avec captures à 1 280 px et 390 px.

## Contraintes

- Composants en place, aucun nouveau style ; thèmes clair et sombre, clavier, axe-core.
- Aucun prix ni niveau inventé : inconnu s'affiche « inconnu ».
- L'exclusion, les plafonds et la garde de la passerelle ne sont jamais affaiblis.
- Migration seulement si elle est nécessaire, additive.
- Aucun test désactivé, ignoré, supprimé ni affaibli.

## Hors périmètre

Évaluation automatique des modèles, nouveaux fournisseurs, déploiement (S-27).
