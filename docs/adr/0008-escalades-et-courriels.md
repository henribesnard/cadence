# ADR 0008 — Escalades, décisions et notifications par courriel

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 07, en attente de recette) |
| Date | 2026-12-07 |
| Date de vérification | 2026-12-07 (SDK `temporalio` 1.37.0 installé ; Jinja2 3.1.6 sur PyPI, publiée le 2025-03-05 ; Mailpit v1.34.1 du compose) |
| Contexte | `spec/SPECIFICATION.md` § 2.6, 2.8, 3.4, 3.8, 4.4 ; ADR 0007 |

## Contexte

La session 07 livre `EscaladeWorkflow` (création, notification, relances 24 h / 72 h, attente de la réponse, annulation), le fichier de décision, le notifieur courriel et le récapitulatif quotidien. La règle « Ne pas réinventer » (`CLAUDE.md`) impose Temporal pour toute attente, relance et minuterie, et une bibliothèque établie pour l'envoi de courriel.

## Décisions

### 1. Règles pures dans le domaine

`cadence.domaine.escalades` porte tout ce qui se décide : effet et mode d'envoi de chaque catégorie (tableau du § 2.6), calendrier des relances, validation d'une réponse, texte de la décision, nom du fichier `decisions/AAAA-MM-JJ-titre.md`, heure du prochain récapitulatif. Les workflows appliquent ; ils ne décident rien. Aucune règle ne transforme un silence en décision.

| Catégorie | Effet en attendant | Envoi |
| --- | --- | --- |
| Sécurité, Budget | session bloquée / aucun nouveau lancement | **immédiat** |
| Décision produit, Secret ou accès, Plafond de passes, Choix technique, Incident technique | session bloquée (par la machine à états) | récapitulatif |
| Jalon humain | sessions dépendantes restent `PLANIFIEE` (ordonnancement, jalons) | récapitulatif |
| Validation du plan, Livraison | aucun nouveau lancement (escalade de projet) | récapitulatif |

Budget : **tous** les seuils partent immédiatement (§ 4.4 : « chaque seuil franchi … envoyée immédiatement »), ce qui couvre aussi « Budget à 100 % » du § 2.6. Le critère de la session (« Sécurité et Budget partent immédiatement ») va dans le même sens.

### 2. Un `EscaladeWorkflow` par escalade

- Identifiant déterministe `escalade-{projet}-{escalade}` ; enfant de `SessionWorkflow` (escalade de session) ou de `ProjetWorkflow` (signal `escalader`, escalade de projet : budget, plan, livraison), avec `ParentClosePolicy.REQUEST_CANCEL`. Le parent annule aussi explicitement ses escalades encore ouvertes quand il se termine : elles passent `ANNULEE` (sans objet).
- Relances : `workflow.wait_condition(…, timeout=…)` jusqu'à 24 h puis 72 h après l'ouverture, puis `wait_condition` **sans délai**. Ce sont des minuteries Temporal : elles survivent au redémarrage du worker et se testent en temps simulé.
- Une escalade de projet suspensive (Validation du plan, Budget, Livraison) met `ContexteProjet.escalade_suspensive` : l'ordonnancement du domaine ne lance plus rien (`Suspension.ESCALADE`) jusqu'à sa réponse.

### 3. La réponse : une mise à jour Temporal avec validateur

Le porteur répond par la mise à jour (*update*) `repondre` (`ReponseEscalade` : option et/ou texte libre). Son **validateur** refuse une réponse vide, une option inexistante (« L'option « E » n'existe pas : choisissez parmi A, B. »), une seconde réponse, ou une réponse à une escalade annulée : le refus revient à l'appelant et rien n'est écrit. Deux réponses acceptées dans la même activation : la seconde échoue dans le gestionnaire (test `test_deux_reponses_simultanees_une_seule_consignee`).

Une réponse à une escalade dont le workflow est terminé renvoie `NOT_FOUND` (constaté sur le serveur de test 1.37.0) ; `repondre_escalade` la traduit en `ReponseRefusee` avec un message en français. C'est l'entrée que l'API (session 09), l'écran (12) et l'issue GitHub (14) appelleront.

