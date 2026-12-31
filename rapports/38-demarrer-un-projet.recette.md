# Rapport de recette — [S-38] Démarrer un projet sans tout ressaisir

| Champ | Valeur |
| --- | --- |
| Session | `sessions/38-demarrer-un-projet.recette.md` |
| Type | Recette n° 1 |
| PR | #60 |
| Commit recetté | `d7eb81c` |
| Date | 2026-12-31 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD` (Docker, PostgreSQL, Temporal) |
| Secrets utilisés | aucun |
| Branche | `session/38-demarrer-un-projet` |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Refusée, non fusionnée. Le parcours principal, la migration, le cloisonnement et le cycle de vie des accès sont bons. Trois défauts sont à corriger, dont deux bloquants.

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | bloquant | Point transmis au porteur hors dépôt (`CLAUDE.md`, dépôt public). | hors dépôt | hors dépôt | hors dépôt |
| D2 | bloquant | Critère 3. Clé d'API partagée, avec une limite en euros et **sans** plafond par passe : la passe d'un projet réserve toute la marge restante. Celles de l'autre projet échouent aussitôt au lieu d'attendre. | Deux projets sur une clé limitée à 10 € par mois, plafond par passe vide (valeur par défaut). Lancer le premier, puis le second pendant que la passe du premier travaille. | Le second attend que la passe du premier finisse. C'est ce que promet le message : « la passe repartira quand elles seront finies ». | Trois passes en échec (`ClePasseRefusee`, sans nouvel essai) en moins d'une seconde, session bloquée et escalade « RG-06 : trois échecs techniques consécutifs ». Rien ne repart sans une décision du porteur. Avec un plafond de 1 € par passe, les deux projets avancent. |
| D3 | mineur, à corriger dans la même passe | Critère 9. Après l'enregistrement d'un jeton d'abonnement, l'écran dit que « Tester l'abonnement » éprouve « celui du serveur de Cadence, le seul que les passes utilisent ». C'est faux depuis cette PR : le jeton saisi sert aux passes et au test. | Réglages, « Ajouter un accès », Abonnement, enregistrer, puis lire la ligne de l'accès. | Le texte dit que le jeton saisi est celui qui sert. | Ancien texte, `backend/src/cadence/adaptateurs/verification_acces.py:118`. |

Origine de D2 : `_part_disponible` (`backend/src/cadence/pilotage/activites_passerelle.py`) rend toute la marge à la première passe quand aucun plafond ne la borne, et `ClePasseRefusee` compte comme un échec technique. Le test existant couvre le refus, pas ce que devient la session refusée.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | verts |
| Tests unitaires | 2 444 réussis |
| `tests/integration/api` | 331 réussis |
| `tests/integration/pilotage` (deux parts) | 191 et 217 réussis |
| `tests/integration`, reste | 84 réussis, 38 erreurs de construction d'image dues au réseau de cette machine ; bac à sable, moteur neutre et CLI relancés avec des images construites à part : 40 réussis |
| `tests/integration/poste` | 24 réussis |
| `tests/bout_en_bout` | 14 réussis |
| Web : `lint`, `typecheck`, `test` | verts, 374 tests |
| Web : e2e sur maquettes | 325 réussis |
| Web : e2e sur l'API réelle | 103 réussis |
| `tests/serveur` | non rejoué ici ; journal de la CI lu : 13, 7 et 1 réussis |
| `gitleaks` sur les commits de la PR | aucune fuite |

La CI de `d7eb81c` est verte (15 contrôles). Ses journaux ont été lus.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-34, S-35 et S-36 |
| Périmètre respecté | ✅ | ni `ROADMAP.md` ni `README.md` dans la PR |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | tests existants seulement adaptés à la nouvelle table |
| Aucun secret | ✅ | `gitleaks` et recherche manuelle |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | vraies clés, vrai dépôt, vrai serveur |
| Journal de `ROADMAP.md` complet | ✅ | |
| Rapport de développement conforme et fidèle | ✅ | D2 n'y figure pas |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id`, `evenement` en ajout seul, `docs/DESIGN.md` | ✅ | |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Réutiliser une clé puis un abonnement | oui | ✅ | Base remplie par le code de `main` : cinq accès, projet clos compris, repris dans le projet neuf. Même geste refait pour un abonnement dans un navigateur, sur la vraie API. |
| 2 | Remplacer, révoquer, retirer ; projet clos ou archivé | oui | ✅ | Essai de recette : après un remplacement, la relance d'une passe en cours prend le nouveau jeton dans les deux projets. Après un retrait, la passe en cours finit et la suivante est refusée. Après une révocation, plus rien ne part. Reprise depuis un projet archivé, puis restauration : bonnes. |
| 3 | Même forfait, passes simultanées | oui | ❌ | Sommes et seuils justes, dépenses d'avant la mise à jour comptées. **D2** pour les clés en euros. |
| 4 | Accès d'un autre projet ou d'une autre organisation | oui | ✅ | Relecteur : 403 sur les onze demandes essayées. Sans connexion : refus. Autre organisation : 404 partout. |
| 5 | Aucune fuite de la valeur d'une clé | oui | compte rendu hors dépôt | Rien dans les réponses, la base, les journaux ni l'historique Temporal, même quand le lancement échoue avec l'ordre dans l'erreur. |
| 6 | npm par projet | oui | ✅ | Liste de sites propre à chaque passe et à chaque projet ; le vrai proxy refuse un site hors de la liste. Les deux ont été éprouvés séparément : pas de téléchargement npm réel. |
| 7 | Spécification depuis `main` | oui | ✅ | Commit, dépôt vide, dossier absent, panne et CI manquante : tests rejoués. Parcours fait dans le navigateur. |
| 8 | Mise à jour puis retour | oui | ✅ | Base remplie par le code de `main` (`8a96786`), montée, redescendue puis remontée : accès, dépenses et réglages des projets d'avant lus à l'identique par les deux versions. |
| 9 | Clavier, 390 px, thèmes, textes | oui | ⚠️ | Création au clavier seul ; aucune violation d'accessibilité ni débordement à 390 px, clair et sombre. **D3** sur un texte. |
| 10 | Suites et CI vertes | oui | ✅ | voir plus haut |

