# Rapport de fin de session — [S-19] Adaptateur moteur neutre (OpenHands)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/19-moteur-neutre.md` |
| Type | Développement |
| Date | 2026-12-13 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` (Docker lancé à la main : `dockerd` en arrière-plan) |
| Secrets utilisés | aucun |
| Branche | `session/19-moteur-neutre` |
| Commit de départ | `8186263` (main, ouverture de la passe) |
| Dernier commit | `b222a80` (code) |
| PR | #19 |
| Durée approximative | 3 h |

## État à la fin de la session

Terminé et prêt pour la recette. Essai réel non fait : jalon H03 non levé (`non vérifié`).

## Ce qui a été fait

- **Image de passe** `infra/images/passe-openhands` : OpenHands CLI 1.16.0 dans un environnement virtuel en lecture seule (`/opt/openhands`, hors des tmpfs du runner), 171 dépendances épinglées par version et empreinte (`pip --require-hashes`), résolues à la date de publication du CLI (`--exclude-newer 2026-05-09`) : résolues aujourd'hui, elles cassent OpenHands (`authlib` manquant, constaté). Point d'entrée `cadence-passe-openhands` : clone, branche, puis `openhands --headless --json --override-with-envs -f <ordre>` sous `timeout`.
- **Adaptateur** `cadence.adaptateurs.moteur_neutre` (interface commune, session 06) au-dessus du runner et du proxy de la session 15 :
  - clé virtuelle de la passe recalculée (`cle_de_passe`, session 17) et **posée par le proxy** sur le domaine de la passerelle ; le conteneur ne voit qu'une valeur factice dans `LLM_API_KEY` ; modèle `litellm_proxy/<accès>/<modèle>` ;
  - jeton du dépôt (App « Agents », `jeton_installation` de la session 14) posé par le proxy sur `github.com` (git, en-tête `Basic x-access-token`) et `api.github.com` ;
  - résultat : sortie JSON d'OpenHands relue (message de l'outil `finish`, puis messages de l'agent), compte rendu validé par `compte_rendu.decider` (session 18), **une seule relance** dans un nouveau conteneur avec le gabarit `rappel_compte_rendu`, puis échec technique ; journaux courts (bilan, refus du proxy, fin de sortie) ; coût laissé à la mesure de la passerelle ;
  - annulation : conteneur, réseau et configuration du proxy supprimés (idempotent) ;
  - aucune attente ni relance écrite à la main : `CapaciteAtteinte` remonte (au lancement et à la relance) et Temporal relance l'activité.
- **Pilotage** : `OrdreDePasse.modele_passerelle`, posé par `PasseWorkflow` quand la clé est ouverte. Worker : adaptateur enregistré si l'image, l'adresse HTTPS de la passerelle vue des passes, la passerelle et l'App « Agents » sont configurées (variables `CADENCE_MOTEUR_NEUTRE_*`, `CADENCE_GITHUB_AGENTS_APP_ID`, `_PRIVATE_KEY`, `_INSTALLATION_ID` dans `.env.example`).
- **OpenHands « skills » publics** : le CLI clone à chaque démarrage, sans version, `github.com/OpenHands/extensions` (code lu, non désactivable par option). Détourné vers un domaine réservé (`git config url.….insteadOf`) que le proxy refuse.
- **Tests** : 36 unitaires (règles pures ; cycle de vie sur un faux runner : idempotence, relance, plafond de passes, reprise après redémarrage, annulation ; configuration et worker) ; 5 d'intégration avec OpenHands réel dans le bac à sable, face à un faux serveur HTTPS (fournisseur scripté + dépôt `git http-backend`) qui refuse toute requête sans la clé de la passe ou le jeton du dépôt. Couverture de l'adaptateur ajoutée à la CI (seuil 90 %).
- **ADR 0016** : choix, options vérifiées à la source, impact de R1 (S-17), non vérifié.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Le test d'intégration fait passer une session de référence simple de bout en bout (faux fournisseur) | ✅ | `test_session_de_reference_r01_de_bout_en_bout` : OpenHands réel modifie `texte.py`, ajoute les tests, pousse la branche ; compte rendu valide (C1 à C4) ; la vérification automatique de R01 (`references.evaluer`, tests cachés) réussit sur le clone de la branche |
| Annulation d'une passe en cours : conteneur et clé virtuelle libérés (test) | ✅ | `test_annulation_libere_conteneur_reseau_et_proxy` (conteneur, réseau et configuration du proxy supprimés pendant un `sleep 600` de l'agent) ; `test_annulation_du_workflow_de_passe_libere_conteneur_et_cle_virtuelle` (`PasseWorkflow` réel ouvre la clé, OpenHands tourne, le workflow est annulé : passe `ANNULEE`, conteneur absent, clé révoquée) |
| Options de ligne de commande vérifiées à la source ou marquées `non vérifié` | ✅ | ADR 0016 § 1 : chaque option avec sa page de documentation officielle et le code lu |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | ✅ | CI 6/6 verte sur `b222a80` (1279 tests, couverture de l'adaptateur 96 %, seuil CI 90 %) ; gitleaks 8.30.1 local et en CI : aucune fuite ; valeurs de test factices |

## Écarts par rapport au prompt de session

- La relance du compte rendu se fait dans un **nouveau conteneur** (nouvelle conversation, ordre initial + rappel), pas par `--resume` : garder `~/.openhands` entre deux conteneurs demanderait un montage en écriture, refusé par le runner (ADR 0009).
- Ajout de variables de configuration de l'App « Agents » (identifiant, clé, installation), nécessaires pour donner au conteneur un jeton limité au dépôt.

## Non vérifié / hypothèses

- Essai réel (Mistral Studio ou OpenRouter) : H03 non levé.
- Poussée sur GitHub avec le jeton posé en `Basic` par le proxy : H01 non levé (vérifié contre `git http-backend` seulement).
- Comportement de LiteLLM à la déconnexion du client pendant un appel (impact de la réserve R1 de S-17 : au plus un appel non mesuré par passe interrompue, ADR 0016).
- Image construite et testée pour x86_64 seulement.

## Problèmes rencontrés

- **CLI non maintenu** : la documentation officielle signale qu'OpenHands CLI « n'est plus activement maintenu » (au profit d'Agent Canvas, avec interface). C'est encore le seul mode sans interface documenté ; retenu, épinglé, remplacement en suite.
- **Dépendances cassées** à la résolution du jour (`authlib`) : résolution figée à la date de publication.
- Outils d'OpenHands 1.16.0 : un appel sans `security_risk` est refusé, `create` n'écrase pas un fichier existant (constaté ; le faux fournisseur scripté en tient compte).
- CI : le constructeur classique de Docker (utilisé par le SDK Python dans les tests) refuse `COPY --chmod` ; option retirée (le script est exécutable dans git).
- **Abandon d'une session pendant une passe longue à clôturer** : en essayant un test d'abandon de bout en bout (session → passe → OpenHands), le workflow de passe a été vu, de façon intermittente, se terminer sans clôturer la passe (restée `EN_COURS`, journal Temporal « Activity not found on completion… Completed workflow », puis « No completion event found »). Hypothèse : la session se termine avant que sa passe enfant ait fini de s'annuler (clôture lente ici : arrêt Docker, puis minuterie de mesure de 20 s), et la passe est alors terminée par la politique de fermeture par défaut (`TERMINATE`). Comportement du pilotage (sessions 06 et 17), hors périmètre : non corrigé, test remplacé par une annulation directe de `PasseWorkflow` (déterministe, 5/5 et CI verte) ; voir les suites.
- Environnement cloud : image construite depuis une copie temporaire (autorité de l'environnement, apt en HTTPS), Dockerfile inchangé (`docs/DEVELOPPEMENT.md`).
- Tests à temps simulé du pilotage : comme signalé par la recette S-17, ceux qui attendent un délai ne progressent pas dans ce conteneur (ex. `test_cle_revoquee_apres_un_delai_depasse`) ; jugés sur la CI. Tests instables connus de `main` (`test_budgets::test_plafond_total…`, `test_scenario_depassement_de_memoire`) : hors périmètre, non modifiés.

## Suites proposées

- Remplacer OpenHands CLI (non maintenu) par le SDK OpenHands ou son serveur d'agent, derrière la même interface.
- Exposer la passerelle LLM en HTTPS sur 443 pour les passes (le proxy n'injecte de secret qu'en TLS) : session 27.
- Renouveler le jeton d'installation (une heure) pour les passes plus longues (suite de S-15).
- R1 de S-17 : mesurer l'appel en vol après la révocation.
- Pilotage (06/17) : vérifier qu'une session abandonnée attend la fin de l'annulation de sa passe enfant (ou `parent_close_policy=REQUEST_CANCEL` pour les passes), sinon la passe peut rester `EN_COURS` et sa clé non révoquée (filet : durée de vie de la clé).
- Session 21 : choix de l'adaptateur et du modèle par passe (aujourd'hui `adaptateur` de l'entrée du projet).

## Prochaine étape

Lancer la recette dans une nouvelle session, environnement `CLOUD` (Docker requis) :

> Récupère la branche de la PR #19 (`git fetch origin && git checkout session/19-moteur-neutre && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/19-moteur-neutre.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/19-moteur-neutre.recette.md`, et fusionne la PR si tu la valides.
