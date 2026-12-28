# Rapport de recette — Correction transverse, recette sur le poste, lot 4

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-recette-poste-lot4.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-28 |
| Agent | Claude Code ; session distincte de celle du développement : oui |
| Environnement | `CLOUD`, Docker, vrais serveurs PostgreSQL et Temporal |
| Secrets utilisés | aucun |
| Branche | `session/correction-recette-poste-lot4` |
| PR et commit recetté | #54, `5e40164` |
| Durée approximative | 1 h |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES : les cinq points bloquants tiennent. Il reste huit réserves mineures d'affichage, aucune ne fausse un chiffre dans un projet créé avec cette version.

## Ce qui a été fait

### Commandes rejouées

| Commande | Résultat |
| --- | --- |
| CI de `5e40164` | 8 contrôles verts, intégration comprise |
| `ruff`, format, `lint-imports`, `mypy` (CI), `pnpm lint`, `pnpm typecheck` | verts |
| `pytest tests/unitaires` | 2 157 réussis |
| `pytest tests/integration`, en quatre parts sur des infrastructures séparées | 723 réussis (330, 177, 177, 39), images de passe construites sur place |
| `pytest tests/bout_en_bout` | 14 réussis, dont 1 au second essai (voir « Problèmes rencontrés ») |
| `pnpm test` | 329 réussis |
| `pnpm test:e2e`, `test:e2e:api`, `test:e2e:bout-en-bout` | 247, 102 et 3 réussis |
| `pnpm api:generer`, `pnpm build` | client à jour, construction réussie |
| gitleaks sur tout l'historique de la branche | aucune fuite |

### Essais propres à cette recette

