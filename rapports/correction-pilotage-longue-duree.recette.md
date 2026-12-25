# Rapport de recette — Correction transverse « pilotage de longue durée et pannes de Temporal »

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilotage-longue-duree.recette.md` (version de `main`, contrôle 8 bis compris) |
| Type | Recette n° 1 |
| PR | #46 |
| Commit recetté | `d9b5d60` |
| Date | 2026-12-25 |
| Agent | Claude Code, session distincte de celle du développement |
| Environnement | `CLOUD`, Docker |
| Secrets utilisés | aucun |
| **Verdict** | **REFUSÉE** : un critère bloquant sur dix n'est pas atteint (8 bis) |

## En bref

- **Le produit est bon.** RP-21, RP-22, RL-7 et RL-8 sont corrigés. Aucun défaut du pilotage trouvé, y compris sur un vrai serveur Temporal à limite abaissée.
- **Ce qui bloque est un essai.** `test_essai_livraison.py`, répété sous charge, échoue encore : 1 exécution sur 96, contre 8 sur 36 sur `main` (échec ou blocage). La fiche demande « sans échec ni blocage ». RL-9 a une seconde cause, que la PR ne traite pas (B1).
- La correction attendue ne touche que les essais. La recette suivante pourra se limiter à B1, à la CI et aux réserves traitées.

## Défaut bloquant

### B1 — RL-9 : une seconde cause de blocage reste dans `test_essai_livraison.py`

| | |
| --- | --- |
| Essai | `test_recapitulatif_arrete_avec_son_lot_l_envoie[True]` |
| Attendu | Aucun échec sous charge (contrôle 8 bis) |
| Obtenu | 1 échec sur 96 exécutions du fichier, 12 en parallèle, machine de 4 cœurs chargée. `TimeoutError` au bout de 60 s, ligne 361. Le journal porte « invalid history builder state for action » |
| Le produit est-il touché ? | Non. Le même essai passe 120 fois sur 120 sur un vrai serveur |

**Cause établie :**

1. L'essai annule l'escalade, puis attend `handle.result()`. Sur le serveur d'essai, cette attente autorise le saut de temps.
2. L'horloge peut alors sauter jusqu'à l'heure du récapitulatif, et la minuterie du récapitulatif se déclenche : 9 fois sur 40 dans ma mesure. L'escalade close, l'horloge aurait dû rester en place.
3. Si ce déclenchement tombe pendant que le récapitulatif traite son annulation, celui-ci demande l'arrêt d'une minuterie déjà passée. Le serveur d'essai refuse la réponse et ne représente jamais la tâche. Son code le montre : `processCancelTimer`, dans `TestWorkflowMutableStateImpl.java`, juste au-dessus du cas `ACTIVITY_UNKNOWN` déjà traité par la PR.

`banc.annuler` attend le repos du workflow, mais pas celui de l'horloge.

**Reproduction à coup sûr du mécanisme**, sans Cadence : un workflow attend une minuterie d'une seconde. On l'annule 0,3 s avant l'échéance, et sa réponse prend 0,6 s puis lance une autre attente.

| Serveur | Bloqués |
| --- | --- |
| Serveur d'essai du SDK 1.37.0 | 4 sur 4 |
| Vrai serveur | 0 sur 4 |

**Piste, mesurée mais non appliquée** : attendre la fin de l'escalade sans saut de temps (`env.auto_time_skipping_disabled()`). L'horloge n'a plus bougé, et la minuterie ne s'est déclenchée aucune fois sur 40. À vérifier aussi dans les autres essais qui attendent un résultat avant d'annuler un second workflow.

## Réserves

Toutes mineures. Aucune ne justifierait seule un refus.

| # | Constat | Attendu |
| --- | --- | --- |
| R1 | Worker arrêté mais Temporal en marche : la réponse à une question reste sans retour pendant au moins 75 s, sans message. Elle est bien prise en compte au retour du worker. Antérieur à la PR | Un délai et un message |
| R2 | Une demande refusée en 503 laisse une trace dans le journal, comme si elle avait eu lieu : constaté pour la vérification de la protection ; livraison et planification par lecture du code. L'ADR 0025 dit « rien n'est fait ». Antérieur | Pas de trace, ou une trace qui dit le refus |
| R3 | ADR 0025 : planification en attente d'un accès, « au plus 60 » événements par jour et « plus de 2 ans ». Mesuré : 82 à 86 par jour, soit environ 1 an et 7 mois. Sans conséquence pratique | Corriger les deux chiffres |
| R4 | Si Temporal tombe entre l'approbation enregistrée et le démarrage du projet (fenêtre très étroite), le message invite à approuver de nouveau alors que l'écran n'affiche plus le bouton. Lecture du code, non reproduit | Garder un moyen de relancer |
| R5 | Un test qui dépasse 300 s arrête toute la suite, sans rapport JUnit ni couverture | Acceptable, voir le point 6 |

## Points demandés

### 1. Renouvellement, vrai serveur, limite abaissée

Suggestion et limite abaissées ensemble (90 et 600 événements).

- **Sur `main`** (`d8b59bc`) : projet et session tués par Temporal en 19 s, à 601 événements. RP-21 est reproduit.
- **Sur la PR** : projets menés au bout. Renouvellements vérifiés pendant une passe en cours, une question ouverte, un jalon, une pause, un accès épuisé, une CI lente, **une zone occupée par une autre session** et **une fusion prête**. Aucune passe, fusion, question ni courriel en double ; historiques rejoués sans écart.

J'ai aussi forcé des renouvellements très fréquents dans toute la suite du pilotage : 85 essais réussis, 10 échoués. Cause trouvée et étrangère à la PR : le serveur d'essai cesse de faire avancer le temps après `continue_as_new` si un enfant est encore ouvert. Cela se reproduit en vingt lignes sans Cadence.

### 2. Annulation, reprise, modification du plan, rafales

- Abandon et reprise après renouvellement, par signal ou par la base seule : conformes.
- Rafale : 30 modifications du plan et 7 questions envoyées pendant les renouvellements. 16 exécutions, 32 sessions fusionnées une seule fois, 30 modifications et 7 questions retrouvées, rien de perdu.
- Niveau de projet accepté : essais existants réussis, y compris avec des renouvellements forcés.

### 3. Projet de l'ancien code, historique déjà long

Aide livrée rejouée, puis variante plus dure : quatre redémarrages du nouveau worker pendant la passe, réponse à une question et jalon levé pendant la passation. Tout est fusionné, sans doublon, historiques rejoués.

### 4. Pannes

Temporal réellement arrêté, proprement puis brutalement.

- Arrêt d'urgence demandé pendant la panne avec deux fusions prêtes : **aucune fusion ni passe au retour**.
- Panne longue, « pause, reprise, pause », « reprise, pause, reprise », « arrêt d'urgence, pause » : la dernière demande gagne.

### 5. Actions refusées (503)

Réponse à une question, approbation du plan, vérification de la protection : refus en 6 à 10 s, message clair, saisie conservée, plan resté proposé, nouvel essai réussi au retour. Seule la trace au journal est de trop (R2).

**La justification de l'ADR 0025 tient.** La réponse est validée et consignée par le workflow ; l'enregistrer ailleurs créerait deux vérités. Rien n'est perdu et le porteur sait quoi faire.

### 6. RL-7, RL-9 et délai par test

- **RL-7** : l'essai ajouté, joué sur le code de `main`, donne deux courriels ; un seul sur la PR. La cause touche bien le produit.
- **RL-9, première cause** : confirmée. Annulation à l'instant où une activité finit : 56 blocages sur 240 sur le serveur d'essai, 0 sur 240 sur un vrai serveur.
- **RL-9, seconde cause** : B1.

| `test_essai_livraison.py`, 12 en parallèle | `main` | PR |
| --- | --- | --- |
| Exécutions | 36 | 96 |
| Échecs | 1 | 1 |
| Bloquées, coupées à 120 s | 7 | 0 |

- **Blocage provoqué** : code de sortie 1 et test nommé. Les tests suivants ne sont pas joués, faute de pouvoir arrêter proprement un test bloqué. **C'est acceptable** : la CI est de toute façon rouge, le test est nommé, et c'est mieux que deux heures d'attente muette.

### 7. Tests existants modifiés

Je les ai tous lus : aucun n'est affaibli, ignoré, supprimé ni relancé en boucle.

| Modification | Jugement |
| --- | --- |
| `handle.cancel()` devient `banc.annuler` | Légitime : seul le moment change. Insuffisant pour B1 |
| Parallélisme 0 remplacé par la pause | Légitime : la base interdit 0 |
| Réglage écrit en base avant le signal | Légitime : c'est ce que fait l'API |
| Marqueur des jalons attendu à zéro ; champ `moteur_joignable` | Suivent le nouveau comportement |

### 8. Simplicité et usage de Temporal

Confronté à la documentation : `continue_as_new` sur suggestion du serveur, hors des gestionnaires ; politique de fermeture des enfants à prévoir quand le parent se renouvelle ; attente peu fréquente par relances d'activité. L'usage est conforme. `enfants.py` (151 lignes) est nécessaire : Temporal ne transmet pas les enfants à l'exécution suivante. Aucun mécanisme maison superflu.

## Croissance

| Cas (vrai serveur) | Seuils réels de Temporal | Seuil abaissé |
| --- | --- | --- |
| Retenu par un jalon | 5 jours, 6 exécutions, 4 115 événements au plus | 75 exécutions, 225 événements au plus |
| En pause | 5 jours, 7 exécutions, 4 127 au plus | 75 exécutions, 225 au plus |
| Actif, passe en cours | 5 jours, 7 exécutions, 4 130 au plus | 75 exécutions, 127 au plus |

Un projet se renouvelle environ toutes les 20 heures : 75 exécutions représentent donc environ 60 jours. Chaque projet est ensuite allé au bout, sans passe relancée ni doublon. Autres workflows sur 60 jours simulés : session bloquée 77 → 77 événements, récapitulatif 11 → 671, escalade 11 → 38.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| ruff (check et format), mypy, lint-imports, `cadence-openapi --verifier` ; lint et typage de l'interface | sans erreur |
| `tests/unitaires` | 1 902 réussis |
| Intégration : pilotage, en deux moitiés | 149 et 101 réussis |
| Intégration : API, contrôles, racine | 182 réussis |
| Intégration : bac à sable, CLI par abonnement, moteur neutre | 37 réussis |
| `tests/bout_en_bout` | 12 réussis |
| Vitest | 249 réussis |
| Playwright : fictif, API réelle, bout en bout | 146, 94 et 3 réussis |
| gitleaks sur les commits de la PR | aucune fuite |

**Durée de la CI**, job « integration » : 34 min, contre 26 à 30 min sur `main`. Les 26 tests ajoutés coûtent 1 min 43 s ; le reste de l'écart vient de la machine (mêmes tests comparés un à un). Aucun test de `main` ne manque ni n'est sauté.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #45 |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | 8 jobs sur 8 sur `d9b5d60` |
| Aucun test désactivé | ✅ | Point 7 |
| Aucun secret, aucune donnée réelle, aucun détail sensible d'infrastructure | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal sur `main` complet ; la PR ne modifie ni `ROADMAP.md` ni le `README.md` | ✅ | |
| Rapport de développement fidèle | ❌ partiel | « 0 sur 60 » n'est pas confirmé sur une plus longue série (B1) ; chiffres de l'attente d'accès (R3) |
| `organisation_id` ; écrans conformes | ✅ | Aucune table ; axe-core sans violation dans les suites |
| Ne pas réinventer | ✅ | Point 8 |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | RP-21 reproduit sur `main`, corrigé sur la PR | oui | ✅ | Point 1 |
| 2 | Renouvellement pendant chaque attente | oui | ✅ | Point 1 |
| 3 | Signaux en rafale | oui | ✅ | Point 2 |
| 4 | Croissance bornée | oui | ✅ | « Croissance » |
| 5 | RP-22, vraies pannes | oui | ✅ | Point 4 |
| 6 | Écran et API exacts | oui | ✅ | Points 4 et 5, réserves R1, R2 et R4 |
| 7 | Rejeu et reprise ancien → nouveau worker | oui | ✅ | Point 3 |
| 8 | Suite et CI vertes, aucun test affaibli, durée | oui | ✅ | « Commandes rejouées », point 7 |
| 8 bis | RL-7 et RL-9 | oui | ❌ | **B1** : 1 échec sur 96 sous charge. RL-7 et blocage provoqué : conformes |
| 9 | Mécanismes de Temporal | oui | ✅ | Point 8 |
| 10 | Écrans à 1 280 et 390 px, clair et sombre | non | ✅ | 16 captures regardées, sans débordement |

## Mise à jour du poste

À appliquer **après la fusion de #46** et **après la livraison v1** du projet d'essai. Une seule procédure couvre #45 et #46. Aucune migration, variable ni image nouvelle (constaté dans les diffs). Procédure relue et reprise réelle vérifiée ici ; elle n'a pas été jouée sur le poste.

1. Sur GitHub, vérifier que l'App Orchestrateur a « Administration : Read and write » et que l'installation l'a acceptée.
2. Pousser sur `main` du projet d'essai ce qui doit encore l'être directement : ensuite, tout passe par une PR.
3. Laisser **Temporal et PostgreSQL démarrés**. Mettre le projet en pause et attendre, si possible, la fin de la passe en cours.
4. Arrêter l'ancien worker et l'API. Jamais deux workers de versions différentes à la fois.
5. `git checkout main && git pull origin main` ; dans `backend/`, `uv sync --frozen` puis `make migrer` (sans effet attendu) ; dans `web/`, `pnpm install --frozen-lockfile`.
6. Relancer ensemble l'API, le worker et l'interface, avec le même fichier d'environnement ; reprendre le projet.
7. Réglages → « Protection de main » : « Vérifier de nouveau » si le pilotage est terminé. Attendu : « `main` est protégée ». Sinon, suivre l'action affichée.
8. Dans Temporal, plusieurs exécutions « Continued as New » et une « Running » pour un même projet : c'est normal. Ne rien terminer ni relancer à la main.

**Pas de retour à l'ancien code** une fois un projet renouvelé : mettre en pause et corriger en avant.

## Non vérifié / hypothèses

- Soixante jours aux seuils réels : cinq jours joués par cas, le reste déduit du nombre de renouvellements à seuil abaissé.
- Effet sur un vrai dépôt GitHub ; procédure sur le poste.
- R2 (livraison, planification) et R4 : lecture du code.
- La mise à jour appliquera aussi un abandon ou une reprise perdu autrefois pendant une panne (lecture du code). C'est voulu, mais peut surprendre.

## Écarts et problèmes rencontrés

Images de passe construites depuis une copie adaptée au proxy de la session cloud. Scripts d'essai jetables, non livrés.

## Prochaine étape

Correction n° 1 sur la même branche : B1, et de préférence R2 et R3. Puis recette n° 2, limitée à B1 (répétition d'au moins 96 exécutions sous charge), à la CI et aux réserves traitées.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilotage-longue-duree.recette.md` |
| Type | Recette n° 2, après la correction n° 1 |
| PR | #46 |
| Commit recetté | `1e808f8` |
| Date | 2026-12-25 |
| Agent | Claude Code, session distincte de celles du développement et de la recette n° 1 |
| Environnement | `CLOUD`, Docker |
| Secrets utilisés | aucun |
| **Verdict** | **REFUSÉE** : un essai existant est affaibli (critère 8) |

