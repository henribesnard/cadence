# Session 34 — Autres fournisseurs par clé d'API

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 17, 21, 22, 32 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/34-fournisseurs-cle-api` |

## Objectif

Demande du porteur du 2026-12-26 (RP-32) : ajouter depuis l'interface, sans terminal ni redémarrage, un accès par clé d'API chez OpenAI, DeepSeek, Kimi (Moonshot) ou un autre fournisseur.

## Entrées

- `sessions/correction-recette-poste.md`, RP-32 et « Évolutions proposées ».
- ADR 0015 (passerelle), ADR 0018 (réglages et coffre, section « Suite »), ADR 0027 (assistant) et ADR de S-32.
- Code : `passerelle/regles.py` (`ROUTES`), `passerelle/configurer.py`, `adaptateurs/verification_acces.py`, `catalogue/`, `web/src/composants/metier/acces.tsx`.
- Documentation officielle à jour de LiteLLM (fournisseurs, ajout de modèles à chaud) et de chaque fournisseur (adresse, liste des modèles, tarifs, conditions d'usage, lieu de traitement).

## Livrables

1. **Un registre unique des fournisseurs** : route LiteLLM, test de la clé, lecture de la liste des modèles, page des tarifs, conditions. Il remplace les listes dispersées. Au moins Mistral, OpenRouter, OpenAI, DeepSeek et Moonshot, chacun vérifié à la source.
2. **Service compatible avec l'API d'OpenAI**, par son adresse : HTTPS seulement, jamais une adresse interne, locale ou de métadonnées, y compris après résolution DNS ou redirection.
3. **Parcours d'ajout** : choisir dans une liste, coller la clé, la tester, choisir les modèles, confirmer les tarifs et la limite. Avant l'ajout, l'écran dit où les données sont traitées et renvoie aux conditions du fournisseur ; information absente : « inconnu ».
4. **La clé arrive à la passerelle sans terminal** : du coffre à LiteLLM, par ses fonctions existantes ; aucune clé en clair dans un fichier, un journal ou une réponse. Remplacer ou retirer une clé prend effet sans interrompre une passe en cours. Les installations réglées par fichier continuent de marcher.
5. **Tarifs** : relevés à la source avec leur date et leur devise, confirmés par le porteur. Sans tarif, le modèle n'est pas utilisable et l'écran le dit.
6. **Un accès défectueux n'en bloque aucun autre** : la configuration des autres accès aboutit et l'erreur nomme l'accès fautif. Les accès déjà enregistrés avec un fournisseur inconnu sont signalés, jamais supprimés.
7. Mises à jour : nouveaux modèles au niveau 1, jamais utilisés sans l'accord du porteur ; assistant et agents se servent du nouvel accès selon les règles existantes.
8. ADR, spécification et documentation à jour, procédure de mise à jour du poste ; rapport `rapports/34-fournisseurs-cle-api.md`.

## Critères d'acceptation

1. Avec un vrai LiteLLM et des fournisseurs simulés : un accès de chaque fournisseur est ajouté depuis l'interface et sert à une passe, sans commande ni redémarrage ; le coût est compté sur les bonnes limites.
2. Clé refusée, fournisseur injoignable, modèle absent, tarif absent : message clair, aucun effet sur les autres accès.
3. Remplacement et retrait d'une clé pendant une passe : rien n'est perdu, l'ancienne clé ne sert plus ensuite.
4. Adresses internes, locales, redirigées ou changeant de résolution : refusées.
5. Aucune clé dans les journaux, l'API, l'interface, l'historique de Temporal ou un fichier.
6. Mise à jour depuis une installation réglée par fichier : l'accès Mistral existant marche toujours.

## Hors périmètre

Abonnements d'autres fournisseurs, modèles installés sur le poste, client maison à la place de LiteLLM, changement de la règle de choix des modèles.
