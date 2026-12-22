# ADR 0010 — Gabarits des ordres de passe, compte rendu structuré et sessions de référence

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 18, en attente de recette) |
| Date | 2026-12-07 |
| Date de vérification | 2026-12-07 (Jinja2 3.1.6, dernière version publiée sur PyPI ; Pydantic 2.14.4 déjà présent) |
| Contexte | `spec/SPECIFICATION.md` § 2.5, 2.6, 3.5, 3.8 ; ADR 0007 |

## Contexte

La session 18 livre les ordres de passe (gabarits neutres et versionnés), le fichier `AGENTS.md` des dépôts produits, le compte rendu structuré des agents et un jeu de sessions de référence pour la session 21. La règle « Ne pas réinventer » (`CLAUDE.md`) impose un moteur de gabarits établi (Jinja2) et Pydantic pour le schéma.

## Décisions

### 1. Gabarits Jinja2 dans `prompts/`, contexte typé

- Un fichier par gabarit dans `prompts/` à la racine du dépôt (`spec` § 3.8) : `planification`, `developpement`, `recette`, `correction`, `mise_a_jour`, `synthese_escalade`, plus `rappel_compte_rendu` (relance du format) et `modeles/AGENTS.md.j2`. Les parties communes (`_regles`, `_session`, `_compte_rendu`) sont incluses par `{% include %}`.
- `cadence.prompts.gabarits.rendre` valide d'abord le contexte par un modèle Pydantic strict propre au gabarit (`ContexteSession`, `ContextePlanification`, `ContexteEscalade`, `ContexteRappel`, `ContexteAgents`), puis rend avec `StrictUndefined` : une variable absente ou inconnue est une erreur, jamais un blanc silencieux.
- `autoescape=False` : la sortie est du Markdown destiné à un modèle, pas du HTML ; l'échappement abîmerait `<`, `>` et `&` (marqueurs du compte rendu, commandes). Le contexte ne vient que de l'Orchestrateur (base, plan), jamais d'un navigateur.
- Le prompt **désigne** les fichiers à lire (`AGENTS.md`, fichier de session, rapport de recette) au lieu d'en recopier le contenu : l'agent travaille sur une copie du dépôt, et le prompt reste court et stable.
- Les décisions du porteur consignées (RG-11, ADR 0008) sont passées au gabarit avec leur fichier et leur texte, déjà masqué par la session 07 ; elles figurent aussi dans les fichiers à lire en priorité.
- La synthèse d'escalade reçoit des éléments en partie écrits par un agent : `ContexteEscalade` les masque par `cadence.notifications.masquage.masquer` (ADR 0008) **avant** le rendu, avec les valeurs de secret connues passées à `rendre`. Le modèle n'est jamais chargé de masquer.
- Les chemins d'une session (`sessions/NN-nom.md`, `rapports/NN-nom.md`, `.recette.md`) sont déduits de la branche `session/NN-nom` (`SessionPrompt.depuis_branche`), comme le fait déjà la branche elle-même (ADR 0007).

### 2. Version d'un gabarit = empreinte de son texte

La version est `sha256:` suivi de l'empreinte du gabarit **et** de toutes les parties qu'il inclut, trouvées par `jinja2.meta.find_referenced_templates` (fonction fournie par Jinja2). Aucun numéro tenu à la main ne peut être oublié ; deux passes au même texte de gabarit ont la même version. Le test `test_version_suit_le_gabarit_et_ses_parties` le vérifie.

### 3. Enregistrement par passe

