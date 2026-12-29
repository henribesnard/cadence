# Rapport de recette — [S-36] Préparer l'installation sur serveur et la migration du poste

| Champ | Valeur |
| --- | --- |
| Session | `sessions/36-preparation-deploiement.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-29 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker requis) |
| Secrets utilisés | aucun |
| Branche | `session/36-preparation-deploiement` |
| Commit de code recetté | `8df2e60` |
| PR | #57 |
| Durée approximative | 4 h |

## Verdict

**VALIDÉE AVEC RÉSERVES.** Tous les critères bloquants de la checklist passent. Les réserves sont mineures (documentation et confort, plus des points déjà listés `non vérifié` et réservés à S-27) ; chacune devient une suite proposée.

## Méthode

Rejeu depuis zéro, sans me fier au rapport de développement, dans un clone propre de la branche. Les essais de serveur recréent chacun une machine Ubuntu 24.04 (conteneur avec systemd) et déroulent la vie entière d'un serveur avec les commandes du porteur (`docs/EXPLOITATION.md`). Mon conteneur d'essai est en cgroup v1 ; les images de construction et d'agents ont reçu l'autorité de mon mandataire de session (sans toucher au code recetté).

- `tests/serveur/test_installation.py` : **1/1** (première installation sur serveur vierge, sans poste).
- `tests/serveur/test_serveur.py` : **12/12** (1 écarté, voir R3) — préparation interrompue puis relancée, coupure SSH seulement après connexion par clé, poste transféré qui ne pilote plus rien, migration sans perte ni doublon, balayage des ports, compte de la passerelle, sauvegarde chiffrée et restauration essayée, sauvegarde en échec vue, mise à jour pendant une passe puis retour arrière, arrêt brutal pendant une passe, aucun secret dans les journaux ni les arguments, serveur perdu puis repris sur une machine vide.
- `tests/serveur/test_partage.py` : **6/7** en local (voir R3 pour le 7ᵉ), complété par des vérifications manuelles sur la machine partagée laissée ouverte.
- Suite unitaire `tests/unitaires` : **2434** réussis ; `ruff`, `ruff format --check`, `lint-imports`, `mypy` (strict) : propres.
- Interface : `choix-modeles.spec.ts` rejoué (assistant, 16/16 en répétant).
- CI du commit `8df2e60` : **entièrement verte** (15 contrôles, dont les 3 jobs `serveur`).

## Checklist spécifique

| # | Vérification | Résultat | Comment |
| --- | --- | --- | --- |
| 1 | Doc suivie à la lettre : installation depuis zéro, puis migration | ✅ | `test_installation` (vierge) et `test_serveur` (migration) ; `docs/EXPLOITATION.md` déroulé pas à pas |
| 2 | Après migration : projets, escalades, dépenses, historique Temporal, clés chiffrées identiques ; travail en attente repris une fois | ✅ | `test_migration_sans_perte_ni_doublon` : comptes identiques à la copie, même exécution Temporal, même question, clé lue au coffre, modèle de la passerelle présent ; `reprise.py` : escalade répondue une fois, passes `01 DEV 1 BLOQUEE → 2 TERMINEE → RECETTE 3 TERMINEE`, lancées = passes (aucun doublon) |
| 3 | Ancien poste relancé : ne pilote rien et dit pourquoi | ✅ | `test_le_poste_transfere…` : worker, API, `make sauvegarder/migrer/revenir` refusent avec « a été transféré vers … » ; `test_migration` côté poste idem |
| 4 | Ports : seuls ceux du reverse proxy ; Temporal, passerelle, base inaccessibles | ✅ | `test_seuls_ssh_et_le_reverse_proxy_repondent` : 22, 80, 443 seulement ; `/api/metrics`, `/api/docs`, `/api/openapi.json` → 404. Vérifié aussi à la main sur la machine partagée (bases/passerelle/API sur 127.0.0.1) |
| 5 | Une passe ne voit ni secrets, ni socket Docker principal, ni réseaux de production | ✅ | `sonde_passe` : `joint=[]`, `vus=[]`, `variables=[]`, `uid≠0`, passerelle interne 401 (sans clé) / 404 (administration), `refusées=["example.org"]`, Docker des passes `rootless`, compte `cadence-passes` ne lit aucun secret |
| 6 | Script serveur : relancé deux fois, interrompu au milieu, sans clé SSH ; n'enferme jamais le porteur dehors | ✅ | `test_preparation_interrompue_puis_relancee` (coupure à 12 s puis reprise, 2ᵉ exécution ne réécrit/redémarre rien) ; `verrouiller-ssh` refuse tant qu'aucune connexion par clé n'est constatée dans le journal |
| 7 | Sauvegarde chiffrée illisible sans la clé, échec signalé, restauration complète sur pile vide | ✅ | `test_sauvegarde_chiffree…` (chez l'hébergeur SFTP : ni `PGDMP`, ni `SQLite`, ni `CADENCE_`, ni `Projet jouet` en clair) ; `test_une_sauvegarde_en_echec_se_voit` (alerte `ServeurSauvegardeEnEchec`) ; `test_serveur_perdu…` restaure tout sur une machine vide avec le seul fichier gardé |
| 8 | Arrêt brutal et mise à jour pendant une passe ; retour arrière | ✅ | `test_arret_brutal…` (machine tuée puis rallumée : repart seule, données intactes) ; `test_mise_a_jour…` (passe continue, version en panne → retour automatique à l'ancienne, puis `revenir` : données d'avant, passe récente écartée) |
| 9 | Aucun secret dans journaux, `ps` ou messages ; aucun détail d'un serveur réel dans le dépôt | ✅ | `test_aucun_secret…` (≥ 8 valeurs cherchées telles quelles, 0 fuite) ; relevé de `ps` toutes les 0,3 s ; recherche manuelle sur le diff : aucune IP réelle (seulement RFC 5737/1918 et adresses internes), domaines en `example.*`, aucun motif `KEY/SECRET/TOKEN/PASSWORD/BEGIN PRIVATE` réel |
| 10 | Mesures de mémoire refaites ; conclusion sur 12 Go partagés justifiée | ✅ | Voir « Mémoire » |
| 11 | Poste local inchangé ; suites et CI vertes ; aucun test affaibli | ✅ | Commandes du poste et chemins inchangés ; 2434 unitaires + CI 15/15 ; `choix-modeles.spec.ts` corrigé par une attente de synchronisation, sans affaiblir ni changer de délai |

## Mémoire : 12 Go partagés suffisent-ils pour une passe ?

Mesures refaites sur la machine partagée d'essai (15,7 Go, pile complète + applications voisines + une passe) : serveur utilisé ~4,4 à 5,8 Go, ~10,3 à 11,7 Go disponibles. Cohérent avec ~2 Go pour Cadence au repos.

La conclusion du développement tient et est **prudente** : elle raisonne sur le **plafond** de 4 Go par passe (et non l'usage réel d'une passe), d'où un pic modélisé d'environ 7,6 Go à côté d'applications occupant 1,5 Go, soit ~4 Go de marge sur 12 Go. **12 Go suffisent pour une passe à la fois.** Deux passes au maximum (≈ 11,6 Go) ne tiennent pas sur 12 Go : passer à 24 Go avant d'en autoriser deux — identique à `docs/EXPLOITATION.md`. Le garde-fou `CapaciteAtteinte` (passe en attente si la mémoire libre ne couvre pas 4 Go + 512 Mo) a été vu refuser une 2ᵉ passe sur la machine partagée.

## Secret de la base de la passerelle (ADR 0032, décision 19)

Vérifié indépendamment. Le moteur Prisma de LiteLLM montre un instant, dans la liste des processus, l'adresse `postgresql://litellm:<mot>@postgres:5432/litellm…`. Portée réelle de ce compte, mesurée depuis un compte ordinaire du serveur avec ce mot de passe :

