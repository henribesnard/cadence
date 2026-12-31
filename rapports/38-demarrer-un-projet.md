# Rapport de fin de session — [S-38] Démarrer un projet sans tout ressaisir

| Champ | Valeur |
| --- | --- |
| Session | `sessions/38-demarrer-un-projet.md` |
| Type | Développement |
| Date | 2026-12-31 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/38-demarrer-un-projet` |
| Commit de départ | `a8b5860` |
| Dernier commit | voir la PR |
| PR | #60 |
| Durée approximative | 1 h 30 |

## État à la fin de la session

Terminé, prêt pour la recette une fois la CI verte. Les sept livrables sont faits ; aucun n'est reporté.

## Ce qui a été fait

1. **Reprendre un accès.** « Ajouter un accès » et la création d'un projet listent les clés et abonnements déjà enregistrés : fournisseur, modèles, état, projets d'origine, archivés compris. Un choix suffit. Modèles et tarifs sont repris ; la limite mensuelle du projet se règle à part.
2. **Une clé, une seule vérité** (ADR 0033). La clé appartient à l'organisation (`cle_acces`), l'accès au projet. Remplacer ou révoquer vaut pour tous ; l'écran nomme les projets avant. « Retirer de ce projet » ne touche que lui.
3. **Quotas justes.** Consommation et seuil d'arrêt additionnent tous les projets de la clé, passes simultanées comprises. Chaque projet garde ses budgets et lit sa part.
4. **Cloisonnement.** Rien n'est partagé d'office, rien ne sort d'une organisation.
5. **Bibliothèques externes par projet** : PyPI et npm au choix, avec le risque de npm. Sans choix, le réglage du serveur s'applique.
6. **Spécification depuis `main`** : commit, message et date montrés avant de déclarer ; saisie à la main conservée. Avertissement, sans blocage, si la CI manque ou n'a pas publié l'artefact `junit`.
7. **Documentation** : ADR 0033, `EXPLOITATION.md`, `ARCHITECTURE.md`, `DESIGN.md`, `.env.example`, complément à l'ADR 0009.

Changement utile à connaître : un jeton d'abonnement saisi dans l'interface sert maintenant aux passes. Avant, seul celui du serveur servait. Un abonnement existant garde celui du serveur jusqu'à ce que le porteur en saisisse un.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Un second projet reprend une clé et un abonnement sans saisie, puis lance une passe avec chacun | ✅ avec des fournisseurs simulés | `test_acces_partages.py`, `test_cles_partagees.py`, `demarrer-projet.spec.ts` |
| Clé remplacée : les deux projets prennent la nouvelle ; révoquée : les deux s'arrêtent, l'écran l'avait annoncé | ✅ | `test_remplacer_puis_revoquer_vaut_pour_tous`, `test_les_deux_projets_se_servent_du_jeton_saisi`, `demarrer-projet.spec.ts` |
| Forfait commun : le seuil compte la somme, passes simultanées comprises | ✅ | `test_deux_projets_sur_un_forfait_s_arretent_a_la_somme`, `test_passes_simultanees_sur_une_cle_limitee_en_euros` |
| Un projet sans l'accès ne peut pas s'en servir (écran, API, passe) | ✅ | `test_cloisonnement_entre_projets_et_organisations`, `test_seul_un_administrateur_choisit`, `test_un_projet_qui_n_a_pas_choisi_l_abonnement_ne_s_en_sert_pas` |
| npm ouvert pour un projet reste fermé pour les autres | ✅ | `test_registres_de_chaque_projet`, `test_registres_de_paquets_du_projet` |
| Projet créé, accès repris, spécification déclarée sans copier de clé ni d'empreinte | ✅ | `demarrer-projet.spec.ts` (maquettes), `6-pilote-reel.spec.ts` (vraie API) |
| Une base de la version précédente se met à jour et fonctionne comme avant | ✅ | essais de la migration 0020 (aller, retour, données remplies) ; base remplie par le code de `main`, montée puis redescendue : accès lus à l'identique par les deux versions, `test_abonnement_d_avant_garde_le_jeton_du_serveur` |

Aucune valeur de clé rendue ni consignée : `test_aucune_valeur_rendue_ni_consignee`. Aucun test désactivé, ignoré, supprimé ni affaibli. Le parcours e2e de la spécification passe d'abord par « Saisir un commit à la main », puisque la saisie n'est plus le premier choix ; ses vérifications restent, une déclaration depuis `main` s'y ajoute.

## Mettre le serveur à jour (porteur)

1. Après la fusion : `sudo cadence mettre-a-jour`. Environ une minute d'arrêt ; les passes en cours continuent. Une copie complète est faite avant, et tout revient seul en cas d'échec.
2. Vérifier : `sudo cadence etat`, puis Réglages : les accès des projets sont inchangés.
3. Rien à ressaisir, rien à changer dans les réglages du serveur.
4. Un problème juste après : `sudo cadence revenir` (code et données d'avant ; le travail fait depuis est oublié par Cadence).

Deux projets qui avaient déjà chacun leur saisie de la même clé restent séparés. Pour les réunir : dans l'un, « Retirer de ce projet », puis « Ajouter un accès » et choisir la clé de l'autre.

## Écarts par rapport au prompt de session

- Les registres se choisissent dans les réglages du projet, pas à sa création : il suit d'abord le réglage du serveur.
- Un forfait n'a pas de réservation : une passe en cours se termine même si la somme atteint le seuil entre-temps ; la suivante est refusée. Aucun fournisseur ne publie la consommation d'une passe avant sa fin.

## Non vérifié / hypothèses

- Vraies clés, vrais abonnements et vrai dépôt GitHub : non essayés (session sans secret).
- Mise à jour du serveur du porteur : essayée sur un serveur recréé par la CI, pas sur le vrai.

## Problèmes rencontrés

- Deux passes du même projet, lancées au même instant sur une clé limitée en euros, pouvaient se promettre la même marge. Corrigé : toutes les passes en cours comptent.

## Prochaine étape

Recette dans une nouvelle session, même environnement :

> Récupère la branche de la PR #60 (`git fetch origin && git checkout session/38-demarrer-un-projet && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/38-demarrer-un-projet.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/38-demarrer-un-projet.recette.md`, et fusionne la PR si tu la valides.
