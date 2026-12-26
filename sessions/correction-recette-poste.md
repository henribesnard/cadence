# Correction transverse — défauts de la recette sur le poste (S-31)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Statut | **Liste ouverte**, complétée pendant S-31. Lot 1 (RP-1, RP-3, RP-4, RP-13, RP-15, RP-18, RP-19, RQ-2 et une part de RL-4) : [`correction-recette-poste-lot1.md`](correction-recette-poste-lot1.md), fusionné le 2026-12-24 (#45). Pilotage de longue durée : #46, fusionnée le 2026-12-25. Lot 2 : [`correction-recette-poste-lot2.md`](correction-recette-poste-lot2.md), lancé le 2026-12-25 sans attendre la fin de S-31. Le reste forme le lot 3, après S-31 |
| Dépend de | S-31 terminée et lot 2 fusionné (lot 3) |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-recette-poste` (lot 3) |
| Recette | `sessions/correction-recette-poste.recette.md` (lot 3), à écrire à la clôture de la liste |

## Objectif

Corriger tous les défauts encore ouverts, trouvés pendant S-31 ou laissés en réserve par les recettes précédentes. Ce fichier est la **liste unique** : un défaut absent d'ici n'est pas prévu à la correction.

Sources : `rapports/31-recette-poste.md` (branche `session/31-recette-poste`, provisoire), `rapports/30-quotas-par-acces.recette.md`, `rapports/correction-essai-livraison.recette.md`. En cas d'écart avec ces rapports, relire le rapport et le code avant de corriger.

## 1. Défauts trouvés pendant S-31

| N° | Gravité | Défaut | Preuve | Attendu |
| --- | --- | --- | --- | --- |
| RP-1 | majeur | La création accepte un dépôt auquel les Apps n'ont pas accès : le projet existe mais ne pourra jamais fonctionner | Projet créé sur un dépôt public tiers ; `creer` (`backend/src/cadence/api/routes/projets.py`) ne contrôle que le doublon | Vérifier l'accès réel des deux Apps avant de créer ; sinon refuser avec l'explication et le lien d'installation |
| RP-2 | à qualifier | Aucun moyen d'archiver ou de supprimer un projet créé par erreur | Aucune route de suppression ni d'archivage dans l'API ; un projet créé par erreur reste dans la liste | Archivage réversible, avec confirmation et arrêt propre des workflows |
| RP-3 | majeur | La branche `main` des projets pilotés n'est pas protégée | `creer_rulesets` (`backend/src/cadence/github/client.py`) n'est appelé nulle part. Dépôt d'essai, après approbation du plan : liste des rulesets vide et `main` avec `protected: false` | Protéger `main` au bon moment, vérifier l'effet réel, signaler clairement un échec. Vérifier à la source si l'offre GitHub du dépôt le permet (dépôt privé : `non vérifié`) |
| RP-4 | majeur | Un premier plan ne peut pas être rejeté ni renvoyé au planificateur avec un motif : approuver, abandonner ou modifier la PR à la main | `OPTIONS_VALIDATION` (`backend/src/cadence/pilotage/planification.py`) ; le rejet n'existe que pour un plan différentiel | « À revoir » avec motif obligatoire, nouvelle passe du planificateur, nouvelle proposition. Ne plus présélectionner l'approbation |
| RP-5 | mineur | Le planificateur a proposé un plan sans aucun parallélisme possible, sans que rien ne le signale : 06 et 07 déclaraient toutes deux `app/main.py` | Plan v1 du projet d'essai (899b878), corrigé à la main (429c00e) | Consigne : prévoir des points d'extension quand des sessions indépendantes partagent un fichier. À l'approbation, afficher les sessions qui pourront avancer ensemble et celles qu'un fichier partagé empêche |
| RP-6 | mineur | Sur écran étroit, l'interrupteur n'a pas de libellé visible : « activé » se lit comme « en pause » | `web/src/coquille/barre-superieure.tsx`, texte masqué sous `xl` | État lisible à toutes les largeurs ; libellé accessible cohérent |
| RP-7 | mineur | La Vue d'ensemble affiche « Pas encore de plan » alors qu'un plan est proposé | Observation de S-31 | Distinguer aucun plan, plan proposé, plan approuvé |
| RP-8 | mineur | « Total du projet 0,00 € » à côté de consommations d'abonnement : peu clair. De même « Coût par session fusionnée : 0,00 € » et « Aucune dépense » | Observation de S-31, confirmée par l'essai de Vibe du 2026-12-25 : l'explication n'existe que dans une infobulle | Dire que les abonnements ne sont pas facturés en euros |
| RP-9 | mineur | Ouvrir Cadence sur `127.0.0.1` mène à une erreur GitHub (« Invalid Redirect URI ») | Le retour OAuth est enregistré pour `localhost` | Rediriger vers l'adresse configurée avant la connexion, ou l'expliquer |
| RP-10 | à examiner | Le suivi en direct s'est figé, puis page blanche après actualisation, dans le navigateur intégré de VS Code | L'affichage est revenu une fois le relais distant de VS Code désactivé et le port 5173 non transféré ; Chrome n'était pas touché. Cause exacte non établie | Vérifier qu'un flux interrompu est signalé et reprend ; documenter le réglage dans `docs/DEVELOPPEMENT.md` |
| RP-11 | mineur | Avertissement pnpm sur `@tanstack/react-router` à l'installation | Journal de S-31 ; l'interface fonctionne | Établir s'il est attendu, puis le traiter ou le documenter |
| RP-12 | mineur | La même escalade s'appelle « Incident technique » dans le courriel et « Choix technique » dans l'interface | Escalade « aucun modèle disponible » de la session 01 ; catégorie `TECHNIQUE` (`backend/src/cadence/domaine/escalades.py`), sans libellé propre dans `web/src/lib/format.ts` | Un seul libellé par catégorie, partout |
| RP-13 | mineur | Fiche de session, lien « Branche » cassé (404) | `/blob/main/session/…` au lieu de `/tree/session/…` ; rapport de S-31 | Lien vers l'arbre de la branche, testé avec un nom contenant `/` |
| RP-14 | mineur | Explication du modèle choisi ambiguë : le nom affiché après « départagé » est celui du candidat écarté | `backend/src/cadence/domaine/selection.py:805-810` ; rapport de S-31 | Nommer clairement le modèle retenu et les écartés |
| RP-15 | majeur | Fiche de session, liens vers le fichier de session, la recette et le rapport cassés (404) | Chemin déduit du titre (`01-socle-applicatif-fastapi-sante-et-format`) alors que le dépôt contient `01-socle-applicatif.md` ; rapport de S-31 | Utiliser les chemins réels du plan, sur la branche qui contient le document |
| RP-16 | mineur | Vue d'ensemble : les Indicateurs restent périmés après une fusion, alors que l'Avancement est à jour | Fusion de la session 02 du projet d'essai, écart de plus d'une minute, levé par un rechargement ; rapport de S-31 | Actualiser les indicateurs aux événements de fusion et de recette |
| RP-17 | mineur | Coûts : « 0 sessions fusionnées » et « Aucune consommation pour l'instant » avec trois sessions fusionnées et des abonnements consommés. À traiter avec RP-8 | Observé deux fois ; rapport de S-31 | Nombre réel de fusions ; messages qui précisent s'ils ne portent que sur les euros |
| RP-18 | majeur | Le contexte d'une escalade est coupé à trois lignes, sur la carte **et sur l'écran de réponse**. Le porteur ne voit ni les fichiers demandés, ni les options écartées, ni les avertissements, ni que seule l'option A élargit le périmètre. La question est en plus répétée dans le contexte | `versEscalade` dans `web/src/donnees/conversion.ts` (`.slice(0, 3)`) ; escalades des sessions 06 et 07 du projet d'essai, captures du porteur | Écran de réponse : contexte complet. Carte : résumé qui ne s'arrête pas au milieu d'une liste. Une option d'agent qui dit « Autoriser » sans élargir le périmètre ne doit pas être proposée à côté de l'option A (voir RL-4) |
| RP-19 | **bloquant** | Un jalon humain ne peut pas être levé dans l'interface, et rien ne prévient le porteur qu'il est attendu : les sessions qui en dépendent restent bloquées | `POST /jalons/{id}/lever` existe (`backend/src/cadence/api/routes/sessions.py`) mais aucun écran ne l'appelle ; aucune escalade `JALON_HUMAIN` n'est ouverte par le pilotage. Projet d'essai : H01 bloque 09 et 10 | Lever un jalon depuis la Vue d'ensemble et le Plan, avec son objet, ce qu'il débloque et une confirmation ; porteur prévenu dès que le jalon devient la seule chose attendue (`spec` § 2.6). **Ajouté au lot 1** |
| RP-20 | majeur | Une session écrit des tests qui figent une absence provisoire (« aucune route », « GET renvoie 405 ») ; la session suivante du plan est alors bloquée par son périmètre. Trois sessions sur huit (06, 07, 08) ont exigé une réponse du porteur pour cela | Escalades des sessions 06, 07 et 08 du projet d'essai ; recettes de 05 et 07 validées sans le signaler | Consignes de développement et de recette : ne pas figer ce qu'une session planifiée doit changer ; la recette compare les tests ajoutés aux sessions suivantes du plan |
| RP-21 | majeur, **traité à part** : [session](correction-pilotage-longue-duree.md) | `ProjetWorkflow` n'a pas de `continue_as_new` : à la limite d'historique, Temporal termine de force le projet et ses sessions, sans prévenir. Environ 10 jours de pilotage, 8 si un jalon retient une session ; un projet en pause compte aussi | Recette n° 2 de #45, R1 : durées extrapolées d'une mesure, arrêt forcé constaté avec une limite abaissée ; réserve R1 de la recette de S-06, jamais traitée | `continue_as_new` avant la limite, sessions filles et état repris, rejeu des historiques. À corriger avant S-27 : un projet durera des semaines sur le VPS |
| RP-22 | majeur, **traité à part** : [session](correction-pilotage-longue-duree.md) | Pause ou arrêt d'urgence demandé pendant une panne de Temporal : enregistré en base et affiché, mais ignoré par le pilotage, qui continue de lancer des sessions. Reprise et réglages (parallélisme, heure du récapitulatif) perdus de même | Recette n° 2 de #45, R2 : une session a été fusionnée malgré la pause ; réglages constatés à la lecture du code | Même règle que les jalons : la base fait foi, relue au tour de garde ; l'écran dit que le moteur ne répond pas |
| RP-23 | majeur, **en tête du lot 2** | Répondre « Relever la limite dans Réglages » à une escalade de budget ne relève rien : la réponse est acceptée, l'escalade disparaît, la limite reste la même et le projet reste arrêté. Le commentaire du porteur (« relève les limites à 2 fois plus ») est ignoré sans le dire | Décisions du 2026-12-25 du projet d'essai (`claude-abonnement` à 26,04 sur 25, `mistral-vibe` à 33,5 M sur 30 M) ; `_options` dans `backend/src/cadence/domaine/budgets.py` | Demander la nouvelle limite dans la réponse, l'appliquer avec confirmation, puis reprendre ; à défaut, garder l'action visible tant que la limite n'a pas changé. Un commentaire qui ne sera pas exécuté est annoncé comme tel |
| RP-24 | majeur | Projet arrêté faute de budget sur tous les accès utilisables, mais la Vue d'ensemble affiche « Projet en cours », « Lancements actifs » et « Les prochaines passes démarreront dès qu'une session sera prête ». Rien ne dit que la session 11 attend une limite | Écran du porteur du 2026-12-25 à 7 h 36 ; `web/src/ecrans/vue-ensemble.tsx:273-278` | Dire quelle session attend, pourquoi, jusqu'à quand, avec le bouton « Relever la limite » ; prévenir le porteur (rejoint RQ-1) |
| RP-25 | mineur | Les modèles d'un accès ne se modifient plus après sa création, et le catalogue ne se met à jour que par une commande dans un terminal. Les nouveaux modèles des fournisseurs ne sont ni signalés ni proposés | `AccesModification` dans `backend/src/cadence/api/schemas.py` ; `cadence-catalogue construire` ; `mistral-5-nano` et `mistral-5-flash` présents dans la documentation de Mistral le 2026-12-25, absents de l'écran | Voir « Évolutions proposées » |
| RP-26 | mineur | Agents et modèles : « Passes — » et « Coût moyen par session — » pour des modèles qui ont travaillé ; Vue d'ensemble dit « Passes par session : 2,3 » et Coûts « 27,82 $ indicatifs · 17 appels » pour le même modèle | Essai de Vibe sur le poste, 2026-12-25, constat 4 ; écran du porteur du même jour | Afficher les mesures réelles, ou dire pourquoi elles manquent |
| RP-27 | mineur | À 390 px : titres des « Sessions les plus coûteuses » réduits à « S… », « AP… » ; « Coût cumulé » de la fiche de session coupé (« 8 244 907 jetons + 1,… ») | Même essai, constats 6 et 7 | Titres et montants lisibles en entier, sur deux lignes si besoin |
| RP-28 | mineur | Libellés : « Modèle choisi » de la fiche désigne le modèle de la dernière passe seulement ; ordre « $ + jetons » qui change d'une ligne à l'autre ; deux cartes de même nom dans Agents et modèles ; numéro de PR décalé d'un par rapport à la session, sans explication (la première PR est celle du plan) | Même essai, constats 8 à 11. Icône devant le lien de PR (constat 12) : à vérifier | Libellés précis, ordre constant, nom de l'accès sur chaque carte. À traiter avec RP-14 |
| RP-29 | mineur | Assistant : « Questions libres indisponibles » liste toutes les conditions (clé vérifiée, modèle permis, tarif) sans dire laquelle manque, et renvoie vers Réglages même si la cause est la grille tarifaire, hors de l'interface | Poste du porteur, 2026-12-26 ; code : `choisir`, `api/assistant/acces.py` | Nommer l'accès, le modèle et la condition manquante, avec l'action |
| RP-30 | mineur | Un modèle exclu pour les agents l'est aussi pour l'assistant, et inversement : impossible de réserver un modèle à l'assistant. Exclure `mistral-small-2603` a coupé les questions libres sans avertissement | Poste du porteur, 2026-12-26 (diagnostic en lecture seule) | Choisir séparément le modèle de l'assistant, ou prévenir de l'effet au moment d'exclure |
| RP-31 | mineur | Réglages, « Notifications » : adresse vide et aucune case cochée, alors que tout part par courriel à l'adresse réglée au déploiement (`canaux_retenus`, `domaine/notifications.py`). Le porteur peut croire qu'il ne sera pas prévenu | Capture du poste, 2026-12-26 ; code | Dire que, sans choix, tout part par courriel, et si une adresse par défaut est réglée |
| RP-32 | majeur | Impossible d'ajouter en direct un autre fournisseur par clé d'API (OpenAI, DeepSeek, Kimi/Moonshot…) : seuls `mistral` et `openrouter` sont pris en charge. Le champ « Fournisseur » accepte pourtant n'importe quel nom : la clé est enregistrée sans être testée, l'accès ne sert à rien, et la prochaine commande `cadence-passerelle configurer` échoue pour **tous** les accès. De plus, même pour un fournisseur pris en charge, une clé saisie dans l'interface n'arrive pas à la passerelle : il faut encore un fichier et une commande dans un terminal | Demande du porteur, 2026-12-26 ; lecture du code : `ROUTES` (`passerelle/regles.py`), `POINTS_DE_TEST` (`adaptateurs/verification_acces.py`), `URLS` (`catalogue/sources.py`), `FOURNISSEURS` (`web/src/composants/metier/acces.tsx`), ADR 0018 des réglages (« Suite ») | Voir « Évolutions proposées ». En attendant : refuser un fournisseur non pris en charge, en disant lesquels le sont |

## 2. Réserves des recettes précédentes

| N° | Origine | Défaut |
| --- | --- | --- |
| RQ-1 | S-30, réserve 1 | Aucune notification quand une planification ou une vérification finale attend longtemps un accès |
| RQ-2 | S-30, réserve 2 | Session de réparation en trop : relire la CI de `main` juste avant de la créer. Rend `test_ci_rouge_sur_main_session_de_reparation` instable et a mis `main` au rouge |
| RQ-3 | S-30, réserve 3 | Jusqu'à 5 min de retard à la première reprise après mise à jour |
| RQ-4 | S-30, réserve 4 | Le test d'un abonnement est refusé dès qu'un seul de ses modèles est arrêté |
| RQ-5 | S-30, réserve 5 | La question de livraison est visible avant que l'escalade existe : une réponse immédiate peut être refusée |
| RL-1 | #44, R1 | Un cas retiré d'un `parametrize` et compensé ailleurs échappe au contrôle automatique |
| RL-2 | #44, R2 | Planificateur bloqué par un accès après un plan complet : une question inutile |
| RL-3 | #44, R3 | `Tests`, `fixtures` ou `tests/unit` sans `/` final proposés comme des fichiers |
| RL-4 | #44, R4 | Deux libellés trompeurs dans les escalades |
| RL-5 | #44, R5 | `test_flux.py` : un événement reçu en 2 s au lieu de moins d'une, cause à établir |
| RL-6 | #45, recette n° 1 | L'option « Laisser bloquée » apparaît parfois en double dans une escalade de périmètre |
| RL-7 | #45, recette n° 1 | `test_recapitulatif_arrete_avec_son_lot_l_envoie[True]` reçoit parfois deux courriels au lieu d'un (sous charge : 2 échecs sur 21 sur la branche, 1 sur 21 sur `main`) ; établir si le doublon est réel pour le porteur |
| RL-8 | #45, recette n° 2, R3 | Après une levée, « la session pourra démarrer » s'affiche même si le projet est en pause |
| RL-9 | CI de `main`, `3690aa6` | Le job « integration » s'est bloqué 1 h 30 après `test_escalades_masquage.py`, donc sans doute dans `test_essai_livraison.py`, le fichier de RL-7 ; annulé à la main. Aucun `timeout-minutes` ni délai par test. **Traité à part** avec RL-7 : [session](correction-pilotage-longue-duree.md) |
| RL-10 | #46, recette n° 1, R1 | Worker arrêté mais Temporal en marche : la réponse à une question reste sans retour à l'écran pendant au moins 75 s, puis est bien prise en compte |
| RL-11 | #46, recette n° 2 | L'alerte « 80 % du quota » s'ouvre puis s'annule en fin de projet ; un courriel inutile est possible si la fin tarde plus de 10 s. L'essai `test_arret_a_80…` reste instable sous forte charge (8 sur 60, 7 sur 60 sur `main`) |
| RL-12 | #46, recette n° 2 | Écriture coupée juste après l'accord de Temporal : la demande est exécutée, mais l'écran affiche une erreur ; pour une livraison, la demande du porteur manque au journal |
| RL-13 | #46, recette n° 2 | Après un démarrage accepté, un rechargement peut redire brièvement « le projet n'a pas démarré » |
| RL-14 | #46, correction n° 2 | Essai `test_session_fermee_pendant_la_passe_passe_annulee_et_cle_revoquee` (`test_fermeture_session.py`) : 1 échec sur 3 passages (`KeyError`), non reproduit. Il ferme sans doute la session avant le démarrage de l'agent simulé ; attendre aussi son lancement |
| RL-15 | #46, recette n° 3, R11 | Aucun essai ne voit la suppression presque complète du tour de garde du pilotage ; identique avant #46. Ajouter un essai dédié |
| RL-16 | #47, recette n° 1, R1, **majeure** | Une réponse envoyée worker arrêté est perdue si Temporal redémarre avant son retour, et le message dit à tort « Inutile de la renvoyer ». La consigner en base et la rattraper, comme les demandes de #46. **En tête du lot 3** |
| RL-17 | #47, recette n° 1, R2 | Plan différentiel : « Je modifie la PR moi-même » ou une réponse libre ferme la question sans la rouvrir. Lu dans le code, à reproduire |
| RL-18 | #47, recette n° 1, R3 | Au-delà de cent fois la limite, l'escalade refuse et renvoie à Réglages sans l'annoncer pendant la saisie |
| RL-19 | #47, recette n° 1, R4 | `docs/DEVELOPPEMENT.md` : ajouter à la mise à jour d'un poste la sauvegarde commune de PostgreSQL et de Temporal (commandes éprouvées dans le rapport de recette) |
| RL-20 | #47, recette n° 1, R5 | Projet archivé : « Arrêt d'urgence », « Limites » et « Gérer » paraissent actifs ; l'API les refuse |
| RL-21 | #47, recette n° 1, R6 (commentaire de #47) | `test_annulation_du_workflow_de_passe_libere_conteneur_et_cle_virtuelle` se bloque parfois sur le serveur d'essai de Temporal (famille RL-9 ; 0 sur 380 avec un vrai serveur) : utiliser `banc.annuler` |
| RL-22 | #49, recette n° 2, S1 | Dialogue : une reprise due au renouvellement de la fenêtre est présentée comme l'effet d'une hausse insuffisante, avec une heure sans date. Prévenir que la hausse ne suffit pas |
| RL-23 | #49, recette n° 2, S3 | Dialogue : « Aucune session n'attend à cause d'elle en ce moment » est affirmé alors que Cadence ne le sait pas |
| RL-24 | #49, recette n° 2, S2 | Interblocage PostgreSQL rare entre un relèvement de limite et un enregistrement d'accès dans Réglages : prendre les verrous dans le même ordre |
| RL-25 | #49, recette n° 2, S4 | Dialogue : une réponse coupée par un arrêt brutal de l'API reste comptée au coût maximal ; l'estimer ou l'expliquer |
| RL-26 | #49, recette n° 2, S5 | Dialogue : au-delà d'une quinzaine de questions simultanées, l'API manque de connexions à la base ; refuser vite |
| RL-27 | #49, recette n° 2 | `test_blocage_par_changement_de_specification_pendant_une_passe` : course dans l'essai lui-même ; signaler le blocage après le démarrage de la passe simulée |

## 3. À vérifier en réel

- ~~L'envoi d'un courriel d'escalade~~ : vérifié le 2026-12-24 sur le poste, dans Mailpit. Les trois escalades du projet d'essai ont chacune produit un courriel. L'envoi vers une vraie boîte reste à vérifier (S-27).
- L'attente ou le changement de modèle quand le quota Claude est atteint.
- Deux sessions réellement en parallèle (06 et 07 du projet d'essai).

## Priorités

Lots 1 et 2 d'abord, puis le reste. Aucun test désactivé, ignoré ou supprimé. Un défaut non corrigé est reporté avec sa raison dans le rapport.

## Pour mémoire : retours sur le projet d'essai

À envoyer comme retours de la livraison v1, avec les défauts D-app-01 à D-app-04 du rapport de S-31. Ce ne sont pas des défauts de Cadence.

- D-app-05 : l'écran Disponibilité affiche « Libre » pour des créneaux du jour déjà passés, que l'API refuse ensuite à la réservation (`slot_in_past`). Observé dans un navigateur sur `87854c5`.

## Évolutions proposées par le porteur (2026-12-25)

Cadrées le 2026-12-25 avec l'accord du porteur, à lancer après le lot 2 : [S-32](32-veille-modeles.md) et [S-33](33-dialogue-cadence.md).

- **Dialogue avec Cadence.** Une bulle de conversation dans l'interface pour demander où en est le projet, pourquoi il attend, et demander une action. Proposition : l'assistant répond à partir des données réelles du projet et prépare l'action ; le porteur la confirme par un bouton ; elle passe par l'API existante et le journal. Il ne décide ni ne fusionne rien (principe : le LLM propose, le code décide), ne voit aucun secret et a son propre plafond de dépense.
- **Veille des modèles.** Vérification périodique des listes officielles des fournisseurs : nouveaux modèles, modèles annoncés obsolètes, changements de tarif. Le porteur est prévenu et ajoute d'un clic. Un modèle nouveau reste au niveau 1 jusqu'à son évaluation (`spec` § 4, sélection automatique). Pour un abonnement, vérifier que la CLI officielle propose bien le modèle.
- **Autres fournisseurs par clé d'API** (demande du 2026-12-26, RP-32). Choisir le fournisseur dans une liste (OpenAI, DeepSeek, Kimi/Moonshot, ou un service compatible avec l'API d'OpenAI, par son adresse), coller la clé, la tester, choisir les modèles et leurs tarifs : tout depuis l'interface, sans terminal ni redémarrage. LiteLLM sait déjà joindre de nombreux fournisseurs : ajouter des routes, pas un client maison. À traiter : remise de la clé du coffre à la passerelle, liste des modèles et tarifs relevés à la source, domaines autorisés, adresse libre protégée contre les appels au réseau interne, conditions d'usage et pays de traitement des données affichés avant l'ajout. Cadrée avec l'accord du porteur : [S-34](34-fournisseurs-cle-api.md), après S-32.