## Points mineurs, sans effet sur le verdict

- Une fois un jeton saisi, aucun geste de l'interface ne permet de revenir à celui du serveur. S'il est mauvais, il faut le remplacer. À dire dans `docs/EXPLOITATION.md` ou à l'écran.
- Un jeton collé avec un retour à la ligne au milieu est accepté, puis la passe échoue sur une erreur technique (sans la valeur). Un refus à la saisie serait plus clair.

## Écarts par rapport au prompt de session

- Essais propres à la recette écrits hors dépôt ; aucun n'est poussé.
- Compatibilité avec la PR #59 non vérifiée : elle n'est pas fusionnée et cette PR est refusée. À faire à la prochaine recette.

## Non vérifié / hypothèses

- Vraies clés, vrais abonnements, vrai dépôt et vrai serveur.
- D2 est reproduit avec un agent et une passerelle simulés.
- Arrêt du worker avec une clé partagée : code lu (la part déjà fixée est relue à la reprise), pas d'essai dédié.

## Problèmes rencontrés

Les conteneurs de cette machine n'ont pas d'accès direct au réseau : les images de passe ont été construites avec une copie des `Dockerfile` adaptée au proxy local, sans toucher au dépôt.

## Prochaine étape

Session de correction sur la même branche, dans une nouvelle session :

> Récupère la branche de la PR #60 (`git fetch origin && git checkout session/38-demarrer-un-projet && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/38-demarrer-un-projet.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

Le détail de D1 doit lui être remis à part. Une recette n° 2 suivra, par un autre agent.