### En bref

- **Le produit est bon.** B1, R2 et R4 sont corrigés, et aucun défaut nouveau du pilotage n'a été trouvé.
- **Ce qui bloque est un réglage d'essai.** Passer le tour de garde simulé de 5 à 7 min rend `test_arret_a_80_pour_cent_puis_reprise_seule_a_l_heure_annoncee` presque aveugle au défaut qu'il garde (B2).
- La correction attendue tient en une valeur d'essai. La recette suivante pourra se limiter à B2, à la CI et aux suites du pilotage.

### Défaut bloquant

#### B2 — L'essai de la reprise à l'heure annoncée ne détecte plus une reprise tardive

| | |
| --- | --- |
| Essai | `tests/integration/pilotage/test_quotas_par_acces.py`, `test_arret_a_80_pour_cent_puis_reprise_seule_a_l_heure_annoncee` |
| Ce qu'il garde | Le travail reprend à l'heure annoncée au porteur, et non au tour de garde suivant |
| Changement en cause | `REGLAGES_ESSAI` (`tests/aides/pilotage.py`) : `intervalle_ordonnancement` de 5 à 7 min |
| Attendu | L'essai échoue si le pilotage ignore l'heure de reprise |
| Obtenu | Il réussit presque toujours |

**Reproduction.** Dans une copie jetable, `_attente()` de `src/cadence/pilotage/projet.py` renvoie `garde` au lieu de tenir compte de `self._reprise`. Puis lancer l'essai.

