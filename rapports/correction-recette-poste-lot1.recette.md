# Rapport de recette — Correction transverse : recette sur le poste, lot 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot1.recette.md` |
| Type | Recette n° 1 |
| PR | #45 |
| Commit recetté | `d4b8ad0` |
| Date | 2026-12-24 |
| Environnement | `CLOUD`, avec Docker |
| Secrets utilisés | aucun |
| Branche | `session/correction-recette-poste-lot1` |
| Agent de recette | Claude Code, session distincte de celle du développement : oui |
| Durée approximative | 1 h |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette terminée, PR **non fusionnée**. Tout le parcours nominal est conforme. Un défaut bloquant : si Temporal est indisponible au moment où le porteur lève un jalon, le projet reste bloqué sans fin et l'interface dit que rien n'est attendu. Un second défaut, sans danger mais d'une ligne, fait passer le job « integration » de 22 à 38 minutes.

## Défauts

| # | Gravité | Description | Attendu | Obtenu |
| --- | --- | --- | --- | --- |
| B1 | **Bloquant** (majeur, rare) | RP-19, critère 7 bis : jalon levé pendant une panne de Temporal | La levée finit par atteindre le pilotage, ou peut être refaite depuis l'interface | Projet bloqué sans rattrapage, écran faux |
| M1 | Mineur, à corriger dans la même passe | `pilotage/protection.py` : import de SQLAlchemy hors de `imports_passed_through()` | Coût négligeable, comme les autres workflows | Démarrage de chaque worker et rejeu ralentis d'environ 1,1 s ; durée de la CI presque doublée |

### B1 — Jalon levé pendant une panne de Temporal

**Reproduction** (pile réelle, projet de 10 sessions, H01 retient 09 et 10) :

1. attendre que la 08 soit fusionnée : la carte du jalon apparaît ;
2. arrêter Temporal, puis cliquer sur « Lever le jalon H01 » et confirmer ;
3. après environ 7 s : « Jalon H01 non levé : Le serveur de Cadence n'a pas pu répondre. Réessayez dans un instant. » ;
4. redémarrer Temporal et attendre 45 s, soit plus de dix tours de garde.

**Obtenu** : le jalon est `LEVE` en base alors que l'écran dit « non levé ». La carte a disparu, donc « Réessayez » est impossible. L'accueil affiche « Rien ne vous attend ». Les sessions 09 et 10 restent `PLANIFIEE`. Un second appel à l'API répond 409 « Ce jalon est déjà levé ».

**Cause** : `api/routes/sessions.py` (`lever`) enregistre la levée, puis envoie le signal. S'il se perd, rien ne le renvoie : `ProjetWorkflow` ne relit les jalons que sur ce signal, jamais au tour de garde.

**Le projet se rattrape-t-il ?** Non, pas de lui-même. D'après le code, seuls la levée d'un autre jalon du projet ou un changement de plan feraient relire les jalons. Une coupure d'environ 1 s est sans effet : les relances du SDK l'absorbent.

**Contournement vérifié** : `temporal workflow signal --workflow-id projet-<id> --name jalons_changes`. Les sessions sont parties en 1 s et le projet s'est terminé.

**Pourquoi c'est bloquant** : le défaut existait dans l'API et le développement l'a déclaré, mais pas le message faux ni « Rien ne vous attend ». Or cette PR fait de l'interface le chemin normal de la levée. Le résultat est celui que RP-19 devait supprimer : un projet arrêté sans que rien ne le dise, réparable seulement au terminal. Ce n'est ni de la documentation ni du confort, donc pas une réserve au sens de `docs/PROCESSUS.md` §4. Aucune donnée n'est perdue et le cas est rare.

**Correction attendue** (au choix du développement, avec un test qui coupe Temporal) : relire les jalons à chaque tour de garde, sous `workflow.patched`, ou rendre la levée rejouable (un second appel renvoie le signal). Dans les deux cas, l'écran ne doit pas annoncer « non levé » un jalon levé. Temporal suffit : pas de file ni de relance maison.

### M1 — Durée du job « integration » : cause trouvée