Écart avec ADR 0007 : la session ne reçoit plus la réponse brute (`ReponsePorteur`). `EscaladeWorkflow` la consigne d'abord puis envoie à la session le signal `reponse_humaine` avec la `DecisionConsignee`. La table d'états est inchangée : la session reçoit directement `ReponseHumaine(decision_consignee=True)` ; la ligne `decision-a-consigner` (RG-11) reste dans le domaine mais n'est plus empruntée par le pilotage.

### 4. Consigner avant de reprendre (RG-11)

Dans le gestionnaire de `repondre`, dans cet ordre :

1. activité `ecrire_decision` : fichier `decisions/AAAA-MM-JJ-titre.md` (format ADR, gabarit `decision.md.j2`) commité sur `main` du dépôt — le faux dépôt jusqu'à la session 14 (`FauxDepot.ecrire_sur_main`, idempotent ; un fichier déjà écrit pour cette escalade est réutilisé) ;
2. activité `consigner_decision` : escalade `REPONDUE`, ligne `decision` (chemin et commit) et événement `decision.consignee`, en une transaction ;
3. signal au workflow qui attend (session : `reponse_humaine` ; projet : `escalade_resolue`).

La session ajoute la décision au prompt des passes suivantes et le fichier à `fichiers_prioritaires` (le gabarit définitif du prompt arrive en session 18).

### 5. Récapitulatif quotidien : `RecapitulatifWorkflow`

Un par projet (`recapitulatif-{projet}`), démarré par `ProjetWorkflow`. Les escalades non urgentes lui sont confiées par le signal `a_recapituler` ; à l'heure choisie (`Reglages.heure_recapitulatif`, 8 h par défaut, fuseau `Reglages.fuseau`), il envoie un seul courriel avec les nouvelles escalades encore ouvertes et un rappel des autres questions ouvertes du projet. Rien de nouveau : pas de courriel.

- **Constaté** : `zoneinfo` est restreint par le bac à sable des workflows du SDK 1.37.0 (`_RestrictedProxy`). L'instant du prochain récapitulatif est donc calculé par une activité (`instant_recapitulatif`), dont le résultat est consigné dans l'historique (rejeu déterministe), plutôt qu'en levant la restriction.
- Pas de `continue_as_new` : l'historique grandit de 22 événements par jour (mesuré), soit plus de six ans avant la limite de Temporal. Il survit au renouvellement du projet (ADR 0025).
- **Un envoi commencé n'est pas refait (RL-7).** Le récapitulatif s'arrête à un changement de phase ou à la fin du projet. S'il était justement en train d'envoyer le courriel du jour, il abandonnait cet envoi et en lançait un second : le porteur recevait deux fois le même courriel. Il attend maintenant l'issue du premier, cinq minutes au plus.
- Les **relances** partent toujours individuellement, quelle que soit la catégorie : elles sont au plus deux par escalade et le § 2.6 les fixe à 24 h et 72 h, ce qu'un récapitulatif quotidien ne respecterait pas.

### 6. Envoi des courriels : bibliothèque standard

`email.message.EmailMessage` et `smtplib` (bibliothèque standard de Python, la référence pour SMTP), appelés par `asyncio.to_thread` dans l'activité. Aucune dépendance ajoutée pour l'envoi. Chiffrement `aucune` (Mailpit en dev), `starttls` ou `tls`. Le `Message-ID` est dérivé de l'identifiant de l'événement de notification : si Temporal rejoue une activité interrompue après l'envoi, le doublon porte le même identifiant (envoi « au moins une fois »).

Destinataires : abonnements `abonnement_notif` (canal `COURRIEL`, par catégorie), sinon `CADENCE_EMAIL_TO`. Sans serveur (`CADENCE_SMTP_HOST` absente) ou sans destinataire, rien ne part et l'événement `notification.non_envoyee` dit pourquoi.

### 7. Gabarits : Jinja2

Jinja2 3.1.6 (`jinja2==3.1.6`), retenu par la spécification pour les gabarits (§ 3.8). Gabarits texte en français dans `cadence/notifications/gabarits/` (`escalade`, `relance`, `recapitulatif`, `decision`), `StrictUndefined` (une variable oubliée est une erreur, pas un blanc), pas d'échappement HTML (texte brut et Markdown seulement). Chaque courriel porte le lien direct `{CADENCE_DASHBOARD_URL}/escalades/{id}` (route de l'écran de réponse de `web/`).

### 8. Aucune valeur de secret : masquage écrit ici

