# Correction transverse — pilotage de longue durée et pannes de Temporal

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse) |
| Dépend de | Correction « recette sur le poste, lot 1 » (#45), fusionnée. **S-31 est en cours : c'est voulu**, décision du porteur du 2026-12-24 |
| Environnement | `CLOUD` (Docker requis ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-pilotage-longue-duree` |
| Recette | `sessions/correction-pilotage-longue-duree.recette.md` |

## Objectif

Corriger sans attendre le lot 2 les deux défauts majeurs qui rendent le pilotage peu sûr dans la durée : RP-21 (projet arrêté de force par Temporal après une dizaine de jours) et RP-22 (pause ou arrêt d'urgence perdu pendant une panne de Temporal). Tous deux doivent être réglés avant S-27. RL-8 suit, car il touche le même message.

## Entrées

- `sessions/correction-recette-poste.md` : RP-21, RP-22, RL-8.
- `rapports/correction-recette-poste-lot1.recette.md`, passe 2 : mesures, tableau des actions pendant une panne, R1 à R3.
- `spec/SPECIFICATION.md`, `docs/ARCHITECTURE.md`, ADR 0008 et ADR sur l'ordonnancement.
- `backend/src/cadence/pilotage/projet.py` ; les `continue_as_new` déjà en place dans `planification.py`, `cloture.py` et `github.py`.
- Documentation officielle de Temporal et du SDK Python, à lire avant de concevoir : limites d'historique, `is_continue_as_new_suggested`, sort des workflows enfants et de leur politique de fermeture lors d'un `continue_as_new`, signaux reçus pendant la bascule, versions de workflow.

## Livrables (par priorité)

1. **RP-21, historique borné.** `ProjetWorkflow` se renouvelle par `continue_as_new` bien avant la limite, sans rien perdre ni relancer :
   - sessions en cours, escalades, récapitulatif et autres workflows liés continuent ; aucune passe relancée, aucun courriel en double, aucune fusion rejouée ; leurs résultats arrivent bien au nouveau pilotage ;
   - signaux reçus juste avant et pendant la bascule pris en compte ;
   - pause, arrêt d'urgence, budgets acceptés, attentes et modifications de plan conservés ;
   - identifiant du workflow inchangé, pour que l'API et les autres workflows le retrouvent ;
   - **un projet déjà en cours avec l'ancien code est rattrapé** après la mise à jour, y compris si son historique est déjà long.
   - Vérifie les autres workflows qui peuvent durer (session en attente d'une réponse, escalade, récapitulatif, essai de livraison) : mesure leur croissance ; corrige ou justifie, chiffres à l'appui.
   - Réduis la croissance inutile si c'est simple (par exemple une activité de moins par tour de garde).
2. **RP-22, la base fait foi.** Pause, reprise, arrêt d'urgence et réglages demandés pendant une panne de Temporal s'appliquent dès son retour, sans action du porteur, comme les jalons depuis #45.
   - Au retour de Temporal, **aucune passe ni fusion ne part avant que l'arrêt demandé soit relu**. Si un délai est inévitable, mesure-le et dis-le.
   - L'API ne répond plus 500 : la demande est enregistrée, l'écran dit que le moteur ne répond pas et ce qui se passera.
   - L'arrêt d'urgence reste prioritaire et ne se lève jamais seul.
   - Cherche les autres actions qui écrivent en base puis envoient un signal (réponse à une escalade, plan, livraison, budgets) : même règle, ou justification.
3. **RL-8** : le message de levée d'un jalon dit la vérité quand le projet est en pause.
4. **RL-7 et RL-9, ajoutés le 2026-12-25** : CI de `main` bloquée (exécution 51684087538), sans doute dans `test_essai_livraison.py`, et courriel récapitulatif parfois en double dans ce même fichier. Trouver la cause, dire si elle touche le produit ou seulement le test, la corriger ; ajouter un délai au job et un délai par test, pour qu'un blocage échoue en nommant le test. Aucun test ignoré ni relancé en boucle.
5. Documentation : ADR sur le renouvellement du pilotage, architecture, exploitation (ce que voit le porteur, rien à surveiller à la main), procédure de mise à jour du poste.

## Contraintes

- **Ne réinvente rien** : `continue_as_new`, signaux, `patched` et politiques d'enfants sont ceux de Temporal. Pas de moteur, de file ni de journal maison.
- Reproduis chaque défaut avant de le corriger. Pour RP-21, un serveur Temporal réel dont la limite d'historique est abaissée ; pour RP-22, Temporal réellement arrêté.
- Rejeu des historiques de `main` et reprise réelle ancien → nouveau worker obligatoires.
- Aucun test désactivé, ignoré ou affaibli. Ajoute un test qui fait passer un projet complet par plusieurs renouvellements.
- La CI ne doit pas s'allonger de plus de deux minutes.
- Le poste du porteur n'est pas mis à jour par cette session.

## Hors périmètre

Le reste du lot 2 (`sessions/correction-recette-poste.md`), S-27 et S-28.
