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
