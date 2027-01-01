# Rapport de recette — [S-39] Corrections en attente (lot 6)

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/39-corrections-lot-6.recette.md` |
| Type | Recette n° 1 |
| PR | #59 |
| Commit recetté | `9f952a6` |
| Date | 2026-12-31 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD`, Docker démarré dans la session |
| Secrets utilisés | aucun |
| **Verdict** | **VALIDÉE AVEC RÉSERVES** |

Tous les critères bloquants passent. Trois réserves mineures, aucune à corriger avant la fusion.

## Ce qui a été rejoué

| Essai | Résultat |
| --- | --- |
| Essais de la PR sur le code de `main` | 10 échecs et 2 fichiers non chargés : les défauts sont bien là |
| `tests/unitaires` | 2 447 réussis |
| `ruff`, `ruff format`, `lint-imports`, `mypy`, `shellcheck` 0.11.0 | propres |
| Intégration : sélection, assistant, choix des modèles, sécurité | 136 réussis |
| Intégration : moteur neutre et CLI d'abonnement, vraies images | 21 réussis |
| Intégration : autres fichiers du pilotage, poste, schéma, migrations | 110 réussis |
| Interface : `vitest` ; Playwright (`captures-lot6`, `acces`, `choix-modeles`) | 371 et 44 réussis |
| Mise à jour d'un serveur installé avec `8a96786` | réussie, retour arrière compris |
| CI de `9f952a6` | 15 sur 15 ; aucun essai sauté dans les parts d'intégration et de serveur, journaux lus |

**Pas rejoué ici, lu dans la CI** : le reste de l'intégration du pilotage, les scénarios de bout en bout, `web-api`, et les trois fichiers d'origine de `tests/serveur` (21 essais verts), dont `confirmer-cle` sur un vrai serveur.

## Points regardés de près

### L6-1 : même modèle sous deux noms

- Écarté pour la recette : autre nom déclaré, abonnement et clé réunis, accès et passes déjà en base, modèle imposé, nom déplacé entre le développement et la recette.
- **Un choix légitime reste possible** : deux modèles distincts, même du même fournisseur, se relisent toujours. Le même nom chez un autre fournisseur ne relie rien.
- Projet avec un seul modèle réel sous deux noms : la session s'arrête et pose la question au porteur, avec la raison (RG-02) et les remèdes. C'est le comportement voulu.
- Un cas trop prudent : voir R1.

### L6-2 : les trois images

Un projet Python (`uv sync`, `pytest`) et un projet npm (React, TypeScript, Vite, Vitest : installation, essai, construction) dans une **vraie passe** de chaque image : runner et proxy de sortie de Cadence, vrais téléchargements depuis PyPI et npm.

| Mesure | Résultat, égal dans les trois images | Limite |
| --- | --- | --- |
| Mémoire au plus haut, fichiers compris | 640 à 680 Mo | 4 096 Mo |
| `/espace` | 125 Mo | 4 096 Mo |
| `/home/agent` (caches `uv` et npm) | 199 Mo | 1 024 Mo |
| `/tmp` | 5 Mo | 512 Mo |

Isolement inchangé : compte 1000, système en lecture seule, aucun droit, `no-new-privileges`, 512 processus, site non autorisé refusé. **Sans `registry.npmjs.org` dans les réglages, npm reçoit un refus 403**, comme la documentation l'annonce.

Les images ont été construites avec l'autorité du mandataire de ma session, retirée avant ces essais. Tailles : 1,32, 1,28 et 1,52 Go, comme annoncé.

### Mise à jour depuis `8a96786`

Machine Ubuntu 24.04 d'essai (conteneur avec systemd), installée avec le code exact de `8a96786`, poste transféré, Cadence activé, puis `cadence mettre-a-jour` vers cette PR pendant une passe.

