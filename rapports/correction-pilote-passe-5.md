# Rapport de fin de session — [Correction transverse] Pilote réel, passe 5

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilote-passe-5.md` |
| Type | Développement (correction transverse) |
| Date | 2026-12-22 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/correction-pilote-passe-5` |
| Commit de départ | `148f649` (`main`) ; `main` refusionnée ensuite (PR #33 et livrable 9) |
| Dernier commit | dernier commit de #40 |
| PR | #40 |
| Durée approximative | plusieurs heures |

## État à la fin de la session

Terminé et prêt pour la recette. Les neuf points de la session sont corrigés. Un seul élément est reporté : la montée du niveau de recette par les résultats réels, faute de mesure fiable (voir D-P5-4).

## Ce qui a été fait

| Réf. | Correction | Tests principaux |
| --- | --- | --- |
| D-P5-4 | L'escalade « Aucun modèle disponible » propose aussi d'accepter un niveau inférieur **pour tout le projet**. L'accord est enregistré sur le projet, vaut pour les sessions suivantes et débloque celles que la même question arrêtait. Réglages le montre et le révoque. Aucun abaissement automatique. ADR 0018 § 12. | `test_decisions_du_porteur.py` : `test_une_seule_decision_pour_un_projet_de_cinq_sessions`, `test_accord_revoque_la_question_revient`, `test_modeles_suffisants_aucune_decision_ni_abaissement` |
| D-P5-1 | « Laisser la session bloquée » la laisse bloquée. Le porteur la reprend quand il veut depuis sa fiche. Textes d'options corrigés quand ils promettaient plus que l'effet réel (tableau plus bas). ADR 0018 § 13. | `test_session_laissee_bloquee_puis_reprise_par_le_porteur`, `test_reprendre_une_session_laissee_bloquee` |
| I12 | Session de l'interface prolongée par l'activité de la personne, jamais par les lectures automatiques de la page. Fin après 30 min d'inactivité, et 12 h au plus après la connexion. Annonce 2 min avant l'inactivité, 10 min avant la durée maximale. ADR 0014 § 9. | `test_activite_prolonge_la_session_jusqu_a_sa_duree_maximale`, `test_lectures_automatiques_ne_prolongent_pas_la_session`, trois essais Playwright |
| D-P5-5 | La consigne donne la commande exacte pour ouvrir la PR avec `curl` et `python3`, présents dans chaque image, pour vérifier son accès et pour ne pas recréer une PR déjà ouverte. | `test_ouverture_de_la_pr_avec_les_outils_de_l_image`, `test_outils_cites_par_la_consigne_presents_dans_les_images_d_agent` |
| D-P5-2 | Vibe publie un coût de 0 quand il ne connaît pas le prix du modèle (vérifié dans le code de la CLI 3.2.3). On compte alors ses jetons, que la CLI publie. Sans jetons non plus : « non mesurée », jamais 0. ADR 0017 § 5. | `test_vibe_cout_inconnu_consommation_en_jetons`, `test_vibe_consommation_non_mesuree_jamais_zero` |
| D-P5-3 | Le commentaire « non vérifié » ne répète plus ce que la PR liste déjà à l'identique. Un élément reformulé est toujours publié : RG-10 reste entière. | `test_non_verifies_deja_listes_a_l_identique_non_repetes`, `test_non_verifies_reformules_ou_manquants_publies` |
| D-P5-6 | Procédure de reprise fondée sur l'état lu : `docs/DEVELOPPEMENT.md`, « Reprendre un projet en attente ». | commandes essayées une à une (documentation) |
| R2 de #39 | La consigne de recette ne liste plus de fichier modifiable autre que le rapport. | `test_la_recette_ne_liste_aucun_fichier_modifiable` |
| R3 de #39, I13 | Écran Sessions : modèle du développement et modèle de la recette, sans colonne coupée à 1 280 px. | Vitest « distingue le modèle du développement et celui de la recette », essai Playwright à 1 280 px |
| R4 de #39 | `uv` 0.13.13 dans l'image Vibe. | `test_image_d_agent_lance_un_projet_python`, sur les deux images |
| I14 | Montants toujours à deux décimales (« 0,50 $ »). | Vitest « écrit toujours deux décimales » |
| R3 de S-26 (point 9, bloquant 4 bis) | Le développeur déclare ses `risques`. Avec ses « non vérifié », ils sont transmis numérotés à la recette, qui les éprouve un par un. Des essais hors checklist sont exigés, perte de données d'abord. Un verdict favorable sans aucun essai est refait, avec son motif. ADR 0010 § 7. | `test_recette_sans_essai_hors_checklist_refaite`, `test_texte_d_un_essai_jamais_compare`, `test_la_recette_eprouve_les_risques_du_developpeur` |

### Choix du point 9 à connaître

- **Aucun texte n'est comparé** (piège de D-P4-2). L'agent réaliste des tests dit son essai avec ses mots, sans citer de code de risque : sa recette est acceptée. Le risque non cité est seulement signalé au Journal (`risques_non_eprouves`).
- **Un refus sans essai reste un refus.** Il a déjà trouvé un défaut bloquant ; le rejeter ferait perdre ce défaut. La recette suivante devra mener les essais.
- **Le code voit qu'un essai est déclaré, pas qu'il a été mené.** Un recetteur de mauvaise foi peut en inventer un.
- **P1 n'était déclaré nulle part** par le développeur : c'est la consigne d'essais hors checklist qui le vise (« destination qui est déjà un fichier de données »), et « exécutions simultanées » vise P2.

### Reprise des workflows en attente

Les changements de décision passent par `workflow.patched`. Huit historiques ont été produits par le code de `main` d'avant la PR (`tests/donnees/historiques/passe_5/`) : session reprise malgré la réponse, session bloquée, session fusionnée, recette, escalades, projet. Ils se rejouent sans écart, comme ceux de la passe 4. **Contre-épreuve** du point 9 : sans `workflow.patched`, le rejeu de la session fusionnée échoue.

## Options de toutes les escalades

Relevé fait dans le code qui écrit chaque escalade et dans celui qui traite la réponse. « Reprise » : la session repart, avec la réponse du porteur dans la consigne de l'agent (RG-11).

| Escalade | Option | Effet réel | État |
| --- | --- | --- | --- |
| Aucun modèle disponible | « [remède], puis reprendre » (relever le budget, ajouter une clé, réintégrer un modèle, rattacher les modèles) | Reprise et nouveau choix de modèle. Le remède est à faire par le porteur ; sinon la question revient | conforme |
| | « Accepter un modèle de niveau inférieur pour cette session » | Vaut pour toute la session | conforme |
| | « … pour tout le projet » | Vaut pour toutes les sessions, révocable dans Réglages | **ajoutée** (D-P5-4) |
| | « Laisser la session bloquée » | Reste bloquée, à reprendre depuis sa fiche | **corrigée** (D-P5-1) |
| Sécurité | « Secret réel : le révoquer…, puis reprendre » ; « Dépendance vulnérable : …, puis reprendre » ; « Faux positif vérifié : reprendre la session » | Reprise. La révocation est faite par le porteur | conforme |
| Trois recettes refusées (RG-05), passes en échec (RG-06), changement de spécification, agent bloqué sans question | Réponse libre | Reprise avec la réponse | conforme |
| Question posée par un agent | Options écrites par l'agent | Reprise. La réponse est transmise à l'agent ; Cadence n'exécute rien | **texte ajouté** : l'escalade le dit |
| Attente de fusion | Aucune | Information seule | conforme |
| Planification en échec | « Relancer la passe du planificateur » ; « Abandonner cette planification (aucun plan n'est proposé) » | Nouvelle passe ; fin sans plan | conforme |
| Plan non conforme | « Relancer le planificateur avec la liste des erreurs à corriger » ; « Abandonner cette version du plan… » | Nouvelle passe avec les erreurs ; version abandonnée | conforme |
| Approbation du plan | « Approuver le plan tel qu'il est dans la PR [PLAN] » ; « Je modifie la PR [PLAN] moi-même, puis je l'approuve… » ; « Rejeter ce plan : le plan en vigueur reste… » | Approbation ; attente de l'approbation ; rejet | conforme |
| Questions bloquantes sur la spécification | Options de la critique, ou réponse libre | Réponse transmise à la passe de plan | conforme |
| Budget (information) | « Relever la limite (…) » | À faire dans Réglages ; répondre ne change pas la limite | **texte corrigé** |
| | « Attendre la reprise de l'abonnement / la période suivante / que la fenêtre glissante libère du quota » | Reprise automatique | conforme |
| | « Basculer sur un autre accès (…) » | Automatique dès qu'un de ses modèles convient ; répondre ne la déclenche pas | **texte corrigé** |
| | « Ne rien changer… » | Rien | conforme |

## Critères d'acceptation

| Critère (checklist de recette) | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| 1. Une décision pour 5 sessions, révocable, sans abaissement automatique | ✅ | tests d'intégration du pilotage, essai Playwright « D-P5-4 » |
| 2. Chaque option fait ce que dit son texte | ✅ | tableau ci-dessus ; tests pour les options corrigées ou ajoutées, lecture du code pour les autres |
| 3. I12 | ✅ | tests de l'API et trois essais Playwright |
| 4. Autres défauts | ✅ | tableau des corrections |
| 4 bis. Risques et essais hors checklist | ✅ | tests cités plus haut |
| 5. RG-02 et RG-10 entières | ✅ | l'accord ne lève que les conditions de niveau ; tests RG-02 et RG-10 inchangés et verts |
| 6. Rejeu d'historiques d'avant la PR | ✅ | `test_rejeu_historiques.py` |
| 7. Suite, bout en bout, CI | ✅ | CI de #40 |
| 8. Interface à 1 280 px et sur mobile | ✅ | captures claires et sombres en commentaire de #40 ; axe-core sans violation |

## Écarts par rapport au prompt de session

- **Montée du niveau de recette retirée**, au lieu d'être rendue fiable. Le niveau montait quand 80 % des recettes rendaient « validée » : un recetteur qui valide tout progressait. Les cinq recettes de Vibe auraient compté comme cinq réussites. Le niveau de recette ne monte plus que par l'évaluation sur les sessions de référence. Une mesure fiable demande de confronter les verdicts à des défauts connus ; elle est **reportée**.
- **Champs `risques` et `essais`** ajoutés au compte rendu : ils ne figurent pas dans `spec` § 3.5 (ADR 0010 § 7).
- **Sessions de référence** : une recette favorable sans essai y est aussi comptée en échec, pour évaluer un recetteur sur la même exigence qu'en passe réelle.
- **Tests existants dont l'attente a changé**, parce que le comportement voulu a changé : textes des options de budget, numéro de la dernière migration. Aucun test n'est supprimé ni ignoré.

## Non vérifié / hypothèses

- Comportement de Claude Code et de Vibe réels avec la nouvelle consigne (essais réellement menés, codes de risques cités). À observer à la prochaine passe du pilote.
- Consommation en jetons d'une vraie passe Vibe sur abonnement : le champ est vérifié dans le code de la CLI 3.2.3, pas sur un appel réel.
- Valeurs exactes recommandées par l'OWASP pour les sessions : lues par résumé seulement. Les durées retenues s'appuient sur le NIST SP 800-63B, lu à la source.

## Problèmes rencontrés

- Exécutés en même temps que d'autres suites, deux tests de l'API (`test_transition_recue_en_moins_d_une_seconde`, `test_journal_filtre_et_pagine`) ont échoué une fois en local. Relancés seuls, ils passent trois fois sur trois. Le premier mesure un délai d'une seconde, donc dépend de la charge. La cause exacte du second n'a pas été établie.

### Limites connues

- Les passes Vibe déjà enregistrées à 0 restent affichées « 0,00 $ » : leur consommation n'a pas été gardée.
- Un quota Vibe déclaré en `usd_cli` ne compte plus ces passes : le déclarer en `jetons`.
- Une réponse du porteur qui croise l'annulation automatique de la même escalade peut se perdre. Ce cas existait déjà ; il n'est pas corrigé.
- Un recetteur exigeant peut perdre un niveau quand moins de 40 % de ses recettes valident. Règle existante, gardée parce qu'elle ne fait que durcir le choix.

## Suites proposées

1. Évaluer les recetteurs sur des défauts connus, dont P1 et P2 de S-26 ; rétablir ensuite la montée du niveau de recette, et revoir la règle de baisse.
2. Traiter la réponse qui croise une annulation d'escalade.
3. Ajouter `uv` à l'image `passe-openhands`.
4. Écrire « requêtes » avec son accent dans les textes d'escalade de budget.

## Prochaine étape

Recette de #40 dans une nouvelle session `CLOUD`. Avant de reprendre un projet sur le poste du porteur après la fusion : suivre « Reprendre un projet en attente » (`docs/DEVELOPPEMENT.md`), lancer `make migrer` (migration `0011`), reconstruire les images de passe et déclarer le quota Vibe en `jetons`.

Phrase de lancement de la recette :

> Récupère la branche de la PR #40 (`git fetch origin && git checkout session/correction-pilote-passe-5 && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-pilote-passe-5.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/correction-pilote-passe-5.recette.md`, et fusionne la PR si tu la valides.