- Migration `0004` (après `0003` de S-07) : colonnes facultatives `gabarit`, `gabarit_version`, `prompt` et `modele` sur `passe` (`spec` § 3.8 demande l'enregistrement ; § 3.3 ne listait pas ces colonnes).
- `PasseWorkflow` appelle l'activité `rendre_prompt` avant `ouvrir_passe` : la lecture des gabarits est une entrée-sortie, donc hors du code de workflow. Le résultat (texte, gabarit, version) est gardé dans l'historique de Temporal ; un rejeu ne relit pas les fichiers. `ouvrir_passe` écrit les quatre colonnes et les reprend (sans le texte) dans l'événement `passe.lancee`.
- `OrdreDePasse.modele` est ajouté : l'adaptateur doit savoir quel modèle appeler. En attendant le catalogue (session 21), le pilotage y met le nom de l'agent simulé.

### 4. Compte rendu : schéma strict, cohérence, liste complète des champs fautifs

- `cadence.adaptateurs.compte_rendu.CompteRenduAgent` : modèle Pydantic strict (`extra="forbid"`) avec les champs de `spec` § 3.5 : `type_passe`, `etat` (`terminée` / `bloquée`), `criteres` (`code`, `atteint`, `preuve`, `bloquant`), `non_verifie`, `besoins_humains` (`categorie`, `question`, 2 à 4 `options`, `recommandation`, `spec` § 2.6), `defauts` (`titre`, `etapes`, `attendu`, `obtenu`, `gravite`), `verdict`, `commits`.
- **Ajout** : `criteres[].bloquant` (vrai par défaut). Sans lui, la règle « verdict favorable avec un critère bloquant en échec = rejeté » (`spec` § 2.5, essai négatif de la recette) ne peut pas être vérifiée.
- Règles de cohérence, chacune rattachée au champ qui la porte : codes de critères uniques ; passe `bloquée` ⇒ au moins un besoin humain ; `verdict` et `defauts` réservés à la recette ; recette terminée ⇒ verdict, recette bloquée ⇒ pas de verdict ; `VALIDÉE` ⇒ aucun critère manqué ni défaut ; `VALIDÉE AVEC RÉSERVES` ⇒ aucun critère bloquant en échec ni défaut bloquant, et des réserves listées ; `REFUSÉE` ⇒ au moins un critère bloquant en échec ou un défaut bloquant.
- `valider` lève `CompteRenduInvalide` avec **tous** les champs fautifs (chemin du champ et message en français) : erreurs de schéma, puis, si le schéma passe, incohérences. Une valeur libre écrite par l'agent (clé inconnue, code en double) n'est citée que masquée puis tronquée (`citer`), car ces messages partent dans le rappel et le motif d'échec.
- `vers_interface` traduit le compte rendu en `CompteRendu` du pilotage (`criteres_bloquants_en_echec`, `reserves`…). Le type `planification` est accepté par le schéma mais n'a pas d'équivalent dans la machine à états (session 22).

### 5. Extraction et relance unique

- Le bloc est placé entre `<!-- orchestrateur:compte-rendu -->` et `<!-- /orchestrateur:compte-rendu -->` (marqueur de fin ajouté pour délimiter sans ambiguïté), avec ou sans clôture de code `json`. Le dernier bloc d'un texte l'emporte (relance, commentaire de PR mis à jour). L'extraction est une expression régulière de la bibliothèque standard, le décodage est fait par Pydantic (`model_validate_json`).
- `decider(sorties, relances_faites)` est une fonction pure : premier bloc valide accepté ; sinon une relance (`Relancer`, avec les champs fautifs à mettre dans `rappel_compte_rendu`) tant que `relances_faites < 1`, puis `EchecTechnique` (`spec` § 3.5). Ce n'est pas une boucle de relance : l'appelant (adaptateur, sessions 19 et 20) envoie le rappel dans la même passe, et toute attente reste sous le contrôle de Temporal.

### 6. Sessions de référence

`prompts/references/*.yaml`, validés par `cadence.prompts.references.SessionReference` : dépôt de départ, fichier de session, vérification (tests cachés ajoutés **après** la passe, commandes sans shell, fichiers à garder inchangés, attentes sur le compte rendu) et solution de référence. Les tests prouvent pour chacune que la vérification réussit avec la solution et échoue sur une mauvaise exécution (dépôt laissé tel quel, fichier protégé modifié, verdict complaisant, état inventé). Les commandes de vérification n'utilisent que la bibliothèque standard (`unittest`), pour ne rien supposer de l'environnement de l'agent.

### 7. Essais hors checklist et risques déclarés — réserve R3 de la recette S-26

Constat du pilote réel : cinq recettes sans réserve ont laissé passer deux pertes de données. Elles déroulaient la checklist, qui dit ce qui était prévu, pas ce qui casse.

- **Deux champs facultatifs de plus** que `spec` § 3.5 : `risques` (développement, correction, mise à jour : limites connues de ce qui est livré) et `essais` (recette : `essai`, `resultat`, et `risque`, le code du risque éprouvé ou `null`).
- **Transmission.** `SessionWorkflow` garde les `risques` et les `non_verifie` déclarés et les donne à la recette, numérotés `N1`, `N2`… par le code. Une correction s'ajoute à ce qui était déclaré ; un nouveau développement repart de zéro. La consigne demande un avis sur chacun, et de lire aussi les sections correspondantes du rapport.
- **Contrôle par le code** (`evenement_de_fin`) : un verdict **favorable** sans aucun essai est une recette incomplète. Elle est refaite, avec ce motif dans son prompt. Un refus passe tel quel : il a déjà trouvé un défaut bloquant, et le rejeter ferait perdre un défaut réel.
- **Un bloc sans `essais` reste valide.** Le rappel de format ne redemande que le bloc : l'agent n'aurait qu'à y écrire des essais qu'il n'a pas faits. C'est donc la passe entière qui est refaite.
- **Aucun texte n'est comparé** (piège de D-P4-2). Seule la présence d'essais est exigée. Un risque transmis dont aucun essai ne porte le code est signalé au Journal (`risques_non_eprouves`), sans rejet : l'agent l'a peut-être éprouvé sans citer le code.
- **Limite.** Le code voit qu'un essai est déclaré, pas qu'il a été mené ni qu'il est pertinent.
- **Versions.** La règle s'applique aux recettes lancées avec la nouvelle consigne (`workflow.patched`, un marqueur par recette) ; une recette déjà partie est jugée selon l'ancienne.

## Conséquences

- Nouvelle dépendance : `jinja2==3.1.6`.
- `cadence.prompts` lit `prompts/` à partir de l'emplacement du paquet dans le dépôt (`REPERTOIRE_PAR_DEFAUT`) ; un déploiement (session 27) devra copier `prompts/` à côté du code ou passer le répertoire explicitement.
- Numérotation : développée en parallèle de S-07 et S-15, cette décision portait d'abord les numéros `0008` (ADR) et `0003` (migration) ; renumérotée en `0010` et `0004` à l'intégration de `main` (correction n° 1).
- Les adaptateurs réels (sessions 19 et 20) utilisent `extraire`, `decider` et le gabarit `rappel_compte_rendu` ; l'adaptateur simulé rend encore directement un `CompteRendu`.

## Non vérifié

- Comportement des modèles réels face à ces gabarits (suivi du format, accents des valeurs `terminée` / `VALIDÉE`) : à mesurer par la session 21 sur les sessions de référence.
