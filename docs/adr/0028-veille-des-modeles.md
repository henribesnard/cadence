# ADR 0028 — Veille des modèles des fournisseurs

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 32, en attente de recette) |
| Date | 2026-12-27 |
| Contexte | `sessions/32-veille-modeles.md` (RP-25) ; `spec/SPECIFICATION.md` § 3.5 ; ADR 0014, 0017, 0018, 0020, 0025 |

## Contexte

Les fournisseurs ajoutent, retirent et retarifent leurs modèles sans prévenir. Le catalogue n'était lu qu'à la main, par une commande. Le porteur veut être prévenu et ajouter un modèle en un clic, sans que rien soit utilisé sans son accord.

## Décisions : lire

1. **Temporal planifie, une activité par fournisseur.** `VeilleModelesWorkflow` tourne chaque jour (Schedule `cadence-veille-modeles`, 04:20 UTC) ou au clic sur « Vérifier maintenant ». Les lectures vont en parallèle : une panne n'en retient aucune autre, et aucun workflow de projet n'attend celui-ci.
2. **Clé d'API : la liste publiée**, par les lecteurs existants de Mistral et d'OpenRouter (`catalogue/sources.py`), pages suivantes comprises.
3. **Abonnement : ce que la CLI officielle annonce**, dans son image de passe, sans envoyer de message. Claude Code répond à la demande `initialize` de l'Agent SDK ; `vibe-acp` donne les choix de sa session. Aucune image à reconstruire. Ce que la CLI n'annonce pas ne s'ajoute qu'après un test volontaire réussi.
4. **La clé est lue dans le coffre par le worker**, au dernier moment, et ne sort que dans l'en-tête HTTP. Elle n'est ni dans l'historique Temporal, ni dans une erreur, ni en base.

## Décisions : comparer

5. **La première lecture est un point de départ.** Elle n'annonce que ce qui touche un modèle déjà utilisé. Sinon, OpenRouter annoncerait 496 nouveautés.
5 bis. **Un modèle, plusieurs noms.** Un nom utilisé reste valable tant que le fournisseur le publie, comme nom principal ou comme alias. Un nom stable (`grand-latest`) qui passe à la version suivante n'est donc ni une menace ni un retrait. L'exclusion suit tous les noms : un modèle exclu n'est pas proposé sous un autre.
6. **Dans le doute, rien n'est retiré.** Liste vide, tronquée, illisible, refusée ou fournisseur en panne : l'état précédent reste, et l'écran dit pourquoi. Une chute brutale de la liste doit durer avant d'être crue. Un modèle absent d'une lecture n'est retiré qu'après confirmation par une lecture suivante, ou dès sa date de retrait publiée.
7. **Une annonce, une fois.** La liste, les annonces et le retrait s'écrivent dans la même transaction : une activité rejouée n'annonce rien de plus. Aucun changement : aucune écriture d'annonce ni d'événement.
8. **Un prix absent est « inconnu », jamais 0.** Mistral ne publie pas ses prix dans son API. Les prix lus servent à informer ; la grille tarifaire reste seule à compter les dépenses.

## Décisions : prévenir et agir

9. **Deux chemins.** Un modèle **utilisé** qui va disparaître : courriel immédiat, par un workflow détaché. Tout le reste : l'écran, puis le récapitulatif du jour. Le récapitulatif en cours est prévenu par un **signal** : aucune étape nouvelle dans les workflows existants, donc ni `patched`, ni historique à migrer.
10. **Rien n'est automatique.** Le porteur choisit l'accès et confirme. Le modèle entre au catalogue au niveau 1. Un modèle exclu n'est ni annoncé, ni ajoutable.
11. **Un modèle retiré n'est plus choisi** (`agent.retire_le`) et garde son historique. Une session qui n'a plus de candidat s'arrête avec cette raison et un remède. Pour un abonnement, « plus annoncé » n'est pas « retiré » : le porteur est invité à le tester.
11 bis. **La passerelle dit ce qu'elle sert** (`GET /v1/models`), et seul un modèle qu'elle sert est candidat. On interroge la configuration réellement chargée plutôt que de la supposer. Passerelle muette : sa dernière réponse vaut encore ; sans réponse connue, rien n'est écarté et l'ouverture de la clé de passe vérifie de nouveau, avant tout appel.
11 ter. **Un modèle ajouté est à l'essai** (`agent.ajoute_le`) jusqu'à sa première session validée dès la première recette, ou son évaluation (une session refusée puis corrigée ne met pas fin à l'essai : c'est la mesure de l'ADR 0018). Le catalogue entier peut être au niveau 1 : le niveau seul ne protège donc ni la planification ni la vérification finale. Tant qu'un modèle éprouvé est disponible, elles lui reviennent ; sinon la question au porteur propose de les confier au modèle à l'essai. Accepter un niveau inférieur pour tout le projet ne couvre pas un modèle ajouté ensuite. La colonne reste vide pour les modèles déjà en service : ils gardent leurs rôles.
12. **Sans tarif, un modèle à la clé n'est pas choisi** quand la passerelle compte les dépenses : son coût ne serait pas mesuré. L'écran le dit avant l'ajout.
13. **L'évaluation est annoncée avec son coût, pas lancée.** L'évaluation réelle n'existe pas encore (ADR 0018) ; un bouton sans effet serait trompeur.

## Données

`liste_modeles` (une ligne par organisation, fournisseur et type d'accès) et `annonce_modele`, avec `organisation_id`. Migration 0016, additive. La migration 0017 ajoute `agent.ajoute_le` et l'état `COFFRE_ILLISIBLE`.

## Écarté

- **Lire les pages de tarifs des sites** : fragile et non prévu par les fournisseurs.
- **Demander au modèle quels modèles existent** : facturé, et faux.
- **Retirer un modèle à la première absence** : une page manquante bloquerait un projet.
- **Activer le modèle dans la passerelle par son API** (`/model/new`) : il faudrait lui confier la clé du fournisseur et stocker ses modèles en base. C'est l'objet de la session 34 : fait, voir l'ADR 0030.
- **Étape nouvelle dans la boucle du récapitulatif** : casserait le rejeu des projets en cours.

## Conséquences

- Le worker a besoin de `CADENCE_COFFRE_CLE`, la même que l'API. Sans elle, il lit les clés de la passerelle (`CADENCE_PASSERELLE_CLE_<ACCÈS>`), sinon l'écran dit que la clé enregistrée est illisible et nomme la variable.
- Un modèle ajouté à une clé d'API n'est servi qu'après la mise à jour de la passerelle, par commande. La session 34 supprime cette étape pour un accès réglé depuis l'interface (ADR 0030).
- Un nouveau fournisseur s'ajoute par une entrée dans `catalogue/fournisseurs.py` (depuis la session 34).
