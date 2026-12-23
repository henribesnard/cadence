# Rapport de fin de session — Correction transverse : « Faux positif vérifié »

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-faux-positif.md` |
| Type | Développement (correction transverse) |
| Date | 2026-12-23 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/correction-faux-positif` |
| Commit de départ | `9487747` |
| Dernier commit | voir la PR |
| PR | voir le journal de `ROADMAP.md` |
| Durée approximative | 30 min |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- La réponse « Faux positif vérifié » écarte, pour la session, les alertes nommées par l'escalade (secrets et vulnérabilités critiques). Elles ne sont plus soulevées aux passes suivantes. Détail et raisons : ADR 0013 § 8.
- Une alerte est reconnue par sa règle, son fichier et le texte signalé (condensat), pas par son numéro de ligne.
- Le résultat du contrôle nomme à chaque passe les alertes écartées.
- Libellé de l'option : « Faux positif vérifié : écarter ces alertes pour cette session et reprendre ».

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Plus d'arrêt par la même alerte, même déplacée | ✅ | `test_faux_positif_verifie_ne_revient_pas_a_la_passe_suivante` (session menée à la fusion), `test_empreinte_stable_quand_la_ligne_se_deplace` (vrai gitleaks) |
| Nouveau secret, texte ou fichier : alerte | ✅ | `test_un_nouveau_secret_apres_un_faux_positif_alerte_encore`, `test_empreinte_d_une_fuite_suit_le_texte_pas_la_ligne` |
| Autres réponses sans effet ; seules les alertes montrées sont écartées | ✅ | `test_une_autre_reponse_n_ecarte_pas_l_alerte`, `test_seules_les_alertes_montrees_au_porteur_sont_ecartables` |
| Alertes écartées visibles, sans valeur | ✅ | mêmes tests ; motif du contrôle |
| Rejeu sans écart | ✅ | `test_rejeu_historiques`, avec deux historiques nouveaux produits par le code de `9487747` : session bloquée une seconde fois par la même alerte |

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

Aucun.

## Problèmes rencontrés

- gitleaks signalait un identifiant de workflow factice dans l'historique d'essai. L'UUID du projet jouet y a été remplacée par une valeur neutre ; aucune exception n'a été ajoutée.

## Limites connues

- Une alerte déjà ouverte au moment de la mise à jour ne porte pas d'empreinte : après la réponse, elle revient une dernière fois, puis plus.
- « Faux positif vérifié » relance toujours une passe de développement, comme avant : la passe arrêtée n'est pas reprise telle quelle.

## Prochaine étape

Recette par un autre agent :

