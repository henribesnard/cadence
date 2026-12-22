# Rapport de recette — Correction transverse : interface du pilote réel (S-26)

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-interface-pilote.recette.md` |
| Type | Recette n° 1 |
| PR | #37 (remplace #36, fermée) |
| Branche | `session/correction-interface-pilote-v2` |
| Commit recetté | `9cf2961` |
| Date | 2026-12-22 |
| Environnement | `CLOUD` (Docker : PostgreSQL, Temporal, Mailpit) |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES : les dix défauts I1 à I10 sont corrigés et testés, et le parcours complet se fait dans le navigateur sans appel d'API à la main. Huit réserves mineures. R1 est à traiter avant la passe 4 de S-26.

## Ce qui a été fait

### Parcours indépendant, base vide

J'ai écrit mon propre script Playwright, hors dépôt. Il ne réutilise pas les tests de la PR.

- **Pile** : base PostgreSQL neuve avec un seul compte autorisé et aucun projet, vraie API, Temporal réel, worker de production, build de production de l'interface.
- **Remplacés** : l'identité GitHub, le dépôt et les agents (simulés).
- **Différence avec les tests de la PR** : ceux-ci simulent la liste vide de projets et le pilotage Temporal. Ici, les deux sont réels.

| Étape | Constat |
| --- | --- |
| Garde, puis connexion | Renvoi vers `/connexion`, puis second facteur |
| QR code | Décodé par un outil tiers (OpenCV) : contenu identique à l'URI `otpauth://` |
| Code faux, puis code juste | « Il vous reste 4 essais sur quinze minutes. », puis connexion |
| Menus sans projet | Sept menus parcourus, chacun avec son texte ; création accessible |
| Création du projet | Adresse GitHub collée normalisée, montant « 20,50 » accepté, 201, projet courant |
| Spécification | Version 1 déclarée, 201, relue |
| Planification | 202 ; plan `PROPOSE` par le worker en moins de dix secondes |
| Approbation | Depuis l'interface : plan approuvé, sessions démarrées, `modele.choisi` lisible |

Les seules écritures reçues par l'API pendant ce parcours viennent de l'interface.

### Vérifications ciblées

- **I2** : `cadence-api` réel, client Authlib réel. `/auth/rappel` sans paramètre ou avec un état inconnu donne `erreur=etat` ; `error=access_denied` donne `erreur=refus`.
- **I3** : horloge avancée. « Étape valable encore 54 s : saisissez votre code maintenant. », puis « Connexion expirée », secret effacé.
- **I4** : 4, 3, 2, 1, 0 essais, puis « Trop de codes faux ».
- **I6** : session rendue invalide pendant l'inscription. Secret et QR code retirés, « Recommencer avec GitHub », nouveau secret différent.
- **axe-core** (A et AA) : sept écrans, clair et sombre, aucune violation.
- **Captures** : 1440, 768 et 390 px, clair et sombre, examinées une à une ou en planche. Aucun défilement horizontal de la page.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy`, `lint-imports` | sans erreur |
| `pytest tests/unitaires` | 1327 réussis |
| `pytest tests/integration` | 259 réussis, 32 erreurs de préparation (voir « Problèmes rencontrés ») |
| `pnpm lint`, `typecheck`, `build`, `api:generer` | sans erreur, aucun écart sur `src/api` |
| `pnpm test` | 144 réussis |
| `pnpm test:e2e` (maquettes) | 67 réussis |
| `pnpm test:e2e:api` | 74 réussis |
| `pnpm test:e2e:bout-en-bout` | 2 réussis |
| `gitleaks git --log-opts=HEAD` | aucune fuite |

`pytest tests/bout_en_bout` n'a pas été rejoué localement : il est couvert par la CI.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #34 |
| Périmètre respecté | ✅ | API : ajouts en lecture, en-tête et motif de refus ; ni `ROADMAP.md` ni `README.md` racine modifiés |
| CI verte, tests rejoués | ✅ | 8/8 sur `9cf2961` |
| Aucun test désactivé | ✅ | Le test « écran pas encore branché » vise désormais Coûts, car Agents est branché : justifié |
| Aucun secret | ✅ | gitleaks local et CI |
| Aucune donnée réelle, licence | ✅ | `qrcode.react` : ISC, ADR 0005 |
| Éléments « non vérifié » listés | ✅ | Le décodage du QR code est désormais vérifié (OpenCV) ; reste le scan par un téléphone |
| Journal complet | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id`, `docs/DESIGN.md` | ✅ | Aucune table ; composants existants réutilisés |
| Règle « Ne pas réinventer » | ✅ | QR code par bibliothèque, état OAuth par Authlib, blocs de formulaire partagés avec Réglages |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Parcours complet, base vide | oui | ✅ | Parcours indépendant ci-dessus ; voir R1 |
| 2 | I10 dans Sessions et Journal | oui | ✅ | `6-pilote-reel.spec.ts` et capture `60` : « claude-opus-5-5 », « Claude Code · accès « claude-abonnement » » ; phrase du journal constatée aussi sur la pile réelle |
| 3 | I5 et I1 | oui | ✅ | Groupes de quatre, police sans empattement, chiffres soulignés, rappel « jamais de zéro ni de un », copie ; `qrcode.react` |
| 4 | I2, I3, I4, I6, I8 | oui | ✅ | Vérifiés un à un ; tests présents pour chacun |
| 5 | I1 à I10 contre le rapport de la PR #33 | oui | ✅ | Dix corrigés, aucun manquant |
| 6 | Accessibilité, captures | oui | ✅ | axe-core sans violation ; captures en commentaire de la PR |
| 7 | CI, tests | oui | ✅ | 8/8 |
| 8 | Qualité visuelle | non | ✅ | Sobre, cohérente avec la charte, lisible aux trois tailles ; voir R2 |

