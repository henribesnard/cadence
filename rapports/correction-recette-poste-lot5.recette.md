# Rapport de recette — Correction transverse, recette sur le poste, lot 5

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot5.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-28 |
| Agent | Claude Code ; session distincte de celle du développement : oui |
| Environnement | `CLOUD`, Docker, vraie LiteLLM, vrais PostgreSQL et Temporal ; GitHub et fournisseurs simulés |
| Secrets utilisés | aucun |
| Branche | `session/correction-recette-poste-lot5` |
| PR et commit recetté | #55, `4cfd334` |
| Durée approximative | 1 h 20 |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette REFUSÉE pour un seul point bloquant : le durcissement des demandes d'une clé de passe (RL-40) est incomplet. Le détail est transmis en privé. Tout le reste tient, dont la sauvegarde de la vraie base du poste (RL-36).

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `pytest tests/unitaires` | 2 312 réussis |
| Vitest, Playwright (interface), Playwright (API) | 340, 281 et 102 réussis |
| `ruff`, format, `mypy`, `lint-imports`, `pnpm lint`, `pnpm typecheck` | verts |
| Collecte des deux parts de la CI (3 138 essais) | tous réussis, dont un au second essai et une part reprise en plusieurs morceaux (voir « Problèmes rencontrés ») |
| Bout en bout (`pytest`, puis Playwright) | 14 et 3 réussis |
| `pnpm api:generer`, `pnpm build` | client à jour, construction réussie |

## Essais propres à cette recette

### RL-36 : sauvegarde de la vraie base

Poste reconstitué en `00d73f5` : base `cadence_pilote3` (0019) à côté d'une base `cadence`, mot de passe à encoder, fichier d'environnement hors du dépôt, deux projets, deux workflows Temporal en cours, passerelle avec dépenses.

- **Défaut reproduit** avec l'ancienne version : « Sauvegarde complète », mais la copie ne contient pas les projets.
- **Nouvelle version** : bonne base annoncée, avec 2 projets. Après modification puis restauration, projets, 7 sessions, workflows et dépenses de la passerelle sont retrouvés à l'identique.
- **Refus sans rien toucher**, avec un message clair : Cadence en marche, worker seul, API seule déjà utilisée, ancienne copie de la mauvaise base, base absente, autre serveur (même avec les mêmes identifiants), serveur qui ne répond pas.
- **Restauration coupée net** à cinq instants. Avant l'échange, l'état présent est intact. Après, `make poste` ne lance rien et donne la commande exacte ; relancée, elle va au bout.
- Paramètre après « ? » : accepté. Fichier étranger dans le dossier de copie : sans effet.
- Ni adresse ni mot de passe dans les sorties relevées.

### Procédure du poste

Déroulée depuis `00d73f5`, dans l'ordre de `docs/DEVELOPPEMENT.md` : arrêt, `git pull`, `uv sync --frozen`, `pnpm install --frozen-lockfile`, `make sauvegarder`, `make migrer`, `make poste`. Aucune commande fausse ni manquante. `make poste` montre les vrais projets **sans** `VITE_API_URL` ni `CADENCE_API_RACINE`, et aussi **avec** les deux (RL-37).

### Le reste

- **RL-35** : `/plan` revient après la connexion, depuis `127.0.0.1` comme `localhost`. Neuf formes d'adresses étrangères essayées : aucune requête vers l'autre site, avant comme après connexion.
- **RL-38, RL-40, RL-41** : vraie LiteLLM, avec un témoin sans la garde, plus de 500 demandes par version. Les demandes ordinaires d'OpenHands et de l'assistant passent, avec ou sans budget sur la clé.
- **RL-31 à RL-34, RL-37** : captures relues à 1 280 et 390 px, clair et sombre. Pas de débordement, graphe dégagé, bandeau présent avec les données d'exemple et absent avec l'API.
- **Assistant** : second modèle ajouté depuis Réglages, tarif confirmé, modèle choisi puis réellement appelé.
- **Essais modifiés** relus un par un, puis code cassé volontairement : 24 altérations sur 26 font échouer un essai (exceptions : réserves 2 et 4).
- **CI** : les deux parts couvrent exactement les 3 138 essais de la collecte complète, sans doublon.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | 10 contrôles sur 10 sur `4cfd334` |
| Aucun test désactivé | ✅ | |
| Aucun secret | ✅ | gitleaks sur les commits de la branche |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | ✅ | aucune nouvelle table |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Base au nom différent : sauvegarder, modifier, restaurer | oui | ✅ | poste reconstitué, ci-dessus |
| 2 | Cadence en marche : sauvegarde et restauration refusées | oui | ✅ | réserve 1 pour l'API seule, jamais utilisée |
| 3 | Restauration coupée net : signalée, puis menée au bout | oui | ✅ | cinq instants, vrai `make poste` |
| 4 | `make poste` avec un environnement minimal | oui | ✅ | vrais projets, connexion comprise |
| 5 | RL-40 rejoué ; conversation, assistant et passes possibles | oui | ❌ | durcissement incomplet, détail en privé ; les usages normaux marchent |
| 6 | RL-28 à RL-35, RL-38, RL-39 et RL-41 | non | ✅ | ci-dessus |
| 7 | Suite et CI vertes ; aucun test affaibli | oui | ✅ | ci-dessus |

