# Prompts

Gabarits Jinja2 des ordres de passe (`spec/SPECIFICATION.md` § 3.8), rendus par `cadence.prompts.gabarits`. Ils sont écrits pour n'importe quel modèle : aucune syntaxe ni balise propre à un fournisseur (contrôlé par `backend/tests/unitaires/prompts/test_gabarits.py`).

| Fichier | Rôle |
| --- | --- |
| `planification.md.j2` | Planificateur (session 22) : étape `critique` (rapport `sessions/critique.yaml`), puis étape `plan` (sessions, recettes, PR `[PLAN]`) avec les réponses du porteur et les erreurs du contrôle précédent |
| `developpement.md.j2` | Passe de développement d'une session |
| `recette.md.j2` | Passe de recette (agent distinct, ne pousse que son rapport) ; reçoit les risques déclarés par le développeur et exige des essais hors checklist |
| `recette_finale.md.j2` | Recette finale (session 29) : le produit entier sur le commit livré, sans rien pousser ; rend le verdict, les défauts et le guide de test du porteur |
| `correction.md.j2` | Passe de correction après une recette |
| `mise_a_jour.md.j2` | Fusion de `main` dans la branche en conflit |
| `synthese_escalade.md.j2` | Question au porteur de projet, rédigée à partir des éléments bruts |
| `rappel_compte_rendu.md.j2` | Relance unique quand le compte rendu est absent ou invalide |
| `_github.md.j2`, `_ouvrir_pr.md.j2`, `_reprise.md.j2` | Accès à GitHub avec les outils de l'image, ouverture d'une PR, intégration de `main` au début d'une reprise ; incluses par tous les gabarits concernés, planification et recette finale comprises |
| `_regles.md.j2`, `_session.md.j2`, `_compte_rendu.md.j2` | Parties communes incluses par les gabarits ci-dessus |
| `_sessions_suivantes.md.j2` | Sessions du plan encore à faire, lues en base : un test ne fige pas ce qu'elles doivent changer, et la recette le vérifie (RP-20) |
| `_format_plan.md.j2` | Format du plan et du rapport de critique remis au planificateur, recopié mot pour mot de [`docs/FORMAT-PLAN.md`](../docs/FORMAT-PLAN.md) (le dépôt produit ne contient pas la documentation de Cadence) ; un test interdit toute divergence |
| `modeles/AGENTS.md.j2` | Fichier de règles unique posé dans chaque dépôt produit |
| `references/*.yaml` | Sessions de référence pour évaluer les modèles (session 21) |

La **version** d'un gabarit est l'empreinte SHA-256 de son texte et de celui des parties qu'il inclut : elle change dès qu'un caractère change, sans numéro à tenir à la main. Chaque passe enregistre le nom du gabarit, cette version, le prompt rendu et le modèle utilisé (table `passe`). Détails : [`docs/adr/0010-prompts-et-compte-rendu.md`](../docs/adr/0010-prompts-et-compte-rendu.md).
