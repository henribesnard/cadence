# Rapport de recette — [S-19] Adaptateur moteur neutre (OpenHands)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/19-moteur-neutre.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-14 |
| Agent | Claude Code (session distincte du développement) |
| Environnement | `CLOUD` (démon Docker lancé à la main : `dockerd` en arrière-plan) |
| Secrets utilisés | aucun |
| Branche | `session/19-moteur-neutre` |
| PR | #19 |
| Commit recetté | `014307c` (dernier commit de code : `b222a80` ; `014307c` ne touche que le rapport) |
| Commit de départ (`main`) | `3cf56d5` (ouverture de la passe de recette) |
| Durée approximative | 1 h 30 |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES : tous les critères bloquants passent ; réserves R1 à R6 en suites.

## Commandes rejouées

Depuis la branche de la PR, environnement neuf (`uv` 0.13.15, version exigée par `pyproject.toml`) :

```bash
cd backend && uv sync --frozen
uv run ruff check && uv run ruff format --check && uv run mypy && uv run lint-imports   # propres
uv run pytest tests/unitaires --no-cov                     # 1002 passés
make infra-up && make migrer                               # PostgreSQL, Temporal, Mailpit
# image cadence-passe-openhands:test construite depuis une copie temporaire (méthode cloud
# de docs/DEVELOPPEMENT.md, Dockerfile du dépôt inchangé) ; `openhands --version` → 1.16.0
uv run pytest tests/integration/moteur_neutre --no-cov -v  # 5 passés (61 s)
```

Sur l'arbre **fusionné** `main` (avec S-09, fusionnée après l'ouverture de la PR) + PR, fusion locale sans conflit :

```bash
uv run ruff check && ruff format --check && mypy && lint-imports && alembic upgrade head   # propres
uv run pytest tests/unitaires --no-cov                     # 1067 passés
uv run pytest tests/integration/moteur_neutre tests/integration/api \
  tests/integration/test_migrations.py tests/integration/test_schema.py --no-cov  # 64 passés
```