## Défauts

| # | Gravité | Description | Attendu | Obtenu |
| --- | --- | --- | --- | --- |
| 1 | bloquant | RL-40 : durcissement des demandes d'une clé de passe incomplet | Toute demande hors de ce que la clé permet est refusée | Un cas reste accepté ; reproduction transmise en privé. Il existait avant ce lot |

## Réserves et suites proposées

1. **Mineur, RL-36.** Une API démarrée seule, sans worker et sans aucune demande reçue, n'a pas encore ouvert de connexion à la base : sauvegarde et restauration sont acceptées. Les données restaurées étaient cohérentes. La procédure demande déjà de tout arrêter.
2. **Mineur, RL-35.** Le retour de `127.0.0.1` vers `localhost` avec l'écran demandé n'est couvert par aucun essai d'intégration : retirer l'écran du renvoi laisse `test_authentification.py` vert. Le comportement, lui, est juste.
3. **Mineur, RL-40.** Une demande en flux, sans usage demandé, est refusée à tort pour certains services. Ni OpenHands ni l'assistant n'envoient cette forme aujourd'hui. Détail en privé.
4. **Mineur, RL-40.** Une partie du durcissement n'a pas d'essai propre : l'ôter laisse les essais verts. Détail en privé.

## Non vérifié

- Vrais GitHub, fournisseurs et clés ; vrai poste du porteur ; Windows, WSL et Docker Desktop.

## Problèmes rencontrés

- `test_fusion_du_plan_refusee_par_github_puis_nouvelle_approbation[reseau-question]` a dépassé son délai pendant que plusieurs suites tournaient ensemble ; rejoué une fois, seul avec ses variantes : 9 réussis. Le lot ne touche pas cet essai, vert en CI.
- La part « reste » s'est arrêtée au bout du délai d'un essai de sauvegarde, sous la même charge. Tout ce qu'elle n'avait pas passé a été repris en morceaux, sans rien sauter.
- Images des bacs à sable reconstruites avec le certificat du conteneur de recette ; leurs 39 essais passent ensuite.
- Couverture totale non recalculée ici, à cause de ces reprises : celle de la CI fait foi.

## Conclusion

Non fusionnable en l'état : corriger le défaut 1, avec un essai qui échoue sans la correction, puis nouvelle recette limitée à RL-40 et aux suites.

---

# Recette n° 2 (après la correction n° 1)

| Champ | Valeur |
| --- | --- |
| Type | Recette n° 2, ciblée sur la correction (`4cfd334..1c7fcde`) |
| Date | 2026-12-28 |
| Agent | Claude Code ; session distincte du développement, de la correction et de la recette n° 1 : oui |
| Environnement | `CLOUD`, Docker, vraie LiteLLM, vrais PostgreSQL et Temporal, vrai OpenHands ; GitHub et fournisseurs simulés |
| Secrets utilisés | aucun |
| PR et commit recetté | #55, `1c7fcde` |
| Durée approximative | 1 h 10, puis attente de la CI |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Le défaut bloquant de la recette n° 1 est corrigé. Les quatre réserves sont levées. Une réserve mineure de documentation reste.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| Les trois parts de la CI (`pytest`) | 183, 217 et 2 747 réussis, soit 3 147 ; union exacte de la collecte complète, sans doublon |
| `ruff`, format, `mypy`, `lint-imports`, `pnpm lint`, `pnpm typecheck` | verts |
| Vitest, Playwright (interface), Playwright (API) | 340, 281 et 102 réussis |
| Bout en bout (`pytest`, puis Playwright) | 14 et 3 réussis |
| `pnpm api:generer`, `pnpm build` | client à jour, construction réussie |
| gitleaks, tout l'historique de la branche | aucune fuite |

## Essais propres à cette recette

### RL-40 : demandes d'une clé de passe durcies

- Vraie image de LiteLLM, réglée comme dans le compose, et témoins avec les mêmes droits sous un nom que la garde ne contrôle pas. Le défaut de la recette n° 1 est reproduit avec les témoins, donc l'essai voit bien l'envoi. Avec une clé de passe ou de l'assistant, il est refusé.
- 389 formes de demandes par clé, 66 autres sur la route propre à certains modèles, puis les mêmes routes avec des clés sans restriction de route, pour éprouver la garde seule. **Aucune n'atteint un autre accès**, avec ou sans flux. Les témoins, eux, y parviennent par 33 formes.
- Réglages qu'un porteur pourrait ajouter dans la passerelle, essayés de bout en bout : repli, nouvelle tentative, répartition entre deux services de même nom, autre nom. Rien n'est servi hors de ce que la clé permet.
- **13 altérations de la garde, un contrôle ôté à la fois, dont celui que le développeur n'avait pas rejoué : chacune fait échouer un essai.** Sans altération, les essais sont verts.

