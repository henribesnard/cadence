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

---

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot1.recette.md` |
| Type | Recette n° 2 |
| PR | #45 |
| Commit recetté | `62b00f9` |
| Date | 2026-12-24 |
| Environnement | `CLOUD`, avec Docker |
| Secrets utilisés | aucun |
| Agent de recette | Claude Code, session distincte de celles du développement et de la recette n° 1 : oui |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la passe

B1, M1 et la réserve sur l'escalade de protection sont corrigés, et je l'ai vérifié en arrêtant réellement Temporal. Deux défauts majeurs, **antérieurs à la PR**, sont portés en réserve pour la liste unique (R1 et R2) : ils sont à traiter en premier dans le lot 2.

## Priorités de cette passe

### 1. B1 : jalon levé pendant une panne de Temporal — corrigé

Essais sur la pile réelle (Temporal, PostgreSQL, API, worker), hors du test livré. Une même panne de 75 s a touché neuf projets :

| Cas | Résultat |
| --- | --- |
| Un jalon, levé deux fois | Levée enregistrée une fois, seconde levée acceptée (même date), projet reparti seul et terminé |
| Deux jalons, un seul levé | La session qui attend l'autre jalon ne part pas ; elle part quand il est levé |
| Projet en pause, ou en arrêt d'urgence, **avant** la panne | Rien ne démarre au retour ; le projet repart à la reprise demandée |
| Worker arrêté pendant la panne, relancé plus tard | Rien ne se perd, le projet se termine |

À l'écran, l'intervalle de production (cinq minutes) étant conservé :

- panne de 400 s : le message est exact et lisible en 1 280 et 390 px, clair et sombre : « Jalon H01 levé. Le moteur de Cadence ne répond pas pour le moment : votre action est enregistrée, et il en tiendra compte dans les cinq minutes qui suivent son retour. La session 05 pourra démarrer. Vous n'avez rien à refaire. » La session est partie 6 s après le retour ;
- panne courte, juste après un tour de garde : session partie 274 s après le retour, donc sous les cinq minutes annoncées.

En retirant la relecture dans une copie jetable, `test_jalon_leve_sans_signal_relu_au_tour_de_garde` échoue : il détecte bien le défaut.

### 2. Historique Temporal — déterministe, mais il grossit sans limite, comme sur `main` (R1)

- **Déterminisme** : 73 historiques rejoués ; 30 historiques de mes propres essais rejoués aussi, pannes comprises, et un projet retenu par un jalon et produit par le code de `main` : aucun écart. Un seul marqueur de version par projet.
- **Reprise réelle ancien → nouveau worker** : rejouée depuis `49d387b`, les quatre projets vont à leur terme.
- **Croissance** : mesurée sur un projet retenu 18 h, temps simulé. `ProjetWorkflow` n'a jamais eu de `continue_as_new`.

| | `main` | PR |
| --- | --- | --- |
| Événements par jour | 4 896 | 6 624 (+35 %, seulement tant qu'un jalon retient une session) |
| Limite de Temporal (51 200 événements) atteinte en | 10,5 jours environ | 7,7 jours environ |

Voir R1 pour la conséquence et pour ma décision de ne pas refuser.

### 3. M1 et durée du job « integration » — corrigé ; l'écart restant vient de la machine

Les rapports JUnit de la CI, comparés test par test sur les 2 237 tests communs :

| Exécution | Durée des tests communs |
| --- | --- |
| `main`, machine rapide (`b3bfdd4`) | 20,3 min |
| `main`, machine lente (`e82ee9b`) | 28,3 min |
| PR, recette n° 1 (`d4b8ad0`) | 33,7 min |
| PR, cette passe (`62b00f9`) | 28,4 min |

La PR se comporte comme `main` sur une machine lente. Son coût propre est celui de ses 108 tests ajoutés : 2,1 min. Le test qui protège l'import échoue bien si l'on remet l'import fautif.

### 4. Escalade de protection — corrigé

Une vérification réussie la ferme, qu'elle vienne du porteur ou du pilotage ; un nouveau refus la laisse ouverte. Les deux tests échouent si l'on retire la fermeture.

### 5. `test_lever_un_jalon` — modification légitime

L'assertion retirée figeait le 409, c'est-à-dire l'impasse de B1. Un nouveau test la remplace par plus exigeant : 200, même auteur et même date, signal renvoyé, une seule entrée au journal. Le 404 reste vérifié. Dans tout le diff : aucun `skip`, `xfail`, `only` ni relance ; aucun test de `main` ne manque dans le rapport JUnit de la PR, aucun n'est sauté.

### 6. Autres actions pendant une panne — défectueuses, antérieures à la PR (R2)

| Action pendant la panne | API | En base | Pilotage au retour |
| --- | --- | --- | --- |
| Pause | 500 | en pause | **continue de lancer des sessions** |
| Arrêt d'urgence | 500 | arrêté | **continue : session lancée, puis fusionnée** |
| Reprise | 500 | en cours | reste arrêté, sans que rien ne le dise |
| Réglages | 500 | enregistrés | budgets relus au tour suivant ; parallélisme et heure du récapitulatif non transmis (lecture du code) |

À l'écran, la pause pendant la panne affiche « En pause » **sans aucune erreur**.

## Défauts bloquants

Aucun.

## Réserves pour la liste unique

| # | Gravité | Défaut | Attendu |
| --- | --- | --- | --- |
| R1 | **majeur**, antérieur (réserve R1 de la recette de S-06, jamais traitée), **accentué par la PR** | `ProjetWorkflow` sans `continue_as_new`. À la limite, Temporal **termine de force** le projet et ses sessions, sans prévenir : constaté avec une limite abaissée (« Workflow history count exceeds limit »), la session restant `PLANIFIEE` en base. Un projet en pause compte aussi : ses tours continuent | `continue_as_new` avant la limite, enfants et état repris. En attendant, relire les jalons sans activité de plus (par exemple avec `etat_budget`) |
| R2 | **majeur**, antérieur | Pause, arrêt d'urgence, reprise et réglages perdus pendant une panne de Temporal (tableau ci-dessus) | Même règle que les jalons : la base fait foi, relue au tour de garde ; l'écran dit que le moteur ne répond pas |
| R3 | mineur | « La session 05 pourra démarrer » est affiché même si le projet est en pause | Le dire si le projet est en pause |

**Pourquoi R1 ne fait pas refuser la PR** : le défaut existe déjà sur `main` pour tout projet piloté plus de dix jours. La PR avance l'échéance d'environ trois jours, pour les seuls projets qu'un jalon retient, et ces projets n'avaient auparavant aucune issue à l'écran. Le vrai correctif change la vie du workflow principal et mérite sa propre session, avec ses reprises. Je le signale sans le minimiser : une attente humaine de plus d'une semaine est plausible.

**R2** : la PR ne change pas ces actions. Une nuance toutefois : un jalon levé pendant la panne est maintenant pris en compte, alors qu'une pause demandée pendant la même panne ne l'est pas ; la session part donc.

**Contournement de R2** : une fois Temporal revenu, basculer l'interrupteur dans l'autre sens puis de nouveau dans le bon ; pour les réglages, les enregistrer de nouveau.

Les réserves de la recette n° 1 déjà inscrites (RL-6, RL-7) restent ouvertes.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| ruff (check et format), mypy, lint-imports, `cadence-openapi --verifier` ; eslint, prettier, `tsc` | sans erreur |
| `tests/unitaires` | 1 887 réussis |
| Intégration : API, contrôles, racine | 178 réussis |
| Intégration : pilotage, en deux moitiés | 116 et 127 réussis |
| Intégration : bac à sable, CLI par abonnement, moteur neutre | 37 réussis |
| `tests/bout_en_bout`, dont la panne de Temporal | 11 réussis |
| Vitest | 245 réussis |
| Playwright : fictif, API réelle, bout en bout | 146, 90 et 3 réussis |
| gitleaks sur les commits de la PR | aucune fuite |

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | |
| Périmètre respecté | ✅ | |
| CI verte, tests rejoués | ✅ | 8 jobs sur 8 sur `62b00f9` |
| Aucun test désactivé | ✅ | Point 5 ci-dessus |
| Aucun secret ; aucune donnée réelle ; aucun détail sensible d'infrastructure | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal sur `main` ; la PR ne modifie ni `ROADMAP.md` ni le `README.md` | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes | ✅ | Aucune nouvelle table |
| Ne pas réinventer | ✅ | Tour de garde, versions et signaux de Temporal ; aucun mécanisme maison ajouté |

## Checklist spécifique

« Suites » : tests rejoués dans cette passe ; le code concerné n'a pas changé depuis `d4b8ad0`, où la recette n° 1 l'avait aussi essayé à l'écran.

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | RP-3, protection | oui | ✅ | Suites, et point 4 |
| 2 | RP-3, flux réels | oui | ✅ | Suites, sur le faux GitHub |
| 3 | RQ-2 | oui | ✅ | Suites ; code inchangé, répétition sous charge non refaite |
| 4 | RP-18, RL-4 | oui | ✅ | Suites |
| 5 | RP-4 | oui | ✅ | Suites |
| 6 | RP-1 | oui | ✅ | Suites |
| 7 | RP-15, RP-13 | oui | ✅ | Suites. Liens non ouverts sur github.com |
| 7 bis | RP-19 | oui | ✅ | Point 1 : jalon levé à l'écran pendant une panne, projet mené au bout sans autre action |
| 8 | Rejeu et reprises | oui | ✅ | Point 2 |
| 9 | Suite et CI vertes | oui | ✅ | |
| 10 | Écrans | non | ✅ | Aucun débordement ; axe-core sans violation dans les suites. Le message de panne n'a pas été passé à axe-core |

## Mise à jour du poste

À appliquer **seulement après la livraison v1** du projet d'essai. Aucune migration, variable ni image nouvelle (constaté dans le diff). La reprise des projets en cours est vérifiée ; la procédure n'a pas été jouée sur le poste.

1. Sur GitHub, vérifier que l'App Orchestrateur a « Administration : Read and write » et que l'installation l'a acceptée.
2. Pousser sur `main` du projet d'essai ce qui doit encore l'être directement : ensuite, tout passe par une PR.
3. Vérifier que Temporal tourne, mettre le projet en pause, attendre la fin de la passe en cours, puis arrêter le worker et l'API. **Laisser Temporal en marche.**
4. `git checkout main && git pull origin main` ; dans `backend/`, `uv sync --frozen` puis `make migrer` (sans effet attendu) ; dans `web/`, `pnpm install --frozen-lockfile`.
5. Relancer l'API et le worker avec le même fichier d'environnement, puis l'interface ; reprendre le projet.
6. Réglages → « Protection de main » : « Vérifier de nouveau » si le pilotage est terminé. Attendu : « `main` est protégée ». Sinon, suivre l'action affichée ; la question ouverte se ferme seule une fois la vérification réussie.
7. H01 est déjà levé : il ne sera pas annoncé, c'est normal.
8. Ouvrir la fiche d'une session fusionnée et suivre ses liens.

**Tant que R1 et R2 ne sont pas corrigées** :

- après toute panne ou tout redémarrage de Temporal, contrôler l'interrupteur et le basculer deux fois s'il a été touché pendant la panne ;
- pour un projet piloté depuis plus de cinq jours, lire `HistoryLength`, qui doit rester loin de 51 200 (depuis `backend/`) :

  ```bash
  docker compose -f ../infra/docker-compose.dev.yml exec -T temporal temporal workflow describe --workflow-id projet-<id>
  ```

Ne pas revenir à l'ancien code tant que des projets sont en cours.

## Non vérifié / hypothèses

- Effet des règles sur un vrai dépôt GitHub ; ouverture des liens sur github.com.
- Limite de 51 200 événements : valeur par défaut, confirmée par la documentation de Temporal. L'arrêt forcé a été constaté avec une limite abaissée à 600, pas après dix jours réels ; les durées sont extrapolées.
- Prise en compte d'un motif de renvoi par un vrai agent planificateur.

## Écarts et problèmes rencontrés

Images de passe construites depuis une copie adaptée au proxy de la session cloud (`docs/DEVELOPPEMENT.md`). Scripts d'essai et copies modifiées jetables, non livrés.

## Conclusion

Fusionnable : aucun critère bloquant n'échoue. R1 et R2 sont majeures mais antérieures ; elles doivent ouvrir le lot 2.
