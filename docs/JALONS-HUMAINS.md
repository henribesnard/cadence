# Jalons humains

Ces tâches reviennent au porteur de projet. **Aucun agent ne les exécute** ni ne les simule. L'état de chaque jalon est tenu dans [`ROADMAP.md`](../ROADMAP.md#jalons-humains).

| ID | Jalon | Quand | Livrable attendu du porteur | Sessions concernées |
| --- | --- | --- | --- | --- |
| H01 | **GitHub Apps et dépôt bac à sable** : créer un dépôt de test public vide (ex. `cadence-bac-a-sable`), deux GitHub Apps de test (« Orchestrateur » et « Agents ») installées sur ce seul dépôt, avec les permissions décrites dans la session 14 | Avant 26 (14 se développe avec un faux GitHub) | Variables `CADENCE_TEST_GH_*` et `CADENCE_TEST_DEPOT` dans `CLOUD-SECRETS` | 14 (essai réel), 26 |
| H02 | **Hébergement de Cadence** : VPS agrandi (au moins 16 Go de mémoire et 100 Go de disque) ou machine dédiée ; accès SSH par clé seulement ; sous-domaine pour l'interface | Avant 27 | Hôte prêt, Claude Code installé, `/opt/cadence/.env` rempli d'après `.env.example` | 27, 28 |
| H03 | **Identifiants de test des fournisseurs** : clé Mistral Studio, clé Mistral Vibe (Vibe > Code > Extensions), clé OpenRouter avec plafond, et facultativement un jeton `claude setup-token` | Avant 26 (19 à 21 se développent avec des simulacres) | Variables `CADENCE_TEST_*` correspondantes dans `CLOUD-SECRETS` | 19, 20, 21 (essais réels), 26 |
| H04 | **Usage automatisé de Vibe** : réponse écrite du support Mistral sur l'usage de Vibe CLI par un orchestrateur personnel | Avant 28 | Réponse consignée dans `docs/decisions/` | Activation de l'adaptateur Vibe en production (27, 28) |
| H05 | **Validation des maquettes** de l'interface (session 10) | Après 10 | Commentaire « maquettes validées » sur la PR de la session 10, ou liste de corrections | 11, 12, 13 |
