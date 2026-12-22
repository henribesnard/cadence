# Rapport de recette — [Correction transverse] Pilote réel, passe 5

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilote-passe-5.recette.md` (version de `main`, avec le point 4 bis) |
| Type | Recette n° 1 |
| Date | 2026-12-22 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD` (Docker) |
| Secrets utilisés | aucun |
| Branche | `session/correction-pilote-passe-5` |
| PR | #40 |
| Commit recetté | `bae4661` |
| **Verdict** | **VALIDÉE AVEC RÉSERVES** |

## État à la fin de la session

Recette terminée. Aucun défaut bloquant. Deux réserves à connaître : la règle de niveau des recetteurs s'écarte de la lettre de `spec` § 3.5 (**décision du porteur attendue**), et l'option « Faux positif vérifié » n'empêche pas la même alerte de revenir.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | sans erreur (280 fichiers typés) |
| Tests unitaires et d'architecture | 1 483 passés |
| Intégration : pilotage / API, base, contrôles, migrations / bac à sable, abonnements, moteur neutre | 146 / 146 / 34 passés |
| `pytest tests/bout_en_bout` | 8 passés |
| Web : client d'API, lint, typage, `pnpm build`, Vitest | à jour, sans erreur, 177 passés |
| `pnpm test:e2e` / `test:e2e:api` / `test:e2e:bout-en-bout` | 67 / 83 / 2 passés ; un premier lancement de `test:e2e`, simultané à la suite API, n'a pas démarré (serveur local), relancé seul : vert |
| `gitleaks git --log-opts="HEAD"` | aucune fuite |
| CI de la PR sur `bae4661` | 8 contrôles sur 8 verts |

