# Rapport de recette — [S-34] Autres fournisseurs par clé d'API

| Champ | Valeur |
| --- | --- |
| Session | `sessions/34-fournisseurs-cle-api.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-28 |
| Agent | Claude Code ; session distincte de celle du développement : oui |
| Environnement | `CLOUD`, Docker, vrais PostgreSQL, Temporal et LiteLLM, fournisseurs simulés |
| Secrets utilisés | aucun (valeurs factices) |
| PR et commit recetté | #52, `6406dcf` |
| **Verdict** | **`REFUSÉE`** |

## État à la fin de la session

Recette **REFUSÉE** : le point 5 de la checklist (adresse libre), bloquant, ne tient pas. Tout le reste de ce qui a pu être rejoué tient. Rien n'a été corrigé ni fusionné.

## Défauts

| # | Gravité | Résumé |
| --- | --- | --- |
| D1 | **bloquant** (point 5) | Garde de sortie des services par adresse incomplète |
| D2 | mineur | Un essai placé dans un sous-dossier de `tests/integration/pilotage/` est pris par les deux parts de la CI |
| D3 | mineur | Les prix de Kimi sont publiés, mais l'écran demande de les saisir à la main |

### D1 — Garde de sortie des services par adresse incomplète

Le dépôt est public : étapes, constats et preuves ont été transmis en privé à la session qui pilote S-34, pour l'agent de correction. Ils ont été établis avec la vraie LiteLLM, dans la version épinglée, et un réseau interne simulé dans le conteneur.

**Attendu** : la promesse de `docs/adr/0030-fournisseurs-par-cle-d-api.md` tient dans tous les cas, avec un essai automatisé pour chacun.

**Ce qui tient** : le contrôle à l'enregistrement, et les lectures faites par Cadence elle-même (test de la clé, liste des modèles), y compris nom à plusieurs adresses et DNS qui change.

### D2 — Sous-dossier d'essais et CI

`--ignore-glob=*/integration/pilotage/test_[!a-b]*` ne couvre pas les sous-dossiers. Un essai `pilotage/sous/test_c.py` est collecté par les deux parts. Rien n'est perdu et le job final échoue bien ; seul le commentaire du workflow (« tombe d'office dans une part ») est inexact. Aucun sous-dossier n'existe aujourd'hui.

### D3 — Prix de Kimi

Le registre dit que Cadence n'a pas pu lire ces prix. Une recherche limitée aux sites officiels les donne : 2 et 10 USD par million pour `kimi-k3.1-pro`, 4 et 20 pour la variante rapide. À confirmer sur la page elle-même, dont les tableaux sont vides pour un lecteur automatique. Rien n'est deviné : sans saisie, le modèle n'est pas utilisé.

## Checklist spécifique

| # | Vérification | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Sources officielles | ✅ avec réserves | Tableau « Sources » ci-dessous |
| 2 | Ajout de bout en bout | ✅ | Essais avec la vraie LiteLLM, parcours Playwright, sans commande ni redémarrage |
| 3 | Accès défectueux isolé | ✅ | Clé refusée, service absent, adresse interdite, coffre illisible : les autres accès servent |
| 4 | Clé remplacée ou retirée, redémarrages | ✅ | Passerelle arrêtée puis relancée, clé maîtresse changée passe ouverte, worker coupé avant puis après la pose du modèle : rien de perdu, un seul modèle posé, seule la nouvelle clé sert après synchronisation |
| 5 | Adresse libre | ❌ | D1. Contrôle à l'enregistrement : toutes les écritures internes essayées sont refusées |
| 6 | Aucune clé en clair, isolation | ✅ | Base et API de Cadence et de LiteLLM, journaux, fichiers du conteneur : 0 clé. Deux organisations, même service : chacune sa clé et son coût ; 403 et 404 en croisé |
| 7 | Tarifs et limites | ✅ | Coûts exacts avec deux tarifs différents, tarif des longs appels ; modèle sans prix non utilisé ; plafond de l'assistant : essais du dépôt rejoués |
| 8 | Mise à jour réelle | ✅ | Passe commencée par l'ancien worker (`aa0d2d9`, puis `main` à `f08db8d`), reprise par le nouveau ; migration 0015 → 0019 avec données ; rejeu des historiques ; sauvegarde et restauration avec clés |
| 9 | Suite et CI | ✅ en CI, voir « Non vérifié » | 10 contrôles verts sur `6406dcf`. Essais existants modifiés relus : aucun affaibli |
| 10 | Écrans | ✅ | 219 essais Playwright, 28 captures de l'ajout et des tarifs (1 280 et 390 px, clair et sombre), axe-core sans violation, parcours au clavier |

### Sources

| Fournisseur | Constat |
| --- | --- |
| Mistral | Les 4 prix concordent avec la page officielle. Entraînement selon l'offre : conforme aux conditions |
| DeepSeek | Prix des heures pleines conformes ; heures creuses à moitié prix. Entraînement et refus possible : conformes |
| OpenAI | Astra 6.3, Sol 6.2, 5.5, 5.4, 5.4 mini et nano conformes, longs appels compris pour les deux premiers. Lu par recherche sur le site officiel, la page étant refusée ici |
| Kimi | Amélioration du service : conforme. Prix : D3. Lieu non trouvé, affiché « inconnu » |
| OpenRouter | Frais de 5,5 %, minimum 0,80 $, et absence de conservation par défaut : conformes |

### CI en deux parts, cassée exprès

| Casse | Résultat |
| --- | --- |
| Témoin : 308 + 2 719 = 3 027 essais | accepté |
| Essai retiré d'une liste ; essai en double | refusé, refusé |
| Nouveau fichier (5 noms différents) | pris par une seule part |
| Part échouée, annulée, sautée | refusé chaque fois |
| Mesure d'une part absente ; couverture réduite à 75 % | refusé, refusé |

Joué localement avec les commandes du job, sans pousser de casse sur la PR.

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| Unitaires | 2 255 réussis |
| `ruff`, format, `mypy`, `lint-imports` | sans erreur |
| Intégration, part « reste » | 427 réussis, 37 en erreur : images de passe impossibles à construire ici (voir plus bas) |
| Intégration, part « pilotage » | 308 réussis, dont 1 rejoué seul : Temporal avait été redémarré par un autre essai lancé en parallèle |
| Web : client d'API, lint, types, Vitest, build, Playwright | sans erreur, 219 essais Playwright |
| Playwright sur l'API réelle | 102 réussis |
| Bout en bout (pytest) | 13 réussis sur 14, dont 2 rejoués sur les ports par défaut (mes ports décalés les faisaient échouer) ; le dernier demande une image de passe |
| `gitleaks`, tout l'historique de la branche | aucune fuite |

## Procédure de mise à jour du poste

Relue comme un débutant sous WSL : une seule procédure en 7 étapes, dans le bon ordre (pause, arrêt, `make sauvegarder` et copie de `.env`, mise à jour et `make migrer`, vérification de la clé du coffre, `make poste`, contrôle). `make poste` met la passerelle à jour et refuse de démarrer sur une base en retard. Aucune clé à ressaisir. **Ne pas l'appliquer pour S-34 avant une recette validée.** La phrase « Sans cela, rien ne casse » de « Mettre à jour la passerelle » est à revoir avec D1.

## Non vérifié / hypothèses

- 38 essais (bac à sable, CLI d'abonnement, moteur neutre, `test_succes.py`) : images impossibles à construire ici, `pip` y refuse le certificat du proxy de ce conteneur. Verts en CI.
- Playwright `test:e2e:bout-en-bout` : non rejoué ici, vert en CI.
- Prix OpenAI de `gpt-6.1-terra`, `gpt-6-luna`, `gpt-6.2-astra`, `gpt-6-astra`, `gpt-6.1-sol`, `gpt-6-sol`, des trois `gpt-5.6` et de `gpt-5.3-codex` ; lieu de traitement d'OpenAI ; confidentialité d'OpenRouter à la source : pages refusées ici.
- Aucun vrai fournisseur ni vraie clé. Procédure du poste relue, pas exécutée sous WSL ; ses étapes de migration, de reprise et de sauvegarde ont été jouées séparément.

## Écarts par rapport au prompt de session

Aucun.

## Prochaine étape

Corriger D1 sur la branche de la PR (D2 et D3 au passage), puis lancer la recette n° 2 : *« Fais la recette de la session 34 »*.

---

# Recette n° 2, après la correction n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/34-fournisseurs-cle-api.recette.md` |
| Type | Recette n° 2 |
| Date | 2026-12-28 |
| Agent | Claude Code ; ni développeur, ni correcteur, ni agent de la recette n° 1 |
| Environnement | `CLOUD`, Docker, vrais PostgreSQL, Temporal, LiteLLM et OpenHands, fournisseurs simulés |
| Secrets utilisés | aucun (valeurs factices) |
| PR et commit recetté | #52, `c83c922`, CI 10/10 verte |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

