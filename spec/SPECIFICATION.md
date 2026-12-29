# Cadence — Spécification

Version du 07/12/2026, validée par le porteur de projet. Dans ce document, « l'Orchestrateur » désigne **Cadence**. Les décisions du porteur (§ 4.4) priment sur toute autre formulation.

L'Orchestrateur reçoit une spécification d'application et des accès (GitHub, fournisseurs d'IA), la découpe en sessions avec dépendances, puis enchaîne développement, recette, correction et fusion par des agents distincts jusqu'à l'application complète. Il ne s'arrête que sur ce qui revient au porteur de projet : une décision, un secret, une validation ou un dépassement de budget. Sa conception reprend le processus déjà éprouvé sur Preuve NIS2 (journal des passes, recette par un agent distinct, fusion par la recette) et l'automatise.

## 1. Objet, périmètre et principes

### 1.1 Ce que fait l'Orchestrateur

- Transforme une spécification en **plan de sessions** (feuille de route) validé par le porteur de projet.
- Lance, surveille et clôt des **sessions d'agents** de développement, de recette et de correction, en parallèle quand les dépendances le permettent.
- Fusionne les branches validées, met à jour le journal et débloque les sessions suivantes.
- **Escalade** au porteur de projet tout ce qu'un agent ne doit pas trancher seul, et attend sa réponse.
- Tient un **tableau de bord** et un journal opposable de tout ce qui s'est passé.

### 1.2 Hors périmètre (version 1)

- Déploiement en production et exploitation de l'application produite (seuls les environnements de recette sont gérés).
- Rédaction de la spécification initiale : l'Orchestrateur la critique et pose des questions, il ne l'invente pas.
- Gestion de plusieurs dépôts par projet (un projet = un dépôt GitHub).
- Facturation multi-clients : la v1 est mono-organisation.

### 1.3 Glossaire

| Terme | Définition |
| --- | --- |
| Projet | Une application à produire : une spécification, un dépôt, un plan, un budget. |
| Spécification | Documents fournis par le porteur (fonctionnel, technique, maquettes), versionnés dans le dépôt sous `spec/`. |
| Plan | Liste ordonnée des sessions avec dépendances, jalons humains et critères d'acceptation. Équivalent de `ROADMAP.md`. |
| Session | Unité de travail livrable par une seule PR, réalisable par un agent en une exécution (cible : moins de 2 h, moins de 400 lignes modifiées hors tests). |
| Passe | Une exécution d'agent sur une session : développement, recette, correction. Une session compte une ou plusieurs passes. |
| Agent | Un exécutant IA accessible par un adaptateur : Claude Code, GitHub Copilot coding agent, OpenHands + Mistral (Devstral), etc. |
| Jalon humain | Condition que seul le porteur peut lever : décision, secret, accès, validation métier. |
| Escalade | Demande formelle adressée au porteur, avec contexte, options et recommandation. |
| Verdict | Résultat d'une recette : `VALIDÉE`, `VALIDÉE AVEC RÉSERVES`, `REFUSÉE`. |

### 1.4 Principes directeurs

1. **Séparation des rôles** : l'agent qui recette n'a jamais développé ni corrigé la session. Il utilise un autre modèle que l'agent de développement, et de préférence un autre fournisseur.
2. **Le dépôt est la source de vérité** : plan, journal, rapports et décisions sont des fichiers versionnés. La base de l'Orchestrateur n'en est qu'un index et peut être reconstruite depuis le dépôt.
3. **Déterminisme du pilotage** : les transitions d'état sont du code, pas des décisions d'un LLM. Les LLM produisent du contenu (plan, code, rapports, verdicts) ; l'Orchestrateur applique des règles.
4. **Tout est borné** : nombre de passes par session, durée d'une passe, coût par session et par projet, sessions en parallèle.
5. **Ne rien inventer** : un agent bloqué s'arrête et escalade, il ne contourne pas avec des données fictives.
6. **Moindre privilège** : chaque agent reçoit uniquement les accès de sa passe (branche, secrets nommés, réseau).
7. **Traçabilité** : chaque action automatique est journalisée avec son déclencheur, son agent, son modèle, son coût et son résultat.
8. **Indépendance vis-à-vis des fournisseurs** : l'Orchestrateur ne dépend d'aucun produit d'IA. Il accède aux modèles par **clé d'API** (directement chez un fournisseur ou via un agrégateur comme OpenRouter) et les fait travailler avec un **moteur d'agent open source** qu'il contrôle. Les règles du projet tiennent dans un fichier neutre, `AGENTS.md`. Les produits propriétaires (Claude Code, Codex, Copilot, Mistral Vibe) restent des adaptateurs optionnels, jamais un prérequis.

## 2. Spécification fonctionnelle

### 2.1 Acteurs et rôles

| Acteur | Nature | Responsabilités | Ne fait jamais |
| --- | --- | --- | --- |
| Porteur de projet | Humain | Fournit la spécification, valide le plan, répond aux escalades, lève les jalons, fixe le budget. | Rien n'est imposé ; il peut tout reprendre la main. |
| Relecteur délégué (optionnel) | Humain | Reçoit certaines catégories d'escalades (ex. sécurité, juridique). | Modifier le plan ou le budget. |
| Orchestrateur | Service déterministe | Ordonnance les sessions, attribue les agents, applique les règles, fusionne, journalise, escalade. | Écrire du code applicatif ; trancher une décision produit. |
| Agent planificateur | LLM | Lit la spécification, produit le plan, les fichiers de session et de recette, liste les questions ouvertes. | Lancer du code ; démarrer seul. |
| Agent de développement | LLM outillé | Réalise une session sur une branche, ouvre la PR, écrit le rapport. | Fusionner ; modifier le plan ; toucher à une autre session. |
| Agent de recette | LLM outillé, distinct | Rejoue les tests, déroule les checklists, rend un verdict motivé. | Corriger le code recetté. |
| Agent de correction | LLM outillé | Corrige la PR d'après le rapport de recette, sur la même branche. | Recetter sa propre correction. |
| Agent de synthèse | LLM | Rédige les escalades lisibles et le rapport hebdomadaire. | Prendre une décision. |

La fusion est une **action de l'Orchestrateur** déclenchée par un verdict valide et des conditions vérifiées en code (CI verte, pas de conflit), pas une action laissée à l'agent de recette. C'est l'écart volontaire avec le processus manuel de Preuve NIS2 : on garde la règle, on retire à l'agent le droit d'écriture sur `main`.

### 2.2 Cycle de vie d'une session

Une session passe par neuf états. Seul l'Orchestrateur change un état, sur un événement (fin de passe, verdict, CI, réponse humaine, délai dépassé).

| État | Signification | Sortie |
| --- | --- | --- |
| `PLANIFIÉE` | Décrite dans le plan, dépendances non satisfaites. | Toutes les dépendances `FUSIONNÉE` et jalons levés → `PRÊTE`. |
| `PRÊTE` | Peut démarrer. | Un créneau d'agent est libre → `EN_DÉVELOPPEMENT`. |
| `EN_DÉVELOPPEMENT` | Une passe de dev ou de correction tourne. | PR prête et CI verte → `EN_RECETTE` ; agent bloqué → `BLOQUÉE` ; échec → `EN_DÉVELOPPEMENT` (relance, max 2). |
| `EN_RECETTE` | Un agent distinct recette. | `VALIDÉE`/`AVEC RÉSERVES` → `À_FUSIONNER` ; `REFUSÉE` → `À_CORRIGER`. |
| `À_CORRIGER` | Défauts bloquants listés. | Passe de correction lancée → `EN_DÉVELOPPEMENT` ; plafond de passes atteint → `BLOQUÉE`. |
| `À_FUSIONNER` | Validée, conditions de fusion en cours de vérification. | Conditions réunies → `FUSIONNÉE` ; conflit → `EN_DÉVELOPPEMENT` (passe de rebase). |
| `BLOQUÉE` | Attend un humain (escalade ouverte). | Réponse reçue → état précédent ou `PRÊTE`. |
| `FUSIONNÉE` | Terminée. | État final. |
| `ABANDONNÉE` | Retirée du plan par le porteur. | État final. |

*Diagramme (version en ligne) : PLANIFIÉE → PRÊTE → EN_DÉVELOPPEMENT → EN_RECETTE → À_FUSIONNER → FUSIONNÉE ; EN_RECETTE → À_CORRIGER → EN_DÉVELOPPEMENT (passe de correction) ; EN_DÉVELOPPEMENT → BLOQUÉE (besoin humain) → PRÊTE (réponse du porteur).*

La boucle refus → correction → nouvelle recette est plafonnée à 3 refus (RG-05) ; au-delà, et à chaque besoin humain, la session passe en `BLOQUÉE`. Un conflit au moment de la fusion renvoie en `EN_DÉVELOPPEMENT` pour une passe de mise à jour ; `ABANDONNÉE` est accessible depuis tout état non final.

### 2.3 Phases d'un projet

1. **Création** : le porteur crée le projet (nom, dépôt GitHub existant ou à créer), dépose la spécification, déclare ses clés d'API (noms seulement dans l'interface, valeurs dans le coffre), peut exclure des modèles, et configure ses budgets dans le tableau de bord.
2. **Analyse de la spécification** : l'agent planificateur rend un rapport de critique : manques, contradictions, hypothèses, questions classées *bloquantes* ou *à défaut, hypothèse X*. Les questions bloquantes deviennent des escalades.
3. **Planification** : l'agent planificateur produit le plan (sessions, dépendances, jalons humains, environnement exigé par session), un fichier `sessions/NN-nom.md` et un fichier `sessions/NN-nom.recette.md` par session, et le fichier de règles communes `AGENTS.md`. Le tout arrive dans une PR `[PLAN]`. Si un adaptateur propriétaire exige un autre nom de fichier, c'est l'adaptateur qui le fournit au moment de la passe (lien ou copie temporaire), sans rien ajouter au dépôt.
4. **Validation du plan** : le porteur relit et approuve la PR `[PLAN]` (éventuellement après des allers-retours : renvoi au planificateur avec un motif obligatoire, consigné, cinq fois au plus). **Aucune session ne démarre avant.** L'Orchestrateur vérifie que le graphe de dépendances est acyclique et que chaque session a des critères d'acceptation testables.
5. **Exécution** : boucle d'ordonnancement (2.4) jusqu'à ce que toutes les sessions soient `FUSIONNÉE` ou `ABANDONNÉE`.
6. **Recette finale** : un agent de recette exécute la recette de bout en bout décrite dans la spécification sur `main` ; ses défauts deviennent de nouvelles sessions de correction.
7. **Clôture** : rapport final (couverture de la spécification, sessions, coûts, réserves ouvertes, éléments `non vérifié`), escalade « valider la livraison » au porteur. Le projet passe `EN_VALIDATION` et l'interface dit que le plan est entièrement exécuté. Cadence **propose un nom de tag**, que le porteur accepte ou modifie, et le pose sur le commit livré. Il demande ensuite au porteur de **tester les fonctionnalités**, avec un guide de test quand c'est utile (installation, commandes, résultat attendu). Il **attend ses retours** : le porteur valide la livraison (projet `CLOTURE`), ou décrit des défauts et des améliorations, qui deviennent une nouvelle itération par la planification différentielle ci-dessous, puis une nouvelle clôture avec un nouveau tag.