- il ouvre **uniquement** la base `litellm` ; `cadence`, `postgres`, `template1` refusent CONNECT ;
- `litellm` n'est ni `superuser`, ni `createdb`, ni `createrole`, et n'hérite d'aucun rôle ;
- ce mot de passe est dérivé par HMAC-SHA256 du mot de passe de Cadence : il ne permet pas de le déduire.

Il ne se trouve **pas** dans les journaux. La fuite est donc bien contenue, conforme à la décision 19. **Effet sur le poste** : voir R2.

## Réserves (mineures) → suites proposées

- **R1** — Une version plus récente de `shellcheck` (hors CI) signale `SC2337` (course sur `grep -q` en mode `pipefail`) dans `preparer.sh` et `cadence.sh`, ainsi que `SC2336`/`SC2329`. Bénin ici ; la CI reste verte avec sa version. À reprendre si la CI monte de version.
- **R2** — Sur le **poste** (compose de développement), le compte de la passerelle réutilise le mot de passe de la base principale (`BASE_MOT_DE_PASSE = CADENCE_DEV_POSTGRES_PASSWORD`). Sans portée pratique (poste mono-utilisateur, local), mais la séparation stricte du serveur (compte `litellm` limité) n'existe pas côté poste.
- **R3** — Essais non rejouables dans mon conteneur, **repli sur la CI verte** (déjà `non vérifié`, réservés à S-27) : `test_un_service_qui_s_emballe…` (cgroup v2 absent de mon Docker-dans-Docker), et la seule jambe « domaine autorisé → 200 » de `test_une_passe…` (mon mandataire d'egress renvoie 403 sur `github.com/robots.txt`). Tout le reste de l'isolement de la passe a réussi localement.

## Checklist commune

- [x] Dépendances fusionnées : 25 (#28), 26 (#33), 35 (#56), lot 5 (#55).
- [x] PR limitée au périmètre ; ne modifie pas `ROADMAP.md` ; sur `README.md`, n'ajoute que deux liens à la table de documentation (pas le bloc d'état).
- [x] CI verte sur `8df2e60` ; suites rejouées localement.
- [x] Aucun test désactivé, ignoré, supprimé ni affaibli (job `gitleaks` vert ; recherche manuelle des motifs).
- [x] Aucun secret ni donnée réelle ; `non vérifié` listés dans la PR.
- [x] Aucun détail sensible d'infrastructure dans le dépôt public.
- [x] Tables à `organisation_id`, `evenement` en ajout seul : hors périmètre de cette PR (aucune table ni migration ajoutée).
- [x] Interface : `choix-modeles.spec.ts` rejoué ; pas d'autre écran touché.

## Suite

Verdict `VALIDÉE AVEC RÉSERVES` : fusion de la PR #57 par squash (CI verte, sans conflit), puis mise à jour de `ROADMAP.md` et du bloc d'état du `README.md` sur `main`. S-27 (par le porteur) reste bloquée par H02.
