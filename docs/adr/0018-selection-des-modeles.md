# ADR 0018 — Catalogue des modèles et sélection automatique

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 21, en attente de recette) |
| Date | 2026-12-14 |
| Date de vérification | 2026-12-14 (documentation officielle : Mistral, `GET /v1/models` sur docs.mistral.ai/api/endpoint/models, page des tarifs docs.mistral.ai/inference/pricing et vue d'ensemble des modèles ; OpenRouter, `GET /api/v1/models` sur openrouter.ai/docs/api-reference/models/get-models) |
| Contexte | `spec/SPECIFICATION.md` § 1.4 (principe 3), 2.9 (RG-02, RG-06, RG-07), 3.5 (sélection automatique), 3.9 ; ADR 0010 (sessions de référence), 0011 (budgets), 0015 (passerelle), 0016 (moteur neutre), 0017 (CLI d'abonnement) |

## Contexte

Le choix du modèle de chaque passe doit être fait par du code, avec une justification enregistrée et affichée (§ 3.5). Jusqu'ici, `pilotage.regles.choisir_agent` prenait un agent simulé dans une liste fixe. La session 21 livre le catalogue des modèles, leur niveau mesuré, la règle de choix, l'escalade « aucun candidat » et la justification exposée par l'API.

La règle « Ne pas réinventer » impose de réutiliser : la table `agent` (catalogue, prévue en S-03), les enveloppes, l'estimation et `acces_epuises` du budget (S-08, S-20), la grille tarifaire (S-08, S-17), la machine à états (S-04), Temporal pour l'orchestration et les sessions de référence (S-18).

## Décisions

### 1. Règle pure dans `domaine.selection`

`choisir_modele(demande, catalogue, budget)` ne fait aucune entrée-sortie. Les candidats sont les modèles qui remplissent toutes les conditions suivantes :

- non exclus par le porteur ;
- du bon rôle pour leur adaptateur (Vibe : développement et recette) ;
- de niveau supérieur ou égal à la complexité effective ;
- avec un contexte suffisant ;
- avec l'appel d'outils pour le moteur neutre ;
- rattachés à un accès déclaré du projet ;
- dont l'accès n'a pas son quota épuisé, pour ce modèle, et n'est pas à son seuil d'arrêt (`quota_epuise`, `enveloppe_bloquante` ; ADR 0011 § 10) ;
- dont aucune enveloppe ne bloque la passe (`enveloppe_bloquante`, RG-07).

Pour la recette, le modèle n'a ni développé ni corrigé la session, il est de niveau au moins égal au développeur, et il vient d'un autre fournisseur si l'un d'eux convient (RG-02). Après deux échecs techniques, le modèle de la passe précédente est écarté (RG-06).

Le choix se fait parmi ces candidats. On retient le plus bas **coût attendu par session validée**, c'est-à-dire le coût estimé par `budgets.estimer` divisé par le taux de validation. À égalité, le meilleur niveau, puis le nom l'emportent. La sortie est donc déterministe, quel que soit l'ordre du catalogue. La planification prend le meilleur niveau disponible.

Le taux d'un modèle jamais mesuré vaut 0,5 par défaut. Ce réglage prudent est le même pour tous : il ne favorise aucun inconnu. Le taux retenu ne descend jamais sous 0,05, pour éviter une division par zéro.

### 2. Niveau mesuré et montée en gamme

- **Niveau évalué** : c'est la plus haute complexité dont toutes les sessions de référence du rôle sont réussies, ainsi que celles de complexité inférieure, format du compte rendu compris. Sans évaluation, le niveau vaut 1. Un modèle jamais évalué n'obtient donc que des sessions de complexité 1 (critère testé).
- **Mise à jour continue** : à partir de 5 passes réelles, le niveau perd un cran dans deux cas. Soit plus de 30 % des passes sont des échecs techniques ou des comptes rendus invalides. Soit le taux de validation en première recette est sous 40 %. Le niveau gagne un cran si ce taux atteint 80 %. Il reste borné entre 1 et 3. **En recette, le niveau ne monte plus par les résultats réels** (§ 12). `SessionWorkflow` relance ce calcul (activité `actualiser_niveaux`) après chaque verdict de recette.
- **Complexité effective** : la complexité du plan gagne un cran par recette refusée et un cran par série de deux échecs techniques. Elle est plafonnée à 3.

La planification n'a pas de session de référence propre : son niveau est celui du développement.

**Limite du jeu de référence actuel (S-18).** Les sept sessions de référence vont jusqu'à la complexité 2 en développement (R07) et 1 en recette (R04, R05). L'évaluation seule donne donc au plus le niveau 2 en développement et 1 en recette. Seuls les résultats réels permettent ensuite de monter d'un cran, en développement seulement (§ 12). En attendant des références de complexité 2 et 3 pour chaque rôle (suite proposée), une session de complexité 3, ou une recette de complexité 2, n'a de candidat que par un modèle imposé ou après de bons résultats réels. Sinon, l'escalade propose d'accepter un niveau inférieur.

### 3. Aucun candidat : événement `AucunModele` dans la machine à états

Le pilotage choisit le modèle **avant** d'appliquer un `CreneauLibre` qui lancerait une passe. Pour le savoir, la table est appliquée à blanc ; c'est du code pur.

Sans candidat, l'événement devient `AucunModele`. La table fait alors passer la session de `PRETE`, `EN_DEVELOPPEMENT` (relance), `EN_RECETTE` ou `A_CORRIGER` à `BLOQUEE`. L'action `EscaladerAucunModele` et l'effet `MEMORISER_ETAT` accompagnent cette transition. L'escalade donne la raison, les modèles écartés avec leur motif, et des options :

- relever le budget ;
- ajouter une clé ou un abonnement ;
- accepter un niveau inférieur, avec les modèles concernés, pour cette session ou pour tout le projet (§ 12) ;
- réintégrer un modèle exclu ;
- rattacher un modèle à un accès ;
- laisser la session bloquée.

La réponse du porteur reprend la session là où elle attendait, par les transitions de reprise existantes. Exception : « Laisser la session bloquée » ne la reprend pas (§ 13).

Avec un seul modèle disponible, le changement d'agent exigé par RG-06 après deux échecs techniques n'a pas de candidat. La session est alors bloquée dès le deuxième échec, plutôt que relancée sur le même modèle.

### 4. Budget épuisé : la garde RG-07 du projet reste maîtresse

Il arrive que **tous** les candidats ne soient écartés que par le budget ou un quota. Dans ce cas, l'activité `choisir_modele` rejoue la règle sans les enveloppes. La session garde un modèle prévu, signalé `en_attente_budget`. C'est la garde RG-07 du `ProjetWorkflow` (S-08) qui retient la passe, avec son escalade Budget, et la reprise est automatique au retour du budget.

On évite ainsi deux escalades pour une même cause et un blocage qui demanderait une réponse humaine superflue. Si un autre modèle a encore du budget, la sélection **bascule** sur lui ; c'est le cas d'un quota d'abonnement épuisé (S-20).

### 5. Réserve R2 de la recette S-20 : modèle hors de tout accès

Un modèle réel du catalogue qui n'est rattaché à aucun accès du projet est **écarté** (motif `SANS_ACCES`). La sélection ne peut donc jamais lancer de passe dont le budget ou le quota serait invérifiable. Un quota épuisé s'applique toujours au modèle choisi. Seuls les adaptateurs `simule` (tests) et `humain` n'ont pas besoin d'accès. L'escalade propose de rattacher le modèle à un accès.

### 5 bis. Un candidat est un couple (accès, modèle) — correction n° 1, défaut D1

Un même modèle peut être servi par une clé d'API (moteur neutre) et par un abonnement (CLI officielle, par exemple Vibe) : le catalogue y prévoit deux entrées, l'unicité de la table `agent` portant sur l'adaptateur et le type d'accès. Avant la correction, l'accès d'une passe se déduisait du **seul nom** du modèle (premier accès qui le contenait). Un quota d'abonnement épuisé pouvait alors être imputé à la clé d'API, ou empêcher de basculer sur elle. La recette n° 1 a refusé la PR pour ce motif.

- **Invariant de S-08 affiné** (`budgets.verifier_plafonds`). Un modèle se rattache à au plus **un accès par type** : une clé d'API et un abonnement peuvent servir le même modèle, mais deux clés d'API restent refusées, comme deux abonnements. Le couple (modèle, type d'accès) désigne donc un accès unique. Les tests de S-08 sur deux clés d'API sont inchangés.
- **Type d'accès d'un adaptateur** (`selection.type_acces_de`) : `moteur_neutre` consomme une clé d'API, `vibe` et `claude_code` un abonnement, `simule` et `humain` rien. Une entrée du catalogue porte aussi le type d'accès de sa ligne `agent`, qui prime.
- **De bout en bout.** La règle cherche l'accès de chaque entrée par `acces_du_modele(modèle, accès, type)`. L'estimation du projet reprend l'accès du choix (`ChoixModele.acces`). La clôture d'une passe impute son coût et son quota épuisé (`acces.quota_epuise`) à l'accès du couple (modèle, type d'accès de l'adaptateur de la passe). La passerelle ne cherchait déjà que parmi les clés d'API.
- **Affichage.** Quand un modèle a deux entrées, la justification et l'escalade précisent l'adaptateur (« devstral par vibe »).
- **Tests.** Même modèle sur deux accès dont l'un est épuisé, dans les deux ordres d'accès et de catalogue (règle pure, activité en base, `etat_budget`, imputation du coût et du quota).

### 5 ter. Budget épuisé au moment du lancement — réserve R-1

Si le choix fait au lancement ne trouve qu'un modèle « en attente de budget », c'est que le budget ou un quota a manqué entre la lecture du projet et le lancement. La passe n'est alors **pas** lancée : la session journalise `modele.lancement_differe`, ne fait aucune transition et rend le créneau au projet. Au tour suivant, le projet relit le même budget ; son modèle prévu est alors lui aussi en attente, et la garde RG-07 retient la passe avec l'escalade Budget de S-08.

### 6. Catalogue construit depuis les accès déclarés

`cadence-catalogue construire` lit les accès de tous les projets et produit une entrée de la table `agent` par modèle **déclaré** dans un accès. Pour un accès `cle_api`, ce modèle doit aussi être **exposé** par la liste de son fournisseur. La fenêtre de contexte et l'appel d'outils viennent de cette liste.

Champs vérifiés à la source :

- **Mistral** : `id`, `capabilities.completion_chat`, `capabilities.function_calling`, `max_context_length`, `deprecation`, `archived`. La réponse se présente sous la forme `{"object": "list", "data": [...]}` ; l'exemple de la documentation est un tableau nu, et les deux formes sont acceptées.
- **OpenRouter** : `id`, `context_length`, `supported_parameters` (contient `tools`), `expiration_date`. La réponse se présente sous la forme `{"data": [...]}`.

Un accès `abonnement` donne une entrée de sa CLI : Vibe pour Mistral, Claude Code pour Anthropic. Un modèle déclaré mais absent de la liste ne donne aucune entrée, seulement un avertissement : rien n'est deviné. Les niveaux, taux et exclusions ne sont jamais modifiés par la construction.

La clé d'un fournisseur est lue dans la variable de la passerelle (`CADENCE_PASSERELLE_CLE_<ACCÈS>`) et ne sort que dans l'en-tête `Authorization`. La commande se lance là où ces variables existent ; `--liste` accepte une réponse enregistrée.

**Tarifs** : la page officielle de Mistral publie ses prix en dollars, et `pricing` d'OpenRouter est en dollars par jeton. La grille tarifaire est en euros et ne se devine pas (§ 3.9). Aucun tarif réel n'est donc ajouté à `config/grille-tarifaire.yaml`, faute de taux de change vérifié. Sans tarif, l'estimation d'une passe prend le défaut de la grille. Le porteur relèvera les prix en euros (bascule de la page de Mistral) : **non vérifié**.

### 7. Justification enregistrée et exposée

Chaque lancement journalise un événement `modele.choisi` : modèle, adaptateur, accès, complexité, justification en français, candidats, écartés avec motif et détail. Un blocage journalise un événement `modele.aucun_candidat`. `GET /sessions/{id}` expose le dernier choix (`choix_modele`), masqué comme le reste de la fiche. L'affichage sur l'écran de la fiche revient aux sessions d'interface (voir le rapport).

### 8. Évaluation sur les sessions de référence

`catalogue.evaluation` définit l'interface `Evaluateur` et l'enchaînement « sessions de référence → niveau par rôle ». Le détail est rangé dans `agent.niveau_par_role` (clé `evaluation`), sans nouvelle table.

`EvaluateurSimule` pose la solution de référence à la place d'un agent et lance la **vraie** vérification de la référence : tests cachés, fichiers intouchables, compte rendu. `cadence-catalogue evaluer` l'utilise pour les modèles servis par l'adaptateur simulé.

Faire passer une référence à un agent réel demande un dépôt bac à sable où il pousse (H01) et des identifiants de test (H03). Ce n'est donc pas livré ici ; c'est une suite.

### 9. Source des agents transmise par l'API — correction transverse « adaptateur de l'API »

Défaut trouvé par le pilote réel S-26 (passe 2) : les routes `POST /projets/{id}/planification` et `POST /projets/{id}/plan/approuver` ne renseignaient pas l'adaptateur. La valeur par défaut `simule` des entrées des workflows s'appliquait donc : tout projet mené par l'API choisissait ses agents dans le catalogue simulé (`simule-planificateur`, etc.), même avec un catalogue réel déclaré.

- **Source retenue** : le **catalogue de l'organisation** (table `agent`), seule source que la spécification prévoit en production (§ 3.5 : `simule` est réservé aux tests). Il n'y a pas de choix par projet : les accès déclarés du projet filtrent déjà ce catalogue (§ 5, 5 bis : un modèle sans accès est écarté), et un champ « adaptateur » sur le projet serait une seconde source de vérité. La valeur transmise est la constante `CATALOGUE_ORGANISATION` (`"catalogue"`), déjà employée par les essais de la session 21.
- **Chemins concernés** : les deux routes ci-dessus et la poussée de la spécification sur `main` (webhook, `ActivitesGitHub`, signal-with-start de la planification), qui construisait la même entrée. La planification transmet ensuite sa valeur au `ProjetWorkflow`, qui la transmet aux sessions, à la sélection et au budget (inchangé).
- **Aucune valeur par défaut** : `adaptateur` (`EntreePlanification`, `EntreeProjet`, `EntreeSession`, `EntreePasse`, `CloturePasse`) et `adaptateur_projet` (`DemandeSelection`, `LectureBudget`) sont obligatoires. Un appelant qui l'oublie est refusé par mypy et à l'exécution, au lieu de basculer silencieusement sur les agents simulés.
- **Simulation explicite** : les bancs d'essai (`Banc`, `PiloteBoutEnBout`, pilotes d'essai de l'API) choisissent `ADAPTATEUR_SIMULE` en toutes lettres. La démonstration (`cadence-demo`) déclare ses agents simulés dans le catalogue de l'organisation : elle passe donc par la même source que la production.

### 10. Catalogue jamais évalué, escalade juste et niveau inférieur accepté — correction transverse « passe 4 du pilote »

Constat du pilote réel (passe 4, défaut D-P4-4) : aucun modèle n'est évalué, tous sont donc au niveau 1. Après deux échecs, la complexité passe à 2 et plus aucun modèle ne convient. L'escalade disait seulement « niveau insuffisant », et son option « accepter un niveau inférieur » n'était appliquée par aucun code.

La spécification (§ 3.5, points 3 à 5) n'est pas modifiée : un modèle jamais évalué reste limité à la complexité 1, la montée en gamme reste, et c'est le porteur qui accepte un niveau inférieur. Aucun abaissement automatique n'est introduit ; ce serait un changement de la spécification.

- **L'option est appliquée.** La décision consignée qui retient « Accepter un modèle de niveau inférieur pour cette session » est reconnue par son texte, écrit par le code (`niveau_inferieur_accepte`) ; un commentaire libre n'est jamais interprété. Elle vaut pour **toute la session** et lève les seules conditions de niveau : complexité, et niveau du développeur pour la recette. Exclusions, RG-02, RG-06, accès, contexte, budget et quotas restent entiers.
- **Meilleur niveau d'abord.** Quand l'option sert, le meilleur niveau disponible est retenu, puis le coût attendu : le porteur accepte moins que prévu, pas le moins bon.
- **La vraie cause est dite** : complexité relevée de N à M et pourquoi (échecs consécutifs, recettes refusées), modèles « niveau 1 par défaut, jamais évalué », modèle écarté par RG-06, motifs du dernier rejet.
- **Compteur d'échecs.** Toute réponse du porteur remet à zéro les échecs consécutifs (inchangé) : une session de complexité 1 y revient. L'option couvre les cas où cela ne suffit pas (complexité 2 ou 3 du plan, recettes refusées, recette d'un modèle dont le niveau de développement a monté).

**À prévoir avec un catalogue jamais évalué** : dès que le modèle développeur atteint le niveau 2 par ses résultats réels, aucun autre modèle n'a le niveau de recette exigé, et chaque recette suivante demande cette option. Évaluer les modèles, ou imposer un modèle, évite la question.

*La décision unique pour le projet (§ 12) répond depuis à ce constat.*

### 11. Passes d'abonnement à 0 € — D-P3-2 en développement et en recette

Une passe d'abonnement est enregistrée à 0 €. La médiane de l'historique valait donc 0 € pour le modèle qui avait déjà servi, et le défaut de la grille pour les autres abonnements : ils étaient dits « plus chers », et le premier modèle utilisé était toujours reconduit. Pour un accès `abonnement`, une passe à 0 € n'est plus prise pour une mesure : l'estimation garde le défaut de la grille. Des abonnements de même niveau et de même taux de validation sont alors à égalité (motif `EGALITE`).

À prix égal, un modèle dont le taux de validation plus faible relève le coût attendu est dit « moins fiable » (`MOINS_FIABLE`), plus jamais « plus cher ».

### 12. Une seule décision de niveau pour tout le projet — D-P5-4

Constat de la passe 5 du pilote : avec un catalogue jamais évalué, le porteur a dû accepter un niveau inférieur session après session.

- **Option.** L'escalade « Aucun modèle disponible » propose aussi « Accepter un modèle de niveau inférieur pour tout le projet ». C'est toujours le porteur qui décide : aucun abaissement automatique n'est introduit (§ 3.5 inchangé).
- **Effet.** L'accord est enregistré sur le projet (`niveau_inferieur_accepte_le`, `niveau_inferieur_accepte_par`), dans la transaction qui consigne la décision (RG-11), avec l'événement `projet.niveau_inferieur_accepte`. `choisir_modele` le relit en base à chaque choix. Il lève les seules conditions de niveau, comme l'accord d'une session (§ 10) ; RG-02, RG-06, exclusions, accès, contexte, budget et quotas restent entiers. La justification de chaque choix abaissé dit que l'accord vaut pour tout le projet.
- **Sessions déjà bloquées.** `ProjetWorkflow` transmet l'accord (signal `niveau_projet_accepte`) aux sessions arrêtées par la même question : leur escalade est annulée et elles reprennent. Sans cela, trois sessions parallèles demanderaient trois réponses. Le chemin est protégé par `workflow.patched`.
- **Révocation.** Réglages montre l'accord, sa date et son auteur, et le révoque (`DELETE /projets/{id}/niveau-inferieur`, tracé). La révocation vaut dès le choix suivant ; une passe en cours va à son terme. Un accord donné pour une session reste acquis à cette session.

**Montée du niveau de recette : retirée, pas remplacée.** Choix confirmé par le porteur le 23/12/2026 et inscrit dans `spec` § 3.5, point 2. Le niveau gagnait un cran quand 80 % des premières recettes rendaient « validée ». Pour un développeur, ce taux mesure son travail, jugé par un autre. Pour un recetteur, il mesure sa propre indulgence : un recetteur qui valide tout montait de niveau. Aucune donnée enregistrée ne dit aujourd'hui qu'un verdict était juste (défaut manqué constaté après fusion, contre-recette). Le niveau de recette ne monte donc que par l'évaluation sur les sessions de référence. Les règles de baisse sont inchangées : échecs techniques, comptes rendus invalides, et taux de « validée » sous 40 %. Cette dernière a le défaut symétrique (un recetteur exigeant peut perdre un cran) ; elle ne fait que rendre la règle plus stricte, et reste à revoir avec la montée. Une montée fiable demande de confronter les verdicts à une vérité connue : suite proposée. Les cinq recettes de Vibe du pilote réel, sans réserve mais qui ont manqué deux pertes de données (P1 et P2 de `rapports/26-pilote-reel.recette.md`), le montrent : l'ancienne règle les aurait comptées comme cinq réussites. Elles ne justifient pas de relever son niveau, et P1 et P2 feraient deux bons cas d'évaluation.

### 13. « Laisser la session bloquée » — D-P5-1

Toute réponse à une escalade reprenait la session, y compris celle qui demandait de ne pas la reprendre. L'option est maintenant reconnue par son texte exact, écrit par le code ; un commentaire libre n'est jamais interprété. La table des transitions a une ligne de plus, `BLOQUEE → BLOQUEE` (`laissee-bloquee`), sans action. Le porteur reprend la session quand il veut, depuis sa fiche (`POST /sessions/{id}/reprendre`, signal `reprise`) : un nouveau choix de modèle est fait, et la question revient si rien n'a changé. Une reprise demandée alors qu'une escalade attend une réponse est ignorée et tracée : elle ne contourne pas la décision.

## Impact de la réserve R1 de S-17 sur l'estimation des coûts

Une passe interrompue (annulation, délai, plafond) peut laisser **au plus un appel** au modèle non mesuré : l'agent est séquentiel, et l'appel en vol n'est pas encore dans le compteur de LiteLLM au moment de la mesure (ADR 0015, 0016).

- **Estimation** : `budgets.estimer` prend la médiane des passes de même type et de même modèle. Une passe interrompue a un coût sous-évalué d'au plus un appel. Elle tire donc la médiane vers le bas seulement si elle est majoritaire, et la médiane est peu sensible à ces valeurs basses isolées.
- **Sélection** : le coût attendu par session validée hérite de cette sous-estimation. Elle est d'au plus un appel par passe interrompue, soit le prix d'une requête du modèle. Elle ne change le classement que si deux modèles ont des coûts attendus séparés de moins que cet écart.
- **Budget** : RG-07 compare le coût engagé, sous-estimé de la même quantité, au plafond. Le plafond de la clé virtuelle reste appliqué par LiteLLM sur son propre compteur.

L'écart réel ne pourra être chiffré qu'avec de vrais appels (H03) : **non vérifié**. La correction de R1 reste une suite de S-17, avant les vrais coûts.

## Conséquences

- `pilotage.regles.choisir_agent` est conservé comme raccourci du catalogue simulé : il délègue à la règle de sélection, et ses tests sont inchangés.
- `EntreeProjet.adaptateur` vaut `simule` (`ADAPTATEUR_SIMULE`) pour les tests et la démonstration, avec le catalogue des agents simulés. Toute autre valeur fait lire le catalogue de l'organisation, et l'adaptateur de chaque passe devient celui du modèle choisi. Depuis la correction transverse « adaptateur de l'API » (§ 9), ce champ n'a plus de valeur par défaut.
- **Modèle prévu.** `SessionWorkflow` n'appelle `choisir_modele` qu'avant un lancement. Le modèle prévu de chaque session, dont le projet tire l'estimation et l'accès (RG-07), est calculé par l'activité `etat_budget` du tour d'ordonnancement, avec la même règle et le budget qu'elle vient de lire.

  La session n'envoie au projet que les entrées de la sélection (`ContexteChoix` : développeurs, modèle précédent, changement, échecs, refus). Aucune activité ne s'intercale donc entre un événement et la notification au projet, et l'ordre d'arrivée des sessions dans un tour reste celui d'avant la session 21. Un premier essai qui appelait `choisir_modele` avant chaque notification avait fait échouer en CI `test_rg07_estimation_par_defaut_superieure_a_la_marge_aucun_lancement`, qui dépend de cet ordre.

  Une estimation n'est valable que si la prévision (type et entrées de la sélection) n'a pas changé depuis la lecture du budget.
