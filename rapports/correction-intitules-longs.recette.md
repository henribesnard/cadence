# Rapport de recette — Correction transverse, intitulés longs du plan

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-intitules-longs.recette.md` |
| Type | Recette n° 1 |
| PR | #62 |
| Commit recetté | `5e15960` |
| Date | 2027-01-01 |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES`, **sous condition d'une CI verte** sur le commit de ce rapport ; confirmé en commentaire de la PR |

## Commandes rejouées

PostgreSQL 16 et Temporal 1.10.1 du compose de développement ; `uv sync --frozen`.

- `pytest` import, migrations, base, schéma, contraintes : 43 réussis.
- `pytest` `test_planification.py` et `test_jalons.py` : 22 réussis, puis 3 échecs dans `test_jalons.py` dus à `gitleaks`, absent de mon conteneur. Une fois installé (version de la CI), les 3 réussissent, sur la PR comme sur la version précédente.

## Checklist spécifique

| # | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | oui | ✅ | Plan lu puis importé par le vrai code. Version précédente, base en 0020 : jalon de 338 caractères et titre de session de 338 refusés (`value too long for type character varying(300)`). PR, base en 0021 : importés entiers, de même à 20 000 caractères. |
| 2 | oui | ✅ | Voir ci-dessous. |
| 3 | oui | ✅ | Base de démonstration (7 sessions, 2 jalons, 9 événements) : empreinte de toutes les données identique en 0020, en 0021 et après descente ; `alembic check` sans écart ; colonnes toujours obligatoires. Intitulés de 1 000 caractères coupés à 300 à la descente, sans erreur. |
| 4 | non | réserve R1 | Numéro, code de jalon et environnement sont bornés par le contrôle du plan, avant l'approbation ; les fichiers déclarés n'ont pas de limite (5 000 caractères importés) ; la branche est coupée à 40 caractères de titre ; l'import d'une approbation ne lit pas de journal. Reste l'octet nul. |
| 5 | non | ✅, réserve R2 | 1 000 caractères, 1 280 et 390 px : « Plan », accueil, fiche et panneau de session sans débordement ni texte coupé. Courriel : texte entier, objet abrégé ; notification courte abrégée. |
| 6 | oui | CI en attente | Sur `5e15960`, à l'écriture du rapport : 8 contrôles verts, 6 en cours, aucun échec ; ce commit relance la CI complète. Aucun essai retiré ni affaibli : un essai ajouté, deux numéros de révision mis à jour. |

### Point 2, avec Temporal réel

Deux processus distincts, sur la même base et le même serveur Temporal (temps réel) ; dépôt GitHub et agents simulés.

1. Worker de la version précédente, base en 0020. Le plan proposé reçoit un objet de jalon de plus de 300 caractères et un titre de session long, puis est approuvé, deux fois de suite (double clic).
2. PR `[PLAN]` fusionnée, aucune session, `enregistrer_approbation` à sa 4ᵉ tentative. Worker tué (SIGKILL).
3. Migration 0021, puis worker de la PR. **Aucune approbation, aucun signal, aucun geste sur Temporal.**
4. 11 secondes après : planification terminée, 4 sessions importées, objet du jalon entier (371 caractères), plan `APPROUVE`, pilotage en cours, session 01 lancée.
5. Une seule fois : un événement `plan.approuve`, un `plan.importe`, un démarrage du pilotage, une exécution. Aucune erreur de rejeu dans l'historique.

L'attente entre deux tentatives est plafonnée à une minute : en service, la reprise est attendue environ une minute au plus après le démarrage du worker.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | aucune |
| Périmètre respecté | ✅ | migration, modèle, essais, une ligne de documentation, rapport |
| CI verte, tests rejoués | CI en attente | essais rejoués localement ; résultat de la CI dans le commentaire de la PR |
| Aucun test désactivé | ✅ | |
| Aucun secret, donnée réelle ou détail d'infrastructure | ✅ | diff relu, `gitleaks` vert |
| Éléments « non vérifié » listés | ✅ | reprise automatique : prouvée ici |
| Journal de `ROADMAP.md` complet ; non modifié par la PR | ✅ | |
| Nouvelle table, nouvel écran | sans objet | |

## Réserves et suites proposées

| # | Gravité | Description |
| --- | --- | --- |
| R1 | mineur, antérieur à la PR | Un octet nul écrit dans le YAML (`objet: "a\0b"`), dans l'objet d'un jalon, un titre ou un fichier déclaré, passe le contrôle du plan puis fait échouer l'import après l'approbation, sans fin. Très improbable. Attendu : le refuser au contrôle du plan. |
| R2 | confort | Un intitulé de 1 000 caractères s'affiche en entier, en gras : la carte du jalon dépasse la hauteur de l'écran. Attendu : replier au-delà de quelques lignes. |

Non vérifié : la réaction de GitHub réel à un titre de commit de fusion très long (le titre d'une session y est repris en entier).

## Conclusion

Fusionnable dès que la CI est verte : les points bloquants 1 à 3 passent, et une approbation bloquée aboutit seule après la mise à jour. Fusion laissée à la session pilote, avec l'accord du porteur.