| Code des essais | Le défaut est-il détecté ? |
| --- | --- |
| `main` (5 min) | 4 fois sur 4 |
| PR remise à 5 min | 3 fois sur 3, puis 9 départs simulés sur 10 |
| **PR (7 min)** | **0 fois sur 3, puis 1 départ simulé sur 10** |
| PR à 8 min | 4 fois sur 4 |

**Cause.** La fenêtre de quota dure 5 h, soit 300 min. Avec 7 min, le 43e tour de garde tombe à 301 min : juste dans la minute de tolérance de l'essai. Avec 5 min, le tour suivant arrive à 305 min, hors tolérance.

**Aucun autre essai ne prend le relais.** Avec ce défaut, les autres essais du pilotage que j'ai joués et les tests unitaires passent. Seul `test_worker_redemarre_pendant_l_attente[False]` le voit, environ une fois sur deux.

**Piste, mesurée mais non appliquée.** Un tour de garde de 8 min rend l'essai de nouveau sensible (tour à 304 min), et la relecture d'une fusion reste stable : 96 sur 96 sous charge. Les autres essais du pilotage n'ont pas été rejoués à 8 min. Autre voie : garder 7 min et donner à cet essai son propre tour de garde.

### Réserves

Toutes mineures.

| # | Constat | Attendu |
| --- | --- | --- |
| R1 | Reprise de la recette n° 1, toujours ouverte : worker arrêté mais Temporal en marche, une réponse reste sans retour | Un délai et un message |
| R6 | Le même essai `test_arret_a_80…` reste instable sous charge : 8 échecs sur 60, contre 7 sur 60 sur `main` et 8 sur 60 avec la PR remise à 5 min. Le passage à 7 min ne le stabilise donc pas. Toujours au même endroit (`laisser_tourner`, 4 h simulées) ; les 5 premiers échecs de la PR portent `ACTIVITY_UNKNOWN`, perte propre au serveur d'essai | À stabiliser |
| R7 | L'alerte « 80 % du quota atteint » s'ouvre à la fin du projet puis s'annule 0,7 à 2 s plus tard, aussi sur un vrai serveur (15 sur 15). **Aucun courriel** avec le regroupement de production de 10 s (0 sur 15). Si la fin tarde plus de 10 s, un courriel peut partir ; son contenu est alors exact. Antérieur | Ne pas ouvrir l'alerte quand plus rien n'est à lancer |
| R8 | Écriture en base coupée juste après l'accord de Temporal : la demande est bien exécutée, l'écran affiche une erreur. Un nouvel essai la consigne, sauf pour la livraison (409, « déjà en préparation ») : la demande du porteur manque alors au journal. Le workflow consigne tout de même l'ouverture de la clôture | Garder la trace de l'auteur |
| R9 | Après un démarrage accepté, tant que le worker ne l'a pas consigné, un rechargement affiche encore « le projet n'a pas démarré » et son bouton. Un nouveau clic est sans effet | Message d'attente |
| R10 | `test_renouvellement.py` : la borne passe de 270 à 390 aussi pour la session, alors que la rafale ne vise que le projet | Borne relevée pour le seul projet |
| R11 | Supprimer presque entièrement le tour de garde n'est vu ni par `test_jalons.py` ni par `test_signaux_perdus.py`. Identique sur `main` | Un essai dédié |