### Éléments reportés

| Report | Fondé | Vérification |
| --- | --- | --- |
| Passes de planification absentes de Sessions | oui | Une contrainte de la table `passe` impose `session_id` nul et `plan_id` pour `PLANIFICATION` ; aucune route ne les liste |
| Nombre de passes par agent | oui | Absent de `AgentLu` ; « — » affiché, pas de chiffre inventé |
| `agent_id` vide dans le choix de modèle (D-P3-1) | oui | Traité par la PR #35 |

## Défauts

Tous mineurs.

| # | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- |
| R1 | L'écran du plan ne se met pas à jour après le lancement. `planification.*` et `plan.*` ne sont pas écoutés par `temps-reel.ts`, et aucun événement n'invalide la requête du plan. | Lancer la planification et rester sur l'écran | La critique, puis le plan, apparaissent, comme l'annonce « apparaîtra ici » | Après 34 s, l'API rend `PROPOSE` mais l'écran dit toujours « Aucun plan pour ce projet ». Le bandeau « Approuvez-vous le plan… » arrive en direct, et un rechargement affiche le plan |
| R2 | Le lien « Ouvrir dans l'application de cet appareil » sort de son cadre. | Second facteur à 390 px, volet ouvert | Lien dans le cadre | Dépasse de 29 px (la page ne défile pas) |
| R3 | Les événements de planification restent bruts dans le journal. | Journal après une planification | Phrases | « Événement « plan.propose » », et six autres types (`plan.importe`, `plan.controle`, `planification.demarree`, `planification.critique`, `planification.plan_demande`, `humain.planification.lancee`) |
| R4 | Sans projet, « Déclarer un accès » (Agents) mène à Réglages, où aucun accès ne se déclare. | Base vide, Agents et modèles | Action possible, ou texte qui renvoie à la création | Impasse, avec retour possible par « Créer un projet » |
| R5 | Sans projet, Réglages dit que les notifications se règlent « une fois un projet créé », juste au-dessus du formulaire qui les règle. | Base vide, Réglages | Texte cohérent | Contradiction |
| R6 | Une adresse de courriel enregistrée sans aucune case cochée est perdue. Comportement antérieur de l'API. | Saisir l'adresse seule, enregistrer | Adresse gardée, ou refus expliqué | `PUT` 200, puis champ vide |
| R7 | Deux projets peuvent viser le même dépôt. Comportement antérieur de l'API, désormais accessible depuis l'interface ; les maquettes simulent un refus 409 qui n'existe pas. | Créer deux projets sur le même dépôt | Refus ou avertissement | 201 deux fois |
| R8 | `modele.aucun_candidat` est ignoré par la fiche et la liste, qui montrent alors le modèle de la dernière passe. Lu dans le code (`versChoixModele`), non reproduit. | Session avec une passe, puis aucun candidat | « Aucun modèle disponible » | Ancien modèle affiché |

## Réserves et suites proposées

1. **R1 avant la passe 4 de S-26** : avec un agent réel, la planification dure plusieurs minutes et l'écran paraît figé. Écouter ces événements, invalider la requête du plan, et tester sur la pile complète.
2. R2 à R5 et R8 : une petite correction d'interface, à grouper avec R1.
3. R6 et R7 : décisions d'API.

**Pourquoi R1 n'est pas bloquant** : la checklist exige le lancement de la planification, qui fonctionne. La décision attendue du porteur s'affiche en direct, et rien n'est perdu.

## Écarts par rapport au prompt de session

Les captures de cette recette ne sont pas poussées, car la recette ne pousse que son rapport. Celles de la PR couvrent les mêmes écrans.

## Non vérifié / hypothèses

- Connexion contre github.com et scan du QR code par un téléphone : à faire en passe 4 de S-26.
- Combinaison avec la PR #35 : elle est en correction, donc non fusionnée. `git merge-tree` avec sa branche ne montre aucun conflit à cette heure. La CI de la combinaison reste à voir sur #35, une fois `main` intégrée.

## Problèmes rencontrés

- Docker Hub a limité les tirages (429). PostgreSQL, Temporal et Mailpit viennent du miroir `mirror.gcr.io`, mêmes versions.
- L'image du proxy de sortie, épinglée par empreinte, n'a pas pu être tirée. D'où 32 erreurs de préparation dans `bac_a_sable`, `cli_abonnement` et `moteur_neutre`, trois domaines que la PR ne touche pas. Le job `integration` de la CI les exécute et il est vert.

## Conclusion

Fusionnable : tous les critères bloquants passent, la CI est verte et il n'y a pas de conflit.

## Prochaine étape

Fusion par l'agent de recette, puis correction de R1 avant la passe 4 de S-26.