## État à la fin de la session

Le défaut bloquant de la recette n° 1 est corrigé et résiste aux essais de cette recette. Six réserves, aucune bloquante. Aucun code corrigé par la recette.

## Défauts de la recette n° 1

| # | Constat |
| --- | --- |
| D1 — garde de sortie | ✅ Corrigé, voir ci-dessous |
| D2 — sous-dossier pris par deux parts | ✅ Filtre corrigé ; un filtre faussé exprès fait tomber `test_ci.py` |
| D3 — prix de Kimi | ✅ 2 et 10 $, 4 et 20 $ (rapide), 3 et 15 $ (`kimi-k3`), hors taxes : concordent avec le site officiel, lu par recherche limitée à ce site |

### Garde de sortie, éprouvée par d'autres essais que ceux du dépôt

Vraie LiteLLM, réseau interne simulé, connexions comptées côté interne. Un témoin (le même service, sans protection) confirme à chaque série que le banc verrait une fuite.

| Essai | Service protégé | Témoin |
| --- | --- | --- |
| 1 896 routes HTTP et les WebSockets, clé large ; 1 867 avec la clé maîtresse ; modèle désigné par le corps, l'adresse, l'en-tête, le chemin ou un identifiant encodé | 0 connexion | des centaines |
| Repli, nouvelle tentative, flux, redirection, DNS qui change, réglages glissés dans la demande, routes écrites autrement | 0 | — |
| 46 façons d'écrire une adresse interne posée directement dans la passerelle, puis modification d'un modèle déjà posé | 0, refus | 15 |
| Passerelle relancée sans sa garde, même base, 1 867 routes | 0, service coupé | 23 |
| Garde remise | conversation servie de nouveau | — |

