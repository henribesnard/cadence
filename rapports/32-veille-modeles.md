# Rapport de fin de session — [S-32] Veille des modèles des fournisseurs

| Champ | Valeur |
| --- | --- |
| Session | `sessions/32-veille-modeles.md` |
| Type | Développement |
| Date | 2026-12-27 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/32-veille-modeles` |
| Commit de départ | `ba99f21` |
| Dernier commit | voir la PR |
| PR | #50 |
| Durée approximative | 1 h 30 |

## État à la fin de la session

Terminé et prêt pour la recette. L'évaluation d'un modèle est annoncée avec son coût, mais pas encore lançable (voir « Écarts »).

## Ce qui a été fait

- **Vérification** chaque jour à 04:20 UTC par une planification Temporal, ou par « Vérifier maintenant ». Une lecture par fournisseur, en parallèle : une panne ne retient ni les autres, ni les projets.
- **Annonces** uniques, dans « Agents et modèles » et dans le récapitulatif du jour. Courriel immédiat seulement si un modèle utilisé va disparaître.
- **Ajout en un clic** : le porteur choisit l'accès et confirme. L'écran dit avant : niveau 1, prix ou « inconnu », coût de l'évaluation, étape restante.
- **Réglages** : ajouter ou retirer les modèles d'un accès, sans ressaisir la clé ni toucher aux limites.
- **Abonnements** : seuls les modèles annoncés par la CLI officielle, ou confirmés par un test volontaire, s'ajoutent.
- **Modèle retiré** : plus jamais choisi. Une session sans autre candidat s'arrête en expliquant pourquoi et quoi faire. Modèle exclu : ni annoncé, ni ajoutable.
- Migration 0016 (additive), ADR 0028, spécification § 3.5, documentation.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Nouveau modèle annoncé une fois, ajouté en un clic, niveau 1, choisi seulement pour une complexité 1 | ❌ à la première passe (la recette l'a montré), ✅ après la correction n° 1 | `test_veille_modeles.py`, `api/test_veille.py`, `test_selection.py`, `web/e2e-api/9c-modeles.spec.ts` (vraie API) |
| Aucun changement : ni annonce, ni écriture inutile | ✅ | `test_veille_modeles.py` |
| Liste vide, tronquée, illisible, fournisseur en panne : rien n'est retiré | ✅ | `catalogue/test_veille.py`, `test_veille_modeles.py` (401, 429, 500, délai dépassé) |
| Aucune clé affichée ou journalisée, aucun appel facturé sans accord | ✅ | `test_veille_modeles.py` ; vraies CLI en conteneur : aucune requête de message (`test_cli_abonnement.py`) |
| Prix absent : « inconnu », jamais 0 | ✅ | `lib/modeles.test.ts`, `e2e/modeles.spec.ts` |

**Compatibilité** : les historiques enregistrés se rejouent. Reprise réelle d'un worker `aa0d2d9` (migration 0015) vers cette version : un récapitulatif en cours a reçu les annonces, le projet en pause n'a rien lancé seul, les deux projets sont allés à leur terme. Aucun `workflow.patched` n'est nécessaire : aucun workflow existant ne change d'étapes.

## Écarts par rapport au prompt de session

- **Évaluation annoncée, pas lançable.** L'évaluation réelle n'existe pas dans Cadence, seulement une version simulée (ADR 0018). L'écran donne le coût et dit qu'elle n'est pas disponible. Le niveau évolue avec les vraies sessions.
- **Modèle ajouté à une clé d'API** : il faut encore mettre à jour la passerelle par commande, l'écran le dit. Avant cela, une passe confiée à ce modèle échouait ; depuis la correction n° 1, il n'est pas choisi. La session 34 supprime cette étape.
- **Sans tarif dans la grille, un modèle à la clé n'est pas choisi**, et l'écran le dit : sa dépense ne serait pas mesurée.

## Non vérifié / hypothèses

- **Liste réelle de Mistral** : `GET /v1/models` répond 401 depuis cet environnement. Format repris du schéma OpenAPI officiel, essayé avec des réponses enregistrées. `non vérifié`.
- **Prix de Mistral** : absents de son API, donc « inconnu ».
- **Modèles réellement annoncés avec un vrai abonnement** Claude ou Vibe : `non vérifié`. Les vraies CLI (Claude Code 2.1.346, Vibe 3.2.3) ont été essayées avec un jeton fictif et un faux fournisseur.
- **OpenRouter** : liste réelle lue le 2026-12-27 (496 modèles, sans clé).

## Problèmes rencontrés

- Le test d'un modèle précis rendait l'état de l'abonnement au lieu de la réponse du modèle. Corrigé, avec ses tests.
- L'essai complet sur la vraie API a trouvé un texte de cette session (« à venir ») que l'écran ne doit plus afficher. Texte changé, essai inchangé.
- Les images de passe ne se construisaient pas localement derrière le proxy de l'environnement. Copie locale hors dépôt, Dockerfile inchangés ; tous les tests en conteneur ont ensuite tourné.

## Prochaine étape

Recette, par un autre agent : `sessions/32-veille-modeles.recette.md`. À éprouver en priorité :

1. la liste réelle de Mistral et les abonnements réels, sur le poste ;
2. une panne ou une liste tronquée, puis une disparition confirmée au second jour ;
3. un modèle utilisé puis retiré, avec et sans autre candidat ;
4. la mise à jour d'un poste avec un projet en pause.

**Mise à jour du poste** : `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste ». En bref : mettre en pause, arrêter interface, API et worker, `git pull`, `uv sync --frozen`, `make migrer` (0016), `pnpm install --frozen-lockfile`, donner `CADENCE_COFFRE_CLE` au worker, relancer. Aucune image à reconstruire depuis la session 30.

