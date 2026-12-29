# Session 36 — Préparer l'installation sur serveur et la migration du poste

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 25, 26, 35, lot 5 des corrections de la recette sur le poste |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/36-preparation-deploiement` |
| Recette | `sessions/36-preparation-deploiement.recette.md` |

## Objectif

Tout ce qui permet d'installer Cadence sur un serveur neuf et d'y transférer le poste du porteur est écrit, essayé dans le cloud et prêt à dérouler. S-27 n'aura plus qu'à l'exécuter sur le vrai serveur.

## Cible

> **Modifiée le 2026-12-29 par décision du porteur** : le serveur sera d'abord plus petit et partagé. Il décidera de l'agrandir ou non d'après des mesures réelles de Cadence.

Serveur loué, Ubuntu LTS, 6 cœurs partagés, 12 Go de mémoire, 200 Go de disque SSD (ou 100 Go NVMe). Il héberge **aussi** les applications existantes du porteur, migrées en premier. Conséquences :

- une seule passe à la fois par défaut ; une passe attend si la mémoire libre ne suffit pas ;
- cohabitation dès le premier jour : reverse proxy déjà en place, ports réglables et conflits nommés, réseaux, volumes et mémoire séparés ; Cadence ne fait jamais tomber les autres applications, une passe ne les voit pas ;
- la préparation d'un serveur déjà réglé constate et complète, sans rien défaire ni redémarrer ;
- mesures au repos, avec une et deux passes, et une commande qui les refait plusieurs jours sur le vrai serveur ;
- `docs/MIGRATION-SERVEUR.md` (livrable 9) est prioritaire : cette migration passe avant l'installation de Cadence.

Un serveur vierge, dont Cadence tient elle-même 80 et 443, reste pris en charge.

## Livrables (par priorité)

1. **Pile de production** : `infra/docker-compose.prod.yml` avec images figées, redémarrage automatique, limites de mémoire, journaux plafonnés, contrôles de santé. Seuls 80 et 443 sont publiés, par un reverse proxy HTTPS. PostgreSQL, Temporal et son interface, la passerelle et Prometheus ne sont jamais joignables d'Internet. Le reverse proxy peut servir plus tard d'autres applications du serveur, ajoutées une à une.
2. **Passes isolées** : Docker rootless sous un compte dédié, sans accès au socket principal, aux secrets ni aux réseaux de production ; proxy de sortie inchangé.
3. **Préparation du serveur** : script relançable sans dommage (compte non root, SSH par clé, pare-feu, mises à jour de sécurité, Docker, espace d'échange). Il ne coupe jamais l'accès par mot de passe avant d'avoir vérifié qu'une connexion par clé fonctionne, et rappelle de garder une session ouverte. Tenir compte du contournement du pare-feu par les ports publiés de Docker.
4. **Installation et mise à jour** en une commande chacune, contrôles préalables en langage clair, retour en arrière documenté. Les workers en cours finissent leur travail.
5. **Migration du poste vers le serveur** : partir de `make sauvegarder` et `make restaurer`, sans second mécanisme. Couvre PostgreSQL, Temporal, passerelle, fichier d'environnement transféré par `scp` sans être affiché, clé du coffre identique, nouvelle adresse et retour OAuth, abonnements à reconnecter, images à reconstruire, webhooks s'il y en a.
6. **Un seul Cadence actif** : une protection empêche le poste et le serveur de piloter le même projet, même si le porteur relance le poste par erreur. Le retour vers le poste reste possible tant que le serveur n'a rien fait, et la limite est dite clairement.
7. **Sauvegarde quotidienne chiffrée hors du serveur**, rétention, alerte en cas d'échec, restauration essayée. Destination au choix du porteur (stockage compatible S3 ou autre serveur par SSH) ; la clé de déchiffrement n'est pas gardée seulement sur le serveur.
8. **Exploitation** : `docs/EXPLOITATION.md` (démarrer, arrêter, mettre à jour, restaurer, renouveler les secrets, disque plein, serveur redémarré) et alertes utiles : disque, mémoire, sauvegarde, service arrêté.
9. **Applications d'un ancien serveur** : `docs/MIGRATION-SERVEUR.md`, méthode générique pour inventorier en lecture seule, copier, essayer, basculer le DNS et garder l'ancien serveur jusqu'à validation. Aucun détail d'un serveur réel.
10. **Prompt de S-27** prêt à coller sur le serveur, avec les étapes réservées au porteur, et mise à jour de `sessions/27-deploiement.md`.
11. Rapport `rapports/36-preparation-deploiement.md`.

## Essais exigés

- Installation depuis zéro, et migration d'un jeu de données fidèle au poste (base au nom différent du défaut, projet en cours, escalade ouverte, clé chiffrée, historique Temporal) : le projet reprend sans perte ni doublon.
- Redémarrage brutal pendant une passe ; mise à jour pendant une passe ; restauration sur une machine vide.
- Balayage des ports de la pile : seuls ceux du reverse proxy répondent.
- Mémoire et disque mesurés au repos et avec deux passes. Dire si 24 Go suffisent, chiffres à l'appui, et combien il reste pour d'autres applications.

Ce que le cloud ne permet pas d'essayer (rootless réel, TLS public, redémarrage d'un vrai serveur) est listé `non vérifié` et devient une vérification de S-27.

## Contraintes

- Dépôt public : aucune adresse IP, aucun nom de domaine, aucun détail d'un serveur du porteur. Exemples en `example.org`.
- Aucune valeur de secret affichée, passée en argument de commande ou écrite dans un journal.
- Outils éprouvés et maintenus plutôt que mécanismes maison ; versions vérifiées à la source.
- Le poste local continue de fonctionner comme avant.
- Aucun test désactivé, ignoré, supprimé ni affaibli.

## Hors périmètre

Toute action sur un vrai serveur (S-27), achat, DNS, haute disponibilité, Kubernetes.
