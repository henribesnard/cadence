# Session 32 — Veille des modèles des fournisseurs

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 21, 30, lot 2 des corrections de la recette sur le poste |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/32-veille-modeles` |

## Objectif

Demande du porteur du 2026-12-25 : Cadence repère d'elle-même les nouveaux modèles des fournisseurs et les propose. Le porteur les ajoute depuis l'interface, sans terminal.

## Entrées

- `sessions/correction-recette-poste.md`, RP-25.
- `spec/SPECIFICATION.md`, « Sélection automatique du modèle » ; ADR de la sélection des modèles et des réglages.
- `backend/src/cadence/catalogue/` : la construction du catalogue, la lecture des listes de Mistral et d'OpenRouter et l'évaluation **existent déjà** ; à réutiliser.
- Documentation officielle à jour de chaque fournisseur : liste des modèles, dates de retrait, tarifs ; et, pour les abonnements, la façon dont la CLI officielle annonce ses modèles.

## Livrables

1. **Vérification périodique** des accès déclarés, une fois par jour, par un workflow planifié de Temporal ; bouton « Vérifier maintenant ». Un fournisseur injoignable ne gêne ni les autres ni les projets.
2. **Ce qui a changé** : modèle nouveau, annoncé obsolète ou retiré, tarif modifié. Une seule annonce par changement, dans l'interface et dans le récapitulatif quotidien, jamais un courriel immédiat, sauf si un modèle **utilisé** va disparaître.
3. **Ajout en un clic** dans « Agents et modèles » : le porteur choisit l'accès et confirme. Modifier la liste des modèles d'un accès existant devient possible (ajout, retrait), sans ressaisir la clé.
4. **Rien d'automatique** : aucun modèle n'est utilisé sans l'accord du porteur. Un modèle ajouté commence au niveau 1 ; l'écran le dit, et propose son évaluation sur les sessions de référence en annonçant son coût.
5. **Abonnements** : un modèle présent dans l'API d'un fournisseur ne l'est pas forcément dans son abonnement. Ne proposer que ce que la CLI officielle annonce ou qu'un essai volontaire confirme ; sinon le dire.
6. Un modèle retiré par son fournisseur n'est plus choisi ; une passe qui en dépendait est expliquée au porteur.
7. ADR, spécification et documentation à jour ; rapport `rapports/32-veille-modeles.md`.

## Critères d'acceptation

1. Avec des listes enregistrées, un nouveau modèle est annoncé une fois, ajouté en un clic, visible au catalogue au niveau 1 et choisi seulement pour une session de complexité 1.
2. Aucun changement : aucune annonce, aucune écriture inutile.
3. Liste vide, tronquée, illisible ou fournisseur en panne : aucun modèle retiré à tort.
4. Aucune clé affichée ni journalisée ; aucun appel facturé sans accord du porteur.
5. Tarif absent : dit « inconnu », jamais 0.

## Hors périmètre

Ajouter un fournisseur nouveau, évaluation automatique, changement de la règle de choix.