| Vérifié | Résultat |
| --- | --- |
| Avant | aucune ligne de courriel, `uv` et `node` absents : L6-7 et L6-2 reproduits |
| Réglages existants | aucun changé ni perdu ; ligne remplie par le porteur gardée ; droits du fichier inchangés |
| Lignes de courriel | les sept, une seule fois, y compris après une seconde mise à jour |
| Passe en cours | toujours en marche |
| Image du moteur neutre | reconstruite seule, `uv`, `node` et `npm` présents |
| Durée | 4 min 42 s, images comprises ; arrêt court à la fin |
| `cadence revenir`, puis nouvelle mise à jour | réussis, lignes toujours uniques |

### L'essai dont le sens a changé

`test_modele_que_la_passerelle_ne_sert_pas_encore_jamais_interroge` : **changement justifié**. L'ancienne attente (assistant disponible, passerelle injoignable) est exactement le défaut L6-3. Le cas d'origine, un modèle non servi, est gardé. L'essai vérifie en plus le motif, l'absence de nom de modèle et la reprise.

### `apparmor` dans `preparer.sh`

Ancien script, puis nouveau, sur la même machine : paquets, réglages de Docker, de SSH et du pare-feu, et processus **identiques**, sur un serveur vierge comme sur un serveur partagé (nginx en place). Sur un serveur partagé, cette ligne n'est même pas atteinte.

### L6-10 laissé tel quel

**La justification tient.** Ports sur `127.0.0.1`, un seul utilisateur, et qui lit les arguments des processus sous ce compte lit déjà le fichier d'environnement. Séparer toucherait la sauvegarde, la restauration et le transfert de postes existants. L'ADR 0032 dit quand y revenir.

## Checklist spécifique

| # | Vérification | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Défauts rejoués sur `main`, puis sur la PR | ✅ | Essais de la PR sur le code de `main` ; L6-2 et L6-7 sur le serveur `8a96786`. L6-4, L6-6, L6-9 et L6-13 : corrigés constatés sur la PR, état d'avant relu dans le code. L6-12 : relu, essais de veille et de passerelle verts |
| 2 | RG-02 | ✅ | Ci-dessus ; R1 |
| 3 | Images et isolement | ✅ | Ci-dessus |
| 4 | `confirmer-cle` | ✅ | `test_cadence_sh.py` : vide, trop courte, trop longue, fausse, juste ; clé jamais affichée. Sur un serveur : CI |
| 5 | Transfert, puis mise à jour | ✅ | Ci-dessus |
| 6 | Poste existant | ✅ | `tests/integration/poste` ; aucune migration, compose du poste non modifié |
| 7 | Ni migration, ni secret, ni détail réel | ✅ | Diff relu, `gitleaks` sur les 8 commits |
| 8 | Écrans | ✅ | Clavier, 390 et 1 280 px, clair et sombre, axe-core ; captures relues |
| 9 | Suites et CI vertes, aucun essai affaibli | ✅ | Aucun `skip` ni `xfail` ajouté |

## Checklist commune

| Point | Résultat |
| --- | --- |
| Dépendances 34, 35 et 36 fusionnées | ✅ |
| Périmètre respecté ; `ROADMAP.md` et `README.md` non modifiés | ✅ (`apparmor` hors tableau, signalé et nécessaire à la CI) |
| CI verte, essais rejoués | ✅ |
| Aucun secret, donnée réelle ou détail d'infrastructure | ✅ |
| « Non vérifié » listés dans la PR ; rapport et journal fidèles | ✅ |
| `organisation_id`, `docs/DESIGN.md` | sans objet (aucune table) ; ✅ |

## Réserves (mineures) → suites proposées

- **R1 — RG-02 trop prudente pendant la bascule d'un nom « …-latest ».** Si ce nom passe d'une version à l'autre pendant une session, ou si une seule des deux listes du fournisseur (abonnement, clé) a été relue, deux versions différentes comptent comme un seul modèle. Reproduit avec `noms_du_modele` : listes `(m-5, m-latest)` et `(m-4, m-latest)`, les trois noms sont réunis. Attendu : `m-4` et `m-5` distincts, comme dans une liste seule. Effet : une question au porteur si aucun autre modèle n'est disponible ; jamais une relecture par le même modèle.
- **R2 — npm fermé par défaut.** Le porteur doit ajouter une ligne aux réglages, sinon un projet avec une interface échoue à l'installation. Documenté. Un réglage par projet, dans l'interface, éviterait l'oubli.
- **R3 — RG-06 compare encore les noms** : après deux échecs, le même modèle peut reprendre sous son autre nom. Écrit dans l'ADR 0031.