---

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/38-demarrer-un-projet.recette.md` |
| Type | Recette n° 2, après la correction n° 1 |
| PR | #60 |
| Commit recetté | `043b83a` |
| Date | 2026-12-31 |
| Agent | Claude Code, session distincte du développement, de la correction et de la recette n° 1 |
| Environnement | `CLOUD` (Docker, PostgreSQL, Temporal) |
| Secrets utilisés | aucun (jetons et clés fictifs) |
| Branche | `session/38-demarrer-un-projet` |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

D1, D2, D3 et les deux points mineurs de la recette n° 1 sont corrigés. Il reste une réserve de fond (R1), limitée à un incident exceptionnel, et trois réserves légères. La fusion est consignée dans `ROADMAP.md`.

**Portée** : cette recette a porté sur la correction et ce qu'elle pouvait casser. Je n'ai pas refait à la main ce que la recette n° 1 avait validé et que la correction ne touche pas : droits par rôle et cloisonnement, registres de paquets, lecture de la spécification depuis `main`, recherche de fuites dans l'historique Temporal, comptage d'un forfait partagé. Pour ces points, je m'appuie sur les tests automatiques et la CI.

## Corrections vérifiées

| # | Résultat | Constat |
| --- | --- | --- |
| D1 | ✅ corrigé | Détail transmis hors dépôt. |
| D2 | ✅ corrigé, réserve R1 | Deux projets sur une clé limitée, sans plafond par passe, sur un vrai serveur Temporal : ils avancent tour à tour et finissent, sans échec compté ni escalade. L'écran dit « En attente » et pourquoi. |
| D3 | ✅ corrigé | « Jeton enregistré, sans appel au fournisseur : les prochaines passes s'en serviront. « Tester l'abonnement » l'éprouve par un appel minimal. » |
| Mineurs | ✅ corrigés | « Revenir au jeton du serveur » existe et nomme les autres projets touchés. Un jeton contenant un blanc est refusé. Aucun outil n'est choisi d'office. |
| `test_attente_dite.py` | ✅ | Seul changement : le temps simulé démarre après minuit quand le mois finit dans moins de 6 h. Les vérifications sont inchangées. |

### D2 : recherche d'un blocage sans fin

| Situation pendant qu'un projet attend | Résultat |
| --- | --- |
| Projet qui tient la réserve archivé | l'autre part |
| Agent qui ne finit jamais | arrêté par la durée maximale (RG-06), l'autre part |
| Worker arrêté puis relancé ; session abandonnée | reprise correcte (tests fournis, rejoués) |
| Limite vraiment consommée | arrêt et question au porteur, comme avant (test fourni, rejoué) |
| Limite de la clé abaissée pendant l'attente | les deux projets finissent |
| Part d'une passe plus grande que ce qui reste | la passe part avec ce qui reste |
| Passerelle injoignable en fin de passe ; vraie image LiteLLM arrêtée, puis sa base | erreurs relancées, les deux projets finissent |
| 120 opérations tirées au hasard | parts et dépenses ne dépassent jamais la limite |
| Exécution Temporal d'une passe terminée à la main, ou passerelle qui **refuse** la fermeture d'une clé | **blocage sans fin : R1** |

## Réserves

| # | Gravité | Description | Suite proposée |
| --- | --- | --- | --- |
| R1 | à corriger au prochain lot | Après l'un des deux incidents de la dernière ligne ci-dessus, la passe reste « en cours » en base et sa réserve n'est jamais rendue. Les passes suivantes des projets qui partagent la clé attendent sans fin, avec le texte « partira seule », sans échec ni question. Archiver le projet ou changer de mois n'y change rien. Sortie trouvée : relever la limite de la clé. L'alerte « passe sans battement » ne suffit pas : sa mesure est retirée quand le suivi de l'agent s'est terminé normalement (code lu). Ne concerne que les clés partagées avec une limite en euros. Aucun incident ordinaire essayé n'y mène, et aucune procédure de `docs/EXPLOITATION.md` non plus. | Ne plus compter une passe dont la clé est révoquée ou expirée, et prévenir le porteur au-delà d'une durée d'attente. |
| R2 | mineur | Trois essais échouent le dernier soir du mois, avant minuit (Paris) : `test_relever_depuis_le_dialogue_relance_le_projet`, `test_planification_repart_des_que_la_limite_est_relevee` et `test_planification_repart_sans_signal`. Ils avaient réussi dans la CI de `043b83a`, puis ont échoué dans celles de `3ba0984` (le premier) et de `7315505` (les trois), qui n'ajoutent que ce rapport. Cause reproduite pour chacun : l'essai avance le temps simulé de 3 ou 4 h ; il franchit minuit, la limite mensuelle se renouvelle et une passe part, ce qui est le comportement voulu du produit. Ce n'est pas une régression : le premier échoue aussi avec le code de `main`, la PR ne modifie pas les vérifications des trois. | Rendre ces essais indépendants de la date. Pour les deux derniers, décaler le départ suffit (essayé). Pour le premier, non : une vérification suivante échoue alors. |
| R3 | confort | « Une passe à la fois » est dit sur la passe qui attend et dans `docs/EXPLOITATION.md`, mais je ne l'ai pas trouvé à l'endroit où l'on règle la limite. Le message conseille un plafond par passe même s'il y en a déjà un, et un plafond réglé pendant l'attente ne vaut que pour les passes suivantes. | Une phrase près du réglage de la limite. |
| R4 | confort | Chaque nouvel essai d'une passe en attente (30 s) écrit un avertissement avec sa trace dans le journal du worker. | Journaliser en une ligne. |

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| CI de `043b83a` | 15 contrôles verts ; journaux lus (2 920, 217, 214 réussis ; serveur 13, 7 et 1 ; e2e sur l'API réelle 103) |
| `ruff check`, `ruff format --check`, `mypy` | verts dans la CI ; `lint-imports` relu ici : 1 contrat tenu |
| Tests unitaires | 2 458 réussis |
| `tests/integration/api` | 337 réussis ; 3 échecs faute de `promtool`, fichier relancé une fois l'outil installé : 5 réussis |
| `tests/integration/pilotage` | 83, 120 et 202 réussis, 1 échec (R2) ; les fichiers qui demandent la vraie image LiteLLM n'ont pas été rejoués, CI lue |
| `tests/integration/test_migrations.py` | 8 réussis |
| Migration 0020 sur une base remplie par le code de `main` (deux projets, clés, abonnements, coffre, dépenses) | montée, retour, remontée : seule la date technique `maj_le` de l'accès change |
| Reprise d'historiques Temporal produits par `main` | 2 réussis (abandon et arrêt pendant l'ouverture d'une clé) |
| Web : `lint`, `typecheck`, `test` | verts, 379 tests |
| Web : e2e sur l'API réelle | 103 réussis, plus un parcours écrit pour cette recette : 1 réussi |
| Web : e2e sur maquettes, `tests/serveur`, bac à sable, `tests/bout_en_bout` | non rejoués ici ; CI verte |
| `gitleaks` sur les 8 commits de la PR | aucune fuite |

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-34, S-35 et S-36 |
| Périmètre respecté | ✅ | ni `ROADMAP.md` ni `README.md` dans la PR |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | |
| Aucun secret, aucune donnée réelle, aucun détail d'infrastructure | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` complet et rapport de session poussé | ✅ | |
| `organisation_id` sur la nouvelle table, `evenement` en ajout seul | ✅ | tests automatiques |
| `docs/DESIGN.md` | ✅ | clair et sombre, 1 280 et 390 px, axe-core |

