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
