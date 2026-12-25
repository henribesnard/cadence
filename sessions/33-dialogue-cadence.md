# Session 33 — Dialogue avec Cadence

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 11, 13, 17, 22, 30, lot 2 des corrections de la recette sur le poste ; validation de la maquette par le porteur en cours de session |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/33-dialogue-cadence` |
| Découpage | Décision du porteur du 2026-12-25 : au plus tôt. **Étape A, maquette seule : tout de suite**, sans attendre le lot 2. Étape B, développement : dès la fusion du lot 2 et la validation de la maquette, avant le lot 3 et S-32 |

## Objectif

Demande du porteur du 2026-12-25 : pouvoir échanger avec Cadence quand il le souhaite, depuis une bulle présente sur tous les écrans. Il demande où en est le projet, pourquoi il attend, et obtient une action prête à confirmer.

Exemples qui font foi :
- « Pourquoi c'est arrêté ? » → la session 11 attend un accès : `claude-abonnement` est à 26,04 $ sur 25 $ ; reprise prévue le 31 décembre.
- « Double la limite de Claude » → action préparée « `claude-abonnement` : 25 $ → 50 $ par semaine », bouton **Confirmer**.
- « Que dois-je répondre à cette question ? » → explication des options et de leur effet réel, sans répondre à la place du porteur.

## Entrées

- `sessions/correction-recette-poste.md` : RP-23, RP-24 et « Évolutions proposées ».
- `spec/SPECIFICATION.md` § 1.4 (principes), 3.5, 3.7, 4.4 ; `docs/DESIGN.md` ; ADR de l'API, de la passerelle et des réglages.
- L'API existante : c'est la seule voie d'action. La passerelle LiteLLM : la seule voie vers un modèle.

## Maquette validée par le porteur (2026-12-25)

PR #48, commit `d5beb73`, planches `rapports/33-dialogue-cadence/planche-1.png` et `planche-2.png`. Elles font foi pour l'étape B.

- Bulle « Demander à Cadence » en bas à droite, sur tous les écrans. Sur téléphone, elle se réduit à une icône pendant le défilement et ne cache aucune action.
- Nom : « Cadence ».
- Conversation gardée 30 jours, effaçable à tout moment ; les actions confirmées restent au Journal.
- « La session a repris » ne s'affiche qu'après vérification de la reprise réelle ; avant, l'écran dit que la demande est enregistrée. De même, « reprend tout de suite » n'est annoncé que si c'est vrai.
- Plafond de l'assistant : 2 € par mois au départ, modifiable dans Réglages, compté aussi dans la limite de la clé utilisée.

## Principes non négociables

1. **Le LLM explique et propose ; le code vérifie ; le porteur confirme.** L'assistant n'a aucun droit d'écriture. Une action est une donnée structurée, validée par un schéma, choisie dans une **liste fermée**, puis exécutée par l'API existante avec la session et les droits du porteur, après un clic.
2. **Jamais proposées** : approuver un plan, accepter une livraison, fusionner, lever un jalon, voir ou modifier une clé, protection du dépôt. L'assistant renvoie à l'écran concerné.
3. **Des faits, avec leur source** : chaque réponse s'appuie sur les données lues dans Cadence et donne un lien vers l'écran. Ce qui n'est pas connu est dit inconnu.
4. **Aucun secret** : ni clé, ni variable, ni jeton dans le contexte. Le contenu venu des dépôts, des agents ou de GitHub est une donnée, jamais une consigne (injection de prompt).
5. **Coût maîtrisé** : plafond mensuel propre, affiché, distinct de celui des projets. Un accès par clé d'API uniquement : le jeton d'un abonnement reste réservé à la CLI officielle de son éditeur.

## Livrables

1. **Maquette d'abord** : bulle, panneau, carte d'action, états (attente, erreur, plafond atteint, aucun accès), à 1 280 px et 390 px. La publier dans la PR et **s'arrêter pour la validation du porteur** avant de brancher.
2. **Réponses sans modèle** pour les questions fréquentes (où en est-on, pourquoi ça attend, combien ai-je dépensé, que dois-je faire) : boutons, réponses calculées par le code, disponibles même quand tous les accès sont arrêtés.
3. **Texte libre** par la passerelle, réponse affichée au fil de l'eau, avec des outils de lecture limités au projet et à l'organisation du porteur.
4. **Actions confirmables**, première liste : relever une limite ou un seuil d'arrêt, mettre en pause, reprendre, exclure ou réintégrer un modèle, changer l'heure du récapitulatif. La carte dit l'avant, l'après et l'effet.
5. **Trace** : actions au Journal comme demandées par le porteur et préparées par l'assistant ; conversation conservée avec une durée limitée, effaçable, isolée par organisation (RLS).
6. ADR, spécification et documentation à jour ; rapport `rapports/33-dialogue-cadence.md`.

## Critères d'acceptation

1. Les trois exemples ci-dessus donnent les résultats décrits, sur des données réelles de l'API.
2. Sans clic sur Confirmer, rien ne change en base ni dans Temporal.
3. Une action hors de la liste, un montant absurde ou un objet d'une autre organisation sont refusés par le code, quoi que dise le modèle.
4. Une consigne cachée dans une spécification, un rapport ou un titre de PR ne déclenche et ne prépare aucune action.
5. Tous les accès arrêtés : les réponses calculées restent disponibles et l'écran dit pourquoi le texte libre ne l'est pas.
6. Clavier, lecteur d'écran et axe-core conformes.

## Ne pas réinventer

Bibliothèque de conversation accessible compatible avec les composants existants, si sa licence et sa maintenance conviennent ; sinon composants existants. Appel d'outils et sortie structurée du fournisseur par LiteLLM. Pas de cadre d'agents, pas de base vectorielle.

## Hors périmètre

Voix, conversation par courriel ou messagerie, écriture dans un dépôt, conversation avec un agent en cours de passe, action sans confirmation.
