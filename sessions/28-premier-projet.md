# Session 28 — Premier vrai projet : Ma petite école

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 27 |
| Environnement | `HÔTE` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | accès de production du porteur |
| Branche | `session/28-premier-projet` |
| Recette | `sessions/28-premier-projet.recette.md` |

## Objectif

Cadence mène son premier vrai projet en production, **à partir d'une spécification seule** : le dépôt privé `henribesnard/ma-petite-ecole` (application mobile éducative pour les 6–8 ans), dont l'unique entrée est `spec/SPECIFICATION.md`. Il n'y a aucun plan existant à importer : Cadence fait critiquer la spécification, produit le plan par le planificateur (S-22), le soumet au porteur, puis pilote au moins une session jusqu'à la fusion, sous la supervision du porteur.

Décision du porteur du 2026-12-21 : ce projet remplace la reprise de Preuve NIS2 prévue à l'origine.

## Entrées

- Dépôt `henribesnard/ma-petite-ecole` : `spec/SPECIFICATION.md` (seul fichier de référence)
- Cadence déployé sur l'hôte (27)
- Rapport du pilote réel (26) : réglages par défaut recommandés
- `spec/SPECIFICATION.md` de Cadence § 2.3 (phases d'un projet : analyse de la spécification, planification, validation du plan) et `docs/FORMAT-PLAN.md`

## Livrables

1. Création du projet dans Cadence (production) rattaché au dépôt `ma-petite-ecole`, budgets et modèles réglés par le porteur
2. Installation des GitHub Apps de production (« Orchestrateur » et « Agents ») sur ce seul dépôt, permissions conformes à `docs/GITHUB-APPS.md`
3. Critique de la spécification par Cadence ; les questions ouvertes remontent au porteur en escalades, et ses réponses sont consignées
4. PR `[PLAN]` produite par le planificateur (S-22) sur `ma-petite-ecole` : `ROADMAP.md`, `sessions/`, `AGENTS.md` au format de `docs/FORMAT-PLAN.md`, approuvée et fusionnée par le porteur
5. Lancement supervisé des premières sessions prêtes : **au moins une** menée par Cadence (développement, recette, fusion) jusqu'à la fusion
6. Rapport après deux semaines : sessions menées, coûts, escalades, ajustements, écarts constatés entre le plan et la spécification

## Hors périmètre

- Écrire ou corriger soi-même la spécification ou le code de `ma-petite-ecole` : seuls les agents pilotés par Cadence et le porteur le font.
- Activation de l'adaptateur Vibe en production : soumise au jalon H04, non bloquant pour cette session. Tant que H04 n'est pas levé, Vibe reste exclu des modèles du projet.
- Publication de l'application dans les magasins d'applications.

## Critères d'acceptation

- [ ] GitHub Apps de production installées sur `ma-petite-ecole` seulement, permissions conformes à `docs/GITHUB-APPS.md`
- [ ] Critique de la spécification faite par Cadence ; chaque question ouverte a une réponse du porteur consignée dans le journal de Cadence
- [ ] PR `[PLAN]` de `ma-petite-ecole` produite par le planificateur, valide au format 05, approuvée par le porteur (§ 2.3, étape 4 : aucune session ne démarre avant) ; le plan chargé dans Cadence est identique à celui de la PR
- [ ] Au moins une session de `ma-petite-ecole` menée par Cadence jusqu'à la fusion (recette par un agent distinct, fusion par l'Orchestrateur après CI verte), tracée dans le journal des événements
- [ ] Vibe non utilisé en production tant que H04 n'est pas levé
- [ ] Rapport après deux semaines dans `rapports/28-premier-projet.md`
- [ ] CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure dans la PR ou le rapport

## Points d'attention

- Public de l'application : des enfants de 6 à 8 ans. Toute exigence de la spécification de `ma-petite-ecole` sur la protection des données des mineurs, la publicité ou les achats intégrés doit apparaître dans le plan ; un manque relevé par la critique remonte au porteur, il n'est pas tranché par un agent.
- Le dépôt `ma-petite-ecole` est privé : ne recopier dans le dépôt public de Cadence que ce qui est nécessaire au rapport (chiffres, constats), jamais d'extrait de sa spécification au-delà de quelques mots.
- Les règles propres au dépôt produit passent par son `AGENTS.md`, posé par Cadence à l'initialisation (`spec/SPECIFICATION.md` § 3.8).
- La présente PR sur Cadence ne contient que de la configuration, le rapport et, le cas échéant, des correctifs mineurs justifiés ; tout autre changement va en suites proposées.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/28-premier-projet` (correction : `git checkout session/28-premier-projet && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-28]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/28-premier-projet.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
