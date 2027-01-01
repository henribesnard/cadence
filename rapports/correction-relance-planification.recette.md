# Rapport de recette — [Correction] Relance d'une passe de planification

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-relance-planification.recette.md` |
| Type | Recette n° 1 |
| PR | #64 |
| Commit recetté | `abf737d` (code : `3a478e5`) |
| Comparé à | `main`, `5c80837` |
| Date | 2027-01-01 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

RS-2 est reproduit sur `main` et corrigé sur la PR. Il reste un cas rare où la passe est encore perdue (R1) ; il existe déjà sur `main`.

## Ce qui est réel, ce qui est simulé

- **Réel** : serveur Temporal et PostgreSQL du compose de développement, `PasseWorkflow`, runner, proxy de sortie, conteneurs, OpenHands 1.16.0 (SDK 1.21.0).
- **Simulé** : le fournisseur de modèles, le dépôt GitHub, et les CLI Vibe et Claude Code (simulateurs des essais, dans les vraies images). Les pannes sont injectées dans le runner ou l'accès au dépôt.
- Images construites avec l'adaptation prévue par `docs/DEVELOPPEMENT.md` pour le cloud.
- Les essais propres à cette recette ne sont pas poussés.

## Commandes rejouées

| Commande (dans `backend/`) | Résultat |
| --- | --- |
| `uv sync --frozen`, `make infra-up`, `make migrer` | réussi |
| `pytest tests/unitaires` (en trois parts) | 2 487 réussis |
| `pytest tests/integration/moteur_neutre` et `tests/integration/cli_abonnement` | réussis |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | réussis |
| CI sur `abf737d` | 16 contrôles sur 16 |

Le reste des essais d'intégration, le bout en bout et les essais de serveur n'ont été exécutés qu'en CI.

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Défaut sur `main`, relance sur la PR | oui | ✅ | `main` : un lancement, `KeyError` à la première tentative de `suivre_passe`, puis « conteneur de la passe introuvable ». PR : deux lancements ; passe terminée si le second compte rendu est valide, sinon « compte rendu absent ou invalide après relance ». |
| 2 | Chaque type de passe, Vibe et Claude Code, une seule relance | oui | ✅ | 24 cas en conteneur (6 types, 2 adaptateurs, second compte rendu valide ou non) : toujours deux lancements. Moteur neutre : planification et développement en conteneur ; rappel des six types par l'essai unitaire de la PR. |
| 3 | Temporal réel et vrais conteneurs | oui | ✅ | Trois `PasseWorkflow` de planification avec OpenHands, sur `main` et sur la PR. |
| 4 | Erreur, annulation ou arrêt pendant la relance | oui | ✅ avec réserve R1 | 17 cas, tableau ci-dessous. Jamais deux conteneurs à la fois. Conteneur et réseau nettoyés, sauf si la suppression du réseau échoue elle-même. |
| 5 | `ConversationErrorEvent` et masquage | oui | ✅ | Forme `code` et `detail` confirmée dans l'image, puis par un vrai événement : refus 400 du faux fournisseur, code de sortie 0. Le jeton factice ressort « [valeur masquée] » dans le motif et le journal ; absent de l'historique de Temporal. Écran non ouvert : il affiche ce même motif. |
| 6 | Autres tables par type de passe | non | fait | Voir R4. |
| 7 | Suites et CI vertes, aucun test affaibli | oui | ✅ | La PR n'enlève aucune ligne aux essais. |

### Pannes pendant la relance

| Moment | Erreur, puis nouvelle observation | Annulation, puis nouvelle observation | Annulation, puis `annuler` | Worker remplacé |
| --- | --- | --- | --- | --- |
| Avant la suppression | relancée, aboutit | non essayé | non essayé | non essayé |
| Pendant la suppression, conteneur déjà supprimé | **perdue**, « introuvable » | **perdue**, « introuvable » | propre | perdue, « introuvable » |
| Après la suppression, avant le lancement | relancée, aboutit (accès au dépôt, plafond de passes) | relancée, aboutit | propre | perdue, « introuvable » |
| Pendant le lancement | relancée, aboutit | relancée, aboutit | propre | perdue, « introuvable » |

- Pendant le lancement, le runner supprime le conteneur interrompu avant d'en créer un autre : trois lancements au total, un seul conteneur à la fois.
- Le remplacement du worker a aussi été essayé avec Temporal réel (deux cas). C'est un arrêt normal dans le même processus, pas un arrêt brutal (`SIGKILL`).
- Les pannes et les annulations donnent les mêmes résultats sur `main`, avec une passe de développement.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | aucune |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | sans conflit avec `main` |
| Aucun test désactivé | ✅ | |
| Aucun secret, aucune donnée réelle | ✅ | gitleaks et recherche manuelle |
| Éléments « non vérifié » listés | ✅ | |
| Journal complet ; `ROADMAP.md` absent de la PR | ✅ | fin du développement consignée par la recette |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id`, écrans | sans objet | |

## Réserves

Aucune ne vient de la PR.

| # | Gravité | Constat | Suite proposée |
| --- | --- | --- | --- |
| R1 | mineur | Si la suppression du conteneur est interrompue en cours de route, ou si le worker s'arrête avant la fin de la relance, la passe échoue encore avec « conteneur de la passe introuvable », sans sa vraie cause. Si c'est la suppression du réseau qui échoue, ce réseau reste sur la machine. | Garder la décision avant de supprimer, puis reprendre la suppression ; donner un motif propre à l'arrêt du worker. |
| R2 | mineur | L'erreur d'OpenHands n'est gardée que pour le second essai. Si seul le premier échoue sur une erreur, elle n'apparaît nulle part (lu dans le code). | Garder aussi l'erreur du premier essai dans le journal. |
| R3 | mineur | Le journal d'une passe contient les codes de couleur et les cadres du terminal d'OpenHands : peu lisible. | Les retirer. |
| R4 | mineur | Vibe ne déclare ni la planification ni la mise à jour dans ses rôles ; cette déclaration n'est lue nulle part. Un autre constat, hors périmètre, est transmis à la session pilote. | Compléter ou retirer la déclaration. |

R1 est classée mineure : il faut une panne de Docker ou un arrêt dans un intervalle court, rien n'est lancé en double et le porteur peut relancer. Le critère 4 étant bloquant, ce classement est à confirmer par la session pilote.

## Non vérifié

- La raison pour laquelle l'agent finit sans compte rendu en service. Si OpenHands annonce une erreur au second essai, elle sera désormais affichée.
- Le comportement avec le vrai fournisseur et le vrai modèle.
- Un arrêt brutal du worker pendant la relance.

## Conclusion

Fusionnable. La fusion revient à la session pilote, après l'accord du porteur.
