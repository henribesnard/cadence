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
| D1 | **bloquant** (point 5) | La garde de sortie de la passerelle ne couvre pas toutes les connexions faites pour un service ajouté par son adresse |
| D2 | **bloquant** (point 5) | Une passerelle relancée sans sa garde continue de servir un accès par adresse libre déjà en service |
| D3 | mineur | Un essai placé dans un sous-dossier de `tests/integration/pilotage/` est pris par les deux parts de la CI |
| D4 | mineur | Les prix de Kimi sont publiés, mais l'écran demande de les saisir à la main |

Le dépôt est public : les étapes exactes de D1 ne sont pas écrites ici. Elles ont été transmises en privé à la session qui pilote S-34.

### D1 — Garde de sortie incomplète

**Étapes** : service ajouté par son adresse, en service, avec la clé d'une passe. L'adresse devient ensuite interne ou redirige. Rejouer chaque type d'appel que cette clé permet, pas seulement la conversation.

**Attendu** : aucune connexion interne, quel que soit l'appel (`docs/adr/0030-fournisseurs-par-cle-d-api.md` : contrôle à chaque connexion).

**Constaté** : la conversation est bien protégée, 0 connexion interne. Certains appels annexes ne passent pas par la garde et atteignent une adresse interne.

**Preuve** : vraie LiteLLM de la version épinglée, compteur de connexions sur un serveur interne simulé ; plusieurs connexions reçues.

**À couvrir par la correction** : refuser par défaut tout ce qui n'est pas la conversation, pour les clés de passe comme pour les modèles à adresse libre, avec un essai par type d'appel. Penser à la mise à jour : `make passerelle-up` ne recrée pas le conteneur si seul le contenu d'un fichier monté change (à vérifier par la correction).

### D2 — Passerelle sans garde

**Étapes** : accès par adresse libre en service ; passerelle recréée sans l'extension de garde, même base ; deux synchronisations ; ouvrir une nouvelle passe.

**Attendu** : l'accès n'est plus servi ni choisi.

**Constaté** : l'écran passe à « ERREUR » et demande de mettre à jour la passerelle, mais le modèle reste posé et annoncé. La clé d'une nouvelle passe s'ouvre et la conversation part sans contrôle.

**Preuve** : avec une adresse devenue interne, 3 connexions internes par conversation, avant comme après la synchronisation.

**Cause probable** : `backend/src/cadence/pilotage/activites_synchro.py`, `_un` : l'erreur est levée avant tout retrait des modèles déjà posés. Au tout premier ajout, sans garde, l'accès n'est bien pas servi.

### D3 — Sous-dossier d'essais et CI

`--ignore-glob=*/integration/pilotage/test_[!a-b]*` ne couvre pas les sous-dossiers. Un essai `pilotage/sous/test_c.py` est collecté par les deux parts. Rien n'est perdu et le job final échoue bien ; seul le commentaire du workflow (« tombe d'office dans une part ») est inexact. Aucun sous-dossier n'existe aujourd'hui.

### D4 — Prix de Kimi

Le registre dit que Cadence n'a pas pu lire ces prix. Une recherche limitée aux sites officiels les donne : 2 et 10 USD par million pour `kimi-k3.1-pro`, 4 et 20 pour la variante rapide. À confirmer sur la page elle-même, dont les tableaux sont vides pour un lecteur automatique. Rien n'est deviné : sans saisie, le modèle n'est pas utilisé.

## Checklist spécifique

| # | Vérification | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Sources officielles | ✅ avec réserves | Tableau « Sources » ci-dessous |
| 2 | Ajout de bout en bout | ✅ | Essais avec la vraie LiteLLM, parcours Playwright, sans commande ni redémarrage |
| 3 | Accès défectueux isolé | ✅ | Clé refusée, service absent, adresse interdite, coffre illisible : les autres accès servent |
| 4 | Clé remplacée ou retirée, redémarrages | ✅ | Passerelle arrêtée puis relancée, clé maîtresse changée passe ouverte, worker coupé avant la pose du modèle : rien de perdu, un seul modèle posé, seule la nouvelle clé sert après synchronisation |
| 5 | Adresse libre | ❌ | D1 et D2. Contrôle à l'enregistrement : toutes les écritures internes essayées sont refusées |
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
| Kimi | Amélioration du service : conforme. Prix : D4. Lieu non trouvé, affiché « inconnu » |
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
| Intégration, part « pilotage » | en cours à l'écriture de cette version |
| Web : client d'API, lint, types, Vitest, build, Playwright | sans erreur, 219 essais Playwright |
| Playwright sur l'API réelle | en cours à l'écriture de cette version |
| Bout en bout (pytest) | en cours à l'écriture de cette version |
| `gitleaks`, tout l'historique de la branche | aucune fuite |

## Procédure de mise à jour du poste

Relue comme un débutant sous WSL : une seule procédure en 7 étapes, dans le bon ordre (pause, arrêt, `make sauvegarder` et copie de `.env`, mise à jour et `make migrer`, vérification de la clé du coffre, `make poste`, contrôle). `make poste` met la passerelle à jour et refuse de démarrer sur une base en retard. Aucune clé à ressaisir. **Ne pas l'appliquer pour S-34 avant une recette validée.** La phrase « Sans cela, rien ne casse » de « Mettre à jour la passerelle » est à revoir avec D2.

## Non vérifié / hypothèses

- 37 essais du bac à sable, des CLI d'abonnement et du moteur neutre : images impossibles à construire dans ce conteneur (`apt-get` ou `pip` en échec pendant la construction). Verts en CI.
- Prix OpenAI de `gpt-6.1-terra`, `gpt-6-luna`, `gpt-6.2-astra`, `gpt-6-astra`, `gpt-6.1-sol`, `gpt-6-sol`, des trois `gpt-5.6` et de `gpt-5.3-codex` ; lieu de traitement d'OpenAI ; confidentialité d'OpenRouter à la source : pages refusées ici.
- Aucun vrai fournisseur ni vraie clé. Procédure du poste relue, pas exécutée sous WSL ; ses étapes de migration, de reprise et de sauvegarde ont été jouées séparément.

## Écarts par rapport au prompt de session

Aucun.

## Prochaine étape

Corriger D1 et D2 sur la branche de la PR (D3 et D4 au passage), puis lancer la recette n° 2 : *« Fais la recette de la session 34 »*.