### Usages normaux

- **Passe OpenHands complète**, vraie image, bac à sable et proxy de sortie, à travers la vraie passerelle : session de référence R01 menée au bout (code écrit, essais, poussée, compte rendu accepté, dépense comptée). Trois fois : accès Mistral réglé par fichier, service ajouté par son adresse, modèle qu'OpenHands appelle par « Responses ».
- **Assistant** sur l'accès par fichier : réponse en flux, réponse avec outil, réponse sans flux.

### RL-36 : API seule

- API démarrée seule, aucune demande reçue, aucune connexion à la base (vérifié) : sauvegarde et restauration refusées, aucun dossier créé. Cadence arrêté : les deux réussissent. Contrôle ôté : les deux essais échouent.
- API lancée à la main sur un autre port, sans demande reçue : sauvegarde acceptée, comme annoncé (réserve 1).

### RL-35 : retour à l'écran demandé

Trois altérations (écran ôté du renvoi, adresse non filtrée au renvoi, filtre assoupli) : chacune fait échouer au moins deux essais. La réserve 2 de la recette n° 1 est levée : l'essai existait dans un autre fichier.

### Essais modifiés et CI

- `test_assistant_reprise.py` compare maintenant le message entier à l'heure exacte de la passe : plus strict qu'avant, et juste quand la reprise tombe le lendemain.
- `ci.yml` : mêmes essais en trois parts, limite de durée inchangée, seuils de couverture inchangés et jugés sur les trois mesures. `test_ci.py` vérifie en plus qu'aucune mesure n'est oubliée.

### Mise à jour du poste

Déroulée de nouveau depuis `00d73f5` : base `cadence_pilote3` en 0019 à côté d'une base `cadence`, mot de passe à encoder, fichier d'environnement hors du dépôt, deux projets, deux workflows, passerelle en marche. **Les commandes n'ont pas changé depuis la recette n° 1**, et le Makefile, le compose, les migrations et les dépendances non plus :

1. Charger le fichier d'environnement : `set -a; . CHEMIN; set +a`.
2. Arrêter Cadence (Ctrl+C), PostgreSQL et Temporal restant démarrés ; `pgrep -af cadence.pilotage.worker` n'affiche rien.
3. `git checkout main && git pull origin main`, `uv sync --frozen`, puis dans `web/` `pnpm install --frozen-lockfile`.
4. `make sauvegarder`, et lire la ligne « Base de Cadence » (bon nom, bon nombre de projets).
5. `make migrer` (la base reste en 0019).
6. `make poste` : les deux vrais projets sont servis, sans bandeau de données d'exemple.

Ensuite : sauvegarde et restauration refusées pendant que Cadence tourne ; copie faite par l'ancienne version refusée, car elle contient l'autre base ; données et workflow abîmés puis restaurés à l'identique ; `make poste` repart. Aucun secret dans les sorties relevées.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées ; périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | 11 contrôles sur 11 sur `1c7fcde` |
| Aucun test désactivé ni affaibli | ✅ | |
| Aucun secret, aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal complet ; la PR ne modifie ni `ROADMAP.md` ni l'état du `README.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | ✅ | ni table ni écran touché par la correction |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Base au nom différent : sauvegarder, modifier, restaurer | oui | ✅ | poste reconstitué, ci-dessus |
| 2 | Cadence en marche : sauvegarde et restauration refusées | oui | ✅ | API seule comprise |
| 3 | Restauration coupée net : signalée, puis menée au bout | oui | ✅ | recette n° 1, code inchangé ; essais automatiques rejoués |
| 4 | `make poste` avec un environnement minimal | oui | ✅ | vrais projets servis ; connexion GitHub simulée vue à la recette n° 1 et rejouée par Playwright |
| 5 | RL-40 rejoué ; conversation, assistant et passes possibles | oui | ✅ | ci-dessus |
| 6 | RL-28 à RL-35, RL-38, RL-39 et RL-41 | non | ✅ | recette n° 1, code inchangé ; suites rejouées |
| 7 | Suite et CI vertes ; aucun test affaibli | oui | ✅ | ci-dessus |

## Réserves et suites proposées

1. **Mineur, documentation, RL-36.** L'API n'est reconnue que sur son port habituel (8000). Cette limite est dite dans le rapport de développement, pas dans `docs/DEVELOPPEMENT.md`, que le porteur lit. Une ligne suffirait : une API lancée avec `--port` est à arrêter soi-même avant la copie. La procédure demande déjà de tout arrêter.

## Non vérifié

- Vrais GitHub, fournisseurs et clés ; vrai poste du porteur ; Windows, WSL et Docker Desktop.

## Problèmes rencontrés

- Images des bacs à sable reconstruites avec le certificat du conteneur de recette.
- Premier lancement d'un témoin des altérations arrêté avant tout essai : deux bancs lancés ensemble avaient tiré la même plage d'adresses. Relancé une fois : vert.

## Conclusion

Fusionnable, une fois la CI verte sur le commit de ce rapport.