## Non vérifié

- Que les fournisseurs du porteur déclarent bien ses noms équivalents. Sinon, ils restent deux modèles.
- Clé SSH copiée de Windows vers WSL, et commande PowerShell : pas de Windows ici.
- Limite de mémoire par passe sur la machine d'essai (cgroup v2 absent de mon conteneur) : la CI la couvre.

## Prochaine étape

Fusion par la recette, puis, par le porteur, sur son serveur :

1. `sudo cadence mettre-a-jour`
2. `sudo cadence regler` : ajouter `CADENCE_PASSES_DOMAINES_PAQUETS=pypi.org,files.pythonhosted.org,registry.npmjs.org` pour son projet avec npm, et remplir les lignes de courriel s'il veut les alertes.

---

# Recette n° 2 : complément, après intégration de `main` (S-38)

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 2, limitée à ce que l'intégration a changé |
| PR | #59 |
| Commit recetté | `e18716d` (intègre `04986de`) |
| Date | 2027-01-01 |
| Environnement | `CLOUD`, Docker démarré dans la session |
| Secrets utilisés | aucun |
| **Verdict** | **VALIDÉE AVEC RÉSERVES** |

Aucun défaut nouveau. La mise à jour réelle depuis `8a96786` passe, retour arrière compris. **Arrêt constaté : environ 45 secondes.**

## Mise à jour réelle d'un serveur en service (`8a96786`, révision 0019 → `e18716d`, révision 0020)

Machine d'essai du dépôt : serveur installé avec `8a96786`, poste transféré, Cadence activé. En base avant la mise à jour : un projet en cours, une question ouverte, une clé d'API avec plafond, limite et test, et deux abonnements, dont un avec un jeton au coffre. Un conteneur de passe, lancé par le worker, tournait pendant tout l'essai.

| Étape | Durée totale | API sans réponse | Worker arrêté |
| --- | --- | --- | --- |
| `cadence mettre-a-jour`, images reconstruites | 201 s | 41 s | 39 s |
| `cadence revenir` | 72 s | 45 s | 43 s |
| `cadence mettre-a-jour`, images déjà construites | 99 s | 43 s | 40 s |

Mesure : environ trois sondages par seconde, à travers la façade HTTPS. Les pages sont restées servies, à une seconde près. Sur le serveur du porteur, la construction sera plus longue, Cadence en marche ; l'arrêt dépend du disque et de la taille des données.

| Contrôle | Résultat |
| --- | --- |
| Accès après la mise à jour | les trois, champ par champ et de même identifiant ; clés au coffre inchangées |
| Jeton du serveur | gardé pour les deux abonnements, pas pour la clé d'API |
| Registres de paquets | aucun choix écrit : le réglage du serveur continue de s'appliquer |
| Réglages | 7 lignes de courriel, une fois chacune ; valeur déjà remplie gardée ; aucun réglage perdu |
| Images des agents | `uv`, Node.js et npm présents dans celle du moteur neutre |
| Passe en cours | toujours en marche après les deux mises à jour et le retour |
| Après `cadence revenir` | révision 0019, version d'avant, accès et coffre identiques, question toujours ouverte |
| Après la seconde mise à jour | question et historique Temporal commencés sous `8a96786` repris par le nouveau code, dépôt et agent simulés : une décision, passes 2 et 3 terminées, aucune étape en double, aucune erreur de rejeu |

**Non essayé** : une passe d'un vrai agent sur un vrai dépôt GitHub pendant la mise à jour. Le conteneur en cours exécutait une attente, et le banc n'a pas d'application GitHub.

## Résolution des conflits

- `git show --remerge-diff e18716d` relu en entier : les deux imports de `activites_selection.py` et les deux apports de `docs/EXPLOITATION.md` sont gardés ; rien d'étranger.
- `equivalences_de` est importée dans `api/partage.py` depuis son nouvel emplacement ; les 22 essais d'API des accès partagés passent.

