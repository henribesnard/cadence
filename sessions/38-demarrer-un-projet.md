# Session 38 — Démarrer un projet sans tout ressaisir

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 34, 35, 36 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/38-demarrer-un-projet` |
| Recette | `sessions/38-demarrer-un-projet.recette.md` |

## Objectif

Le porteur a déjà saisi ses clés dans Cadence. Pour un nouveau projet, il les choisit dans une liste, sans les recoller ni en créer d'autres chez le fournisseur. Le reste du démarrage devient aussi simple.

Demande du porteur du 2026-12-31, au lancement de son premier vrai projet : « utiliser une clé déjà saisie pour un autre projet ».

## Livrables (par priorité)

1. **Réutiliser un accès.** Dans « Ajouter un accès », et proposé dès la création d'un projet : la liste des accès déjà enregistrés dans l'organisation, clés d'API et abonnements, avec leur fournisseur, leur état et leur projet d'origine. Un choix suffit : modèles et tarifs confirmés sont repris, la limite mensuelle du projet se règle à part. La valeur n'est ni affichée ni renvoyée au navigateur. Un accès d'un projet clos ou archivé se réutilise aussi.
2. **Une clé, une seule vérité.** Remplacer la clé vaut pour tous les projets qui s'en servent. La révoquer aussi, après un avertissement qui les nomme. Retirer un accès d'un seul projet ne touche pas aux autres. Le choix entre référence commune et autre modèle est justifié dans un ADR.
3. **Quotas justes.** Le quota d'un forfait appartient à la clé : consommation et arrêt s'additionnent entre les projets qui la partagent. De même pour la limite mensuelle de la clé, si elle en a une. Chaque projet garde ses budgets et lit sa propre part.
4. **Cloisonnement.** Un projet n'utilise que les accès qu'il a choisis ; aucun accès n'est partagé d'office ; jamais entre deux organisations.
5. **Registres de paquets par projet** : PyPI et npm, au choix, avec une phrase sur le risque de npm. Le réglage du serveur (`CADENCE_PASSES_DOMAINES_PAQUETS`) reste la valeur par défaut des projets existants et nouveaux.
6. **Spécification sans empreinte à copier** : bouton « Utiliser la dernière version de `main` », qui montre le commit trouvé et sa date avant de déclarer. La saisie à la main reste possible. Avant de lancer, Cadence prévient si la CI manque dans le dépôt ou n'a pas publié l'artefact `junit`, sans bloquer.
7. Documentation, ADR, mise à jour du serveur et rapport `rapports/38-demarrer-un-projet.md`.

## Contraintes

- Vérifier d'abord comment la passerelle, le coffre, les essais d'accès, la veille des modèles, les quotas et l'assistant identifient un accès : la réutilisation doit y rester juste.
- Migration sans perte, et sans effet sur un projet en cours ; mise à jour et retour en arrière essayés avec des données fidèles.
- Interface sobre, en français, sans jargon ; clavier, thèmes clair et sombre, 390 px.
- Aucune valeur de secret dans l'interface, l'API, les journaux ou l'historique Temporal.
- Aucun test désactivé, ignoré, supprimé ni affaibli.

## Critères d'acceptation

1. Un second projet reprend une clé d'API et un abonnement du premier sans aucune saisie de clé, puis lance une passe avec chacun.
2. Clé remplacée : les passes suivantes des deux projets utilisent la nouvelle. Clé révoquée : les deux s'arrêtent proprement, et l'écran l'avait annoncé.
3. Deux projets sur le même forfait : le seuil d'arrêt tient compte de la somme, y compris avec des passes simultanées.
4. Un projet sans l'accès choisi ne peut pas s'en servir, par l'interface, l'API ou une passe.
5. Le registre npm ouvert pour un projet reste fermé pour les autres.
6. Un projet se crée, reprend ses accès et déclare sa spécification sans copier ni clé ni empreinte.
7. Une base de la version précédente se met à jour et fonctionne comme avant.

## Hors périmètre

Assistant d'installation et Apps GitHub (S-37), corrections du lot 6 (S-39), partage entre organisations.
