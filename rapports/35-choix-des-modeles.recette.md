# Rapport de recette — [S-35] Choix des modèles : clair et sans doublon

| Champ | Valeur |
| --- | --- |
| Session | `sessions/35-choix-des-modeles.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-29 |
| Agent | Claude Code ; session distincte de celle du développement : oui |
| Environnement | `CLOUD`, Docker, vrais PostgreSQL et Temporal ; passerelle et fournisseurs simulés |
| Secrets utilisés | aucun (valeurs factices) |
| PR et commit recetté | #56, `6ab9ed7` |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Les huit points bloquants tiennent. Quatre réserves mineures d'affichage, aucune ne fausse une dépense, une exclusion ou un choix de modèle. Le code n'a pas été modifié.

**Limite à connaître** : le regroupement de deux noms dépend de ce que le fournisseur déclare. Les noms réellement déclarés par Mistral n'ont pas pu être lus (voir « Non vérifié »). Sans déclaration, les deux noms restent sur deux lignes, ce qui est voulu : Cadence ne devine rien.

## Commandes rejouées

| Commande | Résultat |
| --- | --- |
| `ruff check`, `ruff format --check`, `mypy` | aucune erreur |
| Tests unitaires backend | 2349 réussis |
| Intégration API et racine | 388 réussis ; 2 échecs faute de `promtool` sur la machine, `test_metriques.py` rejoué avec lui : 4 réussis |
| Intégration pilotage | 400 réussis |
| Intégration bac à sable, CLI, contrôles, moteur neutre, poste | 29 réussis, 37 erreurs d'environnement : l'image `cadence-passe-python:test` n'a pas pu être construite ici. Vert en CI |
| ESLint, Prettier, types, Vitest | aucune erreur, 368 réussis |
| Playwright, données d'exemple | 305 réussis |
| Playwright, vraie API | 103 réussis |
| `gitleaks` sur les commits de la PR | aucune fuite |
| CI de `6ab9ed7` | 11 contrôles verts |

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | |
| Périmètre respecté | ✅ | Rien dans `domaine/`, `pilotage/`, `passerelle/` ; aucune migration, aucune dépendance nouvelle |
| CI verte, tests rejoués | ✅ | Sauf suites citées dans « Non vérifié », vertes en CI |
| Aucun test désactivé | ✅ | Aucun `skip` ni `xfail` ajouté |
| Aucun secret, aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | |
| Journal sur `main`, PR sans `ROADMAP.md` | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` ; `docs/DESIGN.md` | ✅ | Aucune table nouvelle ; écrans conformes |

## Checklist spécifique

| # | Vérification | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Parcours du porteur, aucun agent ne prend le modèle | ✅ | Ajout « pour l'assistant seulement », choix, question répondue. Sélection d'agent intercalée de force avant la lecture des accès, puis avant celle du catalogue, modèle neuf ou déjà connu : jamais pris. Environ 115 sélections pendant 12 ajouts et retraits : jamais pris. Témoin sans l'option : pris |
| 2 | État du poste reproduit | ✅ | Deux noms, un exclu, prix différents. Exclusion partielle dite « Exclu sous le nom … seulement ». L'interrupteur, depuis l'un ou l'autre nom, met les deux dans le même état. Un nouveau nom d'un modèle exclu est refusé (409). Dépenses intactes |
| 3 | Noms proches non déclarés jamais regroupés | ✅ | Regroupement sur les seuls noms publiés, par fournisseur et type d'accès. Nom déplacé vers un autre modèle ou disparu : les lignes se séparent ; tarifs, exclusions, coûts et accès inchangés en base |
| 4 | Niveau et prix | ✅ | Comparés à la base et à la grille ; l'inconnu est dit. Exclure l'abonnement laisse la clé d'API, et l'inverse ; dépenses séparées |
| 5 | États des accès | ✅, R1 et R2 | Passerelle arrêtée, service absent, clé manquante : vus sur la vraie API. Les abonnements n'en souffrent pas. Clé refusée, non testé, épuisé : essais du dépôt rejoués |
| 6 | Dollars et euros | ✅ | 0,10 USD → 0,08 € ; 0,05 USD → 0,04 € ; 0,50 € → 0,50 €. Question de l'assistant comptée 0,000336 €, juste au tarif de 0,12 et 0,48 € par million |
| 7 | Écrans | ✅, R3 et R4 | Captures relues à 1 280 et 390 px, clair et sombre. Clavier et axe-core par les suites Playwright |
| 8 | Mise à jour, suites, tests | ✅ | Base créée et remplie par le code de `main`, lue puis écrite par la PR, puis relue par `main` : rien de perdu dans les deux sens. Schéma inchangé (0019) |

### Tests existants modifiés

Aucun n'est affaibli. Dans la veille, l'assertion « deux lignes » est remplacée parce que la session l'exige ; les refus sont inchangés et un cas s'ajoute. Les autres ne changent que des libellés.

Quatre altérations volontaires du code, dans une copie, font chacune échouer les essais : réservation à l'assistant sans effet (4 échecs), exclusion d'un seul nom (1), correction du dialogue retirée (1), autre nom d'un modèle exclu accepté (1).

L'essai ajouté pour le dialogue échoue sur le code de `main` et passe sur la PR : le défaut était réel.

## Défauts

Aucun défaut bloquant.

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur | Passerelle arrêtée : l'assistant dit encore quel modèle répond | Choisir un modèle par clé d'API, arrêter la passerelle, ouvrir les réglages de l'assistant | Dire que rien ne répond | « Répond en ce moment : mistral-small-2603, par l'accès « mistral-api ». » alors que la liste et l'état de l'accès disent le contraire. Phrase déjà présente sur `main` |
| R2 | mineur | Deux états contradictoires sur un abonnement | Abonnement sans jeton au coffre, jamais testé, avec une passe réussie | Un seul état | « En service » en vert à côté de « Clé manquante » en rouge. L'ajout par l'interface exige un jeton : cas rare |
| R3 | mineur | Nom de tête différent selon l'écran | Deux noms équivalents au même prix | Même nom partout | `mistral-5-0-nano` dans l'assistant, `mistral-5-nano` ailleurs |
| R4 | cosmétique | Textes et mise en page | Réglages de l'assistant et des accès | | Modèle et accès nommés deux fois dans le même bloc ; « Enregistrée » pour un abonnement ; avertissement d'écart de prix loin de ses lignes ; à 390 px, la liste touche le bord droit |

## Non vérifié

- Noms équivalents réellement déclarés par Mistral pour les modèles du porteur : l'API répond 401 sans clé valide.
- Poste réel (WSL) et lecteur d'écran.
- Suites bac à sable, moteur neutre et bout en bout : non rejouées ici en entier, vertes en CI.

## Suites proposées

- Corriger R1 à R4 dans un prochain lot.
- RG-02 (développeur et relecteur différents) compare des noms : deux noms d'un même modèle, ajoutés avant cette session, peuvent encore se relire. Comportement identique sur `main` ; la PR réduit le risque en refusant l'ajout d'un second nom.

## Mise à jour du poste

Procédure habituelle de `docs/DEVELOPPEMENT.md`, sans écart : aucune variable, image ni migration nouvelle.

Ensuite, dans Réglages, sur l'accès concerné, « Gérer » puis « Voir et confirmer les tarifs » : corriger les prix saisis en euros par erreur. Retirer les noms en double est facultatif.

## Conclusion

Fusionnable : tous les points bloquants tiennent, les réserves sont d'affichage.
