# ADR 0023 — Élargir le périmètre d'une session, sur décision du porteur

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (correction « essai de livraison », en attente de recette) |
| Date | 2026-12-23 |
| Contexte | `spec/SPECIFICATION.md` § 2.6, RG-08 ; ADR 0006, 0008, 0013 ; défaut DP-12 de `rapports/29-essai-poste.md` |

## Contexte

Deux sessions de l'essai réel ont été bloquées par un test qu'une session précédente avait livré : il figeait ce que la session devait changer, et ne figurait pas dans ses fichiers déclarés. Toutes les options de l'agent modifiaient ce fichier : le contrôle de périmètre les aurait rejetées. La seule issue était de corriger `main` à la main.

## Décisions

1. **Prévenir au plan.** Le format du plan demande de déclarer, dans la session qui change un comportement, les tests et la documentation existants à adapter (`docs/FORMAT-PLAN.md`).
2. **Un champ structuré.** L'agent bloqué nomme les fichiers dans `fichiers_hors_zones` de son compte rendu. Aucun chemin n'est déduit d'un texte libre pour autoriser.
3. **Une option exécutée par Cadence.** « Autoriser ces fichiers pour cette session » est ajoutée en tête par le code. Seul le choix de cette option élargit : un commentaire libre, même identique, n'élargit rien. La session garde les fichiers accordés dans l'état de son workflow ; ses consignes, ses contrôles et sa recette les reçoivent. Les autres sessions et le plan ne changent pas. Le journal porte `session.perimetre_elargi`.
4. **Garde-fous** (`domaine/perimetre.py`, code pur). Un fichier précis par entrée, jamais un dossier ni un motif, 20 au plus. Chemins protégés jamais proposés : `.github/`, `sessions/`, `rapports/`, `decisions/`, `livraisons/`, `spec/`, `ROADMAP.md`, `AGENTS.md`, `CLAUDE.md`. RG-08 ne change pas : un test supprimé, ignoré ou affaibli est rejeté dans un fichier autorisé comme ailleurs.
5. **Pas d'option impraticable.** Une option d'agent qui touche un fichier hors des zones, ou qui retire un test, est écartée des choix et citée dans le contexte avec sa raison.
6. **`main` corrigée pendant l'attente.** La passe suivante commence par intégrer `main` : une correction posée par le porteur est prise en compte, sans conflit artificiel.

## Écarté

- Élargir sans demander, ou par une décision de l'agent : le périmètre protège les autres sessions.
- Modifier le plan en cours : une replanification complète pour un fichier, et un effet au-delà de la session.

## Conséquences

- Aucune migration : la décision est consignée comme les autres (RG-11), l'état est dans le workflow.
- Une escalade ouverte avant la mise à jour garde ses anciennes options. Si aucune ne convient, la réponse relance l'agent, qui nomme alors les fichiers ; la question suivante propose l'autorisation.
- Reconnaître dans le texte d'une option un fichier hors zones est une heuristique : elle évite des choix voués à l'échec, le contrôle de périmètre reste le juge.