J'ai ajouté mes propres essais hors dépôt (projets complets, réponses croisées, session de l'interface, rejeu). Aucun n'est poussé.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-26 (#33) et corrections précédentes |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | Les attentes modifiées correspondent à des textes et à un numéro de migration changés à dessein |
| Aucun secret | ✅ | gitleaks et relecture du diff |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal complet ; la PR ne modifie ni `ROADMAP.md` ni `README.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; écrans conformes à `docs/DESIGN.md` | ✅ | Aucune nouvelle table : la migration 0011 ajoute des colonnes à une table existante |
| « Ne pas réinventer » | ✅ | Attentes et reprises par Temporal, session par le middleware de Starlette |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | D-P5-4 : une seule décision pour le projet | oui | ✅ | Voir « Point 1 » |
| 2 | D-P5-1 : chaque option fait ce qu'elle dit | oui | ✅ avec réserve R2 | Voir « Point 2 » |
| 3 | I12 : session de l'interface | oui | ✅ | Voir « Point 3 » |
| 4 | Autres défauts | oui | ✅ | Tests de la PR rejoués ; images construites et essayées (voir plus bas) |
| 4 bis | Risques transmis, essais exigés, aucune recette correcte rejetée | oui | ✅ | Voir « Point 4 bis » |
| 5 | RG-02 et RG-10 entières | oui | ✅ | Développement et recette toujours par des modèles différents, y compris avec l'accord pour tout le projet ; élément « non vérifié » reformulé toujours publié |
| 6 | Rejeu d'historiques d'avant la PR | oui | ✅ | Voir « Point 6 » |
| 7 | Suite, bout en bout, CI, aucun test affaibli | oui | ✅ | Commandes ci-dessus |
| 8 | Interface à 1 280 px et sur mobile | non | ✅ | Captures regardées, claires et sombres : aucune colonne coupée, modèles « Dév. » et « Recette » distincts, annonces et bouton de reprise lisibles à 390 px |

### Point 1 — Projet de 5 sessions, catalogue du pilote jamais évalué

- Avec les vrais noms de modèles : **une seule escalade de niveau**, 5 sessions fusionnées. Sessions de complexité 1 : aucune décision demandée. Complexité 2 ou 3 : une.
- Révocation par l'API pendant le projet : la session suivante **repose la question** et ne lance aucune passe. L'accord et la révocation sont au Journal. Révoquer sans accord donne 409.
- Trois réponses « pour tout le projet » envoyées en même temps : aucune perte, aucune escalade en trop.

### Point 2 — Option d'escalade → effet réel (tableau refait)

« Essai » : effet observé en exécution. « Code » : lecture du code qui écrit l'option et de celui qui traite la réponse.

| Escalade | Option | Effet réel | Vérifié par | Avis |
| --- | --- | --- | --- | --- |
| Aucun modèle | Remède, puis reprendre | Reprise et nouveau choix ; la question revient si le remède n'est pas fait | code | conforme |
| | Niveau inférieur pour cette session | Vaut pour cette session | essai | conforme |
| | Niveau inférieur pour tout le projet | Débloque les sessions arrêtées par la même question ; vaut pour les suivantes ; révocable | essai | conforme |
| | Laisser la session bloquée | Reste bloquée, même si une autre session obtient l'accord pour le projet ; reprise depuis sa fiche ; trois clics font une seule reprise | essai | conforme |
| Sécurité | Secret réel ou dépendance vulnérable : corriger, puis reprendre | Reprise ; le remède est à la charge du porteur | code | conforme |
| | **Faux positif vérifié : reprendre** | La session reprend, mais **la même alerte revient à chaque passe** | essai, 3 fois sur 3 | **réserve R2** |
| RG-05, RG-06, agent bloqué, changement de spécification | Réponse libre | Reprise avec la réponse | essai (RG-06), code | conforme |
| Question d'un agent | Options de l'agent | Réponse transmise ; rien n'est exécuté, et l'escalade le dit | code | conforme (cas limite m3) |
| Attente de fusion | Aucune | Information | code | conforme |
| Planification en échec, plan non conforme | Relancer / Abandonner | Nouvelle passe / fin sans plan | code | conforme |
| Approbation du plan | Approuver / Modifier soi-même / Rejeter | Approbation / attente / plan en vigueur gardé | code | conforme |
| Questions sur la spécification | Options ou réponse libre | Transmise à la passe de plan | code | conforme |
| Budget | Relever la limite / Attendre / Basculer / Ne rien changer | À faire dans Réglages / automatique / automatique / rien ; le texte le dit | code | conforme (détail m1) |

### Point 3 — Session de l'interface

- La prolongation repousse la fin de 30 minutes et garde l'identité, la date de connexion et la génération : la limite de 12 h ne bouge pas.
- **Flux SSE réel** : un onglet laissé ouvert ne reçoit aucun nouveau cookie. Le serveur ferme le flux à l'échéance et refuse la reconnexion (401).
- Il n'y a pas de jeton CSRF dans Cadence : la protection repose sur le contrôle d'origine et `SameSite=Lax`. Une prolongation demandée depuis une autre origine est refusée (403).
- Attributs du cookie conservés après prolongation. Cookie falsifié : 401. Cookie d'avant la PR : accepté jusqu'à son échéance, sans prolongation ; il faut donc se reconnecter une fois.

### Point 4 bis — Recette sans essai hors checklist

| Compte rendu de recette | Effet |
| --- | --- |
| Favorable avec essais, sans code de risque, avec un code en minuscules ou plusieurs codes | accepté ; un risque non cité est seulement signalé au Journal |
| Favorable, sans essai (champ absent ou liste vide) | refait, avec le motif |
| REFUSÉE, sans essai | **accepté tout de suite**, correction lancée |
| Recette lancée avant la règle | jugée selon l'ancienne règle |
| `essais` mal formé (textes au lieu d'objets, champ inconnu, `null`) | format rappelé à l'agent dans la même passe, puis échec technique s'il persiste |

Un agent qui ne déclare jamais d'essai **ne boucle pas sans fin** : deux recettes, puis une escalade ; après la réponse du porteur, trois recettes au plus, puis l'escalade RG-06 avec le motif.

### Migration 0011

Base peuplée par le code de `main` (un projet terminé, un en cours avec trois escalades ouvertes ; 13 passes, 132 événements) : aller, retour, aller sans erreur. Schéma identique au retour, données inchangées à chaque étape.

### Point 6 — Rejeu et mise à jour en cours de projet

- **32 historiques sur 32** produits par `main` d'avant la PR se rejouent sans écart, dont un projet terminé.
- Contre-épreuve : si l'on retire l'un ou l'autre des deux `workflow.patched`, le rejeu échoue. L'essai détecte donc bien un écart.
- Projet commencé avec `main`, puis repris par le worker de la PR sur un vrai Temporal : il va au bout, 5 sessions fusionnées. Les 22 historiques obtenus se rejouent.

### Images de passe

`passe-vibe` et `passe-claude-code` construites, puis essayées avec l'utilisateur d'une vraie passe et la racine en lecture seule : `uv` 0.13.13, Python 3.12.16, `git` 2.39.5, `curl` 7.88.1. En cloud, la construction passe par la procédure de `docs/DEVELOPPEMENT.md` ; les Dockerfiles sont ceux du dépôt.

## Réserves

### R1 — Le niveau d'un recetteur ne monte plus avec les résultats réels (décision du porteur)

- **Écart** : `spec` § 3.5, point 2, dit que le niveau « est mis à jour en continu par les résultats réels ». Pour la recette, la PR ne garde que la baisse. Le développeur l'a déclaré et motivé : l'ancienne règle récompensait un recetteur qui valide tout.
- **Effet sur les niveaux enregistrés** : les niveaux sont recalculés après chaque verdict. Un recetteur passé au niveau 2 par l'ancienne règle **redescend à 1 au prochain verdict**. Mesuré : cinq recettes avec verdict donnaient 2, elles donnent 1.
- **Conséquence** : les sessions de référence de la recette s'arrêtent à la complexité 1. Aucun recetteur ne peut donc dépasser le niveau 1, et tout projet comportant une session de complexité 2 ou 3 demande l'accord du porteur, une fois par projet.
- **Mon avis** : le choix est prudent et n'affaiblit aucun contrôle, donc non bloquant. **À décider** : modifier `spec` § 3.5 pour l'entériner, ou planifier une mesure fiable (suite 1 du développeur).

### R2 — « Faux positif vérifié : reprendre la session » n'a pas d'effet durable

- **Reproduction** : une ligne signalée à tort par gitleaks dans la PR, puis répondre « Faux positif vérifié ».
- **Attendu** : la session continue. **Obtenu** : elle reprend, puis la même escalade revient à la passe suivante, tant que la ligne est dans le diff. Aucune dérogation n'est enregistrée.
- Le rapport de développement note cette option « conforme ». Le comportement existait avant la PR et va dans le sens sûr : rien n'est fusionné. Non bloquant.
- **En attendant** : demander dans le commentaire de la réponse que l'agent réécrive la ligne.

### Détails mineurs

- **m1** : pour un quota atteint sans autre accès, la recommandation affichée devient « Ne rien changer ».
- **m2** : une docstring est mal placée dans `pilotage/session.py`, près de `_risques` et `_motifs_rejet`.
- **m3** : si un agent écrivait lui-même une option au libellé identique à « Laisser la session bloquée » ou à celui du niveau inférieur, Cadence l'appliquerait, alors que le texte dit qu'aucune option n'est exécutée (lecture du code).

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- Comportement de Claude Code et de Vibe réels avec la nouvelle consigne, et jetons d'une vraie passe Vibe : aucun appel réel dans cette recette. À observer à la prochaine passe du pilote.
- `essais` mal formé : essayé sur l'analyseur du compte rendu, pas dans une passe complète.

## Suites proposées

1. Trancher R1 ; évaluer les recetteurs sur des défauts connus.
2. Enregistrer une dérogation limitée à l'alerte jugée faux positif (R2).
3. Reprendre les suites 2 à 4 du rapport de développement.

## Conclusion

Fusionnable : les critères bloquants sont atteints et les deux réserves ne retirent aucune protection.

## Prochaine étape

Fusion par l'agent de recette, puis session 29. Le porteur tranche R1 et met à jour son poste (`docs/DEVELOPPEMENT.md`, « Reprendre un projet en attente »).
