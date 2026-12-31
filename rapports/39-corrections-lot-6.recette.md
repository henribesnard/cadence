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