## Checklist spécifique

| # | Vérification | Bloquant | Résultat | Commentaire |
| --- | --- | --- | --- | --- |
| 1 | Réutiliser une clé puis un abonnement | oui | ✅ | refait au navigateur sur l'API réelle pour l'abonnement : projet créé, jeton saisi, projet archivé, projet neuf qui reprend l'accès d'une case cochée, sans rien ressaisir ; un nom de modèle récent, inconnu du catalogue, est accepté. Pour la clé d'API : tests fournis rejoués, recette n° 1 |
| 2 | Remplacer, révoquer, retirer ; projet clos | oui | ✅ | reprise depuis un projet archivé refaite ; le reste : tests rejoués, recette n° 1 |
| 3 | Deux projets ensemble | oui | ✅ | D2 corrigé, réserve R1 |
| 4 | Cloisonnement | oui | ✅ | tests rejoués, recette n° 1 |
| 5 | Aucune fuite de clé | oui | ✅ | jeton saisi absent des réponses de l'API et de la page |
| 6 | Registres de paquets | oui | ✅ | non touché par la correction |
| 7 | Spécification depuis `main` | oui | ✅ | non touché par la correction |
| 8 | Migration et retour | oui | ✅ | refaite |
| 9 | Clavier, 390 px, thèmes, textes | oui | ✅ | R3 pour le confort |
| 10 | Suites et CI | oui | ✅ | R2 déjà présent sur `main` |

## Compatibilité avec la PR #59 (S-39)

Fusion d'essai de `main`, #60 et #59 (`b8ac69b`) dans une copie jetable, rien n'est poussé. Compatibles, avec trois adaptations pour la seconde des deux :

1. `docs/EXPLOITATION.md` : conflit de texte, garder les deux ajouts.
2. `backend/src/cadence/pilotage/activites_selection.py` : conflit sur les imports, garder les deux.
3. **Non signalé par git** : #59 déplace `equivalences_de` de `cadence.api.modeles` vers `cadence.catalogue.listes`, alors que `backend/src/cadence/api/partage.py` l'importe encore à l'ancien endroit. Sans cette correction, `mypy` échoue.

Une fois ces points adaptés : `ruff`, `mypy` et typage web verts, une seule tête de migration (0020), 2 812 tests unitaires et d'API réussis, 56 tests de pilotage réussis (clés partagées, choix des modèles, modèles à l'essai). Les e2e n'ont pas été lancés sur cette copie.

## Non vérifié / hypothèses

- Vraies clés, vrais abonnements, vrai dépôt et vrai serveur.
- Agents, éditeurs et consommations simulés ; seule la passerelle a aussi été essayée avec sa vraie image.
- Déclenchement réel de l'alerte de surveillance dans le cas R1 : code lu, pas d'essai.

## Prochaine étape

R1 à R4 au prochain lot de corrections, R1 en premier. La PR #59 devra intégrer `main` selon la section ci-dessus.
