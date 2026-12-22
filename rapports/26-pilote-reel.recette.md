# Rapport de recette — [S-26] Pilote réel sur le projet jouet

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/26-pilote-reel.recette.md` |
| Type | Recette n° 1 (passe 5) |
| PR | #33 |
| Commit recetté | `091b141` |
| Date | 2026-12-22 |
| Environnement | `CLOUD` (le pilote a tourné en `POSTE`, sur décision du porteur) |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES. Le pilote a bien eu lieu et les traces publiques confirment ses résultats principaux. Trois limites à retenir :

- le journal `evenement` et les mesures internes n'ont pas pu être contrôlés (R1) ;
- le critère d'autonomie est atteint à la lettre, pas dans l'esprit (R2) ;
- les cinq recettes de Vibe reposent sur des essais réels, mais elles ont laissé passer deux pertes de données silencieuses (R3, R4).

## Ce qui a été fait

- Historique complet du bac à sable (48 commits, toutes branches), ses 10 décisions, ses rapports et ses fichiers de session, lus depuis un clone.
- PR #1 à #8, commentaires et 35 exécutions de CI lus sur les **pages web publiques**, par un agent de lecture. L'API GitHub de ce dépôt aurait demandé un accès en écriture, non demandé. Rien n'a été écrit dans le bac à sable.
- Produit installé depuis `main` (`9274fc8`), tests rejoués, chaque commande essayée hors des checklists.
- Affirmations vérifiables des recettes de Vibe rejouées.
- Rapport de la PR relu en entier ; chiffres recalculés et heures comparées aux commits.

## Commandes rejouées

```text
Bac à sable (Python 3.12.3, venv neuf)
  pip install -e ".[dev]" ; python -m pytest       166 réussis, 1 ignoré (test de droits, sans objet pour root)
  même suite, utilisateur non root, pip install .  167 réussis, 0 ignoré
  pytest --collect-only par commit de session      13, 86, 119, 149, 167 tests : conformes aux rapports
  gitleaks 8.30.1 git --log-opts=--all             48 commits, aucune fuite

Cadence (clone de la branche, uv 0.13.13)
  uv sync --frozen ; ruff check ; mypy             aucun écart (277 fichiers typés)
  pytest tests/unitaires --no-cov (en 3 parts)     517 + 382 + 531 = 1 430 réussis
  gitleaks git --log-opts=origin/main..HEAD        15 commits, aucune fuite