Une connexion isolée est apparue dans certains balayages, seulement quand un témoin existait ou avait existé dans la passerelle. Rejoués avec un nom distinct pour le témoin, les balayages ciblés n'en montrent qu'une, et elle porte le nom du témoin.

**Clés de passe** : la conversation et la description du modèle, plus « Responses » pour les modèles concernés ; fichiers, lots, administration et autres modèles sont refusés. La limite annoncée par le rapport de développement pour ces modèles est exacte.

**Clés émises par l'ancienne version** : deux clés larges ouvertes pendant une vraie mise à jour, restreintes au démarrage du worker ; budget, dépense et validité gardés, conversation toujours servie.

### Vraies passes OpenHands

| Accès | Résultat |
| --- | --- |
| Mistral, DeepSeek, Kimi, OpenRouter, OpenAI (`gpt-5.5`, `gpt-6.2-sol`) | ✅ outil exécuté, fin normale, coût exact |
| Mistral réglé par fichier | ✅ |
| Service par adresse, modèle ordinaire | ✅ |
| Service par adresse, `gpt-5`, `gpt-5.5`, `gpt-5.3-codex`, `openai/gpt-5.5`, `openai/gpt-5-mini` | ✅ |
| Service par adresse, nom contenant `gpt-5` mais inconnu de LiteLLM | ❌ R2 |

L'assistant est couvert par les essais du dépôt, rejoués.

## Réserves

| # | Gravité | Réserve |
| --- | --- | --- |
| R1 | mineure (documentation), **à lire avant de mettre le poste à jour** | La procédure du poste ne dit pas que `make poste` a besoin de `VITE_API_URL=/api` et `CADENCE_API_RACINE=/api` dans `.env`. Sans la première, l'interface s'ouvre sur des **données d'exemple**, comme si le projet avait disparu. Rien n'est perdu. Antérieur à cette session. Remède vérifié : ajouter ces deux lignes à `.env` avant `make poste` |
| R2 | mineure | Service par adresse dont le modèle contient `gpt-5` sans être connu de LiteLLM (nom maison, modèle plus récent) : la passe échoue au premier appel, LiteLLM refusant un réglage envoyé par OpenHands. Message clair, aucune dépense. L'essai du dépôt ne le voit pas, car il n'envoie pas d'outils |
| R3 | mineure | `test_aucune_route_ne_joint_une_adresse_devenue_interne` dure 227 s en CI pour une limite de 300 s : un exécuteur plus lent le ferait échouer sans défaut du produit. Le suivant, sur les clés de passe, échoue aussi sur une machine très chargée : il compte une réponse trop lente comme une route ouverte. À découper |
| R4 | mineure | `test_cle_d_abonnement_refusee_comme_cle_d_api` échoue si une autre transaction est ouverte sur le même serveur PostgreSQL. **Prouvé** en en tenant une ouverte ; c'est l'essai, pas le produit : le journal attend exprès les transactions plus anciennes (ADR 0014) |
| R5 | mineure | Un durcissement des appels vers les fournisseurs connus, propre à LiteLLM, dont la version est la même dans `main`. Détail transmis en privé |
| R6 | mineure | Aucun essai ne garde la règle « conversation seule » de la garde : l'ôter ne fait rien tomber. Aucune connexion interne ne passe pour autant, la garde vérifiant toujours l'adresse |

