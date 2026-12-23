# Rapport de fin de session — Correction transverse « essai de livraison »

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-essai-livraison.md` |
| Type | Correction transverse, passe 1 |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Branche | `session/correction-essai-livraison` |
| Commit de départ | `87ed176` |
| Dernier commit | tête de la PR #44 |
| PR | #44 |

## État à la fin de la session

Développement terminé, prêt pour la recette. Un projet va de la spécification à la clôture sans rien faire hors de Cadence, en simulation et avec de vrais courriels de test ; aucun agent réel n'a été lancé dans cette session.

## Défauts de l'essai sur le poste

| Réf. | État | Ce qui change | Test |
| --- | --- | --- | --- |
| DP-12 | corrigé | L'agent nomme les fichiers ; « Autoriser ces fichiers pour cette session » est exécuté par Cadence, pour cette seule session. Chemins protégés jamais proposés, RG-08 inchangée, options impraticables écartées. Le plan doit déclarer les tests existants à adapter. La reprise intègre d'abord `main` (ADR 0023) | `test_perimetre.py`, `test_session_bloquee_par_ses_zones_puis_autorisee` (cas 08 et 09), `test_sans_l_option_choisie_rien_n_est_elargi`, `test_un_test_d_un_fichier_autorise_ne_disparait_pas` |
| DP-7 | corrigé | Un récapitulatif qui s'arrête envoie d'abord son lot | `test_recapitulatif_arrete_avec_son_lot_l_envoie`, `test_sans_recapitulatif_l_escalade_part_seule` |
| DP-8 | corrigé | Envoi immédiat de tout ce qui arrête le travail ; regroupement en 10 s | `test_les_escalades_qui_suspendent_sont_immediates_les_autres_regroupees`, `test_questions_ouvertes_ensemble_un_seul_courriel`, `test_question_repondue_dans_la_fenetre_aucun_courriel`, `test_panne_du_serveur_de_courriel_dite_puis_rattrapee` |
| DP-6 | corrigé | Tous les gabarits qui publient reçoivent la consigne GitHub. Un plan poussé sans PR : l'Orchestrateur l'ouvre, sans nouvelle passe | `test_toute_passe_qui_publie_sait_joindre_github`, `test_plan_pousse_sans_pr_recupere_sans_nouvelle_passe`, `test_pr_du_plan_refusee_par_github_puis_reessayee` |
| DP-9, DP-11 | corrigés | L'escalade et la Vue d'ensemble disent ce qui est constaté : canal, moment, échec, absence de canal | `tests/integration/api/test_notifications.py`, `notifications.test.ts`, `composants.test.tsx` |
| DP-5 | corrigé | Code en ligne mis en forme partout, courriels compris, sans HTML | `texte-agent.test.tsx`, `test_code_en_ligne_lisible_en_texte_brut` |
| DP-4 | corrigé | Tag proposé depuis la version annoncée ; écart signalé | `test_version_declaree`, `test_tag_propose_depuis_la_version_declaree` |
| DP-1, DP-3 | corrigés | `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste » | documentation |
| DP-2, DP-10 | hors périmètre | Session 30 | — |

`rapports/29-essai-poste.md` relu à la fin de la passe : voir « Relecture finale ».

## Réserves

| Réf. | État | Correction et test |
| --- | --- | --- |
| S-29 R1 | corrigée | Validation commentée annoncée avant l'envoi, suite affichée partout : `test_commentaire_joint_a_la_validation_explique_puis_oublie`, `test_validation_commentee_puis_validee` |
| S-29 R2 | corrigée | `retours-NN.md` non traité retiré de la spécification, sans relancer de planification : `test_retrait_des_retours_ne_replanifie_pas`, `test_cloture.py` |
| S-29 R3 | corrigée | `test_un_defaut_et_son_critere_comptes_une_seule_fois` |
| S-29 R4 | corrigée | « Repartir du code actuel » garde retours et commentaire : `test_cloture.py` |
| #42 R1 | corrigée | `test_secret_reel_parmi_des_alertes_non_nommees` |
| #42 R2 | corrigée | `test_reponse_recue_avant_la_fusion_n_est_pas_dite_trop_tardive` |
| #42 R3 | corrigée | gitleaks et osv-scanner arrêtés à l'annulation : `test_outil_arrete_quand_l_activite_est_annulee` |
| #42 R4 | corrigée | `docs/GITHUB-APPS.md`, « Renouveler la clé de l'App « Orchestrateur » » |

## Inventaire du pilote réel (`rapports/26-pilote-reel.md`)

Chaque ligne a été vérifiée dans le code de `main` ; les corrections antérieures sont détaillées dans les rapports cités.