Un **changement de spécification** en cours de route relance les phases 2 à 4 en mode différentiel : le planificateur propose une PR `[PLAN]` qui ajoute, modifie ou abandonne des sessions non fusionnées. Les sessions en cours dont le périmètre change sont mises en `BLOQUÉE` jusqu'à la validation.

### 2.4 Boucle d'ordonnancement

À chaque événement et au moins toutes les 5 minutes, l'Orchestrateur :

1. Passe à `PRÊTE` toute session `PLANIFIÉE` dont les dépendances sont fusionnées et les jalons levés.
2. Trie les sessions `PRÊTE` par priorité : chemin critique d'abord (nombre de sessions qu'elle débloque), puis numéro.
3. Lance autant de passes que de créneaux libres (par défaut 3 en parallèle par projet, 1 recette par session).
4. Évite de lancer en parallèle deux sessions dont les **zones de fichiers déclarées** se recouvrent (champ `fichiers` du fichier de session), pour limiter les conflits.
5. Suspend tout lancement si le budget est épuisé, si l'interrupteur d'arrêt est actif ou si `main` a une CI rouge (dans ce dernier cas, il crée une session de réparation prioritaire).

### 2.5 Déroulé des passes

**Passe de développement.** L'Orchestrateur crée la branche `session/NN-nom` depuis `main`, consigne le début de passe dans le journal, puis confie à l'agent choisi un prompt standard : règles communes, fichier de session, critères d'acceptation, interdits. L'agent code, teste, pousse, ouvre la PR brouillon, écrit `rapports/NN-nom.md` et termine par un **compte rendu structuré** (état `terminée` ou `bloquée`, critères atteints, éléments non vérifiés, besoins humains). L'Orchestrateur vérifie lui-même : PR présente, rapport présent, CI verte, aucun fichier hors périmètre interdit modifié (`ROADMAP.md`, fichiers d'autres sessions). Si tout est bon, la PR passe « prête » et la session `EN_RECETTE`.