> Récupère la branche `session/correction-faux-positif` (`git fetch origin && git checkout session/correction-faux-positif && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-faux-positif.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/correction-faux-positif.recette.md`, et fusionne la PR si tu la valides.

## Correction n° 1

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 1 (`rapports/correction-faux-positif.recette.md`) |
| Date | 2026-12-23 |
| Environnement | `CLOUD` |

- **B1 (bloquant), corrigé.** `SessionWorkflow` retient les alertes par escalade et n'écarte que celles de l'escalade répondue (`DecisionConsignee.escalade_id`). Essai : `test_une_reponse_n_ecarte_que_les_alertes_de_son_escalade`, deux alertes ouvertes, réponse à la plus ancienne ; il échoue avec le code refusé. La seconde escalade y est obtenue par une demande de blocage sur la session déjà bloquée, sans ralentir d'activité.
- **R1 (mineur), corrigé.** Les alertes déjà écartées sont nommées à la fin, après celles que le porteur doit juger.
- **R2 (existant, hors PR), non traité.** Une alerte restée ouverte quand une autre réponse fait reprendre la session n'est ni annulée ni signalée. Suite proposée. Y répondre plus tard n'écarte que ce qu'elle nomme.
- Aucune commande de workflow ne change ; les 26 historiques se rejouent sans écart.

Prochaine étape : recette n° 2, par un agent qui n'a ni développé ni corrigé.

## Correction n° 2

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 2 (`rapports/correction-faux-positif.recette.md`, recette n° 2) |
| Date | 2026-12-23 |
| Environnement | `CLOUD` |

- **B3 (bloquant), corrigé.** « Secret réel » l'emporte dans les deux ordres de réponse, pour le secret et ses copies dans d'autres fichiers ; « Faux positif vérifié » n'est plus proposé quand toutes les alertes nommées sont déjà déclarées réelles. Si la réponse arrive après les contrôles, la fin de passe se bloque ou la PR repart en correction au lieu de fusionner. Essais : `test_secret_reel_l_emporte_quel_que_soit_l_ordre` (deux ordres), `test_secret_reel_repondu_avant_la_fusion_renvoie_en_correction`.
- **B2 (bloquant), corrigé.** Une alerte sans réponse reste ouverte et retient la fusion, même si la ligne a disparu ; le porteur est prévenu de l'attente et de sa cause. Sa réponse, à ce moment-là, n'ouvre plus d'escalade « transition interdite ». À l'abandon, l'escalade est close avec un motif explicite. Essais : `test_alerte_sans_reponse_reste_ouverte_et_retient_la_fusion`, `test_abandon_avec_une_alerte_sans_reponse_le_dit`.
- **M1 (mineur), corrigé.** Une copie de la même ligne dans le même fichier est une autre alerte ; une ligne décalée reste la même. Essai : `test_une_copie_de_la_ligne_ecartee_est_une_autre_alerte`. Limite restante dans l'ADR 0013 § 8.
- Les quatre essais d'intégration de B2 et B3 échouent avec le code de `4bcb153`.
- **Combinaisons.** Les règles sont dans `domaine/alertes.py`, code pur ; `test_trois_alertes_reponses_croisees` (Hypothesis) couvre trois alertes, tous les ordres et toutes les réponses.
- **Projets en cours.** Commandes nouvelles sous `workflow.patched`. 28 historiques rejoués sans écart, dont deux nouveaux produits par le code de `main` (`3088183`) : alerte ouverte pendant l'attente de fusion, puis réponse tardive.

**Essai existant modifié.** `test_une_autre_reponse_n_ecarte_pas_l_alerte` répondait « Secret réel », puis « Faux positif vérifié » pour le même secret, et attendait la fusion. C'est ce que B3 interdit. Il vérifie maintenant que la seconde alerte ne propose plus « Faux positif vérifié » et que la fusion n'a lieu qu'une fois la ligne retirée.

### Test instable `test_escalade_budget_suspend_les_lancements`

Cause vérifiée, et c'est celle que la recette suspectait. Le test saute 12 h, soit deux fois la minuterie de garde de 6 h du projet. Quand la réponse arrive juste avant l'expiration de cette minuterie, le serveur de test à temps accéléré ne termine jamais la tâche de workflow déjà démarrée. L'historique bloqué finit sur `WorkflowTaskStarted`. En visant exprès cette coïncidence (20 essais par écart) :

| Réponse visée avant l'expiration | Blocages |
| --- | --- |
| 30 ms | 0/20 |
| 60 ms | 3/20 (signal reçu 1, 5 et 6 ms avant l'expiration) |
| 100 ms | 0/20 |
| 1 h | 0/20 |

Le saut passe à 15 h : toujours deux tours de garde sans lancement, et la réponse tombe à 3 h du suivant. Aucune assertion, aucun délai et aucune relance n'ont changé. Taux d'échec, 6 exécutions en parallèle sur 4 cœurs : **9 échecs sur 150 avant, 0 sur 150 après**.

### Vérifications

- Unitaires : 1560 réussis. Intégration pilotage : 167 réussis, 0 échec. `ruff`, `mypy`, `lint-imports`, gitleaks : propres.

### Suites proposées

- Compléter RG-04 dans `spec/SPECIFICATION.md` : pas de fusion tant qu'une alerte Sécurité est sans réponse (la règle n'est écrite que dans l'ADR 0013).
- Libellé du nouvel événement `securite.reponse_hors_blocage` dans le journal de l'interface.

Prochaine étape : recette n° 3, par un agent qui n'a ni développé ni corrigé.

## Correction n° 3

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 3 (`rapports/correction-faux-positif.recette.md`, recette n° 3) |
| Date | 2026-12-23 |
| Environnement | `CLOUD` |

- **B4 (bloquant), corrigé.** La minuterie de rappel n'est plus supprimée que sous `workflow.patched`, numéroté par occurrence.
- **B5 (majeur), corrigé.** « Secret réel » porte sur la valeur trouvée par gitleaks, « Faux positif vérifié » sur l'emplacement exact. La valeur n'est jamais enregistrée : empreinte à clé (HMAC), avec une clé déjà gérée par Cadence. Choix et limites dans l'ADR 0013 § 8. Essais : `test_secret_reel_vaut_pour_la_meme_valeur_sur_une_autre_ligne` (échoue sur `aec7ad3`), `test_meme_valeur_sur_des_lignes_differentes` (vrai gitleaks).
- **R1.** Pas de borne simple : interrompre l'appel laisserait ignorer si GitHub a fusionné. Le journal signale désormais une réponse arrivée trop tard (`test_reponse_recue_pendant_la_fusion_est_au_journal`), et l'ADR le dit. **R2** : écrit dans l'ADR.

### Relecture des workflows par rapport à `main`

Seuls `session.py` et `passe.py` changent. `passe.py` n'ajoute qu'un argument à une activité existante.

| Commande de `SessionWorkflow` | Protection |
| --- | --- |
| Minuterie de rappel, retirée quand l'attente est signalée | `session-sans-rappel-fusion-N` (**manquait**) |
| Fusion retenue par une alerte sans réponse | `session-fusion-alerte-N` |
| Réponse reçue hors blocage : journal au lieu d'une transition interdite | `session-alerte-tardive-N` |
| Clôture motivée : signal au lieu d'une annulation | `session-clore-alertes` (fin de session, une fois) |
| Réponse trop tardive : journal | `session-reponse-trop-tardive` (fin de session, une fois) |
| Retour en correction, blocage pour une alerte rétablie | sans objet : dépend d'alertes écartées que seul le nouveau code produit |
| Escalades : question, options, contexte | arguments seulement, pas de commande |

### Mise à jour d'un projet en cours

- **Historiques de `main`** (code des workflows inchangé depuis `e8e303a`), quatre nouveaux dans la suite : attente de fusion signalée et relue avec une alerte ouverte ; la même après la réponse ; la même puis abandonnée ; reprise après « Faux positif vérifié » jusqu'à la fusion. Les trois premiers échouent sur `aec7ad3` avec l'erreur de la recette, tous passent. Rejoués aussi, sans être ajoutés : l'attente de la CI seule et les historiques des projets.
- **Reprise réelle** sur le serveur Temporal du compose, worker de `main` arrêté puis remplacé :

| Situation au moment du remplacement | `aec7ad3` | Cette correction |
| --- | --- | --- |
| Attente signalée, alerte ouverte ; puis CI verte et réponse | figée, `Nondeterminism error` | retenue sans réponse, puis fusionnée |
| Attente signalée, réponse déjà donnée ; puis CI verte | figée, `Nondeterminism error` | fusionnée |
| Attente signalée pour la CI seule | fusionnée | fusionnée |

Non essayé : les relances de 24 h et 72 h d'une escalade ouverte ; `EscaladeWorkflow` n'est pas modifié.

### Vérifications

- Essais modifiés : `test_gitleaks_arguments_imposes_et_fuites_lues` n'exige plus `--redact` et vérifie que la valeur ne sort pas du module ; les essais d'empreinte fournissent la valeur et la clé.
- Unitaires : 1565 réussis. Intégration pilotage : 169 réussis, 0 échec. `ruff`, `mypy`, `lint-imports`, gitleaks : propres.

Prochaine étape : recette n° 4, par un agent qui n'a ni développé ni corrigé.

## Correction n° 4

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 4 (`rapports/correction-faux-positif.recette.md`, recette n° 4) |
| Date | 2026-12-23 |
| Environnement | `CLOUD` |

- **B6 (majeur), corrigé.** La valeur est comparée sans blancs ni `\n`, `\r`, `\t` écrits littéralement ; l'emplacement garde le texte exact. Vrai gitleaks : une même clé factice nue, indentée par espaces ou tabulations, en CRLF, dans une chaîne JSON et dans un `.env` donne une seule valeur et six emplacements.
- **R1, corrigé.** « Secret réel » répondu à une alerte sans empreinte : plus aucun secret ne s'écarte dans la session, que « Faux positif vérifié » soit donné avant ou après. Règle volontairement large, le secret visé étant inconnu ; les vulnérabilités ne sont pas concernées. L'escalade l'explique et ne propose plus l'option.
- **Workflows.** Aucune commande ajoutée, retirée ou déplacée ; les 32 historiques se rejouent sans écart.

| Essai nouveau | Sur `1807e9d` |
| --- | --- |
| `test_meme_cle_privee_presentee_autrement` (vrai gitleaks) | échoue |
| `test_cle_privee_indentee_autrement_est_la_meme` (deux ordres de réponse, deux ordres de fichier) | échoue, 4 cas sur 4 |
| `test_secret_reel_sur_une_alerte_de_l_ancien_code` (deux ordres) | échoue, 2 cas sur 2 |

**ADR 0013 § 8 relue.** Trois promesses n'avaient pas d'essai, elles en ont un : « Secret réel » répondu pendant une passe la bloque (`test_secret_reel_repondu_pendant_une_passe_la_bloque`), « Dépendance vulnérable » l'emporte dans les deux ordres, la clé des empreintes survit à un redémarrage. Limites ajoutées : changement de clé, valeur concaténée ou commentée ligne à ligne, escalade de plus de 20 alertes, `securite.reponse_trop_tardive` parfois écrit à tort (R2 de la recette n° 4, non corrigé car hors de cette passe).

### Vérifications

- Unitaires : 1577 réussis. Intégration pilotage : 176 réussis, 0 échec. `ruff`, `mypy`, `lint-imports`, gitleaks : propres.

Prochaine étape : recette n° 5, par un agent qui n'a ni développé ni corrigé.