### Points demandés

#### 1. B1 et répétitions sous charge

Machine de 4 cœurs, 12 exécutions en parallèle.

| Essais | Réussis |
| --- | --- |
| `test_essai_livraison.py` | **120 sur 120**, aucun blocage |
| Relecture d'une fusion et spécification modifiée deux fois | 96 sur 96 |
| `test_acces_arrete.py` | 24 sur 24 |
| `test_renouvellement.py` | 24 sur 24 |
| `test_arret_a_80…`, PR | 52 sur 60 (R6) |
| `test_arret_a_80…`, `main` | 53 sur 60 |
| `test_arret_a_80…`, PR remise à 5 min | 52 sur 60 |

**B1 est corrigé.**

#### 2. Chaque essai détecte-t-il encore son défaut ?

Correctif retiré dans une copie jetable, un défaut à la fois.

| Défaut remis | Détecté |
| --- | --- |
| Relecture d'une fusion sans minuterie | ✅ |
| Projet ou session jamais renouvelé ; projet renouvelé trop tard (420 événements) | ✅ la borne de 390 reste utile |
| Attente d'un accès sans reprise | ✅ les deux minutes ajoutées ne masquent rien |
| Changement de réglages ignoré | ✅ |
| Récapitulatif sans envoi final ; courriel en double (RL-7) ; escalade annulée non close | ✅ |
| Bouton de démarrage jamais proposé (R4) | ✅ |
| **Heure de reprise ignorée** | ❌ **B2** |