- **Chiffres** : six projets d'essai (abonnements seuls, clé seule, les deux, vérification en cours, clôturé, archivé), comparés à des sommes SQL.
- **Restauration (A1)** : restauration tuée par `kill -9` à 17 instants, avant, pendant et après l'échange. Avant l'échange, l'état présent est intact. Entre l'échange de PostgreSQL et la fin, `controler` refuse et donne le dossier exact ; la commande affichée répare. Vrai `make poste` : refusé, puis reparti après `make restaurer`.
- **Verrou du worker (A2)** : PostgreSQL vraiment redémarré de cinq façons (normale, immédiate, tué, arrêté 10 s, deux fois de suite), worker en marche. Le second worker est refusé à chaque fois, le premier continue.
- **Limite relevée, worker arrêté (A3)** et **refus unique (A5)** : essais du lot rejoués, et cassés pour vérifier qu'ils détectent.
- **Masquage (A4)** : 15 phrases avec secret factice, 14 masquées. Seule une valeur écrite à la ligne suivante passe, comme avant ce lot. Les textes ordinaires restent lisibles, à deux tournures anglaises près.
- **V1** : vraie commande `cadence-catalogue construire` lancée trois fois ; le modèle du nouvel accès est à l'essai, l'ancien garde ses rôles.
- **V3** : serveur qui accepte la connexion et ne répond jamais ; l'écran attend 0,5 s au plus, avec une seule lecture à la fois.
- **V4** : sept scénarios de renommage et de retrait ; une seule annonce, contre deux avec l'ancien code.
- **Reprise réelle depuis `aa0d2d9`** : deux jeux de quatre projets, Temporal redémarré pour le second ; tous vont à leur terme. Les 32 historiques obtenus se rejouent sans écart.
- **Essais modifiés** : 26 cassures volontaires du code, 25 détectées. La 26e (un rapport de livraison neuf recalculé au lieu d'être repris) donne le même texte dans l'essai.

## Critères d'acceptation

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Chiffres comparés à la base | oui | ✅ | Projet mixte : 8,15 €, 28,20 $ indicatifs et 33 518 765 jetons, à l'écran comme en SQL. Moyennes, passes par agent et « Hors sessions » exactes. Aucun « 0,00 € » pour un abonnement. Réserves 1 et 2 |
| 2 | Interrupteur | oui | ✅ | Nom fixe « Lancements actifs », coché en marche, décoché en pause, bascule au clavier ; absent d'un projet archivé ou clôturé |
| 3 | Vérification finale visible | oui | ✅ | Accueil : « Vérification finale en cours », agent, durée, lien vers Livraison |
| 4 | Textes de la mission A | non | ✅ | Tous les types d'événement ont une phrase française. Réserves 3, 4 et 5 |
| 5 | 390 et 1 280 px, thèmes, clavier, axe-core | oui | ✅ | Aucun écart axe, aucune page qui déborde ; les défauts RP-27, RP-39 et RP-40 sont corrigés. Des libellés secondaires restent abrégés : réserves 6 et 7 |
| 6 | Recherche et total du Journal | non | ✅ | « cout », « reglages », « creation » trouvés ; Journal « 167 sur 278 » filtré par session, « 1 sur 278 » avec une recherche ; les lignes sans changement sont écartées |
| 7 | Suites et CI | oui | ✅ | Voir plus haut ; aucun essai affaibli |

Ouverture sur `127.0.0.1` : renvoi vers `localhost`, puis connexion complète avec second facteur, GitHub simulé.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | lot 3 (#53) et S-32 (#50) |
| Périmètre respecté | ✅ | ni `ROADMAP.md` ni `README.md` dans la PR |
| CI verte, tests rejoués | ✅ | |
| Aucun test désactivé | ✅ | les attentes changées suivent un changement voulu |
| Aucun secret | ✅ | |
| Aucune donnée réelle | ✅ | captures sur données fictives |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` complet | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id`, `docs/DESIGN.md` | ✅ | aucune table nouvelle |

## Réserves et suites proposées

Toutes mineures.

| # | Constat | Attendu |
| --- | --- | --- |
| 1 | Livraison écrit « 33 518 765 jetons + 28,20 $ indicatifs », dans l'ordre inverse des autres écrans (RP-28 en partie). Cause : tri alphabétique des unités dans `domaine/depenses.py` | Dollars avant les jetons partout |
| 2 | Rapport de livraison **enregistré avant ce lot**, projet avec clé d'API et assistant : les jetons de la clé se lisent « (abonnement) ». Reproduit en appelant `avec_depenses` ; montants justes | Pas de mention d'abonnement |
| 3 | Moyenne de jetons avec décimales : « 3 046 388,55 jetons » | Nombre entier |
| 4 | Coûts : « Budget : sur 15 €. » | Phrase complète |
| 5 | Projet archivé : « Les prochaines passes démarreront dès qu'une session sera prête » | Dire que le projet est archivé |
| 6 | Textes encore abrégés : fournisseur après le modèle et « Moteur neutre (OpenHands) » dans Réglages à 390 px, nom d'une dépendance dans la fiche de session | Texte sur deux lignes |
| 7 | Graphe de 19 sessions à 1 280 px : lisible et sans colonne coupée, mais titres longs abrégés, et la minicarte ou la bulle cachent une session d'un coin jusqu'au déplacement | Coins dégagés |
| 8 | Réglages dit un instant « Aucune session en cours ou à venir » pendant le chargement (antérieur au lot). Et ouvrir `127.0.0.1/plan` sans être connecté ramène à l'accueil | Message de chargement ; retour à l'écran demandé |

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- Seuils de couverture : vérifiés par la CI sur `5e40164`, pas remesurés ici en entier (fichiers de mesure des parts perdus à la combinaison).
- Vrai GitHub pour la connexion : identité simulée seulement.
- Chiffres du poste du porteur : seules des données d'essai de même forme ont été comparées.
- Lecteur d'écran réel (seuls les noms et états exposés ont été lus), Windows et WSL.
- `make poste` avec une configuration d'API complète : ici, l'infrastructure, le contrôle, le worker et l'interface ont démarré ; l'API a refusé de démarrer faute de variables, comme prévu.

## Problèmes rencontrés

- `test_jalon_leve_pendant_une_panne_de_temporal` a échoué une fois : cet essai arrête le Temporal du projet Compose `cadence`, alors que la suite tournait ici sur une infrastructure parallèle. Rejoué sur l'infrastructure prévue, le fichier entier passe (3 réussis).
- Le script `aides.historiques_recette_poste` vise un code plus ancien que `aa0d2d9` : la question du plan y a déjà trois options. Une copie hors dépôt a été adaptée à cette première étape. Un premier lancement avait aussi dépassé son délai, dans la phase de l'ancien code, sur une machine surchargée.

## Mise à jour du poste

Le poste est à mettre à jour, **une seule fois**, avec tous les lots en attente. La procédure de `docs/DEVELOPPEMENT.md`, « Mettre à jour et exploiter un poste », ne change pas : sauvegarder, `git pull`, `uv sync --frozen`, `make migrer`, `pnpm install --frozen-lockfile`, `make poste`.

- Ce lot n'ajoute ni migration, ni variable, ni image.
- **À regarder** : si `CADENCE_DASHBOARD_URL` est définie dans `.env`, son nom d'hôte doit être celui de l'adresse de retour déclarée chez GitHub (`localhost` d'après la documentation). Absente, rien à faire.
- Nouveau : si `make poste` annonce une restauration coupée, lancer la commande affichée, puis `make poste`.

## Prochaine étape

Fusion par l'agent de recette. S-34 (#52) reprend ensuite `main`. Réserves 1 à 8 à placer dans un prochain lot.
