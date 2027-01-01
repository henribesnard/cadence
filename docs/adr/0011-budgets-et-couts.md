# ADR 0011 — Budgets, coûts et seuils d'alerte

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 08, en attente de recette) |
| Date | 2026-12-08 |
| Date de vérification | 2026-12-08 (SDK `temporalio` 1.37.0, PyYAML 6.0.4, Pydantic 2.14.4 déjà installés ; aucune dépendance ajoutée) |
| Contexte | `spec/SPECIFICATION.md` § 2.4, 2.6, 3.3, 3.5, 3.9, 4.4, RG-07 ; ADR 0007, 0008 |

## Contexte

La session 08 enregistre le coût de chaque passe, applique les plafonds du porteur (projet, mois, accès, passe), estime une passe avant son lancement et escalade à chaque seuil franchi. La règle « Ne pas réinventer » (`CLAUDE.md`) impose Temporal pour toute attente, reprise et minuterie, et des montants en `Decimal`.

## Décisions

### 1. Règles pures dans `cadence.domaine.budgets`

Tout ce qui se décide y est, sans entrée-sortie : validation des réglages, **enveloppes** (plafond total, plafond mensuel, plafond mensuel en euros d'un accès `cle_api`, quotas d'un accès `abonnement`) et leur consommation, enveloppe qui bloque un lancement, réservation du coût estimé, seuils franchis et nouveaux, estimation avant lancement, texte et options de l'escalade Budget. Montants en `Decimal` ; la médiane passe par `statistics.median` (bibliothèque standard), qui garde le type `Decimal`.

| Enveloppe | Unité | Période |
| --- | --- | --- |
| Plafond total du projet | € | tout le projet |
| Plafond mensuel du projet | € | mois civil, fuseau du porteur |
| Plafond mensuel d'une clé d'API | € | mois civil |
| Quota d'un abonnement | unité de la CLI (ex. `requetes`) | mois civil, ou `nb` heures / semaines **glissantes** |

### 2. RG-07 et « à 100 % »