#### 3. Relecture d'une fusion : seul le serveur d'essai perd la tâche

J'ai provoqué la coïncidence : la minuterie arrive à échéance pendant la tâche qui l'annule.

| Serveur | Tâches perdues |
| --- | --- |
| Serveur d'essai | 8 sur 8 |
| Vrai serveur Temporal | **0 sur 200** |

Avec Cadence sur le vrai serveur et des minuteries rendues égales, 120 projets sur 120 ont fusionné, sans tâche refusée. Le produit n'est pas touché.

#### 4. L'alerte à 80 %

Voir R7. Ce n'est pas un blocage : aucun courriel inutile avec les réglages de production, tous les projets se terminent, et le comportement précède la PR.

#### 5. R2 : plus de trace mensongère

Temporal réellement arrêté : planification, protection, essai d'un accès et livraison répondent 503 et n'ajoutent rien au journal ni à l'audit. ✅ Pour l'écriture coupée juste après l'accord, voir R8.

#### 6. R4 : « Démarrer le projet »

Joué au navigateur, avec la vraie API et Temporal arrêté entre l'approbation et le démarrage.

| Cas | Résultat |
| --- | --- |
| Panne | Message clair et bouton, aussi dans un second onglet |
| Seconde panne | Message après 9,9 s, bouton de nouveau actif |
| Double clic et second onglet en même temps | Un seul démarrage, aucune passe en double, projet mené au bout |
| Projet terminé | Bouton absent ; appel direct refusé (409) |
| 1 280 et 390 px, clair et sombre | Sans débordement, captures regardées |

