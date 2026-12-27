> Rapport de Mistral Vibe, reproduit tel quel (recette S-31, mission B, version finale du 2026-12-27). Constats triés par l'agent de pilotage dans `sessions/correction-recette-poste.md` sur `main` : CB-1 → RP-50, CB-2 → RP-49, CB-3 → RP-44, CB-4 → RP-45, CB-5 → RP-47, CB-6 → RP-48, CB-8 → RP-52.
>
> Écarté après vérification : CB-7. L'annonce avant déconnexion existe et a été vue le 27 à 23 h 21 ; elle dure 2 minutes et personne ne regardait sans doute l'écran le 26. Les vérifications GitHub laissées de côté par Vibe ont été faites par l'agent de pilotage (voir `31-recette-poste.md`).

# Rapport — Mission B : suivi de l'itération vers la livraison 2

Projet « Atelier partagé – réservations » (henribesnard/atelier-partage-reservations) sur http://localhost:5173. Mission commencée le 26 décembre 2026 vers 10:50 (heure de Paris, celle affichée par Cadence). **Convention d'heure : toutes les heures de ce rapport sont en heure de Paris, relevées sur les affichages de Cadence et les courriels** (première version mélangeait UTC et heure locale — corrigée le 26/12 après remarque du porteur ; décalage +1 h vérifié : escalade ouverte à 11:01 Paris = round assistant de 10:01 UTC). Surveillance de Vue d'ensemble, Sessions, Escalades et http://localhost:8025 toutes les ~5 minutes. Journal de bord : `journal.md` (section Mission B).

## Synthèse (dix lignes)

1. Mission B : suivi en lecture seule de l'itération vers la livraison 2 du projet « Atelier partagé – réservations », du 26/12 ~10:50 (heure de Paris) jusqu'à la pause du projet en fin de journée ; surveillance toutes les ~5 min de Vue d'ensemble, Sessions, Escalades et de la boîte courriel.
2. Le plan v2 (8 sessions 12–19 couvrant les 10 retours) a été proposé à 11:01, approuvé par le porteur (Q-B1, option A) vers 11:12 ; les sessions 12 à 17 ont été développées, recettées et fusionnées dans la journée.
3. Trois questions de Cadence ont été soumises au porteur (plan, incident technique session 15, budget 80 %) ; il a répondu à chacune (approbation, autorisation avec commentaire, limite relevée à 65,00 $) — le porteur décide, jamais l'assistant.
4. E1 réussi : 12 et 14 en parallèle, 16 démarrée seulement après la fusion des deux (verrou fichiers respecté) ; aucun conflit sur docs/API.md entre 15 et 16 (le verrou a empêché le conflit en amont).
5. E2/E10 réussis (question bloquante : courriel dans la minute, élargissement de périmètre puis relance) ; E4 réussi côté Cadence (commentaire visible, périmètre élargi, session relancée et fusionnée) — application dans le code non vérifiable (GitHub hors périmètre).
6. E13 partiellement réussi : expiration de 12:30 sans annonce (CB-7), retour au même endroit observé ; nouvelle annonce observée à 23:21:48, mais expiration/reconnexion non suivies après l'arrêt.
7. E6 exécuté avec accord : projet mis en pause à la demande du porteur, recette de 18 allée au bout pendant la pause et 19 restée à l'arrêt ; à la reprise du 27/12 à 22:53:47, 18 a été fusionnée sans nouvelle recette, puis 19 a démarré. Les 19 sessions sont présentes ; Mailpit est une boîte de test non persistante (pas un défaut), avec une référence de 0 courriel.
8. CB-1 à CB-6 sont déjà consignés ; CB-7 (annonce avant expiration) est confirmé, et **CB-8 candidat** (transitions de la vérification finale) est à vérifier, sans défaut avéré.
9. Budget suivi : claude-abonnement passé de 28,20 $ à 47,63 $ / 65,00 $ (limite relevée de 50 à 65 $ à Q-B3) ; Mistral Vibe en jetons d'abonnement.
10. Livraison 2 prête à 23:21:30 (version proposée **v0.2.0**, guide T1–T10, Retours (0), livraison 1 v0.1.0 toujours indiquée) ; surveillance arrêtée à la demande de la mission. E3/E5/E9 non rencontrés avant l'arrêt ; E11 **non rencontré** car le plan n'a aucun jalon — verdict proposé : VALIDÉE AVEC RÉSERVES (voir plus bas).

## Déroulé par session

Heures de Paris, affichages Cadence (temps relatifs recalés sur les courriels datés ; « ~ » = approximatif).