## État affiché d'un abonnement jamais testé

- Les 48 combinaisons (état, jeton au coffre, jeton du serveur, révoqué) donnent un seul libellé, ou aucun, et jamais « Clé manquante ».
- Si les deux jetons existent, l'écran annonce celui du serveur : c'est bien celui dont la passe se sert.
- Essai modifié dans `e2e/acces.spec.ts` : justifié. L'accès fictif « vibe » a son jeton sur le serveur depuis S-38, et l'ancien libellé aurait été faux. Les trois contrôles restent : avant le test, après un refus, puis « Abonnement valide ».

## RG-02 avec une clé reprise d'un autre projet

L'essai ajouté est juste : le modèle qui a développé sous un nom n'est pas choisi pour la recette sous l'autre nom, apporté par la clé partagée.

## npm : le réglage du projet suffit

Sans aucune ligne sur le serveur, PyPI et npm choisis pour le projet : l'activité du worker ouvre `registry.npmjs.org`, et une passe dans le vrai bac à sable installe, teste et construit une interface React, puis installe et teste un projet `uv` (655 Mo au plus). Sans choix, npm répond 403 et `uv` continue de marcher.

**Ceci remplace le conseil de la recette n° 1** : la ligne `CADENCE_PASSES_DOMAINES_PAQUETS` n'est plus nécessaire. Il faut garder PyPI coché : le choix du projet remplace la liste du serveur, il ne s'y ajoute pas.

## Suites rejouées sur `e18716d`

| Suite | Résultat |
| --- | --- |
| `tests/unitaires` | 2 471 réussis |
| `ruff`, `ruff format`, `lint-imports`, `mypy` | propres |
| Intégration : clés partagées 32, sélection 11, accès partagés 22, migrations 8 | réussis |
| `vitest` ; Playwright (`acces`, `choix-modeles`, `demarrer-projet`, `captures-lot6`) | 385 et 76 réussis |
| CI de `e18716d` | 15 sur 15 ; celle du commit de ce rapport a échoué une fois sur un essai instable de `main` (R4) |

Un essai unitaire (`test_makefile.py`) a d'abord échoué parce que la suite était lancée depuis `make` ; il passe lancé directement.

## Réserves

- R1 (RG-02 trop prudente avec certains noms « …-latest ») et R3 (RG-06 compare encore les noms) restent, mineures, pour un prochain lot.
- R2 (npm fermé par défaut) est levée : il s'ouvre dans les réglages du projet.
- R4, nouvelle, présente sur `main` avant cette PR : `test_deux_projets_sans_plafond_de_passe_avancent_tour_a_tour` (S-38) est instable. Il a échoué une fois dans la CI de `a917293`, qui n'ajoutait que ce rapport.
  - **Cause** : l'ordre dans lequel les deux projets obtiennent la clé partagée varie. Si la recette finale du premier passe avant la recette du second, sa question normale, « Quel nom donner à la livraison 1 du projet ? », est déjà ouverte à la dernière assertion, qui attend zéro question.
  - **Vérifié** : en laissant le worker tourner un peu plus longtemps, cette question s'ouvre dans les deux projets, à l'identique sur `04986de` et sur `e18716d`. Cadence se comporte comme prévu ; c'est l'essai qui était à corriger.
  - **Levée** par `7863ec0`, relu : l'essai ne compte plus les questions de livraison et compte toujours toutes les autres ; aucun code du produit modifié, CI verte (15 sur 15).

## Pour le porteur, après la fusion

1. `sudo cadence mettre-a-jour`, puis `sudo cadence etat`. Prévoir environ une minute d'arrêt.
2. Dans l'interface, réglages du projet, « Bibliothèques externes » : cocher npm et laisser PyPI coché.
3. Facultatif, pour recevoir les alertes : `sudo cadence regler` et remplir les lignes de courriel.
4. En cas de problème juste après : `sudo cadence revenir`. Ce qui a été fait depuis la mise à jour est alors oublié.