**Passe de recette.** L'Orchestrateur choisit un agent différent de tous ceux qui ont touché à la session (modèle différent, et fournisseur différent si disponible). L'agent part d'un environnement propre, rejoue installation et tests, déroule la checklist commune et la checklist spécifique, pousse uniquement `rapports/NN-nom.recette.md` et rend un verdict structuré avec, pour chaque défaut : étapes, attendu, obtenu, gravité. L'Orchestrateur rejette un verdict incohérent (ex. `VALIDÉE` avec un critère bloquant en échec, ou commit de code par l'agent de recette) et relance une recette.

**Passe de correction.** Même branche, nouveaux commits, sans réécriture d'historique. Le prompt contient le rapport de recette. La correction est suivie d'une nouvelle recette complète par un agent qui n'a ni développé ni corrigé.

**Fusion.** Juste avant de fusionner, l'Orchestrateur revérifie : verdict valide sur le dernier commit de code, CI verte sur la tête, aucun conflit, rapports présents. Il fusionne par squash (`[S-NN] Nom (#X)`), consigne la fusion, met à jour le plan et l'état du `README.md`, puis relâche les sessions dépendantes. Les réserves d'un verdict `AVEC RÉSERVES` deviennent des « suites proposées » que le porteur accepte (nouvelle session) ou écarte.

**Conflit avec `main`.** L'Orchestrateur lance une passe courte de mise à jour (fusion de `main` dans la branche, pas de rebase forcé), suivie d'une nouvelle recette si du code a changé au-delà de la résolution.

### 2.6 Escalades au porteur de projet

Une escalade est créée quand un agent le demande dans son compte rendu, ou quand une règle l'impose. Elle porte toujours : le contexte en trois lignes, la question, 2 à 4 options avec leurs conséquences, la recommandation de l'agent, ce qui est bloqué en attendant, et une échéance suggérée.

| Catégorie | Déclencheur | Effet en attendant | Exemple |
| --- | --- | --- | --- |
| Décision produit | Ambiguïté ou contradiction de la spécification | Session `BLOQUÉE` ; les autres continuent | « Un utilisateur peut-il appartenir à deux organisations ? » |
| Secret ou accès | Variable, clé d'API ou domaine réseau manquant | Session `BLOQUÉE` | « Il manque `MISTRAL_API_KEY` dans l'environnement de recette. » |
| Jalon humain | Prévu au plan (ex. compte créé chez un tiers, contrat signé) ; annoncé quand il est la seule chose qui retient une session, puis levé dans le tableau de bord | Sessions dépendantes `PLANIFIÉE` | « Créer le compte Stripe de test. » |
| Validation du plan | PR `[PLAN]` ou modification de plan | Aucune nouvelle session | Approbation de la PR, ou renvoi motivé au planificateur (premier plan) |
| Plafond de passes | 3 recettes refusées sur une session | Session `BLOQUÉE` | « Découper la session, changer d'agent ou reprendre la main ? » |
| Budget | 80 % puis 100 % du budget du projet ou du mois | À 100 % : aucun lancement | « Relever le budget de 200 € ? » |
| Sécurité | Secret détecté dans une PR, dépendance vulnérable critique, action destructive demandée | PR fermée ou session `BLOQUÉE` | « Une clé a été poussée : révoquer et nettoyer l'historique. » |
| Choix technique structurant | Décision non prévue par la spécification et difficile à défaire | Session `BLOQUÉE` | « PostgreSQL ou SQLite pour la v1 ? » |
| Livraison | Fin du projet | Projet `EN_VALIDATION` | « Valider la livraison ? » |

**Réponse.** Le porteur répond depuis le tableau de bord, par courriel ou depuis l'issue GitHub liée (commande `/choix B` ou texte libre). Relever une limite se fait seulement depuis le tableau de bord, qui montre l'avant et l'après. Une réponse est consignée dans `decisions/AAAA-MM-JJ-titre.md` (format ADR), puis injectée dans le prompt des passes suivantes concernées. Une décision n'est jamais déduite du silence : une escalade sans réponse est relancée à 24 h puis 72 h, et reste ouverte.

**Fichiers hors du périmètre d'une session.** Quand un test ou une documentation d'une session précédente fige ce qu'une session doit changer, l'agent nomme les fichiers et l'Orchestrateur propose « Autoriser ces fichiers pour cette session ». Sur cette réponse, et elle seule, il élargit lui-même le périmètre de cette seule session. L'intégration continue, le plan, les rapports, les décisions, la spécification et les règles des agents ne sont jamais autorisables ; RG-08 reste entière.

**Moment de l'envoi.** Une escalade qui arrête le travail (session bloquée, planification suspendue, plan ou livraison à valider, lancements suspendus) est envoyée immédiatement, comme les catégories Sécurité et Budget. Celles qui s'ouvrent au même moment partent en une seule notification, sans retard sensible. Les autres sont regroupées dans un récapitulatif quotidien (heure choisie par le porteur). Aucune ne se perd à un changement de phase, à la fin du projet ou à un redémarrage.

### 2.7 Tableau de bord

| Vue | Contenu |
| --- | --- |
| Accueil du projet | Avancement (sessions fusionnées / total), chemin critique, budget consommé, escalades ouvertes en tête. |
| Plan | Graphe des sessions coloré par état, dépendances, jalons ; clic sur une session → sa fiche. |
| Fiche de session | Fichiers de session et de recette, passes avec agent, durée, coût, verdict, lien PR, rapports. |
| Escalades | File à traiter, options, réponse en un clic, historique des décisions. |
| Agents | Agents configurés, quotas, taux de validation en première recette, coût moyen par session. |
| Journal | Toutes les actions automatiques, filtrables, exportables en CSV. |
| Réglages | Budget, parallélisme, modèles exclus ou imposés, heure du récapitulatif, interrupteur d'arrêt. |

Actions disponibles pour le porteur : mettre en pause ou reprendre le projet, arrêter une passe, relancer une session, changer l'agent d'une session, abandonner une session, lever un jalon, fusionner ou refuser manuellement.

**Dialogue avec Cadence** *(session 33)*. Une bulle, sur les écrans d'un projet, répond aux questions du porteur et prépare des réglages. Les questions fréquentes (avancement, arrêt, dépenses, à faire) sont calculées par le code, sans IA. Les questions libres passent par une clé d'API du projet, dans un plafond mensuel propre à l'assistant. Chaque réponse cite ses sources et dit si une IA l'a rédigée. Le modèle ne décide rien : le code vérifie l'action proposée, l'écran montre avant, après et effet, et **rien ne change sans la confirmation du porteur**. Approuver un plan, accepter une livraison, fusionner, lever un jalon ou toucher à une clé restent dans leur écran. Les échanges sont gardés 30 jours et effaçables ; les actions confirmées restent au Journal.

### 2.8 Notifications

Canaux : courriel, notification mobile (application ou ntfy), Slack ou Teams (webhook), issue GitHub. Le porteur choisit les canaux par catégorie. Chaque notification contient un lien direct vers l'élément à traiter et ne contient jamais de valeur de secret. Une escalade affiche par quel canal et quand le porteur a été prévenu ou le sera, et dit si l'envoi a échoué ou si aucun canal n'est configuré ; l'interface ne promet que ce que Cadence a constaté.

### 2.9 Règles de gestion

| Code | Règle |
| --- | --- |
| RG-01 | Une session ne démarre que si toutes ses dépendances sont `FUSIONNÉE` et ses jalons levés. |
| RG-02 | L'agent de recette est distinct de tout agent ayant développé ou corrigé la session (instance et modèle ; fournisseur aussi si possible). |
| RG-03 | L'agent de recette ne pousse que son rapport ; tout autre commit invalide la recette. |
| RG-04 | Seul l'Orchestrateur fusionne, après revérification des conditions de fusion. |
| RG-05 | Une session a au plus 3 recettes refusées (réglable) : le 3e refus fait passer la session en `BLOQUÉE` avec une escalade ; aucune nouvelle recette n'est lancée sans décision humaine, et une réponse consignée remet le compteur à 0. *(Précision du 2026-12-07.)* |
| RG-06 | Une passe dépassant sa durée maximale (défaut 3 h) est arrêtée et comptée en échec. Deux échecs techniques consécutifs → changement d'agent ; trois → escalade. |
| RG-07 | Aucune passe n'est lancée si le coût engagé plus le coût estimé de la passe dépasse le budget, ou si son accès (ou son modèle dans cet accès) est à son seuil d'arrêt. *(Précision du 2026-12-23, session 30.)* |
| RG-08 | Aucun test ne peut être désactivé, ignoré ou supprimé pour obtenir une CI verte ; l'Orchestrateur compare le nombre de tests avant et après chaque PR. |
| RG-09 | Une PR ne modifie ni le plan, ni le journal, ni les fichiers d'une autre session. |
| RG-10 | Tout élément non vérifié à la source est marqué `non vérifié` et listé dans la PR. |
| RG-11 | Une décision du porteur est consignée avant d'être utilisée. |
| RG-12 | Une CI rouge sur `main` suspend tout nouveau lancement sauf la session de réparation. |

### 2.10 Exigences non fonctionnelles

| Domaine | Exigence |
| --- | --- |
| Disponibilité | Une panne de l'Orchestrateur ne perd aucun état : reprise depuis la base et le dépôt, sans relancer une passe déjà terminée. |
| Volumétrie | 10 projets actifs, 200 sessions par projet, 10 passes simultanées par instance. |
| Latence | Un événement GitHub est traité en moins de 60 s ; le tableau de bord se met à jour en moins de 5 s. |
| Sécurité | Secrets chiffrés au repos, jamais dans les prompts en clair, jamais dans les journaux. Authentification forte du porteur. |
| Traçabilité | Conservation du journal et des prompts pendant toute la vie du projet + 12 mois. |
| Réversibilité | Tout l'état utile est dans le dépôt : on peut abandonner l'Orchestrateur et continuer à la main avec le même processus. |
| Langue | Interface, prompts et documents dans la langue du projet (français par défaut). |

## 3. Spécification technique

### 3.1 Choix structurants

| Sujet | Choix | Raison |
| --- | --- | --- |
| Langage du service | Python 3.12 (décidé par le porteur) | Écosystème mûr pour LiteLLM, OpenHands, le SDK Temporal et les tests. |
| Moteur de workflow | Temporal auto-hébergé (décidé par le porteur) | Exécution durable : une passe de 3 h, une escalade qui attend 3 jours, des relances à 24 h et 72 h survivent aux redémarrages. Minuteries, signaux (réponse humaine), reprises et historique rejouable fournis. |
| Accès aux modèles | Passerelle LLM interne (LiteLLM, open source) alimentée par les clés d'API du porteur : Mistral en direct, OpenRouter pour les autres fournisseurs | Une seule interface (compatible OpenAI) quel que soit le fournisseur ; changer de modèle = changer une ligne de configuration. Mesure des jetons et des coûts, budgets par clé. |
| Moteur d'agent par défaut | OpenHands (open source), en mode sans interface, branché sur la passerelle | Outils fichiers, shell, git et navigateur sans dépendre d'un produit propriétaire. Remplaçable par un autre moteur derrière la même interface (3.5). |
| Base de données | PostgreSQL 16 | Index de l'état, journal, coûts, escalades ; requêtes du tableau de bord. |
| API | FastAPI + Pydantic v2 | Schémas partagés avec la validation des comptes rendus d'agents. |
| Interface | Application web (React + TypeScript), mises à jour par Server-Sent Events | Tableau de bord temps réel sans complexité WebSocket. |
| Exécution des agents | Conteneurs éphémères (Docker, rootless) par passe | Isolation, moindre privilège, environnement propre pour la recette. |
| Sortie réseau des conteneurs | Proxy HTTPS filtrant (liste de domaines par passe) | Le conteneur ne joint que la passerelle LLM, GitHub et les registres de paquets autorisés ; il ne voit jamais une clé d'API. |
| Identité GitHub | Deux GitHub Apps : « Orchestrateur » (fusion, commits de journal) et « Agents » (branches de session seulement) | Séparation des droits applicable par les règles de branche de GitHub. |
| Secrets | Coffre (Vault, Infisical ou chiffrement libsodium en base avec clé maître hors base) | Rotation et audit. |

Versions exactes des bibliothèques : `non vérifié` à la date du document ; elles sont figées au lot 0 d'après les pages officielles.

### 3.2 Architecture

| Composant | Rôle |
| --- | --- |
| `api` | API REST, authentification, webhooks GitHub entrants (signature vérifiée), flux SSE du tableau de bord. |
| `web` | Tableau de bord. |
| `temporal` + `worker-pilotage` | Workflows Projet, Session, Passe, Escalade ; activités déterministes (GitHub, base, notifications). |
| `worker-agents` | Activités longues : lance une passe via l'adaptateur choisi, suit son exécution, récupère le compte rendu, mesure le coût. |
| `runner` | Hôte des conteneurs de passe (image de base par pile technique : Node, Python, JVM…). |
| `passerelle-llm` | LiteLLM : seul composant qui détient les clés d'API ; route chaque appel vers Mistral, OpenRouter ou un autre fournisseur ; applique un budget par passe (clé virtuelle) et journalise jetons et coûts. |
| `proxy-sortie` | Filtrage réseau par passe (jeton de passe → domaines autorisés). |
| `postgres` | Données de l'Orchestrateur, de Temporal et de la passerelle (bases séparées). |
| `coffre` | Clés d'API et secrets du porteur. |
| `notifieur` | Courriel (SMTP), webhook Slack/Teams, ntfy, issues GitHub. |

*Diagramme (version en ligne) : porteur → web → api → Temporal + pilotage ; GitHub → api (webhooks) ; pilotage → GitHub (fusion), postgres, notifieur, worker-agents → runner (un conteneur par passe) → proxy-sortie → GitHub et passerelle-llm (clés Mistral, OpenRouter).*

Le pilotage (en bleu) est le seul composant qui décide d'une transition et le seul à fusionner. Les conteneurs de passe ne sortent que par le proxy filtrant et n'atteignent les modèles qu'à travers la passerelle LLM, seule détentrice des clés d'API (Mistral, OpenRouter). Copilot, s'il est activé, travaille directement chez GitHub.

### 3.3 Modèle de données

Toutes les tables portent `organisation_id` (préparation multi-clients) et des horodatages `cree_le` / `maj_le` en UTC. Les identifiants sont des UUID v7.

| Table | Colonnes principales | Remarques |
| --- | --- | --- |
| `projet` | id, nom, depot (owner/repo), etat, budget\_total\_eur, budget\_mensuel\_eur, parallelisme\_max, recettes\_max, langue, pause | `etat` : `CRÉATION`, `ANALYSE`, `PLANIFICATION`, `EXÉCUTION`, `RECETTE_FINALE`, `EN_VALIDATION`, `CLÔTURÉ`, `SUSPENDU`. |
| `specification` | id, projet\_id, version, commit\_sha, chemin | Version = commit du dossier `spec/`. |
| `plan` | id, projet\_id, version, pr\_numero, etat, approuve\_par, approuve\_le | Un seul plan approuvé actif. |
| `session` | id, projet\_id, numero (ex. `15b`), nom, etat, priorite, fichiers\_declares (text\[\]), environnement, branche, pr\_numero, nb\_recettes\_refusees, complexite (1 à 3), modele\_impose? | Index unique (projet\_id, numero). |
| `dependance` | session\_id, depend\_de\_session\_id | Contrôle d'acyclicité à l'approbation du plan. |
| `jalon` | id, projet\_id, code (ex. `H2`), libelle, etat, leve\_par, leve\_le | Lien n-n `session_jalon`. |
| `agent` | id, adaptateur, fournisseur, modele, cle\_api\_ref, contexte\_max, appel\_outils, tarifs, niveau\_par\_role (jsonb), taux\_validation, exclu, budget\_restant\_eur | Catalogue tenu par l'Orchestrateur à partir des clés déclarées ; le porteur ne règle que l'exclusion. |
| `passe` | id, session\_id, numero, type, agent\_id, etat, debut, fin, commit\_debut, commit\_fin, compte\_rendu (jsonb), cout\_eur, jetons\_entree, jetons\_sortie, motif\_echec | `type` : `DÉVELOPPEMENT`, `RECETTE`, `CORRECTION`, `MISE_À_JOUR`. |
| `verdict` | passe\_id, valeur, defauts (jsonb), commit\_recette | Valeur parmi les trois verdicts. |
| `escalade` | id, projet\_id, session\_id?, categorie, question, options (jsonb), recommandation, etat, echeance, reponse, repondu\_par, repondu\_le, issue\_numero | `etat` : `OUVERTE`, `RÉPONDUE`, `ANNULÉE`. |
| `decision` | id, escalade\_id, fichier\_adr, commit\_sha | Une décision = un fichier versionné. |
| `evenement` | id, projet\_id, session\_id?, passe\_id?, type, acteur, donnees (jsonb) | Journal append-only ; aucune mise à jour ni suppression (règle SQL). |
| `cout` | id, projet\_id, passe\_id?, fournisseur, montant\_eur, quantite, unite, source | Source : `mesuré` (renvoyé par l'API) ou `estimé`. |
| `secret_ref` | id, projet\_id, nom, domaine, en\_tete, coffre\_chemin | Jamais la valeur. |
| `abonnement_notif` | utilisateur\_id, categorie, canal, cible |  |

### 3.4 Machine à états en code

Les transitions de session sont une table déclarative `(état, événement, garde) → (état suivant, actions)` dans un module pur, sans entrée-sortie, testé exhaustivement. Le workflow Temporal `SessionWorkflow` reçoit la fin de chaque passe (et le verdict d'une recette) comme **résultat de son workflow enfant** `PasseWorkflow`, et les faits externes par des signaux (`ci_changee`, `reponse_humaine`, `abandon`, `blocage`…), puis applique la table *(précision du 2026-12-07, ADR 0007)*. Une transition non prévue lève une erreur et crée une escalade technique : jamais de passage silencieux.

Exemples de gardes : `ci_verte(tete_pr)`, `rapport_present(pr, "rapports/NN-nom.md")`, `aucun_fichier_interdit(diff)`, `nb_tests_apres >= nb_tests_avant`, `budget_restant >= cout_estime`, `agent_recette ∉ agents_ayant_touche(session)`.

Les workflows Temporal sont : `ProjetWorkflow` (phases, boucle d'ordonnancement), `SessionWorkflow` (un par session), `PasseWorkflow` (lance l'activité agent avec délai maximal et battements de cœur), `EscaladeWorkflow` (création, notification, relances 24 h / 72 h, attente du signal de réponse). Les identifiants de workflow sont déterministes (`session-{projet}-{numero}`) pour garantir l'unicité après redémarrage.

### 3.5 Adaptateurs d'agents

**Interface commune.** Chaque fournisseur est caché derrière la même interface Python ; l'Orchestrateur ne connaît que celle-ci.

```python
class AdaptateurAgent(Protocol):
    nom: str
    capacites: Capacites          # roles, langages, execution_locale|distante, mesure_cout
    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse: ...
    async def etat(self, p: PoigneePasse) -> EtatPasse: ...        # EN_COURS | TERMINEE | ECHEC
    async def annuler(self, p: PoigneePasse) -> None: ...
    async def resultat(self, p: PoigneePasse) -> ResultatPasse: ... # compte rendu + cout + journaux
```

`OrdreDePasse` contient : type de passe, dépôt, branche, commit de départ, prompt rendu, fichiers à lire en priorité, liste de domaines réseau, noms des secrets disponibles, durée maximale, budget maximal de la passe.

**Compte rendu structuré.** Quel que soit l'agent, la passe doit produire un bloc JSON validé par un schéma Pydantic, déposé à deux endroits : en sortie finale de l'agent quand l'adaptateur la capte, et dans un commentaire de PR entre les marqueurs `<!-- orchestrateur:compte-rendu -->` (seul canal fiable pour un agent distant). Champs : `type_passe`, `etat` (`terminée`/`bloquée`), `criteres` (code, atteint, preuve), `non_verifie[]`, `besoins_humains[]` (catégorie, question, options, recommandation), `defauts[]` pour une recette, `verdict` pour une recette, `commits[]`. Un compte rendu absent ou invalide = passe en échec technique, relancée une fois avec un rappel du format.

**Deux familles d'adaptateurs.** Le cœur de l'Orchestrateur est un **moteur d'agent neutre** : OpenHands lancé dans un conteneur de passe, qui appelle n'importe quel modèle via la passerelle LLM. Changer de fournisseur ne touche ni au code ni aux prompts, seulement à la configuration des modèles par rôle. Les **produits propriétaires** (Claude Code, Codex, Copilot, Mistral Vibe CLI) sont des adaptateurs optionnels, utiles quand un abonnement ou un crédit y donne accès à moindre coût.

| Adaptateur | Mécanisme | Accès et facturation | Rôles visés | Points d'attention |
| --- | --- | --- | --- | --- |
| `moteur-neutre` (par défaut) | OpenHands sans interface dans un conteneur de passe, modèle choisi par rôle, appels via la passerelle LLM | Clé d'API : Mistral en direct, ou OpenRouter pour Anthropic, OpenAI, Google, etc. Facturé à l'usage, mesuré par la passerelle. | Tous | Options de ligne de commande d'OpenHands : `non vérifié`. Lit `AGENTS.md` via le prompt standard. |
| `mistral-vibe` (prioritaire pour Mistral) | Mistral Vibe CLI en mode non interactif dans un conteneur de passe | Clé de type Vibe, créée par l'outil Vibe lui-même ; consomme l'allocation Vibe du forfait (255 €/mois en Pro), pas le crédit API | Développement, correction, recette | Seul moyen légitime d'utiliser l'allocation Vibe : passer par l'outil officiel. On n'extrait pas la clé Vibe pour la donner à un autre outil. À tester au lot 3 : première connexion de Vibe CLI dans un conteneur, conservation de sa clé entre passes, et quelle enveloppe baisse réellement. Mode non interactif et format de sortie : `non vérifié`. |
| `copilot-coding-agent` (optionnel) | Issue contenant l'ordre de passe, assignée à Copilot ; suivi par les webhooks de la PR qu'il ouvre | Abonnement GitHub Copilot (requêtes premium incluses puis facturées au-delà) | Développement, correction | Copilot choisit sa branche (préfixe `copilot/`), adoptée comme branche de session. Assignation par API REST : `non vérifié`. Coût estimé, pas mesuré. |
| `claude-code` / `codex` (optionnels) | CLI officielle en mode non interactif dans un conteneur de passe | Clé d'API payée à l'usage, ou jeton d'abonnement du porteur (Claude Pro/Max via claude setup-token, ChatGPT via connexion Codex), selon les règles du tableau ci-dessous. | Tous | Le même modèle est joignable par le `moteur-neutre` via OpenRouter : ces adaptateurs ne servent que si l'outil propriétaire donne de meilleurs résultats, à mesurer. |
| `humain` | Escalade « réaliser cette session » ; le porteur ou un développeur pousse sur la branche puis signale la fin | — | Tous | Permet de reprendre la main sans sortir du processus. |
| `simule` | Agent factice piloté par scénario (succès, blocage, verdict refusé, délai) | — | Tests | Indispensable aux tests de bout en bout. |

**Deux enveloppes Mistral distinctes.** Le forfait Mistral Pro contient deux crédits mensuels qui ne se mélangent pas : l'**utilisation de l'API** (25,50 €), consommée par les clés de type Studio créées dans la console, et l'**usage de Vibe** (255 €), consommé par les outils Vibe via des clés de type Vibe qu'ils créent eux-mêmes. Le `moteur-neutre` avec une clé Studio ne puise donc que dans les 25,50 €. Pour profiter des 255 €, les passes Mistral passent par l'adaptateur `mistral-vibe`, qui peut aussi faire des recettes (avec un modèle différent de celui du développement). La sélection automatique voit ces deux accès comme deux entrées distinctes du catalogue, chacune avec son budget restant. Constaté sur la console Mistral du porteur le 06/12/2026 ; montants propres au forfait Pro à cette date.

**Deux types d'accès, pour tous les fournisseurs.** Mistral n'est pas un cas isolé : les cinq fournisseurs étudiés distinguent un accès **par clé d'API**, facturé à l'usage et utilisable par n'importe quel outil, et un accès **par abonnement**, qui consomme le quota du forfait mais seulement à travers l'outil officiel de l'éditeur. L'Orchestrateur gère donc deux sortes d'entrées dans son catalogue :

- `cle_api` : clé détenue par la passerelle LLM, utilisable par le `moteur-neutre` ; budget en euros. Elle s'ajoute, se remplace et se retire **depuis l'interface**, sans commande ni redémarrage *(session 34, ADR 0030)* : le porteur choisit le fournisseur, colle la clé, la teste, choisit les modèles, puis confirme les tarifs et la limite. Avant l'ajout, l'écran dit où les données sont traitées et sous quelles conditions, ou « inconnu ». Fournisseurs du registre : Mistral, OpenRouter, OpenAI, DeepSeek, Kimi (Moonshot AI). Un autre service compatible avec l'API d'OpenAI s'ajoute par son adresse, en HTTPS et jamais vers une adresse interne, vérifiée à chaque connexion. Une clé retirée ou remplacée laisse finir la passe en cours. Un accès défectueux n'en bloque aucun autre.
- `abonnement` : jeton d'abonnement utilisable **uniquement** par l'adaptateur CLI officiel correspondant, lancé sans modification dans un conteneur de passe ; budget exprimé en quota (allocation, requêtes, limites horaires ou hebdomadaires), suivi par les retours de la CLI et par les erreurs de quota.

| Fournisseur | Accès par abonnement, sans interface | Ce que consomme l'abonnement | Restrictions officielles |
| --- | --- | --- | --- |
| Mistral | Vibe CLI, `vibe --prompt` ; clé de type Vibe créée dans Vibe > Code > Extensions, fournie par `MISTRAL_API_KEY` (testé le 06/12/2026) | Allocation Vibe du forfait | Compte individuel, usage personnel, « usage raisonnable » non chiffré |
| Anthropic | Claude Code, `claude -p` ; jeton d'un an créé par `claude setup-token`, fourni par `CLAUDE_CODE_OAUTH_TOKEN`, « pour les pipelines CI et les scripts » ([authentification](https://code.claude.com/docs/en/authentication)) | Limites du forfait Pro, Max, Team ou Enterprise | Uniquement avec Claude Code non modifié ; interdit de faire passer des requêtes par les identifiants d'abonnement d'autres utilisateurs ou d'intermédier ces identifiants ([conformité](https://code.claude.com/docs/en/legal-and-compliance)) |
| OpenAI | Codex CLI, `codex exec` ; connexion ChatGPT par code d'appareil (bêta) ou copie de `~/.codex/auth.json` ([authentification](https://learn.chatgpt.com/docs/auth)) | Limites incluses du forfait ChatGPT | OpenAI recommande la clé d'API pour l'automatisation et déconseille la connexion ChatGPT en CI sur des dépôts publics |
| Google | Antigravity CLI, `agy -p` ; connexion Google personnelle (Free, Pro, Ultra) ([prise en main](https://antigravity.google/docs/getting-started/?tab=cli)). Gemini CLI a été remplacée par Antigravity CLI pour les comptes personnels le 18/06/2026 | Quota du forfait Google AI | Connexion sans navigateur seulement par une URL OAuth manuelle ; Google oriente le CI vers une clé `GEMINI_API_KEY` |
| GitHub | Copilot CLI, `copilot -p` ; jeton personnel à portée fine avec la permission « Copilot Requests », fourni par `COPILOT_GITHUB_TOKEN`, recommandé « pour la CI/CD et les conteneurs » ([authentification](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli)) | Requêtes premium : une par prompt avec le modèle par défaut, multipliée selon le modèle ([facturation](https://docs.github.com/en/copilot/reference/copilot-billing/request-based-billing-legacy/copilot-requests)) | Jeton personnel, pas d'organisation |

**Règles qui en découlent.** Un jeton d'abonnement n'est jamais passé à un autre outil que la CLI officielle de son éditeur, ni partagé entre plusieurs personnes. Aucun format documenté ne distingue une clé d'abonnement d'une clé d'API : le porteur déclare l'origine de chaque clé d'API, et une clé d'abonnement y est refusée sans être enregistrée *(session 30, P2-9)*. Si l'Orchestrateur est un jour proposé à d'autres, chaque utilisateur fournit ses propres accès, et les accès par abonnement exigent de vérifier les conditions commerciales de chaque éditeur. Pour un dépôt public, on préfère les accès par clé d'API, conformément à l'avertissement d'OpenAI. Vérifié le 06/12/2026 sur les pages officielles citées ; ces règles changent souvent et sont revérifiées avant le lot 5.

**Fichier de règles.** Le dépôt produit ne contient qu'un fichier de règles, `AGENTS.md`. Le prompt standard demande à tout agent de le lire en premier. Un adaptateur propriétaire qui attend un autre nom (`CLAUDE.md`, `.github/copilot-instructions.md`) crée un lien dans le conteneur de passe, ou ajoute la consigne « lis `AGENTS.md` » à l'issue pour Copilot ; rien de propre à un fournisseur n'est commité.

**Sélection automatique du modèle.** L'Orchestrateur choisit lui-même le modèle de chaque passe, d'après la complexité de la session et les capacités des modèles dont il dispose. Le porteur ne configure pas de profil ; il peut seulement exclure un modèle ou en imposer un pour une session. Pour respecter le principe 3, un LLM évalue la complexité, mais c'est du code qui choisit, avec une justification journalisée.

1. **Catalogue des modèles disponibles.** Construit à partir des clés d'API déclarées (liste des modèles exposés par Mistral et OpenRouter). Pour chaque modèle : fournisseur, fenêtre de contexte, appel d'outils, tarifs, crédit ou budget restant sur sa clé, et un **niveau mesuré par rôle** (1 à 3).
2. **Niveau mesuré.** Il vient d'une évaluation faite par l'Orchestrateur sur des sessions de référence (lot 5), puis il est mis à jour en continu par les résultats réels : taux de validation en première recette, échecs techniques, respect du format du compte rendu. Pour le rôle de **recette**, ces résultats peuvent faire baisser le niveau, jamais le faire monter : un taux de « validée » élevé peut venir d'un recetteur trop indulgent. Ce niveau ne monte que par l'évaluation sur des sessions de référence, dont les défauts sont connus. Un modèle nouveau ou jamais évalué commence au niveau 1 et n'est confié qu'à des sessions simples tant qu'il n'a pas fait ses preuves.
3. **Complexité de la session (1 à 3).** Estimée par le planificateur et inscrite dans `sessions/NN-nom.md`, d'après des critères explicites : nombre de fichiers et de modules touchés, nouveauté d'architecture, sujet sensible (sécurité, droits, données multi-tenant, réglementaire), intégration externe, taille du contexte à lire. Elle est rehaussée d'un cran après une recette refusée ou deux échecs techniques.
4. **Règle de choix.** Candidats = modèles non exclus, de niveau ≥ complexité pour le rôle, avec un contexte suffisant, un budget suffisant et, pour la recette, un modèle différent de ceux qui ont développé ou corrigé (RG-02) et de niveau au moins égal. Parmi eux, l'Orchestrateur prend celui dont le **coût attendu par session validée** est le plus bas (coût estimé de la passe ÷ taux de validation du modèle). La planification prend toujours le meilleur niveau disponible.
5. **Aucun candidat** (crédits épuisés, aucun modèle assez fort, un seul fournisseur pour la recette) : la session passe en `BLOQUÉE` et une escalade explique pourquoi, avec les options (relever un budget, ajouter une clé, accepter un modèle de niveau inférieur).
6. **Traçabilité.** Chaque choix est enregistré avec les candidats écartés et la raison, visible sur la fiche de session.
7. **Veille des modèles** *(session 32, ADR 0028)*. Chaque jour, ou à la demande, l'Orchestrateur lit la liste de chaque fournisseur déclaré : liste publiée pour une clé d'API, modèles annoncés par la CLI officielle pour un abonnement, sans appel facturé. Un nouveau modèle, un retrait annoncé ou constaté et un prix modifié sont annoncés une seule fois, à l'écran et dans le récapitulatif ; un courriel immédiat part seulement si un modèle **utilisé** va disparaître. Un nom stable qui passe à une nouvelle version n'est pas un retrait : seul un nom qui ne répond plus en est un. Le porteur ajoute un modèle à un accès en confirmant ; il commence au niveau 1, **à l'essai** : tant qu'il n'a ni session validée ni évaluation, il ne reçoit ni la planification ni la vérification finale, sauf accord du porteur quand il est seul. Un modèle par clé d'API n'est candidat que si la passerelle dit le servir. Une liste vide, tronquée ou injoignable ne retire rien. Un modèle retiré n'est plus candidat ; un prix absent est « inconnu », jamais 0.

**Contrôles après passe, faits par l'Orchestrateur et non par l'agent** : diff limité aux fichiers autorisés, aucun fichier de plan ou de journal modifié, nombre de tests non décroissant (lu depuis l'artefact JUnit de la CI), recherche de secrets (`gitleaks`) sur le diff, taille du diff sous le plafond, rapport présent et conforme au modèle.

### 3.6 Intégration GitHub

- **Webhooks reçus** (signature HMAC vérifiée, livraison idempotente par `X-GitHub-Delivery`) : `pull_request`, `pull_request_review`, `issue_comment`, `check_suite`, `check_run`, `workflow_run`, `push`, `issues`. Chaque webhook devient un signal Temporal vers le bon workflow.
- **Filet de sécurité** : une tâche de réconciliation toutes les 10 minutes relit l'état des PR ouvertes et des checks, au cas où un webhook serait perdu.
- **Règles du dépôt** (rulesets créés par l'Orchestrateur au lancement de la planification, puis relus sur GitHub) : `main` protégée, poussée réservée à l'App « Orchestrateur », fusion à elle et au porteur, qui passe par une PR ; checks obligatoires dès que leurs noms sont connus ; historique linéaire ; branches `session/*` et `plan/*` modifiables par l'App « Agents ». Une règle existante n'est jamais modifiée ; un échec est affiché et expliqué. Ainsi, même un agent qui désobéit ne peut ni fusionner ni toucher à `main`.
- **Jetons** : jetons d'installation d'App (durée de vie d'une heure, renouvelés par le runner), portée limitée au dépôt du projet. Permissions de l'App « Agents » : `contents: write`, `pull_requests: write`, `issues: write`, `checks: read`, `actions: read`.
- **Fusion** : `PUT /repos/{owner}/{repo}/pulls/{n}/merge` avec `merge_method=squash` et le paramètre `sha` de la tête vérifiée, ce qui fait échouer la fusion si un commit est arrivé entre la vérification et la fusion.
- **Journal dans le dépôt** : l'Orchestrateur commite lui-même `ROADMAP.md`, `decisions/` et le bloc d'état du `README.md` sur `main`, avec des commits préfixés `[ROADMAP]`, sérialisés par un verrou par projet (pas de conflit entre passes parallèles).
- **Labels** : `session:en-cours`, `session:en-recette`, `session:a-corriger`, `recette:validee`, `orchestrateur:escalade`.

### 3.7 Sécurité et bac à sable

| Menace | Mesure |
| --- | --- |
| Service ajouté par son adresse qui mène au réseau interne *(session 34)* | HTTPS seulement ; adresses publiques vérifiées à l'enregistrement et à chaque connexion, par Cadence et par la passerelle ; aucune redirection suivie ; adresse non modifiable. |
| Fuite de secret par l'agent (prompt, logs, commit) | Les clés d'API restent dans la passerelle LLM ; le conteneur ne reçoit qu'une clé virtuelle valable pour la passe et plafonnée. Les autres secrets sont injectés par le proxy en en-tête vers leur seul domaine autorisé. `gitleaks` sur chaque diff ; masquage des motifs dans les journaux. |
| Injection de prompt via le contenu du dépôt, d'une issue ou d'une page web | Ordres de passe uniquement depuis l'Orchestrateur ; commentaires externes traités comme données ; liste blanche des auteurs dont les commandes `/choix` sont acceptées ; réseau restreint par passe. |
| Agent qui sort de son périmètre (fusion, `main`, autres branches) | Droits GitHub techniquement limités (3.6) ; contrôle du diff après passe. |
| Action destructive dans le conteneur | Conteneur rootless, sans privilèges, système de fichiers jetable, quotas CPU/mémoire/disque, pas d'accès au socket Docker de l'hôte. |
| Emballement de coûts | Budget par passe transmis à l'agent et contrôlé par l'activité (arrêt à dépassement) ; plafonds projet et mensuel ; interrupteur d'arrêt global. |
| Compromission du tableau de bord | Authentification OIDC (GitHub ou Google) + second facteur ; sessions courtes ; journal d'audit des actions humaines. |
| Dépendance malveillante ajoutée par un agent | Revue automatique des nouvelles dépendances (liste dans le compte rendu, vérification `osv-scanner`) ; escalade Sécurité si vulnérabilité critique. |

### 3.8 Prompts et fichiers de règles

- Les prompts sont des gabarits Jinja2 versionnés dans le dépôt de l'Orchestrateur (`prompts/planification.md.j2`, `developpement`, `recette`, `correction`, `mise_a_jour`, `synthese_escalade`). Ils sont écrits pour n'importe quel modèle : aucune syntaxe ni balise propre à un fournisseur. Chaque passe enregistre le prompt rendu, la version du gabarit et le modèle utilisé.
- À l'initialisation d'un projet, l'Orchestrateur pose dans le dépôt produit un fichier de règles unique et neutre, `AGENTS.md`, qui reprend les règles éprouvées sur Preuve NIS2 (périmètre, langue, secrets, ne rien inventer, tests). Aucun fichier propre à un fournisseur n'est commité (3.5).
- Gabarits de fichiers générés par le planificateur : `sessions/NN-nom.md` (objectif, périmètre, fichiers déclarés, critères d'acceptation numérotés, environnement, hors périmètre), `sessions/NN-nom.recette.md` (checklist spécifique, commandes de vérification), `rapports/MODELE.md`.
- Chaque prompt est évalué sur un jeu de sessions de référence avec chaque modèle du profil, pour détecter un modèle qui suit mal le format du compte rendu.

### 3.9 Coûts

- Le coût des passes du `moteur-neutre` est **mesuré** par la passerelle LLM (jetons × tarif de chaque modèle). Les adaptateurs sur abonnement ou crédit (Copilot, Vibe) ont un coût **estimé** et un compteur de consommation propre (requêtes premium, crédit restant).
- Chaque clé d'API a son propre plafond mensuel ; quand le crédit d'une clé est épuisé, l'Orchestrateur choisit un autre modèle candidat ou escalade.
- **Limites par accès** *(session 30)*. Chaque accès a son mode : montant en euros pour une clé d'API, pourcentage du forfait ou quantité pour un abonnement. Le porteur règle un seuil d'arrêt par limite, sur 5 heures glissantes, une semaine ou un mois, ancrés s'il le veut sur la date de renouvellement, pour tout l'accès ou pour un seul modèle. Un accès arrêté n'arrête pas les autres. Il ne lance plus aucune passe, planification et vérification finale comprises : elles attendent sa reprise.
- **Reprise automatique.** L'accès reprend seul à l'heure affichée. L'heure annoncée par le fournisseur passe avant la règle configurée. Arrêts et reprises sont au journal.
- **Un pourcentage n'est jamais inventé.** Il est publié par le fournisseur, ou estimé sur un forfait déclaré ou étalonné par le porteur et dit « estimé » avec sa source, ou « non mesuré », jamais 0.
- Les tarifs ne sont jamais devinés. Pour un accès ajouté depuis l'interface, le porteur confirme le prix de chaque modèle, avec sa devise, sa date et sa source ; les prix publiés ne font que pré-remplir l'écran *(session 34)*. La grille tarifaire datée, dans un fichier, reste valable pour les autres. Un modèle sans tarif confirmé ne sert pas, et l'écran le dit.
- Estimation avant lancement : médiane des passes de même type et de même modèle sur le projet, sinon valeur par défaut du modèle.
- Indicateurs : coût par session fusionnée, taux de validation en première recette **par modèle**, nombre moyen de passes par session. Ils alimentent le niveau mesuré de chaque modèle (3.5), donc la sélection automatique ; pour le rôle de recette, ils ne peuvent que le faire baisser.

### 3.10 API de l'Orchestrateur

| Méthode et chemin | Usage |
| --- | --- |
| `POST /projets` | Créer un projet (dépôt, budget, agents). |
| `POST /projets/{id}/specification` | Déclarer une nouvelle version de la spécification (commit). |
| `POST /projets/{id}/protection` | Poser les règles absentes et relire la protection de `main`. |
| `POST /projets/{id}/plan/approuver` | Approuver le plan (équivalent de l'approbation de la PR `[PLAN]`). |
| `POST /projets/{id}/pause` · `/reprendre` · `/arret-urgence` | Pilotage global. |
| `GET /projets/{id}/sessions` · `GET /sessions/{id}` | État et passes. |
| `POST /sessions/{id}/relancer` · `/abandonner` · `/changer-agent` | Actions sur une session. |
| `GET /escalades?etat=OUVERTE` · `POST /escalades/{id}/reponse` | File des escalades et réponse. |
| `POST /jalons/{id}/lever` | Lever un jalon humain. |
| `GET` · `DELETE /projets/{id}/assistant` · `POST …/messages` · `POST …/actions/{id}/confirmation` · `/annulation` · `PUT …/plafond` | Dialogue avec Cadence : lire, effacer, demander (réponse au fil de l'eau), confirmer ou annuler une action, régler le plafond. *(Session 33.)* |
| `GET /projets/{id}/evenements` (SSE) | Flux temps réel du tableau de bord. |
| `POST /webhooks/github` | Réception des événements GitHub. |

Schéma OpenAPI généré et publié ; une CLI `orch` reprend les mêmes opérations.

### 3.11 Observabilité

- Journaux JSON structurés avec `projet_id`, `session`, `passe_id`, `workflow_id` ; masquage des secrets.
- Traces OpenTelemetry de bout en bout (webhook → signal → activité → appel agent).
- Métriques Prometheus : passes en cours, durée et coût des passes, escalades ouvertes et leur âge, taux d'échec technique par adaptateur, retard des webhooks.
- Alertes : passe sans battement de cœur depuis 15 min, escalade Sécurité ouverte, budget à 80 %, CI rouge sur `main`.

### 3.12 Déploiement

- Docker Compose sur un VPS pour la v1 : `api`, `web`, `worker-pilotage`, `worker-agents`, `temporal`, `temporal-ui`, `postgres`, `passerelle-llm`, `proxy-sortie`, `coffre`, `caddy` (TLS). Le runner peut être le même hôte (Docker rootless) ou une machine dédiée.
- Sauvegarde quotidienne chiffrée de PostgreSQL hors site ; test de restauration mensuel. L'état du projet reste reconstructible depuis le dépôt (principe 2).
- Mises à jour sans perte : les workers Temporal sont versionnés (*worker versioning*) pour que les workflows en cours terminent sur l'ancien code.
- Dimensionnement, mesuré en session 36 : 2,1 Go de mémoire au repos et 30 Go de disque pour l'Orchestrateur, + 2 vCPU / 4 Go au plus par passe locale simultanée. Une passe à la fois sur 12 Go, deux sur 24 Go. `sudo cadence mesures` refait ces mesures sur le vrai serveur (`docs/EXPLOITATION.md`).

### 3.13 Stratégie de test

| Niveau | Contenu | Outil |
| --- | --- | --- |
| Unitaire | Table de transitions exhaustive, gardes, choix d'agent, calcul de priorité, acyclicité du plan, validation des comptes rendus | pytest + Hypothesis (tests par propriétés) |
| Workflow | `SessionWorkflow` et `EscaladeWorkflow` en temps simulé (relances 24 h / 72 h, délais dépassés, signaux dans le désordre) ; tests de rejeu d'historique | Environnement de test Temporal |
| Intégration | Adaptateurs contre des faux serveurs (GitHub, APIs des fournisseurs) ; proxy de sortie (domaine refusé, secret injecté) | pytest, respx, conteneurs de test |
| Bout en bout | Projet jouet de 5 sessions avec l'agent `simule` sur un vrai dépôt de test : succès, recette refusée puis corrigée, blocage + réponse humaine, conflit, budget épuisé | Scénarios automatisés en CI |
| Réel (manuel, hebdomadaire) | Projet jouet avec les vrais modèles du profil (Mistral, modèles via OpenRouter) pour suivre la qualité et les coûts | Rapport comparé |
| Sécurité | Tentatives d'injection de prompt dans issues et fichiers, agent factice qui tente de pousser sur `main`, d'exfiltrer une variable, d'appeler un domaine interdit | Scénarios dédiés |

Couverture visée : 90 % du module de pilotage, 100 % des transitions de la table d'états.

## 4. Plan de réalisation, risques et points ouverts

### 4.1 Lots

Chaque lot est livrable et utilisable seul ; le lot 3 suffit déjà à automatiser le processus actuel de Preuve NIS2 avec Claude seul.

1. **Lot 0 — Socle et audit du VPS** : un agent audite le VPS existant (CPU, mémoire, disque, Docker rootless, ports, services déjà présents) et rend un rapport « suffisant / à agrandir / machine dédiée ». Puis dépôt, CI, Docker Compose, PostgreSQL, Temporal, API minimale, authentification, versions de bibliothèques vérifiées et figées. *Critère de sortie* : un workflow « bonjour » survit à un redémarrage du worker.
2. **Lot 1 — Machine à états et agent simulé** : modèle de données, table de transitions, `SessionWorkflow`, `PasseWorkflow`, adaptateur `simule`, import d'un plan existant (format `ROADMAP.md`). *Sortie* : projet jouet de 5 sessions mené à bout en simulation, avec refus, correction et blocage.
3. **Lot 2 — GitHub et bac à sable** : deux GitHub Apps, rulesets, webhooks, réconciliation, fusion, commits `[ROADMAP]`, runner rootless, proxy de sortie. *Sortie* : les scénarios de sécurité (poussée sur `main`, domaine interdit, exfiltration) échouent tous.
4. **Lot 3 — Moteur neutre, passerelle LLM et escalades** : passerelle LiteLLM avec la clé Mistral et une clé OpenRouter, clés virtuelles par passe, adaptateur `moteur-neutre` (OpenHands) et adaptateur mistral-vibe (Vibe CLI en mode non interactif) ; `EscaladeWorkflow`, notifications courriel et issue GitHub, décisions ADR. *Sortie* : une session réelle va de `PRÊTE` à `FUSIONNÉE` sans intervention, développée par un modèle Mistral et recettée par un modèle d'un autre fournisseur, et une escalade est résolue par réponse du porteur.
5. **Lot 4 — Planification** : analyse de spécification, génération du plan, des fichiers de session et de `AGENTS.md`, PR `[PLAN]`, contrôle d'acyclicité, changement de spécification différentiel. *Sortie* : une spécification de 10 pages donne un plan approuvable avec au plus 20 % de sessions à redécouper.
6. **Lot 5 — Sélection automatique et adaptateurs optionnels** : catalogue des modèles, évaluation sur sessions de référence, sélection automatique par complexité, bascule sur crédit épuisé ; adaptateurs `mistral-vibe` et `copilot-coding-agent` si leur intérêt est confirmé (4.3). *Sortie* : tableau comparatif coût / taux de validation par modèle sur le projet jouet.
7. **Lot 6 — Tableau de bord et exploitation** : interface web, SSE, récapitulatif quotidien, Slack/ntfy, métriques, alertes, sauvegardes, recette finale et clôture de projet. *Sortie* : un projet complet mené de la spécification à la livraison, avec rapport final.

### 4.2 Risques

| Risque | Effet | Parade |
| --- | --- | --- |
| Sessions trop grosses ou mal découpées par le planificateur | Échecs répétés, coûts | Plafond de taille de session, validation humaine du plan, escalade « découper » après 3 refus. |
| Recette complaisante (agent qui valide trop vite) | Défauts fusionnés | Fournisseur différent, contrôles objectifs faits par l'Orchestrateur, échantillon de recettes relues par l'humain, recette finale de bout en bout. |
| Dérive d'architecture sur la durée | Code incohérent | `docs/ARCHITECTURE.md` imposé dans chaque prompt, session périodique « revue d'architecture » ajoutée au plan toutes les 10 fusions. |
| Évolution rapide des API d'agents (Copilot, OpenHands, SDK) | Adaptateur cassé | Interface d'adaptateur stable, tests d'intégration hebdomadaires réels, bascule automatique sur l'agent suivant. |
| Coûts supérieurs à l'estimation | Budget dépassé | Plafonds durs, estimation par médiane, alerte à 80 %. |
| Porteur submergé d'escalades | Projet ralenti | Regroupement quotidien, questions « à défaut, hypothèse X », recommandation systématique. |
| Conditions d'utilisation des fournisseurs (usage automatisé, comptes partagés) | Blocage de compte | Vérifier les conditions de chaque fournisseur avant le lot 5 (`non vérifié`). |

### 4.3 Points non vérifiés à lever avant développement

- [x] Vibe CLI en mode non interactif — vérifié le 06/12/2026 dans la [documentation officielle](https://docs.mistral.ai/vibe/code/cli/work-with-cli) : mode programmatique prévu « pour les scripts et la CI » (`--prompt`, `--auto-approve`, `--max-turns`, `--time-limit`, `--output json`, `--trust`, `--enabled-tools`, codes de sortie 0 à 3). Clé créée une fois depuis Code > Vibe CLI, puis fournie par `MISTRAL_API_KEY` ([clés et profils](https://docs.mistral.ai/vibe/code/cli/api-keys-profiles)) : pas de navigateur dans le conteneur. « Vibe Code uses the Vibe allowance ». Testé le 06/12/2026 dans un conteneur Linux sans écran, avec Vibe 3.2.1 : fausse clé dans MISTRAL\_API\_KEY, vraie clé Vibe ajoutée par le proxy de sortie vers api.mistral.ai. La tâche est réalisée (fichier créé), code de sortie 0, et export.json donne l'issue, les jetons (17 249) et le coût. L'injection par proxy fonctionne : le conteneur ne voit jamais la clé. Reste à confirmer dans la console quelle enveloppe a baissé.
- [ ] Conditions d'utilisation de Vibe pour un usage automatisé — vérifié en partie le 06/12/2026. Aucune clause n'interdit l'usage automatisé de Vibe. Mais le compte est « pour un usage individuel » et « à titre personnel », sans partage ; le forfait Pro est « soumis à des limites d'usage raisonnable » non chiffrées ; intégrer les produits Mistral à sa propre offre ou y donner accès à un tiers exige une autorisation écrite ([conditions hors EEE](https://legal.mistral.ai/terms/row-consumer-terms), [tarifs](https://mistral.ai/pricing)). Les conditions consommateurs EEE n'ont pas pu être lues. Usage de l'Orchestrateur par le porteur sur ses propres projets : zone grise plausible ; Orchestrateur proposé à d'autres : exige un contrat professionnel. Question écrite à poser au support Mistral avant le lot 3.
- [ ] Usage automatisé autorisé par les conditions de l'API Mistral, d'OpenRouter et des fournisseurs joints via OpenRouter ; frais d'OpenRouter sur l'achat de crédit. Note : selon la [page Abonnements](https://docs.mistral.ai/admin/billing-usage/subscriptions), l'usage fait via des « outils et harnais tiers » compte sur l'enveloppe API.
- [ ] Versions courantes et API de : Temporal (SDK Python), LiteLLM (clés virtuelles, budgets), OpenHands (mode sans interface), FastAPI, Pydantic.
- [ ] Capacité des modèles Mistral (Devstral) à tenir le format du compte rendu structuré sur une passe longue.
- [ ] Copilot coding agent : assignation à une issue par API REST, branche créée, consommation de requêtes premium.
- [ ] Permissions minimales des GitHub Apps et possibilité de réserver la fusion de `main` à une App via un ruleset (liste de contournement).
- [ ] Dimensionnement réel d'une passe locale (CPU, mémoire, durée) : couvert par l'audit du VPS au lot 0.

### 4.4 Décisions du porteur de projet

| Décision | Choix | État |
| --- | --- | --- |
| Langage du service | Python | Décidé le 05/12/2026 |
| Moteur de workflow | Temporal | Décidé le 05/12/2026 |
| Hébergement | Un agent audite le VPS existant (place, Docker, ports) avant toute installation ; machine dédiée seulement si l'audit le demande | Décidé le 05/12/2026, exécuté au lot 0 |
| Accès aux modèles | Clés d'API : clé Mistral Studio (crédit API) et clé OpenRouter pour les autres fournisseurs ; allocation Vibe utilisée via l'outil Vibe officiel. Les abonnements Claude Pro, ChatGPT et Copilot ne sont pas des prérequis. | Décidé le 05/12/2026 |
| Choix des modèles | Automatique, par l'Orchestrateur, selon la complexité de la session et le niveau mesuré des modèles disponibles (3.5) ; le porteur peut exclure ou imposer un modèle | Décidé le 05/12/2026 |
| Niveau des recetteurs | Ne monte jamais d'après leurs propres verdicts, seulement par l'évaluation sur des sessions de référence (3.5) | Décidé le 23/12/2026 |
| Limites par accès | Mode, seuil d'arrêt, fenêtre et modèle réglables par accès ; reprise automatique, heure du fournisseur prioritaire (3.9) | Décidé le 21/12/2026 |
| Clôture d'un projet | Tag proposé par Cadence et choisi par le porteur, guide de test, attente des retours et nouvelles itérations (2.3, étape 7) | Décidé le 22/12/2026 |
| Budget | Configuré par le porteur dans le tableau de bord ; toute limite atteinte lui est remontée par une escalade | Décidé le 05/12/2026 |
| Dialogue avec Cadence | Bulle en bas à droite, réduite à une icône pendant le défilement sur téléphone ; nom « Cadence » ; échanges gardés 30 jours et effaçables ; reprise annoncée seulement une fois constatée ; plafond de 2 € par mois au départ, réglable (2.7) | Décidé le 25/12/2026 |
| Projet pilote | Projet jouet d'abord (lots 1 à 3), puis un premier vrai projet planifié depuis sa seule spécification : l'application `ma-petite-ecole` (lots 4 à 6), au lieu des sessions restantes de Preuve NIS2 | Décidé le 05/12/2026, modifié le 21/12/2026 |

**Budget dans le tableau de bord.** La vue Réglages permet de fixer, en euros : un plafond total par projet, un plafond mensuel par projet, un plafond mensuel par clé d'API, et un plafond par passe (filet contre l'emballement). Les abonnements se règlent en pourcentage du forfait ou en quantité, avec un seuil d'arrêt et une reprise automatique (3.9, session 30). Le porteur choisit aussi les seuils d'alerte (par défaut 80 % et 100 %). Chaque seuil franchi déclenche une escalade de catégorie Budget, envoyée immédiatement (2.6). À 100 %, aucune passe ne démarre sur le périmètre concerné ; les passes en cours se terminent, sauf celle qui dépasse son propre plafond, arrêtée net. L'escalade propose : relever la limite (nouveau montant demandé et confirmé dans le tableau de bord, appliqué par Cadence), attendre le mois suivant, ou laisser l'Orchestrateur se replier sur un autre modèle dont la clé a encore du budget.