#### 7. Non-régression

- Rejeu des historiques de `main` : 88 sur 88.
- Reprise réelle de l'ancien worker par le nouveau : projet mené au bout, sans doublon.
- Code produit changé depuis `d9b5d60` relu en entier : aucun changement des workflows.

### Commandes rejouées

| Suite | Résultat |
| --- | --- |
| ruff (check et format), mypy, lint-imports, OpenAPI ; lint et typage de l'interface | sans erreur |
| `tests/unitaires` | 1 902 réussis |
| Intégration : pilotage, en quatre lots | 250 réussis |
| Intégration : API, contrôles, racine | 182 réussis |
| Intégration : bac à sable, CLI par abonnement, moteur neutre | 37 réussis |
| `tests/bout_en_bout` | 12 réussis, rejoués seuls (2 échecs pendant les séries sous charge, voir « Écarts ») |
| Vitest | 251 réussis |
| Playwright : fictif, API réelle, bout en bout | 146, 95 et 3 réussis (API réelle rejouée seule, voir « Écarts ») |
| gitleaks sur les commits de la PR | aucune fuite |

CI de `1e808f8` : 8 jobs sur 8, « integration » en 24 min 21 s (26 à 30 min sur `main` lors de la recette n° 1).

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #45 |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | Aucun saut ajouté ; affaiblissement : B2 |
| Aucun secret, aucune donnée réelle, aucun détail sensible d'infrastructure | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal sur `main` complet ; la PR ne modifie ni `ROADMAP.md` ni le `README.md` | ✅ | |
| `organisation_id` ; écrans conformes | ✅ | Aucune table |
| Ne pas réinventer | ✅ | |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 à 4 | RP-21 : renouvellement, attentes, rafales, croissance | oui | ✅ | Recette n° 1 ; workflows inchangés depuis ; suites rejouées, point 2 |
| 5 | RP-22, vraies pannes | oui | ✅ | Recette n° 1 ; points 5 et 6 |
| 6 | Écran et API exacts | oui | ✅ | Points 5 et 6, réserves R8 et R9 |
| 7 | Rejeu et reprise ancien → nouveau worker | oui | ✅ | Point 7 |
| 8 | Suite et CI vertes, **aucun test affaibli**, durée | oui | ❌ | **B2** |
| 8 bis | RL-7 et RL-9 | oui | ✅ | Point 1 ; blocage provoqué : recette n° 1 |
| 9 | Mécanismes de Temporal | oui | ✅ | Recette n° 1 ; point 7 |
| 10 | Écrans à 1 280 et 390 px, clair et sombre | non | ✅ | Point 6 |

