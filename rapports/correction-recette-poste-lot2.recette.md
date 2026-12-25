# Rapport de recette — [Correction] Recette sur le poste, lot 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot2.recette.md` |
| Type | Recette n° 1 |
| PR | #47 |
| Branche | `session/correction-recette-poste-lot2` |
| Commit recetté | `6910451` (base commune avec `main` : `eee5902`) |
| Date | 2026-12-25 |
| Environnement | `CLOUD`, Docker démarré dans la session |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

## État à la fin de la session

Les dix points bloquants sont tenus. Une réserve majeure, non bloquante : une réponse peut se perdre si le worker est arrêté **et** que Temporal redémarre avant son retour. Rien n'est affiché comme fait à tort, et la question reste posée.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| `pytest tests/unitaires` | 1 953 réussis |
| `pytest tests/integration/pilotage` (trois parts) | 82 + 102 + 86 réussis |
| `pytest tests/integration/test_*.py` (base, migrations, reprise) | 62 réussis |
| `pytest tests/integration/api` | 115 réussis |
| `pytest` bac à sable, moteur neutre, contrôles et CLI d'abonnement (Docker réel) | 19 + 5 + 20 réussis |
| `pytest tests/bout_en_bout` | 12 réussis |
| `ruff check`, `ruff format --check`, `lint-imports`, `gitleaks` sur les 9 commits | conformes |
| `mypy` | aucune erreur dans les fichiers du dépôt (24 dans mes seuls essais jetables) |
| Web : `lint`, `typecheck`, `test` | conformes |
| Web : `test:e2e` (maquettes, axe-core, clavier) | 155 sur 155, en deux lancements (le premier coupé par ma limite de temps, sans échec) |
| Web : `test:e2e:api` (API réelle) | 95 sur 95 |
| Web : `test:e2e:bout-en-bout` | 3 sur 3 |

Aucun échec dans ces suites, aucune instabilité rencontrée : ni RL-5, ni RL-11, ni RL-14, ni nouvelle. CI de `6910451` : 8 sur 8.

