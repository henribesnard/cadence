# ADR 0031 — Un modèle, une ligne : noms équivalents, usage et état d'un accès

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 35, en attente de recette) |
| Date | 2026-12-29 |
| Contexte | `sessions/35-choix-des-modeles.md` ; ADR 0027, 0028, 0030 |

## Contexte

Un fournisseur sert souvent le même modèle sous plusieurs noms. Cadence montrait une ligne par nom, sans niveau ni prix, et le porteur a ajouté six modèles en croyant en choisir un ou deux.

## Décisions

1. **Seul le fournisseur dit que deux noms désignent le même modèle.** Cadence lit ses alias dans la liste publiée, déjà gardée par la veille (`liste_modeles`). Une ressemblance de nom ne compte jamais. Un nom que deux modèles différents déclarent est ambigu : il reste seul.
2. **Une liste vaut pour un fournisseur et un type d'accès.** Le même nom sur un abonnement et sur une clé d'API donne deux lignes : les coûts et les accès ne se mélangent pas.
3. **Regrouper est un affichage, pas une fusion.** Chaque nom garde sa ligne au catalogue, son tarif, ses dépenses et ses mesures. Rien n'est supprimé ni renommé. Si le fournisseur cesse de déclarer un alias, les lignes se séparent, sans perte. Aucune migration.
4. **Exclure un modèle exclut tous ses noms déclarés**, et le réintégrer les réintègre. Une exclusion ancienne qui ne porte que sur un nom est gardée telle quelle et signalée : Cadence ne l'étend pas seule.
5. **« Pour l'assistant seulement » est l'exclusion existante**, posée dans la même transaction que l'ajout : aucun agent ne peut prendre le modèle entre les deux. L'assistant ne s'en sert que si le porteur le choisit, comme avant.
6. **Le choix de l'assistant suit les règles de la réponse.** La liste, « Automatique » et la réponse passent par la même fonction : l'écran ne peut pas annoncer un autre modèle que celui qui répondrait. Le prix montré est le coût maximal d'une question, celui qui sert déjà à arrêter la dépense.
7. **L'état d'un accès se lit dans un constat** (`api/etat_acces.py`) : clé enregistrée, dernier test, passerelle, limites, dernière passe réussie. Une clé et un abonnement ont les mêmes cinq états. Ce que rien ne prouve est « À vérifier », jamais « En service ».
8. **Tarifs : signaler, ne pas corriger.** La devise proposée est celle de la source du fournisseur. Deux noms du même modèle à des prix différents en euros donnent un avertissement ; le porteur peut enregistrer quand même.

9. **La recette compare le modèle, pas son nom** (RG-02 ; session 39). Est écarté tout modèle dont un nom déclaré équivalent a déjà développé ou corrigé la session. Ici seulement, les listes d'un même fournisseur sont réunies, abonnement et clé d'API (exception à la décision 2) : les coûts se séparent, l'auteur du travail non. Le contrôle se fait au choix du modèle, donc les accès et les passes déjà enregistrés comptent sans rien ressaisir. Les noms connus au lancement de la passe sont gardés avec elle : un alias déplacé pendant le travail ne rouvre pas la porte.
    **Limites** : deux noms que le fournisseur ne déclare pas équivalents, ou le même modèle chez deux fournisseurs (l'éditeur et un revendeur), restent deux modèles pour Cadence (décision 1). Le changement d'agent après échecs (RG-06) compare toujours les noms.
10. **L'assistant répond sous le nom principal du modèle**, celui des autres écrans, quand ce nom peut répondre ; sinon, sous le nom qui répond vraiment (session 39). Passerelle arrêtée, il dit que rien ne répond.

## Écarté

- **Fusionner les lignes du catalogue** : les dépenses et mesures passées y sont rattachées, et un alias peut changer de modèle.
- **Table d'équivalences tenue par Cadence** : elle vieillirait et ferait passer une supposition pour un fait.
- **Rapprocher `x-4` de `x-4-0` par leur forme** : rien ne le prouve.

## Relevé à la source le 2026-12-29

- Description publique de l'API de Mistral (`openapi.yaml`) : chaque modèle de la liste porte `aliases`, vide par défaut.
- **Non vérifié** : que cette liste déclare bien équivalents les noms constatés sur le poste (`mistral-large-4` et `mistral-large-4-0`, par exemple). Si elle ne le fait pas, ils restent sur deux lignes.
