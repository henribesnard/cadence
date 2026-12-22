# Correction transverse — défauts de la passe 4 du pilote réel (S-26)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse, avant la passe 5 de S-26) |
| Dépend de | corrections #35, #37 et #38 (fusionnées) ; aucun jalon |
| Environnement | `CLOUD` (Docker requis pour les tests d'intégration et de bout en bout ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-pilote-passe-4` |
| Recette | `sessions/correction-pilote-passe-4.recette.md` |

## Objectif

En passe 5, **sur le même projet**, une session développée par un agent réel passe en recette, puis est fusionnée, sans contournement. Trois passes de suite se sont arrêtées sur un défaut que les agents simulés ne montraient pas : cette session cherche aussi les blocages suivants **avant** le porteur.

## Entrées

- `rapports/26-pilote-reel.md` sur la branche `session/26-pilote-reel` (PR #33) : tableau « Pilote réel, passe 4 » et section « Passe 4 ». **Le rapport fait foi.**
- `spec/SPECIFICATION.md` (§ 2.5, 3.5, RG-02, RG-06, RG-08 à RG-12), ADR 0007, 0013, 0018.
- `rapports/correction-interface-reserves.recette.md` : réserves V1 à V6 et procédure de reprise.

## Contrainte : reprise du projet en cours

Les workflows du porteur sont en attente (`ProjetWorkflow`, `SessionWorkflow` 01 à 05, escalade « Aucun modèle disponible »). Les règles du domaine (`domaine/etats`, `pilotage/regles.py`) s'exécutent **dans** les workflows : changer RG-06, RG-10 ou RG-12 change les décisions rejouées. Toute modification qui change une décision ou une commande passe par `workflow.patched`, avec un test de rejeu d'historiques produits par le code de `main` : session rejetée deux fois par RG-10 puis bloquée sans modèle, projet avec une réparation abandonnée. Après la reprise, une réponse à l'escalade doit permettre à la session 01 d'aller au bout.

## Livrables (par priorité)

1. **D-P4-2 (bloquant)** : RG-10 est satisfaite sans exiger d'un agent réel une copie mot pour mot. La règle n'est ni supprimée ni affaiblie : tout « non vérifié » du compte rendu reste listé dans la PR. Piste à privilégier : l'Orchestrateur publie lui-même dans la PR la liste du compte rendu (publication idempotente). Pas de comparaison approximative de textes.
2. **D-P4-4** : tant qu'aucun modèle n'est évalué, un double échec ne bloque pas le projet sans issue. L'option « accepter un niveau inférieur » est réellement appliquée. L'escalade dit la vraie cause. Décision consignée dans l'ADR 0018 ; si la spécification doit changer, s'arrêter sur ce point et le signaler à `@parent`.
3. **D-P4-3** : un rejet en fin de passe a un motif, visible dans la fiche et le Journal ; l'agent suivant le reçoit dans son prompt.
4. **D-P4-1** : une CI de `main` en cours n'est pas lue comme rouge ; aucune fausse réparation (RG-12).
5. **D-P4-5** : l'ordre de passe cite le fichier de session du plan.
6. **Recherche des blocages suivants** : un essai de bout en bout où l'adaptateur se comporte comme un agent réel (reformule, écrit un corps de PR libre, CI lente, rapport au nom attendu, consommation en `usd_cli`), du développement à la fusion en passant par la recette, un refus et une correction. Relire chaque garde entre la fin d'une passe et la fusion, et lister dans le rapport celles qui supposent un agent « parfait » : corrigées, ou justifiées.
7. **Fournisseurs différents** : vérifier que la recette d'une session peut être confiée à un autre fournisseur que son développement avec le catalogue du pilote (Claude par abonnement, Vibe, clé Studio), comme l'exige un critère de S-26, et dire au porteur comment l'obtenir.
8. **I11** et V4 : consommation d'un abonnement affichée par session et dans le Journal, au lieu de « 0,00 € » seul. **D-P3-2** étendu au développement et à la recette.
9. **D-P4-6** : tests exécutables dans le conteneur de passe Claude Code pour un projet Python ; lecture du résultat de CI par une voie autorisée. Aucun élargissement du proxy de sortie sans justification dans l'ADR 0009 ; sinon, reporté avec la raison.
10. **D-P4-7, V3, V5, V6**.
11. **D-P4-8** : procédure de reprise de la passe 5, unique et complète (variables par leur nom, réseau de la terminaison TLS, réponse à donner à l'escalade de la session 01, PR #2 du bac à sable), à la fin du rapport.
12. Rapport `rapports/correction-pilote-passe-4.md` : pour chaque défaut, corrigé (avec test) ou reporté (avec raison).

## Hors périmètre

- Exigences du porteur sur les quotas : session d'évolution distincte.
- La passe 5 elle-même, sur le poste du porteur.

## Règles

« Ne pas réinventer » : Temporal et les bibliothèques en place. Aucun test désactivé, ignoré ni affaibli. Attentes des tests sur condition bornée, jamais sur une pause fixe.