### Mise à jour du poste

La procédure de la recette n° 1 reste valable sans changement pour #45 et #46, **après la fusion de #46** et **après la livraison v1** du projet d'essai.

### Non vérifié / hypothèses

- Suite complète du pilotage avec un tour de garde de 8 min.
- Croissance sur 60 jours et longues pannes : non rejouées, mesures de la recette n° 1 reprises car les workflows n'ont pas changé.
- Vrai dépôt GitHub ; procédure sur le poste.

### Écarts et problèmes rencontrés

- `tests/bout_en_bout`, joué d'abord en même temps que mes séries : `test_livraison_iteration_puis_cloture` et `test_redemarrage_du_worker_pendant_une_passe` ont échoué, avec des événements absents du journal lu. Rejoués seuls : 12 sur 12. **Cause probable** : l'API ne lit le journal que jusqu'à la plus ancienne transaction ouverte sur tout le serveur PostgreSQL (ADR 0014), et mes suites partageaient ce serveur. J'ai vérifié qu'une transaction dans une autre base retarde bien cette lecture ; je n'ai pas reproduit les deux échecs ainsi. Ce code n'est pas modifié par la PR.
- Playwright avec l'API réelle, sous la même charge : un dépassement des 30 s pendant l'analyse d'accessibilité (`7-quotas-par-acces.spec.ts`, 1 280 px). Rejoué seul : 95 sur 95.
- Scripts, copies modifiées et captures jetables, non livrés.

### Conclusion

Non fusionnable en l'état : le produit est conforme, mais un essai qui garde une promesse faite au porteur ne la garde plus.

### Prochaine étape

Correction n° 2 sur la même branche : B2, puis rejouer la mutation ci-dessus, la série « relecture d'une fusion » sous charge et la suite du pilotage ; R10 de préférence. Ensuite recette n° 3, limitée à ces points et à la CI.