Les images de passe ont été construites avec l'autorité et le proxy de l'environnement cloud, Dockerfiles inchangés. Mes essais jetables ne sont pas livrés.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #44, #45, #46 |
| Périmètre respecté | ✅ | Ni `ROADMAP.md`, ni `README.md` racine, ni CI, ni infrastructure |
| CI verte, tests rejoués | ✅ | Voir ci-dessus |
| Aucun test désactivé ni affaibli | ✅ | Tous les essais modifiés relus. `test_essai_refuse_sur_un_acces_arrete` est renforcé : refus par accès, refus si tous les modèles sont arrêtés, puis acceptation si un seul l'est |
| Aucun secret, aucun détail d'infrastructure | ✅ | gitleaks et relecture |
| Aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | Le cas de la réponse perdue l'était honnêtement ; il est désormais établi (R1) |
| Journal sur `main` ; la PR ne modifie pas `ROADMAP.md` | ✅ | |
| `organisation_id` ; `docs/DESIGN.md` | ✅ | Aucune table nouvelle ; écrans conformes |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | RP-23, cas réel | oui | ✅ | 26,04 sur 25 et 33,5 M sur 30 M, session 01 en recette : réponse depuis l'escalade seule, limite relue en base, session fusionnée sans autre geste |
| 2 | RP-23, cas limites | oui | ✅ | Voir « Limites » |
| 3 | Effet de chaque option | oui | ✅ | Code relu option par option ; réserve R2 sur le plan différentiel |
| 4 | RP-24, RQ-1 | oui | ✅ | Voir « Attente » |
| 5 | RP-20 | oui | ✅ pour les prompts | Prompts relus en base après un pilotage complet : sessions suivantes, zones, consigne de comparaison. Cas des sessions 06, 07 et 08 (« aucune route », « GET renvoie 405 », liste exacte) couverts par les consignes. Effet sur un vrai modèle : **non vérifié** |
| 6 | RP-2 | oui | ✅ | Voir « Archivage » |
| 7 | Pannes réelles | oui | ✅ | Voir « Pannes » ; réserve R1 |
| 8 | RL-2, RL-4, RL-6, RL-11, RP-12, RQ-4 | non | ✅ | Essais dédiés relus et rejoués |
| 9 | Rejeu et reprise réelle | oui | ✅ | Ancien worker réel puis worker de la PR, sur le même serveur Temporal, depuis `8a9035e` (avant #45) et depuis `eee5902` : livraison à « Vos essais » avec trois retours non envoyés, limite relevée depuis l'escalade, livraison 2 atteinte |
| 10 | Suite et CI vertes | oui | ✅ | |
| 11 | Écrans à 1 280 et 390 px, clair et sombre, clavier, axe-core | non | ✅ | Captures ouvertes et regardées : pas de débordement, textes lisibles, action évidente |

### Limites (points 1 et 2)

- Deux escalades du même accès, réponses simultanées à 30 et 60 : la limite finale est 60, jamais abaissée ; les deux décisions sont consignées. Un nouvel envoi rend 409.
- Vide, espace, `NaN`, infini, négatif : 422. Montant absent : 409, avec la marche à suivre. Rien ne change en base.
- Limite passée à 9 000 dans Réglages, puis réponse avec l'ancien écran : 409, « La limite a changé entre-temps ». Le projet était déjà reparti.
- 1 000 pour une limite de 25 : accepté sans confirmation supplémentaire. Au-delà de cent fois, l'escalade renvoie à Réglages, qui accepte (R3).
- Temporal arrêté : 503 en 5,7 s, « votre demande n'a pas été prise en compte », limite inchangée, question ouverte.
- Worker arrêté, deux envois différents (60 et 70) : 503 en 10,2 s, puis un seul relèvement, à 60, au retour du worker.

### Attente (point 4)

- 31 heures simulées : **un seul** avertissement d'attente. Les autres courriels sont les relances ordinaires des questions.
- Historique : 339 événements à 1 h, 1 206 à 7 h, 616 à 31 h. Il est renouvelé par « Continue as New » et reste borné. Le journal du projet n'ajoute rien entre deux états identiques.
- Planification et vérification finale : une annonce, reprise à l'heure dite ou dès que la limite est relevée, y compris après un redémarrage du worker.
- Causes relues et rejouées : limite, modèle différent exigé en recette, question ouverte, session laissée bloquée, jalon.

### Archivage (point 6)

- **En pleine passe, avec un vrai conteneur du bac à sable** : conteneur et réseau disparus en 0,6 s, passe `ANNULEE`, aucun courriel, aucune écriture sur le dépôt. Restauré, le projet va jusqu'à la fusion sans reste.
- Au repos, avec archivage et restauration répétés à la suite : aucun lancement, courriel ni écriture ; l'attente est de nouveau affichée ensuite.
- En livraison, en planification et en vérification finale : essais du dépôt rejoués ; tags et fichiers inchangés, question retrouvée et utilisable.
- Révocation de la clé : elle suit la clôture normale de la passe (code relu, essais de la passerelle rejoués). Elle n'a pas été éprouvée avec une passerelle réelle pendant un archivage.

### Pannes (point 7)

| Panne provoquée | Observé |
| --- | --- |
| Worker arrêté, Temporal en marche | « Transmise, non confirmée » en 10 s ; appliquée une fois au retour |
| Worker arrêté, **puis Temporal redémarré** avant son retour | Réponse perdue (R1) |
| Temporal arrêté | 503 net ; rien de modifié |
| PostgreSQL coupé avant la réponse | Erreur ; question ouverte ; seconde réponse acceptée |
| PostgreSQL coupé 50 ms ou 200 ms après l'envoi | Réponse confirmée au retour de la base ; un seul tag posé |
| API coupée, moteur injoignable, flux muet | Parcours de l'interface rejoués ; le flux muet reste simulé |

## Migration 0014

Éprouvée sur une base en 0013 remplie par le jeu de démonstration (16 tables, 55 lignes) : montée, rejeu, descente et remontée laissent chaque ligne identique (empreintes par table). `alembic check` ne trouve aucun écart. Deux colonnes facultatives, nulles partout.

La migration elle-même n'exige pas de sauvegarde. **J'en recommande une quand même**, car la mise à jour n'a pas de retour en arrière : l'ancien code ne sait plus reprendre un projet renouvelé. La procédure de `docs/DEVELOPPEMENT.md` n'en parle pas (R4). La sauvegarde et sa restauration ont été éprouvées pour PostgreSQL ; celle de Temporal aussi : la copie se rouvre seule avec ses 439 exécutions.

## Mise à jour du poste (#45, #46 et ce lot)

Une seule fois, après la fusion. Commandes depuis `backend/`. Le projet peut rester à « Livré, à vous d'essayer », retours non envoyés compris.

1. Répondre aux alertes Sécurité ouvertes. Vérifier que l'App Orchestrateur a la permission « Administration : Read and write » sur le dépôt du projet.
2. Couper « Lancements actifs », attendre la fin de la passe en cours, puis arrêter l'interface, l'API et le worker (Ctrl+C). N'envoyer aucune réponse à partir de là.
3. Sauvegarder PostgreSQL et Temporal ensemble :

   ```bash
   DC="docker compose -f ../infra/docker-compose.dev.yml"
   mkdir -p ~/cadence-sauvegarde
   $DC exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > ~/cadence-sauvegarde/postgres.dump
   $DC stop temporal
   $DC cp temporal:/home/temporal ~/cadence-sauvegarde/temporal
   $DC start temporal
   ls -lR ~/cadence-sauvegarde
   ```

   Les deux doivent être présents et non vides. Ne pas les mettre dans le dépôt.
4. Mettre à jour :

   ```bash
   git checkout main && git pull origin main
   uv sync --frozen
   make migrer
   (cd ../web && pnpm install --frozen-lockfile)
   ```

   Les images de passe ne sont à reconstruire que si le poste est antérieur à la session 30.
5. Relancer l'API et le worker avec le même fichier d'environnement qu'avant, puis l'interface. Jamais deux workers de versions différentes.
6. Contrôler Réglages → « Protection de main » (« Vérifier de nouveau » si besoin), la question de livraison et les trois retours, puis remettre « Lancements actifs ».

En cas de problème : mettre en pause, ne rien terminer à la main dans Temporal, le signaler. Ne jamais restaurer une seule des deux sauvegardes.

## Défauts

Aucun défaut bloquant.

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | **Majeure**, non bloquante | Réponse perdue après deux pannes successives | Arrêter le worker ; répondre à une question (503 en 10 s) ; redémarrer Temporal ; relancer le worker | Réponse appliquée, ou enregistrée en base et rattrapée, comme les demandes de #46 | Réponse jamais appliquée ; la question reste ouverte |
| R2 | Mineure, antérieure à la PR | Plan **différentiel** : « Je modifie la PR moi-même » ou une réponse libre ferme la question sans la rouvrir. L'approbation reste possible depuis l'écran du plan, plus le rejet | Lecture de `planification.py` ; non rejoué | Question rouverte, comme pour un premier plan | Question fermée |
| R3 | Mineure | Au-delà de cent fois la limite, l'escalade refuse et renvoie à Réglages ; rien ne l'annonce avant l'envoi | Limite à 25, saisir 5 000 | Refus annoncé pendant la saisie | Refus à l'envoi |
| R4 | Mineure | La procédure de mise à jour ne prévoit aucune sauvegarde | `docs/DEVELOPPEMENT.md` | Sauvegarde décrite | Voir la procédure ci-dessus |
| R5 | Mineure | Projet archivé : « Arrêt d'urgence », « Limites » et « Gérer » gardent l'apparence de boutons actifs ; l'API refuse en l'expliquant | Réglages d'un projet archivé | Boutons désactivés, comme « Enregistrer » | Boutons actifs |

### Pourquoi R1 n'est pas bloquante

- **Le porteur est-il averti ?** En partie. Le message dit « Inutile de la renvoyer : elle s'appliquera à son retour », ce qui est faux dans ce cas. Il ajoute : « Si la question est encore posée ensuite, répondez de nouveau », ce qui est exact et suffit. Une seconde réponse est acceptée et s'applique une fois.
- **La base fait-elle foi ?** Elle ne ment pas : la question y reste ouverte et l'écran la montre. Mais la réponse n'y est pas consignée, contrairement aux demandes de #46. L'exigence « ni perte » de la fiche n'est donc pas tenue dans ce cas.
- Il faut deux pannes dans cet ordre, le porteur a déjà été prévenu que sa réponse n'est pas confirmée, et rien d'irréversible n'est fait. À corriger en tête du lot 3.

## Non vérifié

- RP-20 avec un vrai modèle : la clé Mistral de l'environnement est refusée (401, constaté). À éprouver sur le poste.
- Vrai silence du flux derrière VS Code (RP-10), dont la cause reste inconnue.
- Révocation d'une clé réelle pendant un archivage.
- R2, établie par lecture seulement.

## Écarts par rapport au prompt de session

Les cas des sessions 06, 07 et 08 ont été vérifiés avec les énoncés repris dans les essais de Cadence, pas dans le dépôt du projet d'essai, hors de l'accès de cette session.

## Conclusion

Fusionnable : les points bloquants sont tenus et l'état exact du poste reprend réellement. R1 à R5 vont au lot 3.