## Checklist spécifique

| # | Vérification | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Sources officielles | ✅ avec réserves | Recette n° 1, plus les prix de Kimi |
| 2 | Ajout de bout en bout | ✅ | `test_fournisseurs_litellm.py`, Playwright |
| 3 | Accès défectueux isolé | ✅ | Suite rejouée |
| 4 | Clé remplacée ou retirée, redémarrages | ✅ | Suite rejouée |
| 5 | Adresse libre | ✅ | Tableau ci-dessus |
| 6 | Aucune clé en clair, isolation | ✅ | Suite rejouée |
| 7 | Tarifs et limites | ✅ | Suite rejouée ; coût exact des vraies passes |
| 8 | Mise à jour réelle | ✅ | Passes commencées par `aa0d2d9` et par `main`, reprises par cette version ; quatre projets du lot 3 repris ; 0015 → 0019 avec données ; historiques rejoués |
| 9 | Suite et CI | ✅ | Ci-dessous |
| 10 | Écrans | ✅ | Playwright et axe-core ; captures relues ; Réglages, Coûts, Agents et Plan ouverts sur le poste rejoué à 1 280 et 390 px, sans débordement |

## Commandes rejouées

| Suite | Résultat |
| --- | --- |
| Unitaires | 2 291 réussis |
| Intégration, deux parts | 2 775 + 316 = 3 091 réussis, liste identique à la collecte complète, aucun double ; couverture 96 % |
| `ruff`, format, `mypy`, `lint-imports`, `gitleaks` sur l'historique de la branche | sans erreur |
| Web : lint, types, Vitest, build | 336 essais Vitest réussis |
| Playwright, maquettes | 260 réussis |
| Playwright sur l'API réelle | 102 réussis |
| Bout en bout, pytest | 14 réussis |
| Bout en bout, Playwright | 3 réussis |

**Essais modifiés** : relus, aucun affaibli. **Code cassé exprès**, 15 fois dans une copie (garde, vraie adresse rendue à LiteLLM, scellement, DNS, redirections, ouverture d'une clé et assistant sans garde, clés anciennes, routes, budget, recréation du conteneur, parts de la CI) : 14 fois, au moins un essai tombe ; la quinzième est R6.

## Procédure de mise à jour du poste

Déroulée réellement, dans l'ordre, dans une copie neuve placée en `aa0d2d9`, avec des données, un projet en attente d'un jalon et un accès Mistral par fichier. Elle va jusqu'au bout : sauvegarde, 0015 → 0019, `make poste`, puis reprise du projet jusqu'à la fusion de sa session. `make poste` refuse une base en retard et un second lancement ; `make sauvegarder` refuse tant que Cadence tourne ; `make restaurer` ramène l'ancien état, puis le nouveau. `make passerelle-up` recrée le conteneur quand un fichier monté change, et ne touche à rien sinon. Seul manque : R1.

## Non vérifié

- WSL, vraie connexion GitHub, vrais fournisseurs et vraies clés.
- 29 routes d'administration destructrices (suppression de clés, arrêt…) avec la clé maîtresse ; elles ont été essayées avec la clé large.
- Prix et pages déjà notés comme inaccessibles par la recette n° 1.

## Écarts par rapport au prompt de session

Pendant le balayage de toutes les routes, LiteLLM a tenté de joindre d'elle-même quelques services tiers. Leurs certificats ont été refusés avant tout envoi, et seules des valeurs factices étaient en jeu.

## Prochaine étape

Fusion par la recette. Le porteur met ensuite le poste à jour, avec les deux lignes de R1. R1 à R6 : prochain lot de corrections.