## Recette n° 3

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilotage-longue-duree.recette.md` |
| Type | Recette n° 3, après la correction n° 2 ; limitée à B2, à R10, aux suites du pilotage et à la CI |
| PR | #46 |
| Commit recetté | `cc8416a` |
| Date | 2026-12-25 |
| Agent | Claude Code, session distincte de celles du développement et des recettes n° 1 et n° 2 |
| Environnement | `CLOUD`, Docker, 4 cœurs |
| Secrets utilisés | aucun |
| **Verdict** | **VALIDÉE AVEC RÉSERVES** |

### En bref

- **B2 est corrigé.** L'essai détecte de nouveau une reprise en retard, à chaque fois et sur la bonne vérification.
- **R10 est corrigé.** La borne large ne vaut plus que pour le projet.
- **Aucun code produit modifié** depuis la recette n° 2, qui l'avait jugé conforme.
- Les réserves restantes sont mineures et déjà inscrites au lot 2.

### Contrôles

#### 1. Contenu de la correction

`git diff 8361958..cc8416a` touche trois fichiers d'essai et le rapport de développement, rien d'autre. Aucune vérification retirée, aucun saut ajouté. Dans `test_budgets.py`, seul un commentaire change.

#### 2. B2 : reprise à l'heure annoncée

Essai `test_arret_a_80_pour_cent_puis_reprise_seule_a_l_heure_annoncee`, copies jetables, quatre exécutions en parallèle.

| Code | Résultat | Où l'essai échoue |
| --- | --- | --- |
| Sain | réussi 12 fois sur 12 | |
| `_attente()` renvoie `garde` | **détecté 12 fois sur 12** | Les 12 fois sur l'heure de reprise : reprise environ 59 min trop tard, pour une minute de tolérance |
| Arrêt à 80 % ignoré (`budgets.py`, le seuil devient la limite entière) | détecté 4 fois sur 4 | L'arrêt attendu n'arrive jamais |

La détection ne tient plus au hasard. Le tour de garde de cet essai est de 3 h : les tours tombent 3 h et 6 h après l'arrêt, la reprise est attendue à 5 h.

#### 3. R10 : bornes de `test_renouvellement.py`

Projet 390 (270 + les 120 signaux de la rafale), session 270. C'est justifié : la rafale n'est envoyée qu'au projet, et chaque signal ajoute un événement à son historique. L'essai passe avec ces bornes.

#### 4. Suites rejouées

| Suite | Résultat |
| --- | --- |
| `tests/integration/pilotage`, quatre lots en parallèle | 250 réussis sur 250, aucun saut |
| `tests/unitaires` | 1 902 réussis |
| ruff (check et format), mypy, lint-imports | sans erreur |
| gitleaks sur les commits de la PR | aucune fuite |
| CI de `cc8416a` | 8 jobs sur 8 |

#### 5. Instabilités connues

| Essai | Constat | Antérieur à la PR ? |
| --- | --- | --- |
| `test_arret_a_80…` (R6, RL-11), 12 en parallèle | PR : 48 sur 48. `main` : 43 sur 48, avec les erreurs du serveur d'essai déjà connues (`ACTIVITY_UNKNOWN`, « Activity not found on completion ») | Oui. La correction ne l'aggrave pas ; le développement a encore vu 4 échecs sur 120 |
| `test_session_fermee_pendant_la_passe…` (RL-14) | **Course reproduite** : avec 2 s de retard à la fin de `ouvrir_cle_passe`, le même `KeyError` apparaît sur `main` et sur la PR | Oui, fichier identique à `main` |

Contrairement à R6, RL-14 ne vient pas du serveur d'essai : c'est l'essai lui-même. La session est fermée après l'ouverture de la clé mais avant l'ordre de démarrage, donc l'agent n'est jamais lancé, et l'essai le cherche quand même. Le produit se comporte bien dans ce cas : la passe est close `ANNULEE`, avec le bon motif. Piste du lot 2 confirmée : attendre aussi le lancement de l'agent.

### Réserves

Toutes mineures, aucune nouvelle dans le produit.

| Réserve | Suivi |
| --- | --- |
| R1 : réponse sans retour à l'écran si le worker est arrêté | RL-10 |
| R6 et R7 : essai instable sous forte charge ; alerte à 80 % ouverte puis annulée en fin de projet | RL-11 |
| R8 : écriture coupée juste après l'accord de Temporal | RL-12 |
| R9 : « le projet n'a pas démarré » affiché brièvement après un démarrage accepté | RL-13 |
| Course dans l'essai de fermeture d'une session | RL-14 |
| R11 : aucun essai ne voit la suppression presque complète du tour de garde. Identique sur `main` | **À inscrire au lot 2** |

### Checklist

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Critère 8 : suite et CI vertes, aucun test affaibli | ✅ | Seul critère refusé par la recette n° 2 |
| Autres critères bloquants (1 à 7, 8 bis, 9) et critère 10 | ✅ | Recettes n° 1 et n° 2 ; code produit inchangé depuis |
| Périmètre, langue, secrets, dépôt public | ✅ | |
| La PR ne modifie ni `ROADMAP.md` ni le `README.md` | ✅ | |

### Non vérifié

- Suites de l'interface, de bout en bout et d'intégration hors pilotage : non rejouées ici, couvertes par la CI de `cc8416a` et par la recette n° 2.
- Vrai dépôt GitHub ; procédure sur le poste.

### Écarts et problèmes rencontrés

- Le rapport de développement compte 297 essais dans le pilotage ; j'en compte 250 dans `tests/integration/pilotage`, comme la recette n° 2. L'origine de l'écart n'est pas établie ; il est sans effet sur le verdict.
- Copies modifiées et scripts jetables, non livrés.

### Prochaine étape

Fusion en squash dès que la CI de ce commit est verte, puis mise à jour du poste selon la procédure de la recette n° 1 (après la livraison v1 du projet d'essai).