Une enveloppe **concernée** (celles du projet, et celles de l'accès que consommera la passe) bloque un lancement si elle est atteinte (consommé ≥ limite), ou, en euros, si consommé + coût estimé > limite. La garde de la table d'états (`budget_suffisant`) applique la même règle à l'enveloppe en euros la plus serrée, transmise dans `CreneauLibre` : un plafond atteint bloque même une passe estimée à 0 €. Un accès épuisé ne bloque que ses passes ; les autres continuent.

Le coût estimé d'une passe accordée reste **engagé** (mémoire de `ProjetWorkflow`) jusqu'à ce que sa session rapporte qu'elle n'a plus de passe en cours : son coût réel est alors en base. Sans cela, plusieurs passes successives auraient pu partir sur la même marge.

### 3. Lecture à chaque tour : activité `etat_budget`

À chaque tour de la boucle d'ordonnancement, `ProjetWorkflow` appelle `etat_budget` (plafonds `projet` et `acces`, dépenses `cout`, coûts des passes terminées, seuils déjà signalés). Les fenêtres sont calculées dans l'activité, car `zoneinfo` est restreint dans le bac à sable des workflows (constaté en session 07). Le résultat est consigné dans l'historique Temporal : le rejeu est déterministe. Un plafond relevé en base (écran Réglages, session 13) est donc pris en compte au tour suivant, sans signal.

La prochaine passe de chaque session (type et agent) vient de la session elle-même (`VueSession.prochaine_passe`, `agent_prevu`) : même règle que son lancement (`type_prochaine_passe` du domaine, `choisir_agent`). L'agent détermine l'accès consommé (`acces.modeles`) et l'estimation.

### 4. Une escalade par seuil, jamais de doublon

Chaque seuil a une clé stable : enveloppe, période (`total`, `AAAA-MM`, `glissante`) et pourcentage. Un seuil franchi pour la première fois est journalisé (`budget.seuil_franchi`) puis escaladé (catégorie Budget, envoi immédiat, ADR 0008). Les seuils déjà signalés sont relus **dans le journal** `evenement` (ajout seul) : un nouveau `ProjetWorkflow` du même projet ne les réescalade pas. Un seuil qui n'est plus franchi (limite relevée, fenêtre glissée) est journalisé `budget.seuil_retabli` et pourra être signalé de nouveau. Un nouveau mois a de nouvelles clés. Ce n'est pas une table d'état de workflow : c'est la lecture du journal déjà tenu (principe 7, traçabilité).

Les escalades Budget de projet sont **non suspensives** (`DemandeEscalade.suspensive=False`) : la suspension à 100 % découle des enveloppes, pas de l'escalade. À 80 %, rien n'est bloqué ; après un relèvement, les lancements reprennent sans attendre la réponse. Le signal `escalader` sans précision garde le comportement de la session 07 (catégorie Budget suspensive).

Options proposées (§ 4.4) : relever la limite, exécutée depuis l'escalade ([ADR 0026](0026-limites-et-archivage.md)) ; attendre la période suivante (mois civil) ou que la fenêtre glissante libère du quota ; basculer sur un autre accès qui a encore du budget ; ne rien changer.

### 5. Plafond d'une passe

Le plafond (`projet.plafond_passe_eur`) part avec le créneau (`CreneauLibre.plafond_passe_eur`), puis dans l'ordre de passe (`budget_max_eur`) et `EntreePasse`. `PasseWorkflow` relit le coût déjà dépensé à chaque observation (activité `cout_courant_passe`) : au-delà, il annule l'agent, clôt la passe en `ECHEC` avec son coût et rend un échec, que la table d'états compte comme échec technique (RG-06 : relance, changement d'agent, escalade). Une passe qui ne dépasse qu'à sa fin est aussi en échec.

Le coût courant vient de la capacité facultative `MesureCoutCourant` d'un adaptateur (le simulé l'a). La mesure réelle viendra de la passerelle LLM (session 17), branchée dans la même activité. Pas d'escalade Budget pour une passe arrêtée : c'est un filet contre l'emballement, traité comme un échec.

### 6. Coût de chaque passe

