# Correction transverse — défauts d'interface du pilote réel (S-26)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse, avant la passe 4 de S-26) |
| Dépend de | correction adaptateur-api (fusionnée, #34) ; aucun jalon |
| Environnement | `CLOUD` (Docker requis pour les tests d'intégration et de bout en bout ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-interface-pilote` |
| Recette | `sessions/correction-interface-pilote.recette.md` |
| Session parallèle | `sessions/correction-pilote-reel.md` (pilotage et API) |

## Objectif

Le porteur mène un projet de bout en bout **depuis l'interface web**, sans appel d'API à la main : connexion avec second facteur sans piège, création du projet, déclaration de la spécification, suivi de la planification et des passes (agent, modèle, accès).

## Entrées

- `rapports/26-pilote-reel.md` sur la branche `session/26-pilote-reel` (PR #33) : tableau « Interface web » du récapitulatif des défauts, et détail des passes 2 et 3. Le rapport fait foi.
- `docs/DESIGN.md` (ou équivalent : charte et composants existants), `web/README.md`, routes existantes de l'API.

## Livrables

1. **I7** : création d'un projet depuis l'interface (nom, dépôt, budgets, parallélisme, langue), par la route existante `POST /projets`.
2. **I9** : déclaration de la spécification depuis l'interface, par la route existante.
3. **I8** : sans projet, menus et écrans qui l'expliquent et mènent à la création ; écrans d'organisation (Agents et modèles, Réglages) consultables.
4. **I10** : adaptateur, modèle et accès d'une passe affichés (Sessions, Journal, Agents) ; événement `modele.choisi` lisible ; libellés des adaptateurs réels (`claude_code`, `vibe`, etc.). Si un champ manque dans l'API, l'ajouter **uniquement en lecture** et le signaler (la session parallèle touche aussi l'API : changements minimaux pour limiter les conflits).
5. **Second facteur** : I1 QR code (bibliothèque reconnue, pas d'encodeur maison) ; I5 secret affiché sans confusion O/0 (police et regroupement) ; I3 compte à rebours et bouton « Recommencer » ; I4 nombre d'essais restants et aide ; I6 secret obsolète après révocation ; I2 message exact pour un état OAuth incohérent.
6. Tests (unitaires et Playwright) pour chaque défaut, captures des écrans modifiés aux tailles habituelles du projet, accessibilité vérifiée comme dans les sessions d'interface précédentes.
7. Rapport `rapports/correction-interface-pilote.md` : pour chaque défaut, corrigé (avec test) ou reporté (avec raison).

## Hors périmètre

- Pilotage, adaptateurs et racine `/api` (P2-8) : session parallèle `correction-pilote-reel`.
- Exigences sur les quotas : session d'évolution distincte.

## Règles

Interfaces professionnelles, intuitives et modernes, dans la charte existante. « Ne pas réinventer » : composants et bibliothèques déjà en place. Aucun test désactivé, ignoré ni affaibli.