La suite d'intégration complète n'est pas probante dans ce conteneur (images `passe-python`/`passe-node` non construites, gitleaks et osv-scanner absents, temps simulé de Temporal qui ne progresse pas, déjà constaté par la recette S-17, y compris sur `main`) : elle est jugée sur la CI de la PR, **6/6 verte sur `014307c`** (dont le job `integration` avec le seuil de couverture de l'adaptateur à 90 %).

Vérifications complémentaires :

- `requirements.txt` : recompilé avec la commande documentée en partant du fichier livré → **identique** ; recompilé à partir de rien → autre jeu, lui aussi antérieur au 2026-05-09 (voir R2).
- Sources consultées (2026-12-14) : PyPI `openhands` (dernière version 1.16.0) ; documentation OpenHands « Headless Mode », « Command Reference », « Installation », « LiteLLM Proxy » : `--headless`, `--json`, `-f/--file` et `--override-with-envs` y sont documentés, ainsi que les codes de sortie 0/1/2 et le préfixe `litellm_proxy/`. L'avertissement « The OpenHands CLI is no longer actively maintained » est présent sur les trois pages du CLI, avec un renvoi vers Agent Canvas et l'annonce que la page sera retirée.

## Essais de la recette (fichier de test temporaire, non commité, OpenHands réel + faux fournisseur scripté)

| Essai | Résultat |
| --- | --- |
| **Essai négatif de la recette** : l'agent répond en texte libre, sans outil `finish` ni bloc de compte rendu | `ECHEC` ; **exactement 2 conversations** (dont 1 avec « Compte rendu à reprendre ») ; journal « tentative 2 » ; motif `compte rendu absent ou invalide après relance : compte rendu absent…` ; conteneur supprimé ; une nouvelle observation ne relance pas une 3ᵉ fois |
| Même essai au niveau de `PasseWorkflow` (clé ouverte par la fausse passerelle) | issue `ECHEC`, passe `ECHEC` en base avec le motif ci-dessus, 2 conversations, clé révoquée, aucun alias actif, conteneur absent |
| Fournisseur qui refuse la clé (401, aucun script) | `ECHEC` après une relance ; motif `… aucune sortie à lire` (OpenHands sort pourtant en code 0, voir R3) |
| L'agent affiche son environnement (`env`, `git config -l`) | seule la valeur factice `cadence-factice-…` figure dans `LLM_API_KEY` ; la vraie clé de passe n'apparaît dans aucun échange |

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 15, 17, 18 `✅ Fusionnée` |
| Périmètre respecté | ✅ | Adaptateur, image, config/worker, `modele_passerelle` posé par `PasseWorkflow` (4 lignes), tests, ADR 0016, docs |
| CI verte, tests rejoués | ✅ | CI 6/6 sur `014307c` ; rejoués localement (branche et arbre fusionné), voir ci-dessus |
| Aucun test désactivé | ✅ | Aucun test supprimé, aucun `skip`/`xfail` ajouté ; tests instables connus de `main` non touchés |
| Aucun secret | ✅ | gitleaks CI vert ; recherche manuelle des motifs : valeurs factices seulement |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | PR, rapport et ADR 0016 (H03, H01, LiteLLM à la déconnexion, x86_64) |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | Domaines de test réservés (`.test`, `.invalid`) |
| `organisation_id` ; écrans | sans objet | Aucune table, aucun écran |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer le test d'intégration | oui | ✅ | 5/5 sur la branche, 5/5 sur l'arbre fusionné ; OpenHands 1.16.0 réel, proxy et runner de S-15, faux serveur qui refuse toute requête sans la clé de passe ou le jeton du dépôt |
| 2 | Essai réel (si H03) | non | non fait | H03 non levé |
| 3a | Session de référence simple de bout en bout | oui | ✅ | `test_session_de_reference_r01_de_bout_en_bout` : R01 évaluée par `references.evaluer` (tests cachés) sur le clone de la branche poussée |
| 3b | Annulation : conteneur et clé virtuelle libérés | oui | ✅ | `test_annulation_libere_conteneur_reseau_et_proxy` (conteneur, réseau, configuration du proxy supprimés, idempotent) ; `test_annulation_du_workflow_de_passe_…` (`ANNULEE`, conteneur absent, clé révoquée) |
| 3c | Options de ligne de commande vérifiées à la source | oui | ✅ | Relues par la recette dans la documentation officielle (ci-dessus) ; ADR 0016 § 1 conforme |
| 3d | CI verte, rapport poussé, aucun secret ni détail d'infrastructure | oui | ✅ | Voir checklist commune |
| — | Essai négatif : pas de compte rendu → échec technique, relancée une fois | oui | ✅ | Essais de la recette ci-dessus, et `test_echec_technique_apres_une_seule_relance` |

## Points jugés

- **CLI OpenHands « plus activement maintenu »** : risque **acceptable pour cette session**. Le CLI est le seul mode sans interface documenté ; il est épinglé (version + empreintes), isolé dans un conteneur sans secret derrière le proxy, et caché derrière l'interface commune des adaptateurs : le remplacer ne touchera ni le pilotage ni les autres adaptateurs. Le risque porte sur l'avenir (compatibilité avec de nouveaux modèles/fournisseurs via son LiteLLM figé en mai 2026, page de documentation appelée à disparaître) : remplacement à planifier avant la sélection des modèles (21) et la livraison (26), R6.
- **Image épinglée par empreinte, à la date du CLI** : correct. Base Python épinglée par empreinte, 195 paquets installés par `pip --require-hashes --no-deps` (la PR et le rapport disent 171 : écart de décompte, rattaché à R2), résolution bornée au 2026-05-09 justifiée (régression `authlib` reproduite par le développeur). Réserve documentaire R2 sur la reproductibilité de la commande.
- **Injection de la clé par le proxy en HTTPS sur 443 uniquement** : choix **correct et voulu** (aucun secret en clair, R1 de S-15). L'adaptateur refuse toute adresse de passerelle non HTTPS, hors 443 ou avec identifiants, et le worker n'enregistre pas le moteur neutre sans cette adresse : rien ne peut fuiter, mais la passerelle de développement (HTTP:4000) n'est pas utilisable telle quelle. Prérequis de déploiement (TLS de la passerelle, session 27), pas un défaut.
- **R1 de S-17** (au plus un appel non mesuré par passe interrompue) : analyse de l'ADR 0016 recevable (OpenHands fait ses appels séquentiellement ; arrêt du conteneur puis révocation). Non bloquant tant que H03 n'est pas levé ; reste une suite de S-17 à traiter **avant les vrais coûts**.
- **Course de l'abandon de session** : **non bloquante pour S-19, suite 06/17 prioritaire**. Constat de la recette dans le code : `SessionWorkflow` démarre `PasseWorkflow` (`pilotage/session.py`, `start_child_workflow` vers la ligne 392) **sans** `parent_close_policy`, donc avec `TERMINATE` par défaut, alors que les escalades et les sessions enfants du projet utilisent `REQUEST_CANCEL`. Ce code n'est pas modifié par la PR : le défaut est antérieur (06), S-19 le rend seulement plus visible par une clôture plus lente. Conséquence si elle se produit : passe `EN_COURS` en base, conteneur qui tourne jusqu'à durée max + 10 min, clé non révoquée jusqu'à durée max + 1 h, dans la limite de son plafond. Les critères de S-19 (annulation au niveau de la passe) sont bien remplis. À corriger **avant le premier essai réel (H03)** : R1.

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur pour S-19 (antérieur, 06/17) | Passe enfant terminée (`TERMINATE`) quand la session se ferme avant la fin de son annulation | Abandon d'une session pendant une passe OpenHands longue à clôturer (constaté par le développeur, de façon intermittente ; politique lue dans `session.py`) | Passe `ANNULEE`, conteneur supprimé, clé révoquée | Passe `EN_COURS`, conteneur et clé laissés aux filets (durées) |
| R2 | mineur (documentation) | La commande de `requirements.in` ne redonne le fichier livré que si l'on part de lui (`-o requirements.txt`) ; à partir de rien elle donne un autre jeu (ex. `litellm 1.85.0.dev1`, `pydantic 2.13.4`) | `uv pip compile …` (commande de l'en-tête) vers un fichier neuf | Même jeu, ou mention que le fichier livré sert de base | 14 versions différentes |
| R3 | mineur (diagnostic) | OpenHands sort en code 0 quand le fournisseur refuse la clé ; le motif ne dit que « aucune sortie à lire » ; les journaux gardent les codes de couleur ANSI | Passe sans clé valide côté fournisseur | Motif signalant l'erreur du fournisseur | Motif générique, journaux bruités |
| R4 | mineur | Au démarrage, OpenHands tente `pypi.org` (refusé par le proxy, sans effet) ; non mentionné dans l'ADR 0016 | Journaux de toute passe | Comportement documenté | Refus du proxy non expliqué |
| R5 | mineur | `AdaptateurMoteurNeutre._passes` n'est jamais purgé : chaque passe y garde son ordre (prompt jusqu'à 100 Ko) pour la vie du worker | Lecture du code | Entrée retirée une fois le résultat lu par le workflow | Croissance continue de la mémoire du worker |
| R6 | suite | CLI non maintenu | — | — | Remplacement par le SDK ou le serveur d'agent OpenHands, derrière la même interface |

