# Interface de Cadence — principes et système de design

Objectif : une interface **professionnelle, intuitive et moderne**, qu'on comprend en dix secondes et qui dit d'abord **ce qui attend le porteur**. Ce fichier s'impose à toutes les sessions qui touchent `web/`.

## Pile

| Besoin | Choix | Note |
| --- | --- | --- |
| Application | React + TypeScript strict + Vite | Application monopage servie par Caddy |
| Styles | Tailwind CSS, jetons de design en variables CSS | Thèmes clair et sombre, préférence système par défaut |
| Composants | shadcn/ui (primitives Radix, accessibles) | Copiés dans `web/src/composants/ui`, personnalisés aux jetons |
| Icônes | lucide-react | Taille et trait uniformes |
| Données | TanStack Query + client TypeScript généré depuis l'OpenAPI | Mises à jour en direct par SSE |
| Navigation | TanStack Router (routes typées) | |
| Graphe du plan | React Flow (`@xyflow/react`) avec placement automatique (elkjs ou dagre) | |
| Graphiques | Recharts | Coûts et indicateurs |
| Dates et nombres | `Intl` en `fr-FR`, fuseau Europe/Paris | Chiffres tabulaires |
| Tests | Vitest + Testing Library, Playwright (parcours, captures clair et sombre), axe-core (accessibilité) | |

Les versions sont vérifiées et figées par la session 10 (ADR).

## Principes

1. **Ce qui m'attend d'abord.** Chaque écran commence par les escalades ouvertes qui le concernent. Un badge sur « Escalades » dans la navigation donne le nombre en attente.
2. **Un état, une couleur, partout.** Les neuf états de session ont une couleur, une icône et un libellé fixes (tableau ci-dessous), identiques dans le graphe, les listes, les fiches et les notifications.
3. **Une action principale par écran**, visible sans défiler. Les actions destructives (abandonner, arrêt d'urgence) demandent une confirmation qui nomme la conséquence.
4. **Divulgation progressive** : résumé d'abord, détail au clic (panneau latéral plutôt que nouvelle page quand c'est possible).
5. **Temps réel calme** : les mises à jour SSE s'animent discrètement (transition de 150 à 200 ms), sans décalage de mise en page ni saut de défilement.
6. **États vides, de chargement et d'erreur dessinés** : squelettes de chargement, message vide qui dit quoi faire, erreur qui dit quoi réessayer.
7. **Clavier d'abord** : palette de commandes (Ctrl/⌘ K) pour naviguer et agir ; raccourcis listés par `?`.
8. **Français clair** : pas de jargon interne à l'écran (on écrit « Recette refusée : 2 défauts bloquants », pas `verdict=REFUSEE`). Montants en euros avec unité, durées lisibles (« 1 h 12 »), dates relatives avec date exacte au survol.
9. **Accessibilité AA** : contraste vérifié, focus visible, navigation au clavier complète, aucune information portée par la couleur seule (icône + libellé).
10. **Réactif** : utilisable de 360 px (répondre à une escalade depuis un téléphone) à 1920 px.

## Codes des états de session

| État | Libellé affiché | Couleur (jeton) | Icône lucide |
| --- | --- | --- | --- |
| `PLANIFIEE` | Planifiée | `etat-neutre` (gris) | `circle-dashed` |
| `PRETE` | Prête | `etat-info` (bleu) | `circle-play` |
| `EN_DEVELOPPEMENT` | En développement | `etat-actif` (indigo, pulsation lente) | `loader-circle` |
| `EN_RECETTE` | En recette | `etat-recette` (violet) | `clipboard-check` |
| `A_CORRIGER` | À corriger | `etat-alerte` (orange) | `wrench` |
| `A_FUSIONNER` | À fusionner | `etat-info-cyan` (cyan, distinct du bleu de « Prête » ; décision H05 n° 1) | `git-merge` |
| `BLOQUEE` | Bloquée — vous êtes attendu | `etat-critique` (rouge) | `hand` |
| `FUSIONNEE` | Fusionnée | `etat-succes` (vert) | `circle-check` |
| `ABANDONNEE` | Abandonnée | `etat-neutre` barré | `circle-slash` |

