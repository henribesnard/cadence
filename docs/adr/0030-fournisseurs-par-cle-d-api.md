# ADR 0030 — Fournisseurs par clé d'API, réglés depuis l'interface

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 34, en attente de recette) |
| Date | 2026-12-28 |
| Contexte | `sessions/34-fournisseurs-cle-api.md` (RP-30) ; `spec/SPECIFICATION.md` § 3.2, 3.5, 3.7, 3.9 ; ADR 0015, 0018, 0027, 0028 |

## Contexte

Ajouter une clé demandait un prix dans un fichier, une commande et un redémarrage de la passerelle. Seuls Mistral et OpenRouter étaient connus. Le porteur veut ajouter un fournisseur depuis l'écran, sans terminal, et sans que rien soit utilisé sans son accord.

## Décisions : mettre en service

1. **La base de Cadence fait foi, LiteLLM sert.** Une activité Temporal (`synchroniser_passerelle`) compare ce que la passerelle connaît à ce que le porteur a réglé et ne pose que les différences, par `/model/new` et `/model/delete`. Elle tourne toutes les cinq minutes (Schedule `cadence-synchro-passerelle`) et à chaque changement fait à l'écran. Une passerelle vidée est donc remplie de nouveau, seule.
2. **LiteLLM garde ses modèles dans sa base** (`STORE_MODEL_IN_DB`), clés chiffrées par la clé maîtresse. C'est une fonction gratuite, constatée dans l'image 1.112.3 épinglée. Clé maîtresse changée : LiteLLM ne sait plus les lire, garde leurs lignes et refuse de les poser une seconde fois (constaté). La synchronisation ôte ces lignes, puis pose de nouveau.
3. **La clé ne passe que du coffre à la passerelle.** Le worker la lit au dernier moment. Ni l'API, ni l'historique Temporal, ni un fichier, ni un journal ne la portent. L'API ne fait qu'écrire dans le coffre et tester la clé saisie.
4. **Un déploiement ne se modifie pas : il se remplace.** Son identifiant dépend de l'accès, du modèle, de la clé et du tarif. Une clé remplacée pose d'abord le nouveau, puis ôte l'ancien : la passe en cours continue, sa clé virtuelle étant liée au nom `cadence/<accès>/<modèle>`, qui ne change pas.
5. **Une clé refusée ne remplace pas une clé qui marche.** Elle est testée d'abord. Une clé retirée n'est plus choisie aussitôt, et quitte la passerelle quand la dernière passe qui s'en sert a fini.
6. **Un accès défectueux reste seul.** Chaque accès se règle à part, son échec s'écrit sur sa ligne. Un fournisseur que Cadence ne connaît pas est signalé, jamais supprimé.
7. **L'installation par fichier continue.** `acces.service_revision` vide veut dire « réglé par fichier » : Cadence ne touche à rien. L'accès passe à Cadence quand le porteur enregistre de nouveau sa clé et que tous ses modèles ont un tarif. Le réglage du fichier sert jusque-là.

## Décisions : fournisseurs et tarifs

8. **Un seul registre** (`catalogue/fournisseurs.py`) : nom dans LiteLLM, lecture qui teste une clé, liste des modèles, conditions, lieu de traitement, prix publiés. La passerelle, le test, la veille et l'écran le lisent. Ce qu'une source ne dit pas s'affiche « inconnu ».
9. **Les prix publiés pré-remplissent, le porteur confirme.** Seul un prix confirmé (`tarif_modele`, par organisation) compte, avec sa devise, sa date et sa source. Il passe avant la grille du fichier. Sans tarif, le modèle n'est ni porté dans la passerelle ni choisi, et l'écran le dit.
10. **Tout est compté en euros.** Le taux proposé est celui de la Banque centrale européenne, avec sa date ; le porteur peut le corriger. Il est figé à la confirmation. BCE muette : le porteur le saisit.
11. **Dans le doute, compter plus.** Les réductions (cache, heures creuses) ne sont pas déduites. OpenAI facture tout l'appel plus cher au-delà de 272 000 jetons lus : ce tarif long est porté. LiteLLM ne connaît que certains seuils et **ignore les autres en silence** (constaté) : pour un seuil inconnu, il reçoit le plus cher des deux tarifs, et arrête donc trop tôt, jamais trop tard.

## Décisions : service joint par son adresse