`from sqlalchemy.ext.asyncio import …` est au niveau du module, hors du bloc `imports_passed_through()`. Le bac à sable de Temporal réimporte donc SQLAlchemy pour chaque instance des deux nouveaux workflows, et à la validation de tous les workflows à chaque création de worker ou de `Replayer`.

| Mesure locale | `main` | PR | PR, import déplacé (copie jetable) |
| --- | --- | --- | --- |
| Préparation de tous les workflows | 0,18 s | 1,30 s | 0,16 s |
| dont `ProtectionWorkflow` / `AccesDepotWorkflow` | sans objet | 0,61 s / 0,49 s | 0,003 s / 0,004 s |
| `test_rejeu_historiques.py` | 12 s (56 tests) | 69 s (72 tests) | 19 s (72 tests) |

En CI, pytest prend 21 min 36 et 21 min 43 sur `main`, 37 min 41 sur la PR. Les 92 nouveaux tests n'en expliquent qu'environ 2 min 20. Je n'ai pas rejoué la suite complète avec l'import déplacé : le gain total en CI reste à constater. En production, l'effet est d'environ 1 s au démarrage du worker et 0,5 s par vérification.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| ruff (check et format), mypy, lint-imports ; eslint, prettier, `tsc` | sans erreur |
| `tests/unitaires` | 1 875 réussis |
| Intégration : API, contrôles, racine | 177 réussis |
| Intégration : pilotage, en deux moitiés | 124 réussis ; 115 réussis et 1 échec instable, voir plus bas |
| Intégration : bac à sable, CLI par abonnement, moteur neutre | 19, 13 et 5 réussis |
| `tests/bout_en_bout` | 10 réussis |
| Vitest | 243 réussis |
| Playwright : fictif, API réelle, bout en bout | 146, 90 et 3 réussis |
| gitleaks sur les commits de la PR | aucune fuite |