- **12** « Refus des textes invalides reçus par l'API » (retours 1+7) : dév. claude-opus-5-5 ~11:12→~11:25, recette mistral-large-4-0 ~11:25→~11:35, **fusionnée ~11:35** (PR #15, 3,03 $ + 4 029 718 jetons).
- **13** « Nom de ressource sans caractère visible refusé » (retour 6) : dév. mistral-large-4-0 (~13:05→~13:25, ~20 min), recette claude-opus-5-5 (~13:25→~13:35), **fusionnée ~13:35** (PR #18, 7 065 060 jetons + 1,50 $).
- **14** « Contrôle de la base au démarrage » (retours 2+3+8) : dév. claude-opus-5-5 ~11:12→~11:27, recette mistral-large-4-0 ~11:27→~11:41, **fusionnée ~11:41** (PR #14, 2,21 $ + 3 198 667 jetons).
- **15** « Journal d'erreur interne sans valeur saisie » (retour 9) : dév. 1 claude-opus-5-5 (12 min, 1,30 $) → **bloquée ~11:47** (test ligne 642 contredit le retour 9) → escalade Q-B2 ouverte 11:48 → réponse du porteur (option A + commentaire) ~12:12 → périmètre élargi, dév. 2 mistral-large-4-0 (6 min, 817 043 jetons) → recette claude-sonnet-5-5 (2 min, 0,26 $) « Validée avec réserves » → **fusionnée ~13:5x** (PR #16, 1,56 $ + 817 043 jetons). Attente « Prête » prolongée (~1 h) avant relance, motif non affiché (famille CB-3).
- **16** « Créneaux passés affichés « Passé » » (retour 4) : démarrée ~11:48 **après les fusions de 12 et 14** (E1 conforme) ; dév. claude-opus-5-5 (25 min, 2,28 $) → recette 1 mistral-large-4-0 (15 min, 2 627 221 jetons) **REFUSÉE** (~12:10, motif non affiché — CB-5) → correction claude-opus-5-5 (5 min, 0,75 $) → recette 2 validée → **fusionnée ~13:00** (PR #17, 3,03 $ + 5 928 071 jetons). Complexité rehaussée 2→3 après recette refusée.
- **17** « Résultat inconnu après une coupure réseau » (retour 5) : débloquée par 16, dév. claude-opus-5-5 puis recette mistral-large-4-0 (~13:35→~13:5x), **fusionnée** (PR #19, 1,50 $ + 2 311 965 jetons).
- **18** « Réservation de plusieurs créneaux consécutifs » (retour 10) : dév. claude-opus-5-5 (13 min, 2,67 $, PR #20 prête) → recette mistral-large-4-0 lancée avant la pause, **allée au bout pendant la pause : « Recette validée », 26 min, 7 006 753 jetons** → état « **À fusionner** », **fusion retenue** (événement « fusion.retenue ») en attente de la reprise du projet. Complexité 3/3.
- **19** « Traçabilité des retours et documentation de la livraison 2 » : restée « Planifiée » pendant la pause, puis démarrée après la fusion de 18. Développement passe 1 avec mistral-large-4-0 : 9 min, 3 193 786 jetons ; recette passe 2 avec claude-opus-5-5 : **« Validée avec réserves »**, 7 min, 1,61 $ indicatifs. Session **fusionnée à 23:16 (PR #21)**, coût cumulé 3 193 786 jetons + 1,61 $ indicatifs ; livraison 2 prête à 23:21:30.
- Sessions 01–11 (livraison 1) : conservées fusionnées, non modifiées par le plan v2.

## Reste à faire après l'arrêt à la livraison 2

1. Le porteur décide s'il pose ou ajuste le tag **v0.2.0**, essaie le guide T1–T10, puis valide la livraison ou demande des changements ; l'assistant n'a ni posé le tag ni validé.
2. E3, E5 et E9 n'ont pas été rencontrés/proposés avant l'arrêt ; E11 reste **non rencontré** car le plan n'a aucun jalon. Les reprendre seulement si le porteur demande une nouvelle session.
3. E13 : une annonce préalable a été observée à 23:21:48, mais l'expiration et la reconnexion n'ont pas été suivies. CB-8 candidat (transitions de la vérification finale) reste à vérifier.
4. Mailpit : boîte de test non persistante, **pas un défaut**, référence **0 courriel**.
5. Vérifications hors périmètre (GitHub) : application du commentaire Q-B2 dans le code, motif de la recette refusée de 16, contenu des PR/rapports.

## Questions posées par Cadence et réponses du porteur

### Q-B1 (26/12, ouverte à 11:01 heure de Paris selon Cadence) — Validation du plan, PR [PLAN] #13 — RÉPONDUE (Option A)

- Question exacte : « Approuvez-vous le plan proposé dans la PR [PLAN] #13 ? » (catégorie Validation du plan, échéance suggérée 29/12/2026 11:01 Paris, relances 24 h/72 h annoncées).
- Options : A. Approuver le plan tel qu'il est dans la PR [PLAN] ; B. Je modifie la PR [PLAN] moi-même, puis je l'approuve (écran ou revue GitHub) ; C. Rejeter ce plan : le plan en vigueur reste et les sessions mises en attente reprennent. Champ « Précision ou autre réponse (facultatif) » disponible (opportunité E4).
- Ce que change chaque choix : A → les 8 sessions 12–19 sont lancées selon les dépendances du plan ; B → le porteur édite la PR puis approuve, le plan part avec ses modifications ; C → rien ne change, le plan v1 reste en vigueur, les retours restent à traiter plus tard.
- Contexte affiché : plan passé les contrôles de format, d'acyclicité et de testabilité ; 8 sessions ajoutées (12–19), 0 modifiées, 0 abandonnées, 01–11 conservées ; « Aucune session ne démarre avant votre approbation ».
- Recommandation de l'assistant testeur : **A (approuver tel quel)**, éventuellement avec un commentaire tranchant un ou deux points des 11 manques (ex. retour 1 : choisir « 400 » ; retour 4 : désigner l'horloge de référence) — ce qui permettra aussi d'éprouver E4 (commentaire visible et pris en compte). Raison : E12 vérifié au niveau des titres (chaque retour couvert, aucune session superflue), les contrôles sont passés, et rien ne démarre sans son accord de toute façon.
- Notification : courriel reçu daté 11:01 (heure de Paris) dans la minute suivant l'ouverture de l'escalade, lien correct, options reprises, aucun secret (preuve du mécanisme de notification ; E2 proprement dit reste « non rencontré »).
- Réponse du porteur : **Option A — « Approuver le plan tel qu'il est dans la PR [PLAN] »**, donnée vers 11:12 (heure de Paris, « Répondu à l'instant par henribesnard » dans l'historique des escalades), après vérification de sa part. Décision consignée : decisions/2026-12-26-approuvez-vous-le-plan-propose-dans-la-pr-plan-13.md. **Sans commentaire** → E4 non éprouvée par cette réponse. Attendu annoncé par le porteur pour E1 : sessions 12 et 14 en parallèle, 16 attendant les deux (fichiers partagés).

### Q-B2 (26/12, ouverte à 11:48 heure de Paris) — Incident technique, session 15 (E10/E2) — RÉPONDUE (Option A + commentaire)

- Question exacte : « tests/test_bookings_create.py::test_note_never_appears_in_logs (ligne 642, session 07) exige que le message d'une exception interne ('panne simulée') figure dans le journal, ce que le retour 9 interdit. Autorisez-vous la session 15 à modifier ce fichier pour adapter cette seule assertion ? »
- Options : A. Autoriser ces fichiers pour cette session (tests/test_bookings_create.py) — Cadence élargit le périmètre de cette seule session puis la relance ; proposition de l'agent : remplacer la ligne 642 par « absence du message + présence du type RuntimeError », CI redevient verte, reste du test inchangé, contrôles et recette vérifient ; B. Renoncer au retour 9 pour les messages d'exception (journal garderait des valeurs saisies) ; C. Laisser la session bloquée (reprise plus tard depuis sa fiche, ne relance rien) ; champ précision libre (transmis tel quel à l'agent).
- Contexte : session 15 « Journal d'erreur interne sans valeur saisie », 1 passe lancée, bloquée ~11:47 ; « les autres sessions continuent ». Recommandation de l'agent : autoriser.
- Recommandation de l'assistant testeur : **A (autoriser)** — conflit réel entre un test livré en session 07 (ancien comportement) et le retour 9 ; la modification proposée est minimale et vérifiable ; B contredit le retour 9 du porteur ; C laisse la CI rouge et le retour 9 non livré (mais permettrait d'éprouver E5 si le porteur le choisit).
- Notification E2 : courriel daté 11:48 (même minute que l'ouverture), lien correct, écran « prévenu par courriel ».
- Réponse du porteur : **Option A + commentaire** (donné vers 12:12, heure de Paris) : « Adapte seulement cette assertion : vérifie que le message « panne simulée » est absent du journal, et que le type RuntimeError et l'identifiant de corrélation y figurent. Mets à jour le commentaire au-dessus. Garde toutes les vérifications sur la note, et ne supprime aucun test. » Décision consignée : decisions/2026-12-26-tests-test-bookings-create-py-test-note-never-appears-in.md. Perimeter de la session 15 élargi par Cadence, session repassée « Prête ». E4 : commentaire visible ✓, application du contenu à vérifier en fin de passe/recette. Consigne supplémentaire du porteur : surveiller le conflit possible sur docs/API.md entre les branches des sessions 15 et 16 (fusion de la seconde) ; E5 à proposer à la prochaine question.

### Q-B3 (26/12, ouverte à 12:13 heure de Paris) — Budget, seuil 80 % claude-abonnement — RÉPONDUE (option A, limite à 65,00 $)

- Question exacte : « 80 % du quota en dollars de l'abonnement « claude-abonnement » (1 semaine glissante) atteint : que faire ? » — Consommé : 40,94 $ sur 50,00 $ (81,9 %). « Rien n'est bloqué pour l'instant : les passes continuent jusqu'à 100 %. »
- Options : A. Relever la limite (50,00 $ aujourd'hui) ; B. Attendre que la fenêtre glissante libère du quota ; C. Basculer sur un autre accès (mistral-studio, mistral-vibe), automatique dès qu'un de ses modèles convient ; D. Ne rien changer pour l'instant (recommandée par l'agent, pré-cochée). Champ précision libre (« ne change aucune limite »).
- Analyse chiffrée (assistant testeur) : passes de dév. ~2,3–3,5 $ chacune ; ~5 passes de dév. restantes (13, 15, 17, 18, 19) ≈ 12–15 $ → dépassement probable du plafond de 50 $ avant la fin de l'itération ; la fenêtre glissante de 7 j ne libère rien avant ~31/12 (projet créé le 24/12) ; option C peu utile pour les dév. de complexité 2 (mistral-large-4-0 « niveau 1 < 2 »).
- Recommandation de l'assistant testeur : **A (relever modérément, ex. 60 $)** si le porteur veut que la livraison 2 se termine aujourd'hui sans interruption ; sinon D en acceptant un arrêt probable à 100 % avec reprise quand le quota se libère. Décision budgétaire réservée au porteur.
- Point 2 de contrôle : l'option A n'affiche que l'ancienne limite (50,00 $) dans son libellé — à vérifier si la nouvelle limite est proposée à la saisie. Observation : option D pré-cochée.
- Notification : courriel daté 12:13 (même minute), écran « prévenu par courriel ».
- Réponse du porteur : **Option A — limite relevée à 65,00 $** (vers 12:25, heure de Paris) : « nouvelle limite : 65,00 $ (au lieu de 50,00 $) », décision consignée decisions/2026-12-26-80-du-quota-en-dollars-de-l-abonnement-claude-abonnement-1.md. Vérifié à l'écran : budget « 40,94 $ sur 65,00 $ », « Arrêt à 100 % (65,00 $) », activité « Limite relevée… 50,00 $ → 65,00 $ » + « Budget revenu sous le seuil ». **Point 2 de contrôle satisfait** : ancienne limite affichée dans l'option, nouvelle saisie à la réponse, les deux consignées.

## Situations E1–E13

| N° | Situation | Résultat | Preuve |
|----|-----------|----------|--------|
| E1 | Deux sessions en même temps | **réussi** — 12 et 14 en dév. en parallèle (~11:12→~11:25/27, claude-opus-5-5), recettes en parallèle (mistral-large-4-0) ; 12 fusionnée ~11:35, 14 fusionnée ~11:41, **16 démarrée ~11:48, après les deux fusions** (chronologie reconstituée depuis le Journal). Conforme à l'attente du porteur ; verrou fichiers respecté | Journal (journal.md, round ~12:06) ; fiches /sessions/12, /14, /16 ; graphe /plan |
| E2 | Question bloquante | **réussi (en attendant la réponse du porteur)** — session 15 bloquée ~11:47, escalade ouverte à 11:48, courriel daté 11:48 (même minute, < 1 min), lien correct, écran « Vous avez été prévenu par courriel il y a 18 minutes » | courriel Mailpit (Date: Sat, 26 Dec 2026, 11:48 am) ; /escalades/01a2b1f7-0a69-7006-9c8f-4aa144e380d4 |
| E3 | Récapitulatif quotidien | **non rencontré avant l'arrêt** — le récapitulatif de 08:00 n'est pas arrivé avant la livraison 2 | — |
| E4 | Réponse par option avec commentaire | **réussi côté Cadence** — Q-B2 répondue « Option A » + commentaire ; commentaire visible en entier dans l'historique ; périmètre élargi (« session.perimetre_elargi »), session relancée : passe 2 (mistral-large-4-0, 6 min, 817 043 jetons) puis recette (claude-sonnet-5-5, 2 min, 0,26 $) « **Validée avec réserves** », session fusionnée (PR #16). **Limite** : l'application exacte du contenu dans le code (assertion RuntimeError + identifiant de corrélation, etc.) n'est vérifiable que sur GitHub (hors périmètre) — signalé au porteur | historique /escalades ; fiche /sessions/15 ; Journal |
| E5 | « Laisser la session bloquée » puis reprise | **non rencontré avant l'arrêt** — aucune question bloquante avec cette option | — |
| E6 | Pause puis reprise du projet | **pilotage conforme ; intégrité des sessions confirmée** — pause exécutée avec accord ; recette de 18 allée au bout pendant la pause (« Recette validée », 26 min, 7 006 753 jetons), 19 restée « Planifiée ». Reprise autorisée le 27/12 à 22:53:47 : chronologie « Projet repris » → 18 « À fusionner → Fusionnée » → PR #20 fusionnée → 19 « Planifiée → Prête → En développement » → passe lancée. Fiche 18 : toujours deux passes, coût inchangé, **aucune nouvelle recette**. Sessions « 19 sur 19 » : 01–18 fusionnées, 19 en développement. Mailpit : boîte de test non persistante expliquée par le porteur, pas un défaut ; référence 0 courriel | Journal du 27/12 ~22:53–22:55 ; fiches /sessions/18 et /sessions/19 ; /sessions ; Mailpit :8025 |
| E7 | Arrêt du worker | déjà réussi (mission précédente) — non refait | — |
| E8 | Accès arrêté à son seuil | déjà réussi (mission précédente) — non refait | — |
| E9 | Modèle exclu puis rétabli | **non rencontré avant l'arrêt** — proposition non faite ; à traiter seulement si le porteur demande une nouvelle session | — |
| E10 | Fichier hors périmètre | **réussi** — option « Autoriser ces fichiers » choisie par le porteur : périmètre de la seule session 15 élargi (« session.perimetre_elargi »), session relancée, passe de correction puis recette passées, session fusionnée (PR #16) | activité Vue d'ensemble ; fiche /sessions/15 |
| E11 | Jalon humain | **non rencontré** — le plan n'a aucun jalon | Plan v2 : aucun jalon humain ; aucun essai à proposer |
| E12 | Plan des changements | **réussi (niveau titres)** — plan v2 : 8 sessions ajoutées (12–19), chaque retour couvert (1+7→12, 6→13, 2+3+8→14, 9→15, 4→16, 5→17, 10→18, +19 traçabilité/doc), aucune session superflue, 0 modifiée/abandonnée, 01–11 conservées. Détail des sessions non vérifiable (PR GitHub hors périmètre) | /plan/approbation (round ~11:01) |
| E13 | Expiration de la connexion | **partiellement réussi — annonce avant non satisfaite lors de l'expiration de 12:30 (CB-7), mais nouvelle annonce observée à 23:21:48** — expiration survenue naturellement ~12:30 ; page second facteur (code 6 chiffres, non lu/non saisi par l'assistant) ; porteur : « je n'ai vu aucune annonce à l'écran avant l'expiration » ; reconnexion : porteur note tel quel « j'ai retrouvé (le même écran / un autre écran) » (formulation indécise) — observation de l'assistant : atterrissage sur /escalades après reconnexion (retour au même endroit via le paramètre `suite`), à trancher par le porteur | URL /connexion/second-facteur?suite=%2Fescalades ; réponse du porteur consignée dans journal.md (section E13) ; /livraison à 23:21:48 : « Sans action de votre part, vous serez déconnecté dans 2 min. » ; expiration/reconnexion non suivies après l'arrêt |

## Points à contrôler pendant le travail

1. Sessions suivantes tenant compte des précédentes (RP-20) : à suivre.
2. Limite atteinte : question avec ancienne et nouvelle limite : **satisfait** (Q-B3, 12:13) — ancienne limite (50,00 $) affichée dans l'option A, nouvelle limite (65,00 $) saisie par le porteur et consignée avec les deux valeurs ; affichage mis à jour partout (Vue d'ensemble, arrêt à 100 % = 65,00 $).
3. Assistant expliquant question ouverte et session en attente : à suivre (questions fréquentes uniquement).
4. Aucun écran ne dit « en cours » quand rien ne travaille : à suivre.
5. Livraison 2 : **présence vérifiée à 23:21:30** — « Livré, version à choisir », champ **v0.2.0** non tagué, code **7afb7f4**, guide **T1–T10**, onglet **Retours (0)** « Aucun retour pour l'instant ». Le Rapport annonce docs/TRACABILITE.md avec R-01 à R-10 et des tests, tout en listant des réserves/limites encore ouvertes. **Livraison 1 · v0.1.0**, commit **986ef48**, reste indiquée dans « Livraisons précédentes ».

## Reprise et consignes de suivi (27/12/2026, ~22:53, heure de Paris)

- Reprise autorisée et effectuée à 22:53:47. Vérifications réussies : 18 fusionnée **sans nouvelle recette**, puis 19 démarrée ; les 19 sessions sont présentes avec leurs états et leurs titres.
- Suivre la session 19 puis la livraison 2 ; à l'arrivée de la livraison 2, arrêter et prévenir le porteur.
- Proposer E3, E5 et E9 au moment opportun, avec l'accord du porteur avant chaque action. E11 est **non rencontré** : le plan n'a aucun jalon.
- CB-1 à CB-6 sont déjà consignés : ne relever que les constats nouveaux. Mailpit est une boîte de test non persistante, expliquée par le porteur : **pas un défaut**, référence **0 courriel**, seuls les prochains arrivages sont à vérifier.

## Défauts (avec étapes pour reproduire)

- **CB-1** (faible) : liste Escalades — texte concaténé erroné « Sessions ajoutées : 12, 13, 14, 15, 16, 17, 18, 19, Sessions modifiées : aucune et 3 autres ». Repro : ouvrir /escalades avec une escalade de validation de plan en attente ; comparer avec l'écran de réponse qui détaille proprement.
- **CB-2** (faible) : courriel et escalade invitent à relire « le plan à l'écran Plan », or /plan n'affiche que le plan en vigueur (11 sessions) ; le plan proposé n'est lisible que sur /plan/approbation ou dans la PR. Repro : ouvrir /plan pendant qu'un plan v2 est proposé.
- **CB-3** (moyenne) : la fiche d'une session « Prête » qui attend en réalité des fichiers occupés (ex. session 16 attendant 12/14) n'affiche pas ce motif : « Dépendances — Aucune » + « démarrera dès qu'un créneau d'agent se libérera ». Repro : ouvrir /sessions/16 pendant que 12 et 14 sont en développement.
- **CB-4** (faible, à vérifier) : l'interrupteur « Mettre le projet en pause » de l'en-tête paraît coché alors que le projet tourne. Repro : observer le switch sur n'importe quel écran pendant des passes en cours.
- **CB-5** (moyenne) : le motif d'une recette refusée n'est affiché nulle part dans Cadence — fiche : seulement « Recette refusée » + « 1 recette refusée sur 3 autorisées » ; Journal : « En recette → À corriger ». Le détail n'existe que dans le rapport de recette sur GitHub. Repro : session 16, première recette refusée (~12:10) ; ouvrir /sessions/16 et le Journal.
- **CB-6** (faible/moyenne) : pendant la pause, la fusion d'une session « À fusionner » est retenue sans que le motif soit affiché — fiche 18 : seulement « À fusionner » ; Journal : événement brut « Événement « fusion.retenue » (session 18) » (famille C21) ; seul le bloc « Passes en cours » de la Vue d'ensemble mentionne la pause. Repro : mettre le projet en pause, laisser une recette se terminer, ouvrir /sessions/18 et le Journal.
- **CB-7** (moyenne, confirmé par le porteur) : aucune annonce à l'écran avant l'expiration de la session (~12:30) — l'utilisateur est déconnecté sans avertissement préalable. Repro : laisser la session expirer pendant une surveillance ; observer l'absence de bandeau/courriel avant la redirection vers /connexion/second-facteur.
- **CB-8 candidat (à vérifier, non confirmé)** : 27/12 23:20–23:21, Vue d'ensemble puis /livraison, **largeur non relevée** — « En vérification finale » avec « Passes en cours (0) » alors que le Journal indique une passe lancée il y a 5 min ; /livraison restait « Vérification finale en cours » à 23:21:17 après « Passe terminée », avant « Livré, version à choisir » à 23:21:30. Repro : observer ces écrans pendant une vérification finale ; cause possible de délai de mise à jour, aucun défaut avéré.

## Améliorations classées

1. **Afficher le motif de chaque attente** (CB-3, CB-5, CB-6 — moyenne) : une session « Prête » qui attend des fichiers occupés, une recette refusée, une fusion retenue pendant la pause — dans les trois cas l'écran ne dit pas pourquoi. Ajouter le motif sur la fiche de session et dans le Journal en texte clair (pas seulement l'identifiant d'événement brut).
2. **Traduire les événements techniques du Journal** (famille C21, faible) : « notification.envoyee », « session.perimetre_elargi », « fusion.retenue » sont affichés bruts.
3. **Corriger les textes concaténés et les pointeurs d'écran** (CB-1, CB-2 — faible) : liste Escalades (« …et 3 autres ») et invitation à relire « le plan à l'écran Plan » alors qu'il faut /plan/approbation.
4. **Clarifier l'interrupteur de pause** (CB-4 — faible) : libellé = action disponible, case cochée = projet actif ; déroutant. Envisager un libellé d'état (« Projet en cours » / « Projet en pause ») plutôt qu'une action.
5. **Supprimer les changements d'état no-op du Journal** (famille C22, faible) : « En recette → En recette » récurrents.
6. **Option pré-cochée dans les formulaires d'escalade** (observation Q-B3, faible) : la recommandation de l'agent (option D) est pré-cochée — risque d'ancrage pour le décideur ; préférer aucun choix par défaut.

## Ce qui n'a pas été vérifié

- **GitHub (hors périmètre, règle 1)** : contenu des PR (#13 à #20), rapports de passe/recette, branches, code livré — dont l'application exacte du commentaire Q-B2 (assertion RuntimeError + identifiant de corrélation, E4) et le motif détaillé de la recette refusée de 16 (CB-5).
- **E13** : l'expiration de 12:30 sans annonce avait été confirmée par le porteur (CB-7). Une nouvelle annonce a ensuite été observée sur /livraison à 23:21:48 : « Sans action de votre part, vous serez déconnecté dans 2 min. » L'expiration et la reconnexion qui ont suivi n'ont pas été suivies, la surveillance étant arrêtée à la livraison 2. Volet « retour au même endroit » de la reconnexion précédente : formulation du porteur restée indécise, à trancher si nécessaire.
- **Raison des attentes « Prête » prolongées** (15 et 17 avec un créneau libre) : verrou fichiers plausible mais non affiché ni vérifiable à l'écran.
- **Situations non rencontrées avant l'arrêt** : E3 (récapitulatif quotidien), E5 (laisser bloquée puis reprise), E9 (modèle exclu puis rétabli, proposition non faite) ; E11 est **non rencontré** car le plan n'a aucun jalon. E6 : reprise et séquence 18/19 vérifiées, intégrité des sessions confirmée ; Mailpit est une boîte de test non persistante (pas un défaut), référence 0 courriel.
- **Livraison 2** : arrivée et point 5 vérifiés à 23:21:30 (v0.2.0 proposée, guide T1–T10, Retours (0), réserves listées, livraison 1 v0.1.0 toujours indiquée). Reste au porteur : choisir/taguer la version, exécuter le guide et décider de la validation. CB-8 candidat (transitions de la vérification finale) reste à vérifier.
- Fiabilité de la boucle de surveillance : des tirs cron manqués (~35–40 min d'écart observés deux fois) ; chronologie reconstituée via le Journal.

## Round de suivi — 27/12/2026 ~22:58 (heure de Paris)

- Vue d'ensemble : projet correct, « Projet en cours », une passe de développement de la session 19 avec mistral-large-4-0, aucune décision en attente.
- Sessions : « 19 sur 19 » ; 18 « Fusionnée », 19 « En développement » ; 18 sessions fusionnées au total.
- Escalades : « En attente 0 ». Mailpit : « 0 of 0 », conforme à la référence de **0 courriel** ; aucun nouvel arrivage à ce round, et ce n'est pas un défaut.

## Round de suivi — 27/12/2026 ~23:00 (heure de Paris)

- Session 19 : « En développement », passe 1 avec mistral-large-4-0, début « il y a 7 minutes » ; une passe en cours, aucune décision en attente.
- Sessions : « 19 sur 19 » ; 18 « Fusionnée », 19 « En développement », aucun changement d'état depuis 22:58.
- Escalades : « En attente 0 ». Mailpit : « 0 of 0 », aucun nouvel arrivage depuis la référence de 0 courriel.
- E3 non rencontré à ce round ; E5 non applicable sans question bloquante ; E9 non proposé à ce round.

## Round de suivi — 27/12/2026 ~23:05–23:06 (heure de Paris)

- Session 19 : développement passe 1 terminé (« PR prête », 9 min, 3 193 786 jetons avec mistral-large-4-0), puis recette passe 2 avec claude-opus-5-5 « En cours » depuis 2 min, consommation « À mesurer ».
- Vue d'ensemble : 18 sessions fusionnées sur 19, session 19 « En recette », une passe en cours, aucune décision en attente.
- Sessions : « 19 sur 19 » ; 18 « Fusionnée », 19 « En recette ». Escalades : « En attente 0 ». Mailpit : « 0 of 0 », aucun nouvel arrivage.
- E3 non rencontré ; E5 non applicable sans question bloquante ; E9 non proposé à ce round. Aucun nouveau constat CB.

## Round de suivi — 27/12/2026 ~23:10 (heure de Paris)

- Session 19 : recette passe 2 avec claude-opus-5-5 toujours « En cours », début « il y a 8 minutes », « Depuis 7 min », consommation « À mesurer » ; développement passe 1 inchangé (9 min, 3 193 786 jetons).
- Sessions : « 19 sur 19 » ; 18 « Fusionnée », 19 « En recette ». Escalades : « En attente 0 ». Mailpit : « 0 of 0 », aucun nouvel arrivage.
- E3 non rencontré ; E5 non applicable sans question bloquante ; E9 non proposé à ce round. Aucun nouveau constat CB.

## Round de suivi — 27/12/2026 ~23:15–23:16 (heure de Paris)

- Recette de 19 : **« Validée avec réserves »**, 7 min, 1,61 $ indicatifs avec claude-opus-5-5 ; développement passe 1 : 9 min, 3 193 786 jetons avec mistral-large-4-0.
- Fusion confirmée à 23:16 : **19 sessions sur 19 fusionnées**, session 19 PR **#21**, coût cumulé 3 193 786 jetons + 1,61 $ indicatifs.
- **Livraison 2 démarrée** : « Vérification finale en cours », guide de test en écriture par un agent ; « Livraison 1 · v0.1.0 » toujours indiquée dans les livraisons précédentes.
- Escalades : « En attente 0 ». Mailpit : « 0 of 0 », aucun nouvel arrivage. E3/E5/E9 non proposés à ce round. Aucun nouveau constat CB.

## Clôture à la livraison 2 — 27/12/2026 ~23:21–23:22 (heure de Paris)

- Vérification finale avec claude-sonnet-5-5 : **4 min**, **0,40 $ indicatifs**, « Recette validée » dans le Rapport.
- Livraison 2 prête : « Livré, version à choisir », **v0.2.0** proposée mais non taguée, code **7afb7f4**, guide **T1–T10**, **Retours (0)** « Aucun retour pour l'instant ».
- Rapport : 19 sessions livrées, traçabilité R-01 à R-10 annoncée avec des tests, réserves et limites encore listées. **Livraison 1 · v0.1.0**, commit **986ef48**, toujours indiquée.
- **CB-8 candidat** : transitions « En vérification finale » / « Passes en cours (0) » puis mise à jour à « Livré, version à choisir », à vérifier ; aucun défaut confirmé.
- Annonce observée à 23:21:48 : « Sans action de votre part, vous serez déconnecté dans 2 min. » Expiration/reconnexion non suivies après l'arrêt.
- Surveillance cron **annulée** ; aucune pose de tag ni validation par l'assistant. E3/E5/E9 non rencontrés avant l'arrêt ; E11 **non rencontré**.

## Verdict proposé

**VALIDÉE AVEC RÉSERVES** (proposition de l'assistant testeur — la décision appartient au porteur, à la livraison 2).

- Points solides : le porteur décide de tout (3 questions, 3 réponses consignées) ; les dépendances et verrous fichiers sont respectés (E1, aucun conflit docs/API.md) ; les notifications courriel partent dans la minute (E2) ; le périmètre s'élargit proprement sur autorisation (E10) ; la pause laisse finir la passe en cours, retient la fusion et garde les sessions planifiées à l'arrêt (E6, volet pause) ; retour au même endroit après reconnexion (E13) ; session 19 fusionnée (PR #21) et livraison 2 prête pour l'essai.
- Réserves : motifs d'attente/refus/fusion non affichés (CB-3, CB-5, CB-6) ; E13 : annonce avant non satisfaite à 12:30, mais nouvelle annonce observée à 23:21:48, expiration/reconnexion non suivies ; situations non rencontrées avant l'arrêt (E3, E5, E9) ; E6 : séquence de reprise 18/19 conforme ; livraison 2 prête, mais tag, guide et validation appartiennent au porteur ; CB-8 candidat à vérifier ; Mailpit est une boîte de test non persistante (pas un défaut) ; E11 non rencontré car le plan n'a aucun jalon ; vérifications GitHub hors périmètre.