Libellés abrégés (« En dév. ») admis dans les légendes et le graphe ; libellé complet dans les en-têtes et infobulles (décision H05 n° 2). La légende du plan liste toujours les neuf états, pour qu'une mise à jour en direct ne décale pas le graphe.

## Situations d'un projet

Une seule source : `situationProjet` (`web/src/lib/livraison.ts`). Un plan exécuté n'est jamais dit « En cours ».

| Situation | Libellé affiché |
| --- | --- |
| Arrêt d'urgence | Arrêté |
| Pause | En pause |
| Projet archivé | Archivé |
| Sessions à mener | En cours |
| Sessions à mener, rien ne peut avancer | En attente |
| Plan exécuté, livraison pas commencée | Plan exécuté |
| Recette finale | En vérification finale |
| Recette finale sans résultat, réponse attendue | Vérification finale interrompue |
| Recette finale refusée, réponse attendue | Défauts trouvés, à vous de choisir |
| Nom de version attendu | Livré, version à choisir |
| Essais du porteur | Livré, à vous d'essayer |
| Retours envoyés | Itération en préparation |
| Livraison validée | Clôturé |

Pause et arrêt restent affichés en priorité, sauf pour un projet clôturé ou archivé.

Quand rien ne peut avancer, la Vue d'ensemble nomme la session, la raison, l'heure de reprise et **une** action ; « prochaines passes » ne s'affiche pas (RP-24).

## Textes d'agents et notifications

- Tout texte écrit par un agent ou un porteur passe par `TexteAgent` : le code entre accents graves est mis en forme, rien d'autre n'est interprété.
- Une notification se dit au passé quand l'envoi est constaté, au futur avec sa date quand il est prévu. Un échec ou un canal absent s'affiche en alerte. Jamais de promesse sans canal prêt.

## Structure des écrans