**Test instable, antérieur à la PR** : `test_essai_livraison.py::test_recapitulatif_arrete_avec_son_lot_l_envoie[True]` reçoit parfois deux courriels au lieu d'un. Sous charge, `[True]` seul a échoué 2 fois sur 21 sur la branche et 1 fois sur 21 sur `main`. Le test et le workflow du récapitulatif ne sont pas modifiés ici.

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | 8 jobs sur 8 sur `d4b8ad0` |
| Aucun test désactivé | ✅ | Rapports JUnit comparés : 2 237 tests sur `main`, 2 329 sur la PR, aucun retiré ni ignoré. Tests modifiés relus : aucun affaibli |
| Aucun secret | ✅ | |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal sur `main` ; la PR ne modifie pas `ROADMAP.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | ✅ | Aucune nouvelle table |
| Ne pas réinventer | ✅ | Rulesets GitHub, relances et versions de Temporal ; aucun mécanisme maison superflu |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | RP-3, protection | oui | ✅ | Charges utiles conformes à la documentation REST de GitHub. Idempotence, règle du porteur intacte, refus visible et projet en cours : tests relus et rejoués sur le faux GitHub. « Vérifier de nouveau » essayé à l'écran |
| 2 | RP-3, flux réels | oui | ✅ | `plan/*`, `session/*`, réparation, décisions, tag et fusion passent sous les règles, même si un check change de nom. Le porteur fusionne par PR. Simulé, jamais posé sur un vrai dépôt |
| 3 | RQ-2 | oui | ✅ | Les deux tests, 20 fois sous charge (4 lots en parallèle) : aucun échec. Aucune attente allongée |
| 4 | RP-18, RL-4 | oui | ✅ | Textes réels des sessions 06, 07 et 08 rejoués : une seule option « autoriser », celle que Cadence exécute. 06 et 07 vus à l'écran, contexte complet. Question ordinaire : options inchangées |
| 5 | RP-4 | oui | ✅ | Dans le navigateur, au clavier : motif vide refusé, deux renvois, fichier du porteur gardé, motifs consignés dans `decisions/`, puis approbation. Abandon et plan différentiel : suites existantes |
| 6 | RP-1 | oui | ✅ | À l'écran, avec le vrai contrôle contre le faux GitHub : une App, l'autre, aucune, panne (dite comme telle), puis les deux. Aucun projet créé en cas de refus |
| 7 | RP-15, RP-13 | oui | ✅ | Adresses lues à l'écran pour des sessions fusionnées. Les 36 fichiers des 9 sessions livrées du projet d'essai existent bien à leur commit. Avant fusion et branche avec `/` : tests. **Liens non ouverts sur github.com** |
| 7 bis | RP-19 | oui | ❌ | Parcours nominal réussi (détail ci-dessous), mais B1 |
| 8 | Rejeu et reprises | oui | ✅ | 72 historiques rejoués. Reprise réelle ancien → nouveau worker : quatre projets menés à leur terme |
| 9 | Suite et CI vertes | oui | ✅ | Voir le test instable, antérieur |
| 10 | Écrans | non | ✅ | axe-core sans violation et aucun débordement à 1 280 et 390 px, clair et sombre |

### RP-19 : le parcours nominal

Projet de 10 sessions mené en une fois, sur Temporal, PostgreSQL, l'API et l'interface réels, comme dans le cas d'origine (09 et 10 attendent la 08 et H01) :

- la carte apparaît sans rechargement après la fusion de la 08, avec l'objet du jalon et les sessions retenues ;
- un seul courriel est reçu ; 09 et 10 attendent ;
- le dialogue s'utilise au clavier : le focus est sur « Pas encore », Échap ne lève rien ;
- les sessions partent 2 s après la levée, consignée au nom du porteur ; les 10 sont fusionnées.

**Jalon levé avant la mise à jour** (H01 du projet d'essai) : ni annoncé, ni bloquant. Essayé avec l'ancien puis le nouveau worker, signal déjà traité ou encore en attente à l'arrêt.

### RP-3 : points vérifiés à la source

- L'identifiant `5` du rôle « admin » est confirmé par la documentation du fournisseur Terraform de GitHub ; la documentation de GitHub ne le donne pas.
- Le contournement `pull_request` permet bien au porteur de fusionner par PR, sans pousser sur `main`.
- Les noms de checks viennent de la dernière PR fusionnée ; l'Orchestrateur contourne la règle, donc un nom périmé n'arrête pas Cadence.

## Réserves et suites proposées

- « Vérifier de nouveau » ne ferme pas une escalade de protection déjà ouverte : il faut y répondre.
- RP-18 : si l'agent propose lui-même « Laisser la session bloquée… », l'option apparaît deux fois (cas de la 08). Les deux ont le même effet.
- Stabiliser le test du récapitulatif.
- RP-1 : ajouter un lien vers l'installation de l'App.

## Mise à jour du poste

**Ne rien appliquer maintenant** : la PR n'est pas fusionnée. La procédure du rapport de développement convient, **après** la fusion et **après** la livraison v1 du projet d'essai, avec deux précisions :

- étape 7 : H01 est déjà levé, il ne sera donc **pas** annoncé ; c'est normal ;
- avant de lever un jalon, vérifier que Temporal tourne, tant que B1 n'est pas corrigé.

La PR n'ajoute ni migration, ni variable, ni image (constaté dans le diff). La reprise des projets en cours est vérifiée. Le retour à l'ancien code n'a pas été essayé : il reste déconseillé. La procédure n'a pas été jouée sur le poste.

## Non vérifié / hypothèses

- Effet des règles sur un vrai dépôt GitHub, code rendu pour deux rulesets de même nom, texte du refus selon l'offre.
- Ouverture des liens sur github.com.
- Prise en compte d'un motif de renvoi par un vrai agent planificateur.

## Écarts et problèmes rencontrés

Aucun écart. Les images de passe ont été construites à partir d'une copie adaptée au proxy de la session cloud, comme le prévoit `docs/DEVELOPPEMENT.md`. Tous les scripts d'essai sont jetables et non livrés.

## Conclusion

Non fusionnable en l'état : corriger B1 et M1, puis recette n° 2 sur la checklist complète, avec une attention particulière à ces deux points.

## Prochaine étape

Session de correction sur la même branche (`docs/PROCESSUS.md` §6), puis recette n° 2.