Tout texte rendu (sujet compris, **avant** troncature) passe par `notifications.masquage.masquer` : valeurs de secret de la configuration (8 caractères ou plus) remplacées telles quelles, puis motifs usuels (clé privée PEM, jetons préfixés `sk-`, `ghp_`, `github_pat_`, `xox?-`, `AKIA`, `AIza`, JWT, mot de passe dans une URL, `NOM_SECRET=valeur`). Les noms de variables restent lisibles.

**Où** (correction n° 1, défaut B1 de la recette) : le masquage s'applique à **toute** sortie d'une escalade, pas seulement aux courriels. Cela couvre les colonnes `escalade` (question, contexte, ce qui est bloqué, options, recommandation, réponse) dès l'écriture en base, ainsi que les événements `escalade.creee`, `decision.consignee` et `escalade.annulee`. Le **nom** du fichier de décision, commité, est calculé sur la question masquée. Le contenu de ce fichier est masqué lui aussi. Le texte de la décision est masqué par l'activité `ecrire_decision` et c'est cette version qui est consignée, renvoyée à la session et réinjectée dans le prompt. Un test par sortie : `tests/integration/pilotage/test_escalades_masquage.py`.

Pourquoi pas une bibliothèque : `gitleaks` (déjà en CI) est un binaire qui analyse des dépôts, pas une fonction appelable sur un texte ; `detect-secrets` repose sur l'entropie et masquerait les identifiants UUID et empreintes de commit des liens directs et des fichiers de décision. Le masquage est une défense en profondeur : les escalades ne portent que des noms de secrets par construction.

### 9. Données

Migration `0003` : colonnes facultatives `escalade.contexte` et `escalade.bloque` (le § 2.6 exige « le contexte » et « ce qui est bloqué », le § 3.3 n'avait pas de colonne). `echeance` est renseignée (72 h par défaut). Événements ajoutés : `escalade.creee` (avec le mode d'envoi), `notification.envoyee` / `notification.non_envoyee`, `decision.consignee`, `escalade.annulee`.

### 10. Envoi immédiat de tout ce qui arrête le travail — correction « essai de livraison »

DP-7 et DP-8 : pendant l'essai réel, 17 escalades n'ont produit aucun envoi. Cette décision remplace la colonne « Envoi » du § 1 et complète le § 5.

- **Règle** (`domaine.escalades.mode_envoi`) : une escalade qui suspend la planification, une session, les lancements ou la livraison part tout de suite. Sécurité et Budget aussi, comme avant. Le récapitulatif garde le reste.
- **Regroupement** : l'escalade attend `Reglages.regroupement_escalades` (10 s, minuterie Temporal). La première à se réveiller annonce toutes celles du projet encore à annoncer ; les suivantes lisent dans le journal que c'est fait. Une question répondue entre-temps n'est pas envoyée.
- **Rien de perdu** : un récapitulatif qui s'arrête (changement de phase, fin) envoie d'abord son lot ; projet et clôture ferment leurs escalades avant lui. Sans récapitulatif vivant, l'escalade part seule.
- **Échec** : consigné une fois (`notification.echouee`), relancé par Temporal pour le courriel, puis `notification.envoyee`.
- **Projets en cours** : les escalades déjà ouvertes gardent leur règle (récapitulatif, relance à 24 h) ; les nouvelles suivent celle-ci. Les commandes déplacées sont derrière `workflow.patched`.

## Conséquences

- `uv run pytest` exige Mailpit (déjà dans le compose et la CI) pour `test_courriels_mailpit.py`.
- `make worker` envoie à Mailpit et adresse à `porteur@exemple.test` (valeurs de dev du Makefile).
- Hors périmètre, préparé : réponse par issue GitHub (14), Slack/ntfy (25), écran (12) et API (09) appellent `repondre_escalade` ; budgets (08) envoient `escalader` au projet.

## Non vérifié

- Réponse `NOT_FOUND` à une mise à jour sur un workflow terminé, et restriction de `zoneinfo` dans le bac à sable : constatés par essai sur le SDK 1.37.0, pas lus dans une documentation.
- Comportement de `ParentClosePolicy.REQUEST_CANCEL` sur le serveur de développement en cas de terminaison brutale du parent : non essayé (le parent annule explicitement ses escalades dans le cas normal).
- Envoi par `starttls` ou `tls` vers un vrai fournisseur SMTP : non essayé (seul Mailpit sans chiffrement l'est).