## Correction n° 1

| Champ | Valeur |
| --- | --- |
| Date | 2026-12-27 et 2026-12-28 |
| Recette traitée | n° 1, refusée (`rapports/32-veille-modeles.recette.md`, `eaac65e`) |
| Secrets utilisés | aucun |

Mon premier rapport affirmait qu'un modèle ajouté n'était choisi que pour une complexité 1. C'était faux pour la planification, la vérification finale et un projet au niveau inférieur accepté (D2).

| Point | Correction | Essai |
| --- | --- | --- |
| D1 | Cadence demande à la passerelle ce qu'elle sert. Un modèle absent est écarté, avec la raison et le remède à l'écran et dans la question. Passerelle muette : sa dernière réponse vaut encore ; sans réponse connue, rien n'est écarté et la passe vérifie avant tout appel. | `test_modeles_a_l_essai.py`, `test_passerelle_litellm.py` (vrai LiteLLM), `api/test_veille.py`, `api/test_assistant.py` |
| D2 | Un modèle ajouté est « à l'essai » jusqu'à sa première session validée ou son évaluation : ni planification ni vérification finale tant qu'un modèle éprouvé est disponible. S'il est seul, le porteur décide. Un niveau inférieur accepté avant l'ajout ne le couvre pas. Les modèles déjà en service gardent leurs rôles. | `test_modeles_a_l_essai.py`, dont deux projets menés par les vrais workflows ; `e2e/livraison.spec.ts` |
| D3 | Un nom encore publié, principal ou alias, n'est ni menacé ni retiré. | `catalogue/test_veille.py`, `test_veille_modeles.py` |
| D4 | `configurer` laisse de côté le modèle sans tarif, le nomme et configure les autres. | `test_passerelle_configurer.py` |
| D5 | Un modèle exclu n'est ni annoncé, ni ajoutable, ni testable sous un autre nom. | `test_veille_modeles.py`, `api/test_veille.py` |
| D6 | « Le worker ne peut pas lire le coffre », avec le nom de la variable. | `test_veille_modeles.py` (clé absente, clé différente) |
| D7 | Le délai couvre toute la lecture ; l'échec est enregistré. | `test_veille_modeles.py` (réponse au compte-gouttes) |
| R1 | La question de la planification propose le remède, dont « ajouter un autre modèle à un accès ». | `test_modeles_a_l_essai.py` |
| R2 | Les routeurs d'OpenRouter sont écartés, même gratuits. | `catalogue/test_veille.py` |
| R3 | Textes propres aux abonnements ; plus de renvoi vers « Réglages » depuis Réglages. | `e2e/modeles.spec.ts`, `lib/modeles.test.ts` |

**Échec avant, réussite après.** Les nouveaux essais du moteur, lancés sur le code de `eaac65e` : 28 échecs. Pour D1 et D2, l'ancien code échoue surtout parce que les champs n'existent pas ; j'ai donc aussi neutralisé les deux nouvelles règles dans le code corrigé : 8 essais échouent alors parce que le mauvais modèle est choisi.

**Vérifié localement** : 2 709 essais du moteur (couverture 96 %), 291 essais unitaires de l'interface, 202 sur les maquettes, 101 contre la vraie API. Les scénarios de bout en bout tournent en CI.

**Essais existants modifiés**, sans en affaiblir : le numéro de révision passe à 0017 ; `9c-modeles.spec.ts` et `modeles.spec.ts` attendent « À l'essai » au lieu de « Niveau de départ » ; `test_passerelle_configurer.py` met de côté les accès laissés par les essais précédents, car la commande ne s'arrête plus au premier modèle sans tarif.

**Compatibilité** : les nouvelles réponses n'apparaissent que si l'activité de choix les fournit, ce qu'aucun ancien historique ne fait. Le rejeu passe et la reprise réelle d'un worker `aa0d2d9` mène les deux projets à leur terme. Aucun `workflow.patched` nécessaire.

**Choix assumés**

- Pas d'activation automatique dans LiteLLM : il faudrait lui confier la clé du fournisseur, ce qui relève de la session 34.
- « Éprouvé » commence à **une** session validée. Un seuil plus haut se règle dans `a_l_essai` (`activites_selection.py`).
- La dernière réponse de la passerelle est gardée en mémoire : un worker redémarré pendant qu'elle est muette n'écarte rien, mais la passe échoue avec la vraie raison avant tout appel.

**Non vérifié** : la liste réelle de Mistral et les abonnements réels, comme à la première passe.

**Hors périmètre** : R4 (`test_flux` instable), traité par le lot 3.

**Mise à jour du poste** : `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste », avec la révision 0017, le contrôle de `CADENCE_COFFRE_CLE` avant de relancer et l'ordre après l'ajout d'un modèle à une clé (« Veille des modèles » : prix, `configurer`, redémarrage).