```

L'intégration, le bout en bout et les suites web n'ont pas été rejoués ici : la PR n'ajoute qu'un rapport, et la CI les exécute.

## Ce que les traces publiques confirment ou non

| Affirmation du rapport | Constat |
| --- | --- |
| 5 sessions fusionnées, PR #3, #5, #6, #7, #8 | ✅ Fusionnées par l'App Orchestrateur ; le contenu fusionné est celui que la recette a validé |
| CI verte | ✅ 35 exécutions sur 35 réussies, dont `9274fc8` |
| Développement Anthropic, recette Mistral | ✅ pour le fournisseur : signatures « Claude Opus 5.5 » et « Mistral Vibe » dans les commits des cinq sessions. Le modèle exact de Vibe (`mistral-large-4-0`) n'est **pas** prouvé publiquement |
| La recette ne touche pas au code (RG-03) | ✅ Chaque recette n'ajoute que son rapport |
| 12 escalades, dont 10 répondues (1 plan, 2 produit, 1 accès, 6 techniques) | ✅ Les 10 fichiers de `decisions/` donnent cette répartition ; les 2 annulées correspondent aux PR #2 et #4, fermées par le porteur |
| 19 passes ; 9,5901 `usd_cli` ; moyennes 1,92 et 1,34 | ✅ Sommes justes d'après les tableaux ; les valeurs elles-mêmes ne sont **pas vérifiables** ici |
| Heures de fusion, durées des sessions | ✅ À quelques secondes près d'après les commits |
| Journal `evenement`, `projet.termine`, absence d'erreur `TMPRL1100` | ❌ **Non vérifiable** : base et Temporal sur le poste du porteur |
| Coûts, 0 € dépensé, durées internes des passes | ❌ **Non vérifiable**, pour la même raison |

### Le non-vérifiable bloque-t-il ?

Non : cela devient la réserve R1. Le point 2 de la checklist est bloquant et **n'a pas été exécuté comme écrit**. Je ne le compte pas comme réussi. Je ne refuse pas pour autant :

- les résultats qui fondent les critères 1 et 2 (sessions, fusions, fournisseurs, escalades, ordre des faits) ont une preuve publique, écrite par les Apps et indépendante du rapport ;
- aucune contradiction de fond n'est apparue entre ces preuves et le rapport ;
- une correction de la PR n'y changerait rien : seul un accès au poste du porteur lèverait ce point.

Le critère 3 demande que les coûts soient **indiqués** : ils le sont. Leur exactitude repose sur la seule parole de l'agent du pilote.

## Critères d'acceptation

| Critère de `sessions/26-pilote-reel.md` | Résultat | Preuve |
| --- | --- | --- |
| Au moins 4 des 5 sessions fusionnées sans intervention humaine hors escalades prévues | ✅ **à la lettre, de justesse** (4 sur 5, R2) | Analyse ci-dessous |
| Au moins une session développée et recettée par des fournisseurs différents | ✅ | Les cinq |
| Coût total et coût par session indiqués | ✅ | Section « Passe 5 » ; Vibe non mesuré (D-P5-2), exactitude non vérifiée (R1) |
| CI verte, rapport poussé, aucun secret ni détail sensible | ✅ | Checks de la PR, gitleaks, relecture |

### « Sans intervention humaine hors escalades prévues »

| Session | Interventions humaines | Hors escalade ? |
| --- | --- | --- |
| 01 | Deux réponses, dont une à une question née d'un défaut (D-P5-1) ; arrêt du pilote, correction de Cadence (#39) et redémarrage ; abandon de R1 et R2, fermeture de deux PR | **Oui : ne compte pas** |
| 02, 03, 04 | Une réponse chacune, pour autoriser le modèle de recette | Non |
| 05 | Deux réponses : accès GitHub, puis modèle de recette | Non |

Le compte est donc de **4 sur 5**, et non de 5 sur 5 comme le laisse entendre le tableau du rapport, qui abrège le critère en « au moins 4 sessions sur 5 fusionnées ». La PR, elle, cite le critère en entier et énumère les interventions.

Ce résultat est à lire avec trois faits :

- **Aucune session n'est allée au bout sans le porteur** : 0 sur 5.
- **10 des 12 escalades viennent de Cadence, pas du projet** : critique refusée (D-P3-4), session 01 rejetée (D-P4-2), « laisser bloquée » qui relance (D-P5-1), R1 et R2 (D-P4-1), accès GitHub (D-P5-5), quatre recettes sans modèle admis (D-P5-4). Seules deux étaient de vraies décisions de porteur : la question Q2 et l'approbation du plan.
- Le porteur a aussi exclu `mistral-large-4` dans Réglages pour que la recette aille à Vibe. C'est un réglage hors escalade, valable pour tout le projet. Sans lui, les sessions auraient probablement été fusionnées, mais avec un autre recetteur.

L'escalade « aucun candidat » est prévue par la spécification (§ 3.5, point 5) : d'où le critère atteint à la lettre. Le pilote prouve que Cadence **sait mener** un projet à son terme. Il ne prouve pas encore qu'il le fait **seul**.

## Qualité du produit livré

Les cinq exigences de `spec/SPECIFICATION.md` sont satisfaites dans l'usage courant : version, saisie relue à l'identique (accents, espaces, sauts de ligne), recherche, export, guide dont les exemples sont exacts. Le code est court et lisible, les tests nombreux. Les essais hors checklist trouvent pourtant ceci :

| # | Gravité | Défaut | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| P1 | **majeur, perte de données** | `exporter` vers le fichier du carnet détruit toutes les notes et annonce un succès | `CARNET_FICHIER=a.json carnet ajouter "précieuse"` puis `CARNET_FICHIER=a.json carnet exporter a.json` | Refus, code 1 | « Notes exportées », code 0 ; ensuite le carnet n'est plus lisible |
| P2 | **majeur, perte de données** | Des ajouts simultanés se perdent, chacun annonçant « Note ajoutée. » | 20 `carnet ajouter` lancés ensemble (`xargs -P20`), trois essais | 20 notes | 18, 20 et 20 annoncées ; **11, 8 et 9** conservées. Avec deux ajouts seulement : une note perdue 5 fois sur 20 |
| P3 | mineur | Si le carnet est un lien symbolique, il est remplacé par un fichier ordinaire ; le fichier visé n'est plus mis à jour | `ln -s d/r.json lien.json`, puis `ajouter` | Fichier visé mis à jour | Deux carnets divergents, sans message |
| P4 | mineur | Trace Python quand le lecteur ferme le tube, ou quand la sortie n'accepte pas un caractère | `carnet lister \| head -1` sur un gros carnet ; `PYTHONIOENCODING=latin-1 carnet lister` avec « — » | Arrêt propre ou message en français | `BrokenPipeError`, `UnicodeEncodeError` |
| P5 | mineur | Certains carnets invalides échappent au message en français (critère 5 de la session 02) | JSON de 200 000 crochets ouvrants ; entier de 5 000 chiffres ; texte `"\ud800"` | Message en français, code 1 | `RecursionError`, `ValueError`, `UnicodeEncodeError` |
| P6 | mineur | Un texte ou un terme comme `-x` est refusé avec un message trompeur ; `--` n'est pas documenté dans le guide | `carnet ajouter "-x"` | Note ajoutée, ou aide claire | « the following arguments are required: texte » |
| P7 | mineur | `ajouter` efface sans prévenir les champs inconnus d'une note | `[{"texte":"a","date":"2026"}]`, puis `ajouter` | Champs conservés, ou refus | `date` supprimé |

Le développeur (Claude) avait déclaré dans ses rapports l'absence de verrou (P2), le cas du tiret (P6) et l'écriture non atomique de l'export. **P1 n'est signalé nulle part.** P2 figure dans le rapport de la session 02, mais pas dans la liste « non vérifié » de sa PR.

## Qualité des recettes de Vibe

**Ce sont de vraies recettes, pas des approbations de façade.** Ce que j'ai rejoué concorde :

- les nombres de tests des cinq sessions sont exacts ;
- l'essai négatif de la session 05 (commande `essai` non documentée) donne bien 4 échecs, dont celui qui nomme « essai » ;
- les comptages de titres et d'exemples du guide sont exacts au chiffre près ;
- les limites sont dites : l'artefact JUnit n'a pas pu être ouvert.

**Elles restent pourtant faibles comme filet de sécurité :**

- **Elles ne cherchent guère hors de la checklist.** Deux essais ajoutés en session 02, un rejeu indépendant des exemples en session 05, presque rien en 03 et 04. La checklist vient du planificateur, du même modèle que le développeur : un angle mort commun n'est pas rattrapé.
- **Elles ne pèsent pas les risques déjà déclarés.** Le rapport de développement de la session 02 signale l'absence de verrou et celui de la session 04 l'écriture non atomique ; aucune des deux recettes n'en parle.
- **Zéro défaut et zéro réserve en cinq recettes**, alors que P1 et P2 méritaient au moins une réserve. P1 se trouve en essayant une seule fois la commande sur le carnet lui-même.
- **Une preuve fausse** : la recette 02 affirme deux fois que `main` compte 11 tests ; il y en a 13. Sans effet sur le verdict.

« 5 validées sur 5 du premier coup » mesure donc la conformité à la checklist, pas la qualité du recetteur. Ce taux ne doit pas suffire à relever le niveau de Vibe en recette, ce que prévoit déjà `sessions/correction-pilote-passe-5.md`.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 21, 22, 24 ; H01 et H03 levés |
| Périmètre respecté | ✅ | Un seul fichier : `rapports/26-pilote-reel.md` |
| CI verte, tests rejoués | ✅ | Tests unitaires rejoués ici ; le reste par la CI, revérifiée juste avant la fusion |
| Aucun test désactivé | ✅ | Aucun dans la PR ; dans le bac à sable, un seul `skipif`, justifié (root) |
| Aucun secret | ✅ | gitleaks et recherche manuelle : noms de variables seulement |
| Aucune donnée réelle, aucun document tiers | ✅ | |
| Éléments « non vérifié » listés | ✅ | Dans la PR |
| Journal de `ROADMAP.md` complet ; la PR ne le modifie pas | ✅ | Cinq passes consignées ; l'erreur de la passe 4 est corrigée ouvertement |
| Aucun détail sensible d'infrastructure | ✅ | Adresses locales et nom de test seulement. Le rapport raconte l'exposition d'un secret TOTP dans une capture : la valeur n'y est pas et ce secret est déclaré invalidé |
| `organisation_id`, `docs/DESIGN.md` | sans objet | Aucun code |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Relire la PR et l'historique du bac à sable | oui | ✅ | Ci-dessus |
| 2 | Cohérence du rapport avec le journal `evenement` | oui | ⚠️ **non exécuté** | Base inaccessible ; remplacé par les traces publiques, cohérentes (R1) |
| 3 | Chaque critère d'acceptation vérifié | oui | ✅ avec R1 et R2 | Tableau des critères |
| — | Essai négatif : un cas limite non couvert | — | ✅ | P1 à P7 |

## Réserves et suites proposées

| # | Réserve | Suite proposée |
| --- | --- | --- |
| R1 | Journal `evenement`, coûts et durées internes non vérifiés | Sur le poste du porteur : joindre un export en lecture seule, sans secret, de `passe`, `cout`, `escalade` et `evenement`. À terme, le rapport final de projet (S-29) devrait le produire |
| R2 | Autonomie atteinte à la lettre seulement : 0 session sur 5 sans le porteur, 10 escalades sur 12 dues à Cadence | Corrections déjà planifiées (passe 5). Mesurer au prochain projet les **escalades évitables par session** |
| R3 | Recettes de Vibe fiables sur la checklist, faibles au-delà | Dans la consigne de recette : au moins un essai hors checklist par commande, et un avis sur chaque risque déclaré par le développeur. Évaluer les recetteurs sur des défauts connus : P1 et P2 en font deux bons cas |
| R4 | Défauts P1 à P7 du produit livré | Au choix du porteur : une bonne matière pour la première itération de S-29. Rien à corriger dans Cadence |
| R5 | Inexactitudes mineures du rapport | Voir ci-dessous ; sans effet sur les conclusions |

Détail de R5 :

- « six commits sur `main` : quatre décisions et cinq fusions » : la somme est fausse, et le bac à sable montre **six** décisions et cinq fusions pendant la passe 5, donc onze commits. La conclusion (aucune fausse réparation) en sort renforcée.
- La passe 01-3 « se termine » à 19:36, alors que son commit date de 17:06. L'écart s'explique sans doute par l'arrêt du worker entre les deux passes, mais le rapport ne le dit pas.
- La réponse sur la recette de la session 05 est notée 21:24 ; sa décision est commitée à 21:23:08.
- Le critère d'autonomie est abrégé dans le tableau final, ce qui masque la question traitée en R2.
- La PR portait encore le label `session:en-cours`.

Les défauts D-P5-1 à D-P5-6 et I12 sont pris en charge par `sessions/correction-pilote-passe-5.md`, la clôture de projet par `sessions/29-cloture-projet.md` : ils ne sont pas comptés comme oubliés.

## Écarts par rapport au prompt de session

- Point 2 de la checklist non exécuté comme écrit (R1).
- Environnement `CLOUD`, sans la pile du pilote.

## Non vérifié / hypothèses

- Journal `evenement`, coûts, jetons, durées internes, état de Temporal et de l'archive des volumes.
- Modèle exact utilisé par Vibe.
- Contenu des artefacts `junit` et journaux de CI du bac à sable.
- « 13 valeurs de secrets cherchées dans les journaux, 0 occurrence » : affirmation de la PR, non contrôlable ici.

## Problèmes rencontrés

Aucun blocage.

## Conclusion

Fusionnable : les critères sont atteints, le rapport est honnête sur les défauts, et ce qui n'a pas pu être vérifié est énoncé.

## Prochaine étape

Correction transverse de la passe 5, puis session 29. S-27 attend la session 29, par décision du porteur, et le jalon H02.
