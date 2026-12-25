# ADR 0027 — Dialogue avec Cadence

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 33, en attente de recette) |
| Date | 2026-12-25 |
| Contexte | `sessions/33-dialogue-cadence.md` ; `spec/SPECIFICATION.md` § 1.4, 3.5, 3.9, 4.4 ; ADR 0014, 0015, 0025, 0026 |

## Contexte

Le porteur veut demander « Pourquoi c'est arrêté ? » ou « Double la limite de Claude » depuis n'importe quel écran. Un modèle de langue comprend mieux une phrase qu'un analyseur, mais il se trompe, coûte, et peut lire un texte piégé écrit par un agent ou un dépôt.

## Décisions : qui fait quoi

1. **Le modèle comprend et rédige, le code vérifie, le porteur confirme.** Les quatre questions fréquentes sont calculées par le code, sans modèle et sans coût. Elles restent disponibles quand tout est arrêté.
2. **Deux appels au plus, jamais de boucle.**
   - *Comprendre* : le modèle reçoit la question du porteur et des faits écrits par Cadence, avec quelques outils. Il ne voit aucun texte d'agent ni de dépôt.
   - *Répondre* : il reçoit les données du projet, délimitées, et **aucun outil**. Une consigne cachée dans un commentaire ou un rapport n'a donc rien à déclencher.
3. **Un message long ou de plusieurs lignes ne prépare aucune action.** C'est la forme d'un texte collé : l'outil d'action est retiré.
4. **Liste fermée d'actions** : relever une limite, pause, reprise, exclure ou réintégrer un modèle, heure du récapitulatif. Le modèle rend un type et des valeurs ; le code les valide, calcule « avant », « après » et l'effet, et enregistre une proposition. Approuver, accepter, fusionner, lever un jalon ou toucher à une clé : renvoi à l'écran.
5. **Confirmer passe par les fonctions existantes** (ADR 0026) : une limite se relève comme dans Réglages ou depuis l'escalade ouverte. La proposition est revérifiée au clic, refusée si le réglage a changé entre-temps, et ne sert qu'une fois. Le Journal porte `prepare_par: "assistant"`.
6. **« La session a repris » est une constatation** : une passe a démarré, après la confirmation, sur l'accès concerné. Avant, l'écran dit que la demande est enregistrée.

## Décisions : coût et accès

7. **Clé d'API seulement**, par la passerelle LiteLLM : le modèle le moins cher de la grille parmi les accès non arrêtés du projet. Un abonnement ne sert jamais ici.
8. **Plafond mensuel de l'assistant** : 2 € au départ, commun aux projets de l'organisation, 0 pour désactiver. Le coût maximal d'une question est retenu, sous verrou, avant tout appel. La dépense compte aussi dans la limite de la clé et le budget du projet.
9. **Une clé virtuelle par réponse**, dont le budget est ce coût maximal, supprimée ensuite. Une erreur du code ne peut pas dépenser plus.

## Décisions : données

10. **Isolation par PostgreSQL.** Les trois tables de l'assistant ont une politique de sécurité par ligne. Un super-utilisateur y échappe : la transaction prend alors le rôle sans privilège `cadence_assistant`, créé par la migration 0015. Rôle absent : la lecture échoue, elle ne se fait jamais sans isolation.
11. **30 jours, effaçable.** `PurgeDialogueWorkflow`, planifié chaque jour par Temporal, supprime le reste. Aucun workflow existant n'est modifié : les historiques en cours se rejouent tels quels.
12. **Aucun secret dans le contexte.** Les valeurs connues sont masquées à l'aller et au retour. Une question qui ressemble à une clé est écartée avant tout appel.

## Bibliothèques

- **`httpx-sse` 0.4.3** (MIT) lit le flux du modèle, plutôt qu'un analyseur maison.
- **Interface : composants existants** (shadcn/ui). Évalué le 2026-12-25 dans le registre npm :

| Bibliothèque | Version, date | Licence | Pourquoi non |
| --- | --- | --- | --- |
| `@assistant-ui/react` | 0.16.0, 24/12/2026 | MIT | Entretenue, avant 1.0. Gère un fil et ses outils côté client : ici, le fil et les actions vivent sur le serveur |
| `@copilotkit/react-ui` | 1.93.1, 20/12/2026 | MIT | Cadre d'agents, exclu par la fiche |
| `@llamaindex/chat-ui` | 0.6.1, 28/08/2025 | MIT | 34 dépendances, sans nouvelle version depuis plus d'un an |
| `@chatscope/chat-ui-kit-react` | 2.1.1, 15/05/2025 | MIT | Styles propres, sans nouvelle version depuis plus d'un an |
| `ai-elements` | 1.9.1, 14/10/2026 | Apache-2.0 | Copie des composants shadcn proches des nôtres |

  Le panneau n'a besoin que d'une liste, d'un champ et d'une carte de confirmation. Ce dernier élément, le plus sensible, n'existe dans aucune. L'accessibilité de ces bibliothèques n'a pas été essayée.

## Écarté

- **Un seul appel avec données et outils** : une consigne cachée pourrait préparer une action.
- **Filtrer les consignes par mots-clés** : contournable. L'absence d'outil ne l'est pas.
- **Réutiliser la clé d'une passe** : les coûts seraient mêlés.

## Conséquences

- L'API, et non plus seulement le worker, a besoin de la passerelle : `CADENCE_PASSERELLE_URL`, `_CLE_MAITRE`, `_SEL_CLES` et `CADENCE_GRILLE_TARIFAIRE`. Sans elles, seules les questions fréquentes répondent, et l'écran le dit.
- Le compte PostgreSQL qui migre doit pouvoir créer un rôle.
- Un modèle peut mal expliquer. La réponse dit alors « Rédigé par une IA » et cite ses sources ; elle ne change rien.