`clore_passe` écrit une ligne `cout` par passe (identifiant fixé par le workflow, écriture idempotente) : montant, accès (d'après le modèle), fournisseur de l'accès (sinon l'adaptateur), quantité et unité d'abonnement, source `MESURE` ou `ESTIME` (`ResultatPasse.cout_mesure`).

### 7. Grille tarifaire datée

`config/grille-tarifaire.yaml` (ou `CADENCE_GRILLE_TARIFAIRE`), lue au démarrage du worker par `yaml.safe_load` puis un modèle Pydantic strict. Un montant écrit en flottant YAML est refusé (« entre guillemets ») : aucun tarif ne passe par un flottant. La grille livrée ne contient **aucun tarif de fournisseur réel** (rien n'a été relevé) : seulement les agents simulés et une estimation par défaut d'une passe (réglage prudent, pas un tarif). Les tarifs réels sont relevés aux sessions 17 et 21.

### 8. Données (migration 0005, chaînée après la 0004 de la session 18)

`projet.plafond_passe_eur`, `projet.seuils_alerte` (`NUMERIC(5,2)[]`, défaut `{80,100}`, contrôle 0 < seuil ≤ 100), table `acces` (projet, nom, fournisseur, type, modèles, plafond mensuel en euros **ou** quotas en JSONB, contraintes qui interdisent le mélange), `cout.acces_id`. La table `acces` porte `organisation_id` et le déclencheur `maj_le`. Le plafond total et le plafond mensuel restent `budget_total_eur` et `budget_mensuel_eur`. `EntreeProjet.budget_eur` (valeur fixe de la session 06) est supprimé : les plafonds viennent de la base.

### 9. Correction n° 1 (recette n° 1 refusée)

- **Jamais d'estimation à 0 € par repli (B1).** Une estimation est rattachée à la passe pour laquelle elle a été calculée (type, modèle). Une session dont la prévision change pendant un tour (signal reçu pendant les activités du tour) n'a pas d'estimation valable : l'ordonnancement du domaine ne la lance pas (`SessionPlan.cout_estime_passe_eur = None`, `Decision.a_estimer`) et `ProjetWorkflow` refait aussitôt un tour, avec sa vraie estimation. `SessionPlanifiee.cout_estime_passe_eur`, toujours à 0 €, est supprimé.
- **Marge insuffisante.** Un plafond pas encore atteint mais trop entamé pour la prochaine passe (RG-07) bloquerait des sessions en silence. Il fait l'objet d'une escalade Budget, clé `<enveloppe>@marge`, dédoublonnée et rétablie par le même journal que les seuils.
- **Source de l'estimation (R2).** `domaine.budgets.estimer` rend le montant et sa source (`MEDIANE`, `DEFAUT_MODELE`, `DEFAUT_GRILLE`). Un lancement sur une valeur par défaut est journalisé (`budget.estimation_par_defaut`), et `budget.lancements_refuses` donne l'estimation et la source de chaque session refusée (journalisé seulement s'il change depuis la session 30).
- **Montants en français (R1).** `montant_fr`, `pourcentage_fr` : virgule décimale, arrondi au plus proche (`ROUND_HALF_UP`), espace fine insécable pour les milliers et avant « % », espace insécable avant l'unité, comme `Intl.NumberFormat("fr-FR")` de l'interface.
- **Masquage (R3).** Les noms d'accès sont masqués (`notifications.masquage.masquer`) dès leur lecture par `etat_budget`, avant le calcul des clés : clés, textes, journal et dédoublonnage restent cohérents. Les données de `budget.seuil_franchi` sont masquées elles aussi.

### 10. Quotas et consommation par accès et par modèle (session 30)

Exigences du porteur du 2026-12-21 : un mode par accès, un seuil d'arrêt réglable, des fenêtres de 5 heures, d'une semaine et d'un mois avec reprise automatique, l'heure du fournisseur avant la règle configurée, un suivi par modèle.

**Une limite** (`domaine.budgets.LimiteQuota`, rangée dans `acces.quotas`) compte une **quantité** (`QUANTITE`) ou un **pourcentage du forfait** (`FORFAIT`) sur une fenêtre, pour tout l'accès ou pour un seul modèle. Elle a son seuil d'arrêt (`arret`), distinct de la limite et des seuils d'alerte du projet. Une clé d'API garde son plafond mensuel, avec un seuil d'arrêt (`acces.arret_pct`), et peut porter d'autres limites en euros. RG-07 s'applique au plafond ramené au seuil : consommé + estimé ne le dépasse jamais.

**D'où vient un pourcentage**, dans cet ordre ; l'écran dit toujours lequel :

| Source | Quand | Affichage |
| --- | --- | --- |
| `PUBLIE` | La CLI officielle a publié le pourcentage de cette fenêtre, pas encore échu | « Publié » |
| `ESTIME` | Consommation mesurée, rapportée au forfait déclaré ou déduit du pourcentage que le porteur a relevé chez son fournisseur (étalon) | « Estimé », avec le calcul |
| `NON_MESURE` | Ni relevé, ni forfait déclaré, ni étalon | « Non mesuré », jamais 0 |

Sans pourcentage, un accès s'arrête quand même : à l'annonce d'épuisement de sa CLI.

**Fenêtres** (`domaine.fenetres`). Les heures sont glissantes. Une semaine est glissante, ou ancrée sur un renouvellement connu. Un mois est civil, ou ancré. L'ancre est une heure locale du porteur : « lundi 9 h » reste 9 h au changement d'heure ; le 31 devient le dernier jour des mois courts. Une fenêtre glissante atteinte se libère quand assez de consommation en est sortie : l'heure est calculée sur les passes enregistrées. Elle compte à la minute : une dépense compte jusqu'à l'heure affichée, jamais quelques secondes de moins.

**Arrêt et reprise.** Un accès arrêté ne bloque que ses passes ; les passes en cours se terminent. Plusieurs fenêtres atteintes : la reprise est la plus tardive. `ProjetWorkflow` se réveille à l'heure de reprise (délai de `workflow.wait_condition`, donc une minuterie Temporal durable), sans attendre le tour de garde. Les arrêts et reprises sont au journal (`acces.arrete`, `acces.repris`), dédoublonnés en relisant ce journal, comme les seuils (§ 4). Ces commandes sont sous `workflow.patched("projet-reprise-des-acces")`.

**Heure du fournisseur d'abord.** L'heure annoncée remplace la règle configurée. Illisible, passée, ou à plus de 45 jours, elle est ignorée : la prochaine fin de fenêtre réglée par le porteur sert de repli, sinon le délai d'une heure de l'ADR 0017. Jamais une erreur.

#### Ce que publient les CLI officielles

Vérifié le 2026-12-23 dans les documentations et avec les versions épinglées, face à un faux serveur local, avec un jeton factice.

| | Claude Code 2.1.346 | Mistral Vibe 3.2.3 |
| --- | --- | --- |
| Pourcentage | Événement `rate_limit_event` de `--output-format stream-json` : `status`, `resetsAt`, `utilization` (0 à 1), type de fenêtre `five_hour`, `seven_day`, `seven_day_opus`, `seven_day_sonnet` ([SDK](https://code.claude.com/docs/en/agent-sdk/python#ratelimitinfo)) | Affiché par la commande `/usage`, absent du mode non interactif. Cadence ne le lit pas : voir ci-dessous |
| Épuisement | « You've hit your session limit · resets 3:45pm », « weekly limit · resets Mon 12:00am », « Opus limit… » ([erreurs](https://code.claude.com/docs/en/errors)) ; constaté : « You've hit your 5-hour limit · resets 2:06pm (UTC) », « … resets Dec 26, 11:26pm (UTC) » | HTTP 402, export `model_billing_denied` ; constaté pour une limite de dépense : « … It resets on 2027-01-01. » |
| Fenêtres | 5 heures, semaine, et semaine par famille de modèles | Mois, et semaine Vibe pour Pro et Max ; remise à zéro à 00:00 UTC ([abonnements](https://docs.mistral.ai/admin/billing-usage/subscriptions)) |
| Clé refusée | `api_error_status: 401` | `invalid_api_key` |

- **Claude Code, champ non documenté.** Quand tout va bien (`status: allowed`), le pourcentage n'est présent que dans `unifiedWindows`, un champ constaté mais non documenté. Il est lu s'il est là et bien formé ; sinon l'accès retombe sur l'estimation ou « non mesuré ». Une mise à jour de la CLI peut le retirer sans casser une passe.
- **Vibe, relevé écarté.** La commande `/usage` de Vibe donne un pourcentage, mais en appelant `console.mistral.ai` avec la clé. Cadence ne pose le jeton que vers `api.mistral.ai` (ADR 0017 § 4). Ouvrir un second domaine au jeton est une décision du porteur. D'ici là, le pourcentage de Vibe est estimé ou non mesuré, et l'écran en donne la raison. Cette note propre au fournisseur est rangée avec les adaptateurs (`adaptateurs/notes_forfait.py`) et servie par l'API (`note_forfait`).

#### Tester un abonnement (DP-2)

`EssaiAccesWorkflow` : un appel minimal de la CLI officielle dans son image, derrière le proxy, seulement à la demande du porteur ; la consommation est annoncée avant et enregistrée après (`cout`, sans passe). Verdict : valide, clé refusée, quota épuisé, service injoignable, ou non testable (CLI absente du worker). Le jeton testé est celui que les passes utilisent : saisi dans l'interface ou, à défaut, installé sur le serveur (ADR 0033). Un seul test à la fois par accès (identifiant du workflow).

#### Passes hors session (correction n° 1)

La planification (critique, plan, plan différentiel) et la vérification finale choisissent leur modèle sans passer par l'ordonnancement du projet. Elles lançaient donc une passe, ou posaient une question, sur un accès arrêté. RG-07 s'y applique maintenant aussi :

- `choisir_modele` rend une `attente` quand tous les modèles possibles sont arrêtés : la limite en cause, la phrase à afficher et l'heure de reprise. Pour un modèle, la limite qui se libère en dernier ; entre plusieurs modèles, le premier disponible.
- Le workflow attend cette heure (`pilotage/attente_acces.py`, `workflow.wait_condition`), relit les limites au moins toutes les heures, et aussitôt qu'un réglage change. Aucune passe, aucune question : l'attente est dite à l'écran du plan ou de la livraison, et une seule fois au journal.
- Si rien ne se libère seul (budget total du projet épuisé), le porteur est prévenu par une question ; relever la limite suffit à repartir, la question s'annule.
- Quota épuisé **pendant** une passe hors session : la passe est relancée à la reprise, sans question. Deux épuisements de suite sans attente entre eux : le porteur décide.
- Le test d'un abonnement est refusé tant que l'accès, ou l'un de ses modèles, est arrêté ; le message donne l'heure de reprise. C'est un geste du porteur : il n'est pas relancé seul.

Versions : `attente-acces-arrete`, `quota-epuise-en-cours-de-passe-<n>`, `projet-refus-sans-repetition`. La première et la troisième ne sont demandées que si le résultat d'activité porte un champ absent des anciens historiques : `workflow.patched` garde sa première réponse pour toute la vie du workflow, et une planification déjà commencée n'aurait jamais respecté l'arrêt.

#### Données (migration 0013)

`acces.arret_pct` (100 par défaut), `acces.verification_detail`, `cout.modele`, table `releve_forfait`. Les limites existantes ne sont pas réécrites : un champ nouveau absent vaut l'effet d'avant (quantité, arrêt à 100 %, tout l'accès, sans ancre). Retour arrière : une limite est ramenée à son seuil d'arrêt, jamais plus permissive ; celles que l'ancien code lirait mal (pourcentage, modèle) sont retirées.

## Conséquences

- Le budget d'un projet sans plafond n'est pas limité (enveloppes absentes).
- Le worker refuse de démarrer si la grille est absente ou invalide (code 2, message clair).

## Limites connues

- La consommation d'un **quota** n'est pas estimée avant lancement : deux passes lancées dans le même tour sur un abonnement presque épuisé peuvent le dépasser. Seule la règle des 100 % s'applique.
- Les limites sont suivies **par projet**. Une quantité mesurée ou un pourcentage estimé ignorent les autres projets et l'usage hors de Cadence ; seul un pourcentage publié ou relevé par le porteur les comprend. L'écran des limites le dit.
- « Basculer sur un autre accès » est proposé et consigné, mais le choix d'un autre modèle revient à la sélection automatique (session 21). Le texte de l'option le dit depuis la passe 5 du pilote (D-P5-1) : la bascule est automatique dès qu'un modèle de l'autre accès convient, la réponse ne la déclenche pas.

## Non vérifié

- Pourcentages publiés et messages d'épuisement avec les vrais abonnements du porteur : essais de la session 30 faits face à un faux serveur (§ 10).
- Fenêtres et unités des abonnements sans adaptateur (Copilot, Codex…).
- Comportement à l'échelle : `etat_budget` relit toutes les lignes `cout` du projet à chaque tour ; suffisant pour quelques milliers de passes, à agréger en SQL si besoin.