## Réserves et suites proposées

- R1 : `parent_close_policy=REQUEST_CANCEL` (ou attente explicite de l'annulation) pour les passes enfants — avant H03 (06/17).
- R2 : préciser dans `requirements.in` que le fichier livré est la base de la recompilation.
- R3, R4 : motif d'échec plus parlant (erreurs du fournisseur), journaux sans ANSI, `pypi.org` documenté (ou désactivé si une option existe).
- R5 : purger l'entrée d'une passe une fois son résultat rendu.
- R6 et suites de la PR : remplacement du CLI, TLS de la passerelle sur 443 (27), renouvellement du jeton d'installation, R1 de S-17 avant les vrais coûts, choix de l'adaptateur et du modèle (21).

## Écarts par rapport au prompt de session

Aucun. Les essais complémentaires ont été faits dans un fichier de test temporaire, supprimé et jamais commité.

## Non vérifié / hypothèses

- Essai réel (H03 non levé) ; poussée sur GitHub réel (H01 non levé).
- Course R1 non reproduite par la recette : jugée sur la lecture du code et le constat du développeur.
- Suite d'intégration complète : jugée sur la CI (raisons d'environnement ci-dessus).

## Problèmes rencontrés

- Construction de l'image en cloud : méthode de `docs/DEVELOPPEMENT.md` (copie temporaire, autorité de l'environnement), avec le constructeur classique (`DOCKER_BUILDKIT=0`).
- Suite complète locale interrompue (environnement), remplacée par les sous-ensembles touchés et la CI.

## Conclusion

Fusionnable : critères bloquants vérifiés par la recette (dont l'essai négatif), CI verte, fusion avec `main` sans conflit et testée ; réserves mineures en suites, R1 à traiter avant le premier essai réel.

## Prochaine étape

Fusion de la PR #19 par l'agent de recette (squash), puis mise à jour de `ROADMAP.md` et du bloc d'état du `README.md` sur `main`.
