# Correction transverse — défauts du pilote réel (S-26, passes 1 à 3), pilotage et API

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse, avant la passe 4 de S-26) |
| Dépend de | correction adaptateur-api (fusionnée, #34) ; aucun jalon |
| Environnement | `CLOUD` (Docker requis pour les tests d'intégration ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-pilote-reel` |
| Recette | `sessions/correction-pilote-reel.recette.md` |
| Session parallèle | `sessions/correction-interface-pilote.md` (interface web) : ne modifie pas `web/` |

## Objectif

Le pilote réel de S-26 reprend en passe 4, **sur le même projet** (workflow de planification en attente d'une escalade), et va de la planification à une session fusionnée avec des agents réels, sans contournement.

## Entrées

- `rapports/26-pilote-reel.md` sur la branche `session/26-pilote-reel` (PR #33) : section « Récapitulatif des défauts à corriger » et détail des passes 2 et 3. **Source de vérité des défauts** : en cas d'écart avec ce fichier, le rapport fait foi.
- `spec/SPECIFICATION.md`, ADR 0011, 0012, 0017, 0018, 0019 ; `rapports/correction-adaptateur-api.recette.md` (réserves R1 à R4).

## Livrables (par priorité)

1. **D-P3-4 (bloquant)** : un adaptateur réel (CLI d'abonnement, moteur neutre) conclut une passe de planification (critique puis plan) comme l'adaptateur simulé. Test qui échoue sur le code actuel. **Compatibilité Temporal** : le workflow de planification du pilote est en cours (en attente d'escalade) ; toute modification du code d'un workflow passe par `workflow.patched` (ou un mécanisme de versionnage du SDK), avec un test de rejeu d'un historique antérieur. Une correction limitée aux activités et adaptateurs est préférable.
2. **D-P3-3** : un échec permanent au démarrage d'une passe (ex. 422 « dépôt hors de l'installation ») n'est plus relancé indéfiniment : erreur non relançable (politique de relance Temporal), passe en échec et escalade Technique qui nomme la cause et l'action du porteur.
3. **D-P3-5** : la planification ne dépend plus de fichiers absents du dépôt produit (`AGENTS.md`, `docs/FORMAT-PLAN.md`) ; le contenu nécessaire est fourni par Cadence (prompt ou fichiers déposés), sans inventer de format.
4. **D-P3-1, D-P3-6** : `passe.agent_id` renseigné ; coût d'une passe d'abonnement en échec rapporté sur la passe.
5. **D-P3-2** : justification de sélection exacte à coût et niveau égaux.
6. **R1 / P2-4, P2-5** : `simule` n'est plus enregistré par le worker de production (seulement en test ou démonstration explicite) et ne contourne plus accès ni budget.
7. **R2, R3, R4** de la recette #34.
8. **P2-8** : racine `/api` réglable dans `cadence-api` (relais Vite, adresse de retour OAuth).
9. **P2-2** : le contrat de l'artefact JUnit `junit` (RG-08) est transmis aux agents et documenté pour le porteur. **P2-3** : permission `workflows` des Apps documentée (`docs/` : action du porteur), et escalade claire si GitHub refuse.
10. **P2-6, P2-7, P2-9** : grille tarifaire (emplacement, `source`), port PostgreSQL de développement, distinction clé Vibe / clé Studio à la déclaration d'un accès `cle_api`.
11. **Procédure de reprise** de la passe 4 de S-26 mise à jour dans le rapport (redémarrage du worker, réponse « Relancer la passe du planificateur »).
12. Rapport `rapports/correction-pilote-reel.md` : pour chaque défaut, corrigé (avec test) ou reporté (avec raison).

## Hors périmètre

- Interface web (`web/`) : session parallèle `correction-interface-pilote`. Si l'interface a besoin d'un champ d'API (modèle choisi, adaptateur, accès d'une passe), **l'exposer ici** et le signaler dans la PR.
- Exigences du porteur sur les quotas (section dédiée du rapport S-26) : session d'évolution distincte.
- La reprise du pilote (S-26, passe 4), qui a lieu sur le poste du porteur.

## Règles

« Ne pas réinventer » : Temporal pour toute relance, attente et minuterie ; bibliothèques déjà en place. Aucun test désactivé, ignoré ni affaibli.