12. **HTTPS et adresses publiques seulement**, vérifiées à l'enregistrement puis **à chaque connexion**. Le nom est résolu une fois, toutes ses adresses doivent être publiques, et la connexion part vers l'une d'elles : un DNS qui change de réponse ne contourne rien. Aucune redirection n'est suivie.
13. **Dans la passerelle, le refus est la règle.** LiteLLM ne reçoit jamais la vraie adresse d'un service, mais une adresse **scellée**, sous un domaine réservé qui n'existe pas (`.invalid`, RFC 6761). Seule la garde (`infra/passerelle/garde_sortie.py`, extension officielle `async_pre_call_deployment_hook`) sait la lire, et ne le fait que pour la conversation, avec un client qui applique la règle 12. Toute autre route, toute bibliothèque interne, toute version future de LiteLLM et une passerelle lancée sans la garde ne trouvent personne à joindre. Un essai le vérifie sur **toutes les routes** que l'image déclare, avec un témoin non scellé.
14. **Sans la garde, le service s'arrête.** Cadence vérifie qu'elle est chargée avant de poser un service, avant d'ouvrir la clé d'une passe et avant une réponse de l'assistant. Si elle manque, la synchronisation ôte les modèles déjà posés et l'écran dit quoi faire.
15. **Une clé n'ouvre que ce que l'agent emploie.** Clé de passe : conversation et description du modèle, plus `/responses` pour les modèles qu'OpenHands appelle ainsi (relevé sur OpenHands 1.16.0). Clé de l'assistant : conversation seule. Les clés émises avant cette règle sont restreintes au premier passage de la synchronisation, qui part au démarrage du worker, accès par fichier compris.
16. **L'adresse d'un service ne change pas.** Une autre adresse est un autre service : une clé n'est jamais envoyée ailleurs que là où le porteur l'a donnée.
17. **Demandes d'une clé de passe durcies** (lot 5 de la recette sur le poste). Pour une clé de passe ou de l'assistant, quel que soit l'accès, la garde n'accepte que les champs qu'OpenHands et l'assistant emploient (`async_pre_call_hook`, point d'extension officiel) ; le reste est refusé. L'accès choisi est relu juste avant l'envoi (`async_pre_call_deployment_hook`). Liste relevée dans le code d'OpenHands 1.16.0 et sur ses demandes réelles : une nouvelle version d'OpenHands peut demander de l'étendre, et l'essai `test_demandes_passerelle.py` le montre.
18. **Outils déclarés pour un service ajouté par son adresse** (`allowed_openai_params`). LiteLLM croit reconnaître un modèle d'OpenAI dès que son nom contient « gpt-5 » et refusait alors le choix d'outil d'OpenHands.

## Code maison justifié

| Mécanisme | Briques regardées | Pourquoi |
| --- | --- | --- |
| Client à adresses publiques (`passerelle/sortie_sure.py`) | `httpx-secure`, `drawbridge`, `safehttpx`, `advocate` ; option de LiteLLM | Aucune ne convient à la fois à `httpx` asynchrone, à la vérification à la connexion et à l'image de LiteLLM, où l'on n'installe rien. Le code se limite au point d'extension de `httpcore` et à `ipaddress`. |
| Lecture du taux de la BCE (30 lignes) | bibliothèques de change | Une lecture HTTP et `csv` suffisent, sans clé ni dépendance. |

## Données

Migration additive : `acces.service_revision`, `service_faite`, `service_erreur`, `retrait_le` ; tables `tarif_modele` et `service_compatible`, avec `organisation_id`.

## Écarté

- **Filtrer le réseau du conteneur** (pare-feu dans un conteneur voisin) : couvre tout, mais demande des droits d'administration réseau et un fonctionnement identique sous Linux, WSL et Docker Desktop, non vérifiable ici. L'adresse scellée obtient le refus par défaut sans droit supplémentaire.
- **Modifier LiteLLM** : une copie à entretenir à chaque version.
- **L'API de Cadence règle elle-même la passerelle** : une passerelle arrêtée ferait perdre le réglage. Temporal le rejoue.
- **Rendre à LiteLLM le soin de garder la clé seul** : sa base perdue, il faudrait ressaisir les clés.
- **Bloquer les adresses internes par le seul contrôle du nom** : le DNS peut répondre autre chose à l'appel.
- **Prix de LiteLLM** : en dollars, sans date ni accord du porteur.

## Relevé à la source le 2026-12-28

Adresses des pages : dans le registre. OpenRouter ajoute 5,5 % à l'achat de crédits (au moins 0,80 $) ; l'écran le dit, Cadence ne l'ajoute pas au coût. DeepSeek : prix des heures pleines retenus.

## Non vérifié

- **Kimi** : lieu de traitement non trouvé, affiché « inconnu ». Prix lus sur la page d'accueil de sa plateforme, les tableaux de sa page de tarifs étant vides pour un lecteur automatique.
- **DeepSeek** : l'ordre des colonnes de prix a été déduit de la page. À comparer à la page avant de confirmer.
- **OpenAI** : appel d'outils vérifié pour `gpt-6.3-astra` et `gpt-6.2-sol` seulement ; l'écran le dit pour les autres. `gpt-6-luna` n'appelle des outils que sans raisonnement : il n'est pas proposé. Le traitement « dans le monde entier par défaut » est déduit de l'option d'hébergement régional.
- **BCE** : conditions de réutilisation des taux non lues.
- Aucun vrai fournisseur n'a été appelé avec une vraie clé : les essais emploient une vraie LiteLLM et de faux fournisseurs sous leurs noms officiels.