| Réf. | État | Où |
| --- | --- | --- |
| D-P5-1 | déjà corrigé | `domaine/etats/table.py`, garde `laisser_bloquee` |
| D-P5-2 | déjà corrigé | `adaptateurs/vibe.py` : jetons lus, « non mesurée » sinon |
| D-P5-3 | déjà corrigé, avec une limite | `github/non_verifies.py` : un élément identique n'est plus répété. Un élément reformulé est encore publié, volontairement : l'écarter demanderait de juger que deux textes disent la même chose (RG-10) |
| D-P5-4 | déjà corrigé | niveau accepté une fois pour le projet (ADR 0018 § 12) |
| D-P5-5 | déjà corrigé pour les sessions ; **étendu ici** à la planification | DP-6 |
| D-P5-6, D-P4-8 | déjà corrigés ; **complétés ici** | `docs/DEVELOPPEMENT.md` |
| D-P4-1 | déjà corrigé | `github/client.py` : CI en cours distincte de rouge |
| D-P4-2 | déjà corrigé | l'Orchestrateur publie les « non vérifié » dans la PR |
| D-P4-3 | déjà corrigé | `pilotage/regles.py` : motif du rejet transmis |
| D-P4-4 | déjà corrigé | `domaine/selection.py` : le motif du blocage est donné |
| D-P4-5 | déjà corrigé | `prompts/gabarits.py` : fichier du plan |
| D-P4-6 | corrigé en partie, **limite maintenue** | Python et uv dans l'image. Journaux et artefacts de CI restent fermés aux agents : l'hôte qui les sert est partagé avec des tiers (ADR 0009) |
| D-P4-7 | déjà corrigé | `pilotage/regles.py` : nombres du contrôle RG-08 |
| D-P3-1 | déjà corrigé | `pilotage/activites.py` : entrée du catalogue enregistrée |
| D-P3-2 | corrigé pour la recette ; **corrigé ici** pour le développement | « moins fiable » distinct de « plus cher » : `test_un_taux_de_validation_plus_faible_n_est_pas_un_prix_plus_eleve` |
| D-P3-3 | déjà corrigé | `AccesDepotRefuse` : échec définitif, sans relance |
| D-P3-4 | déjà corrigé | `adaptateurs/compte_rendu.py` |
| D-P3-5 | déjà corrigé | format du plan inclus dans le gabarit |
| D-P3-6 | déjà corrigé | consommation gardée, même en échec |
| R1, P2-4, P2-5 | déjà corrigés | agent simulé sur demande explicite seulement, absent du catalogue réel |
| R2 | déjà corrigé | `api/routes/projets.py`, `pilotage/github.py`, `pilotage/cloture.py` |
| R3 | déjà corrigé | adaptateur inconnu : aucun rôle |
| R4 | déjà corrigé | `test_adaptateur_api.py` nomme l'outil manquant |
| I1 à I9 | déjà corrigés | `rapports/correction-interface-pilote.md` |
| I10, I11 | déjà corrigés | adaptateur, accès et consommation dans Sessions (`api/passes.py`) |
| I12 | déjà corrigé | `rapports/correction-pilote-passe-5.md` |
| P2-2, P2-3 | déjà corrigés | contrat `junit` et permission `workflows` transmis au planificateur |
| P2-6, P2-7 | déjà corrigés | `test_grille_tarifaire.py`, `test_makefile.py` |
| P2-8 | déjà corrigé | `cadence-api --racine` |
| P2-9 | **reporté** | Aucun marqueur documenté ne distingue une clé Vibe d'une clé Studio. Il faut que le porteur déclare l'origine de la clé : migration, API et écran des accès, que modifie la session 30 |

## Projet en attente sur le poste

- 19 historiques produits par le code de `main`, attentes longues comprises, se rejouent sans écart.
- Reprise réelle : quatre projets mis en attente par un worker de `main`, sur un vrai serveur Temporal (question de planification, session bloquée, nom de version, plan d'itération), repris par un worker de la branche et menés à la clôture. Tags attendus, une seule clôture chacun, aucun workflow en erreur ; une question ouverte après la reprise part aussitôt par courriel.
- Une escalade ouverte **avant** la mise à jour garde son ancienne règle d'envoi et ses anciennes options. Si aucune ne convient, la réponse relance l'agent et la question suivante propose l'autorisation.
- Aucune migration de base.

## Écarts par rapport au prompt de session

- `TexteAgent` est écrit à la main : aucune bibliothèque Markdown n'est dans le projet, et le besoin se limite au code en ligne (ADR 0020 § 5).
- Captures : ajoutées puis retirées de la branche ; elles restent dans son historique, liées par commit dans la PR.

## Non vérifié / hypothèses

- Aucun agent réel : que les modèles remplissent `fichiers_hors_zones` et déclarent au plan les tests à adapter reste à constater. À défaut du champ, Cadence propose les fichiers cités par les options.
- Aucun envoi par un serveur SMTP réel, Slack, Teams ou ntfy : Mailpit et doubles d'essai seulement.
- Ouverture de la PR du plan par l'App « Orchestrateur » : faux serveur GitHub seulement.

## Problèmes rencontrés

Les images Docker des passes ne se construisent pas dans ce conteneur (réseau au moment de la construction) : 15 essais de `cli_abonnement` et `moteur_neutre` et un scénario de `bout_en_bout` ne peuvent y tourner. La CI les exécute.

## Relecture finale

`rapports/29-essai-poste.md`, commit `0a509b8` : aucun défaut au-delà de DP-12.

## Suites proposées

- P2-9, avec l'écran des accès de la session 30.

## Prochaine étape

Recette dans une nouvelle session :

> Récupère la branche de la PR #44 (`git fetch origin && git checkout session/correction-essai-livraison && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-essai-livraison.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/correction-essai-livraison.recette.md`, et fusionne la PR si tu la valides.
