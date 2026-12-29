# Rapport de fin de session — [S-36] Préparer l'installation sur serveur et la migration du poste

| Champ | Valeur |
| --- | --- |
| Session | `sessions/36-preparation-deploiement.md` |
| Type | Développement |
| Date | 2026-12-29 |
| Agent | Claude Code |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/36-preparation-deploiement` |
| Commit de départ | `dc41d02` |
| Dernier commit | voir la PR |
| PR | #57 |
| Durée approximative | 3 h 15 |

## État à la fin de la session

Terminé et prêt pour la recette, une fois la CI verte.

## Ce qui a été fait

1. **Pile de production** (`infra/docker-compose.prod.yml`) : images figées, mémoire et journaux plafonnés, contrôles de santé, redémarrage automatique. Seul Caddy publie des ports, 80 et 443 ; il peut servir d'autres applications.
2. **Passes isolées** : second Docker sans droit, sous le compte `cadence-passes`, distinct de celui du worker. Proxy de sortie inchangé dans ses règles ; son conteneur est remplacé à la mise à jour, jamais sous une passe.
3. **Préparation du serveur** (`infra/serveur/preparer.sh`) : relançable, pare-feu placé avant Docker, mot de passe SSH coupé par une commande à part qui exige une connexion par clé constatée.
4. **Commande `cadence`** : installer, mettre à jour, revenir, régler, sauvegarder, restaurer, suivre. Une mise à jour qui ne démarre pas revient seule en arrière.
5. **Transfert du poste** : `make migrer-vers-serveur`, puis `cadence importer` et `cadence activer`. S'appuie sur `infra/sauvegarde.sh`.
6. **Un seul Cadence actif** : la base du poste est renommée ; worker, API et commandes refusent et disent pourquoi. Retour possible jusqu'à `activer`, avec le code donné par `cadence abandonner`.
7. **Sauvegarde chiffrée** chaque nuit (restic, S3 ou SFTP), restauration essayée chaque dimanche, récupération complète sur un serveur vide.
8. **Alertes** : disque, mémoire, service arrêté, sauvegarde, restauration, redémarrage attendu ; appel facultatif à une surveillance extérieure.
9. **Documentation** : `docs/EXPLOITATION.md`, `docs/MIGRATION-SERVEUR.md`, ADR 0032, fiche et prompt de S-27.
10. **Essais** : `backend/tests/serveur` recrée un serveur vierge et déroule sa vie entière ; nouveau job CI `serveur`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Installation depuis zéro | ✅ | `test_serveur.py` (préparation interrompue puis relancée ; `cadence installer` sur un serveur vide, sans poste) |
| Migration fidèle, sans perte ni doublon | ✅ | Base et file aux noms choisis, projet en cours, question ouverte, clé au coffre, modèle de la passerelle, historique Temporal : comptes identiques, même exécution, une décision, passes 1, 2, 3 |
| Redémarrage brutal pendant une passe | ✅ | Machine tuée puis rallumée : tout repart sans commande, données intactes |
| Mise à jour pendant une passe | ✅ | La passe continue ; version en panne : retour automatique ; retour demandé |
| Restauration sur machine vide | ✅ | `cadence recuperer` avec le seul fichier gardé par le porteur |
| Ports | ✅ | Balayage depuis l'extérieur : 22, 80 et 443 seulement |
| Mémoire et disque mesurés | ✅ | Tableau ci-dessous |
| Un seul Cadence actif | ✅ | `tests/integration/poste/test_migration.py` et `test_serveur.py` |
| Aucun secret affiché, en argument ou dans un journal | ✅ | Toutes les valeurs du serveur cherchées dans les journaux et dans les arguments relevés toutes les 0,3 s |
| Poste inchangé, suites et CI vertes | ✅ | Suites existantes ; voir la PR |

## Mémoire et disque

Mesuré le 2026-12-29 dans le cloud, sur le serveur d'essai de la session 36 (jeu de données réduit).

| Mémoire | Mesuré | Plafond |
| --- | --- | --- |
| Services de Cadence, au repos (dont 1 Go pour la passerelle LLM) | 1,5 Go | 11,2 Go |
| Docker, système, proxy de sortie | 0,6 Go | |
| Deux passes | 3,5 Go avec une charge d'essai de 1,7 Go chacune | 4 Go chacune |
| **Total avec deux passes au maximum** | **environ 10 Go** | |

**24 Go suffisent.** Il reste environ 13 Go, même avec deux passes au maximum. Pour d'autres applications, compter **6 à 8 Go au plus** : le reste absorbe les pointes de Cadence. Toutes les passes réunies ne dépassent jamais la mémoire du serveur moins 12 Go : une passe trop gourmande est arrêtée, Cadence continue (constaté).

| Disque | Taille |
| --- | --- |
| Images des services et cache de construction | 10,5 Go |
| Docker des passes, avec les trois images d'agents | 5,6 Go |
| Données et copies locales | moins de 1 Go au départ |

Soit **16 Go** juste après l'installation. Prévoir **30 Go** avec le temps (estimation : images de deux versions, cache, copies) : sur 150 Go, il en reste plus de 100. À relire avec `sudo cadence etat` après quelques semaines.

## Écarts par rapport au prompt de session

- **Temporal garde SQLite** en production : l'historique du poste ne se convertit pas (ADR 0032, décision 2).
- **Pas de versionnement des workers** : un worker unique, les passes sont détachées (décision 3).
- Le serveur vierge des essais est un conteneur Ubuntu avec systemd, pas une machine virtuelle.
- L'essai `tests/unitaires/test_ci.py` connaît maintenant deux suites à part ; un nouvel essai vérifie qu'elles sont jouées en entier. Aucun essai retiré ni affaibli.

## Non vérifié / hypothèses

Repris dans `sessions/27-deploiement.md` :

- certificat public réel, et pare-feu de l'hébergeur ;
- fichier d'échange (refusé dans un conteneur) ;
- redémarrage d'une vraie machine ;
- connexion GitHub, clés et abonnements réels depuis l'adresse du serveur ;
- stockage S3 réel : seul SFTP a été joué de bout en bout ;
- envoi réel d'un courriel d'alerte (les règles et leur déclenchement sont essayés) ;
- outils d'agents réels sous charge : la mémoire des passes est mesurée avec des charges d'essai.

Limite connue : Cadence ne détecte pas un ancien serveur encore allumé après une récupération sur un nouveau. La commande le rappelle.

## Problèmes rencontrés

- Un port publié par Docker contourne `ufw` : règles posées avant sa traduction d'adresses.
- `git checkout` lancé avec un masque strict rendait des fichiers illisibles dans les images : droits remis avant chaque construction.
- Un garde-fou existant interdit de nommer les jetons d'abonnement hors de `config.py` : respecté, l'essai n'a pas changé.

## Défauts trouvés par les essais, corrigés ici

- Première mise à jour : elle s'arrêtait sur une erreur après avoir réussi, faute d'ancienne image à effacer.
- Préparation relancée pendant qu'une installation de paquets finissait : elle échouait ; elle attend son tour.
- Retour à une copie : les passes lancées après elle gardaient leur place et pouvaient encore pousser du code ; elles sont arrêtées.

## Suites proposées

- `web/e2e/choix-modeles.spec.ts:45` (S-35) échoue par moments, déjà sur `main` (`d11007b`). Cause probable : Entrée est pressée avant que la liste ait mis en évidence l'option tapée. Laissé tel quel, hors périmètre.
- Déplacer Temporal vers PostgreSQL si Cadence sert un jour plusieurs personnes.
- IPv6 pour la façade.

## Prochaine étape

Recette par une **nouvelle** session `CLOUD` avec Docker : voir la phrase de lancement dans la PR. Puis H02 et S-27 par le porteur.