- **Barre latérale** repliable : Vue d'ensemble, Plan, Sessions, Livraison, Escalades (badge), Agents et modèles, Coûts, Journal, Réglages. Sélecteur de projet en tête.
- **Barre supérieure** : fil d'Ariane, état global du projet (tableau ci-dessous), interrupteur de pause quand il y a quelque chose à lancer, palette de commandes, notifications, compte.
- **Vue d'ensemble** : escalades en attente ; avancement (sessions fusionnées / total, barre segmentée par état) ; passes en cours avec agent, modèle, durée et coût en direct ; une jauge par accès (la plus proche de son arrêt), puis les euros s'ils servent ; activité récente.
- **Plan** : graphe des sessions (couleurs d'état, chemin critique surligné, jalons humains en losanges), filtrable ; jalons à lever en cartes, avec confirmation ; clic → fiche en panneau latéral.
- **Fiche de session** : en-tête (état, PR, complexité, modèle choisi et pourquoi) ; frise des passes (agent, modèle, durée, coût, verdict) ; défauts de recette ; liens vers fichiers de session, rapports, PR ; actions (relancer, changer de modèle, abandonner).
- **Escalade** : contexte en trois lignes, options en cartes avec conséquences, recommandation mise en avant, champ de réponse libre, échéance.
- **Livraison** (session 29, ADR 0022) : quatre étapes en tête (une étape qui n'a pas eu lieu est dite telle, jamais « faite ») ; une carte dit ce qui se passe et porte la seule action principale ; onglets Guide de test (un résultat par point), Retours et Rapport. Poser un tag, envoyer des retours et valider restent des décisions du porteur.
- **Coûts** (session 30) : consommation par accès d'abord (unité, consommé, seuil d'arrêt, limite, remise à zéro, détail par modèle), puis les euros seulement si une clé d'API sert. Chaque chiffre porte sa source : « Mesuré », « Publié », « Estimé » ou « Non mesuré » ; un inconnu n'est jamais affiché 0. Un accès arrêté dit son heure de reprise.
- **Agents et modèles** (session 32, ADR 0028) : « Nouveautés des fournisseurs » en tête, les modèles utilisés et menacés d'abord, puis l'état de chaque liste. Ajouter ouvre une confirmation : accès, niveau 1, prix (« inconnu » s'il manque), coût de l'évaluation, étape restante. Une panne de lecture dit que rien n'a changé. Chaque carte dit la complexité confiée et pourquoi un modèle ne sera pas choisi. Sous chaque liste, un lien mène aux modèles déjà publiés de l'accès (session 35).
- **Dialogue avec Cadence** (session 33, ADR 0027) : bulle en bas à droite, une réserve de place en bas de page pour qu'elle ne couvre rien ; icône seule pendant le défilement sur téléphone. Panneau de 26 rem sur ordinateur, non modal : l'écran reste utilisable à côté, à la souris comme au clavier (Tab en sort, Échap ferme). Plein écran et modal sur téléphone. Sous un texte rédigé par une IA : « Cette réponse n'a rien changé dans le projet, quoi qu'elle en dise. » Chaque réponse finit par ses sources et sa provenance (« Calculé par Cadence, sans IA », « Rédigé par une IA, d'après vos données », « Règle fixe de Cadence »). Une action montre avant, après et effet, puis « Confirmer » et « Annuler ». « C'est enregistré » d'abord ; « a repris » seulement une fois constaté. Texte libre indisponible : la raison remplace le champ, les questions fréquentes restent.
- **Démarrer un projet** (session 38, ADR 0033) : à la création, les accès déjà enregistrés se cochent un à un, aucun d'office ; leur origine est écrite, leur valeur jamais. « Utiliser la dernière version de main » montre le commit, son message et sa date avant toute déclaration ; la saisie d'un commit reste un repli. Une CI absente ou muette donne un avertissement près du bouton de lancement, jamais un blocage.
- **Suivi technique** (session 40, ADR 0034) : entrée secondaire en bas de la barre, avec l'icône de nouvel onglet ; bouton contour sur la vue d'ensemble, discret sur la fiche de session, jamais à la place de l'action principale. Absent pour un relecteur et sur une installation sans cette interface
- **Serveur** (session 41, ADR 0035) : entrée secondaire en bas de la barre, pour les administrateurs. En tête, une seule bande dit ce qui se passe (en cours, arrêt prévu, coupure, résultat) ; les actions sont coupées tant qu'une autre tourne. Chaque action dit son effet avant d'être demandée ; celles qui changent la version ou donnent un droit redemandent le code à 6 chiffres. Pendant l'arrêt court, la dernière lecture reste affichée et datée. Ce qui ne se fait pas dans le navigateur est dit, avec sa commande. Maquettes : `?serveur=en-cours`, `arret`, `coupee`, `echec`, `a-jour`, `poste`
- **Réglages** : budgets et seuils, plafond de l'assistant, accès (noms des clés et abonnements, jamais les valeurs), limites de chaque accès (valeurs proposées, options avancées repliées), modèles de chaque accès sans ressaisir la clé, test volontaire d'un abonnement ou d'un modèle, modèles exclus ou imposés, notifications par catégorie, parallélisme, arrêt d'urgence. Un modèle tient en une ligne, ses autres noms en petit, seulement s'ils sont déclarés par le fournisseur (session 35, ADR 0031). Le choix de l'assistant montre niveau, prix d'une question et accès ; un modèle qui ne peut pas répondre dit pourquoi. Une clé et un abonnement disent leur état avec les mêmes mots. Une clé partagée nomme les autres projets sur sa ligne, et dans chaque confirmation qui les touche (remplacer, révoquer) ; « Retirer de ce projet » dit que rien ne change pour eux (session 38). Bibliothèques externes : PyPI et npm au choix, avec le risque de npm en une phrase.

## Validation

La session 10 livre un **catalogue** (`/catalogue`, accessible en développement) et des **maquettes interactives** de tous les écrans avec des données fictives. Le porteur les valide (jalon `H05`) avant que les écrans soient branchés sur l'API. Toute PR d'interface joint des captures clair et sombre, et la CI exécute les tests axe-core sur chaque écran.
