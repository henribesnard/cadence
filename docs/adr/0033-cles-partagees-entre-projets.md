# ADR 0033 — Une clé de l'organisation, plusieurs projets

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 38, en attente de recette) |
| Date | 2026-12-31 |
| Contexte | `sessions/38-demarrer-un-projet.md` ; `spec/SPECIFICATION.md` § 3.5 à 3.7 ; ADR 0002, 0009, 0025, 0030 |

## Contexte

Une clé d'API ou un abonnement appartenait à un seul projet. Le porteur devait ressaisir la même clé à chaque projet, et la remplacer autant de fois. Un forfait utilisé par deux projets était compté deux fois à moitié : aucun des deux ne voyait la somme.

## Décision : une référence commune, pas une copie

La table `cle_acces` porte ce qui appartient à la clé : référence au coffre, limites de quota, résultat du test, réglage de la passerelle. `acces` garde ce qui appartient au projet : nom, modèles, plafond mensuel. Reprendre un accès crée un `acces` de plus vers la même clé.

| | Référence commune (retenue) | Copie indépendante |
| --- | --- | --- |
| Remplacer une clé qui a fuité | une fois | une fois par projet, avec un oubli possible |
| Révoquer | la valeur disparaît vraiment | il en reste des copies |
| Quota du forfait | compté au même endroit | à rapprocher entre copies |
| Risque | un geste touche plusieurs projets : l'écran les nomme avant | aucun effet croisé |

Conséquences :

1. **Remplacer et révoquer valent pour tous les projets** qui se servent de la clé, archivés compris. L'écran les nomme avant.
2. **Retirer** un accès ne touche que le projet. La clé reste réutilisable, même sans projet : pour l'effacer, il faut la révoquer. L'accès retiré est daté (`retire_le`), jamais supprimé : ses dépenses restent.
3. **Rien n'est partagé d'office.** À la création d'un projet, aucune clé n'est cochée. Une passe, un écran ou une route ne voit que les accès du projet, dans l'organisation.
4. **Les quotas suivent la clé** : la consommation et le seuil d'arrêt additionnent tous les projets. Les limites de la clé sont communes ; le plafond mensuel et les budgets restent propres au projet.
5. **Passes simultanées.** Limite en euros : chaque clé virtuelle de passe est ouverte sous un verrou de la base, avec la marge laissée par les passes en cours de tous les projets, celles du même projet comprises. Si ces réservations ne lui laissent pas la part demandée (son plafond ou, sans plafond, toute la marge), la passe **attend** : une part rognée la couperait en plein travail. L'activité échoue avec `MargeReservee`, que Temporal relance toutes les 30 secondes, sans échec compté ni escalade. L'écran donne la raison (`passe.en_attente`), et l'attente s'interrompt si la session est abandonnée ou le projet archivé. Seule une limite vraiment consommée arrête et prévient (RG-07). Sans plafond par passe, les passes d'une clé partagée avancent donc une à la fois. Forfait : la consommation n'est connue qu'à la fin de la passe ; une passe en cours se termine, la suivante est refusée dès que la somme atteint le seuil.

## Jeton d'abonnement

Jusqu'ici le jeton venait des réglages du serveur, même si l'interface en enregistrait un. Désormais :

- un abonnement existant garde le jeton du serveur (`jeton_serveur`) : la mise à jour ne change rien ;
- dès que le porteur saisit un jeton, celui-ci sert à la passe suivante de tous les projets ;
- la valeur est lue au coffre par l'activité qui démarre la passe, juste avant (`pilotage/jetons.py`). Elle va au proxy de la passe, comme avant ; elle n'entre ni dans l'ordre de passe, ni dans l'historique Temporal, ni dans un journal. Ce fichier s'ajoute donc à la liste fermée des endroits du code autorisés à construire une CLI d'abonnement (contrôle existant) ;
- un abonnement ne sert que dans l'outil de son éditeur. L'éditeur de la clé est comparé à l'adaptateur avant de lire le coffre, et l'étiquette du jeton vient de la clé. Un modèle d'un autre éditeur est refusé à la saisie, à la reprise et à la modification ; déjà enregistré, il ne sert pas et se voit dans les réglages. Le contrôle s'appuie sur les noms des familles de modèles et sur les listes publiées ; un nom inconnu est accepté, sans que le jeton puisse aller ailleurs que chez son éditeur ;
- « Revenir au jeton du serveur » efface le jeton saisi, pour tous les projets ;
- l'adaptateur n'existe que si le serveur l'a configuré : saisir un jeton n'active pas une CLI absente du serveur.

## Registres de paquets

`projet.registres_paquets` vaut `pypi`, `npm`, les deux ou aucun. Nul : le projet suit `CADENCE_PASSES_DOMAINES_PAQUETS`, comme avant. Le choix se lit au lancement de chaque passe. La liste est fermée : l'interface ne peut pas ouvrir un domaine quelconque. Ce point précise l'ADR 0009.

## Dernière version de `main`

L'API n'a pas la clé de l'App GitHub (ADR 0032, décision 6). Elle demande donc la lecture au worker par un court workflow Temporal (`VersionMainWorkflow`), avec les délais et relances de Temporal. Sans worker, elle répond 503. Chaque cas a son message : dépôt vide, dossier absent, accès refusé, panne. L'état de la CI se déduit de la présence de workflows et du dernier artefact `junit` ; il prévient, sans bloquer.

## Migration

Chaque accès existant reçoit sa propre clé, **de même identifiant** : noms dans la passerelle, références au coffre et dépenses ne changent pas. Deux projets qui avaient saisi la même clé restent séparés : Cadence ne compare pas les valeurs.

Retour à la version précédente : une clé partagée redevient une clé par projet, valeur chiffrée recopiée telle quelle. Un accès retiré revient sans modèle, sous un nom marqué « retire », pour garder ses dépenses. La version précédente relit le jeton du serveur pour les abonnements.

## Écarté

- **Partager la marge en parts égales entre les passes** : personne ne sait combien de passes viendront ; une part trop petite couperait un travail en cours. Le plafond par passe, réglé par le porteur, le fait mieux.
- **Attendre dans un nouveau workflow ou une table de réservations** : la relance d'activité de Temporal suffit, survit à l'arrêt du worker et n'allonge pas l'historique.
- **Copier la valeur dans chaque projet** : voir le tableau.
- **Accès rattaché à l'organisation et visible de tous les projets** : contraire au cloisonnement demandé.
- **Fusionner d'office les clés identiques à la migration** : il faudrait déchiffrer et comparer des secrets, et changer les quotas d'un projet en cours sans accord.
