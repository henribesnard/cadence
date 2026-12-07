# Rapport de fin de session — [S-10] Système de design et maquettes interactives (recette)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/10-design-maquettes.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte de celle du développement) |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/10-design-maquettes` |
| Commit de départ | `295aa56` (main après ouverture de la passe de recette) |
| Dernier commit | commit du présent rapport ; commit recetté `00424d6` (dernier commit de code `bab6336`) |
| PR | #5 |
| Durée approximative | 2 h 45 (dont une interruption de l'environnement) |

## État à la fin de la session

Recette **VALIDÉE AVEC RÉSERVES** : tous les critères bloquants passent ; les réserves sont mineures (finitions visuelles et textes) et deviennent des suites proposées ou des points à trancher au jalon H05. **Fusion bloquée** par un conflit avec `main` (`ci.yml`, `docs/DEVELOPPEMENT.md`) apparu après la fusion de S-02 : passe de mise à jour nécessaire. **La validation des maquettes par le porteur (H05) reste à faire : la session 11 n'attend plus qu'elle.**

# Recette n° 1

| Champ | Valeur |
| --- | --- |
| PR | #5 |
| Commit recetté | `00424d6` |
| Date | 2026-12-07 |
| Environnement | `CLOUD` |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

## Commandes rejouées

```bash
# Clone propre de la branche (00424d6), Node 22.23.5, pnpm 12.26.0 via Corepack
cd web
corepack enable
pnpm install --frozen-lockfile        # OK
pnpm lint                             # code 0 (ESLint --max-warnings 0, Prettier : tous les fichiers conformes)
pnpm typecheck                        # code 0
pnpm test                             # 6 fichiers, 64 tests, 0 échec
pnpm build                            # code 0 (avertissement « module level directive » de dépendances, sans effet)
PW_CHROMIUM_PATH=<Chromium préinstallé> pnpm test:e2e --trace off
                                      # 59 tests, 0 échec ; 48 captures produites dans web/captures/

# Essais propres à la recette (script Playwright écrit par la recette, hors dépôt), sur vite preview :
#  - 12 écrans × scénarios « extreme » et « vide » × clair/sombre × 1440/390 px = 96 pages :
#    0 défilement horizontal, 0 violation axe-core (WCAG 2.0/2.1/2.2 A et AA), 0 erreur JavaScript
#  - parcours « répondre à une escalade » au clavier seul, en clair et en sombre, 1440 et 390 px
#  - confirmations « Abandonner la session » et « Arrêt d'urgence », aide « ? »
# Versions de l'ADR 0002 comparées au registre npm (npm view) : react 19.3.1, vite 8.4.1,
# @xyflow/react 13.0.3, @tanstack/react-router 1.171.0, tailwindcss 4.3.5 = dernières publiées ;
# typescript 6.0.3 (7.0.2 publiée) et @playwright/test 1.63.0 (1.65.2 publiée) : écarts justifiés dans l'ADR.
```

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-01 `✅ Fusionnée` (#1) |
| Périmètre respecté | ✅ | `web/`, job CI `web`, ADR 0002, `docs/DEVELOPPEMENT.md`, rapport. Aucun branchement à l'API |
| CI verte, tests rejoués | ✅ | 5 jobs verts sur `00424d6` (ruff, mypy, pytest, gitleaks, web) ; tous les tests rejoués en local depuis un clone propre |
| Aucun test désactivé | ✅ | Aucun `skip`, `only` ou test retiré ; `forbidOnly` actif en CI |
| Aucun secret | ✅ | gitleaks vert ; recherche manuelle : seuls des **noms** de variables fictifs dans les données de démonstration (écran Réglages) |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Projet fictif « Atelier Facturation », dépôt `exemple/…` ; polices Inter et JetBrains Mono (licence OFL) auto-hébergées |
| Éléments « non vérifié » listés | ✅ | Dans la PR et le rapport (types vs OpenAPI à venir, jeton cyan, choix d'écran, Node 24) |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | Passe 1 consignée ; la PR ne touche ni `ROADMAP.md` ni `README.md` |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | Aucune adresse ni nom d'hôte |
| `organisation_id` (à partir de 03) ; écrans conformes à `docs/DESIGN.md` (à partir de 10) | ✅ / sans objet | Pas de table. Conformité DESIGN : voir checklist spécifique n° 4 |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Premier critère rejoué depuis un clone propre | oui | ✅ | `install --frozen-lockfile`, lint, typecheck, 64 tests, build : tous en code 0 |
| 2 | Chaque écran en clair et sombre, 1440 et 390 px : cohérence, lisibilité, pas de jargon | oui | ✅ | 48 captures examinées une à une + 96 pages en données extrêmes et vides. Textes en français clair (« Recette refusée : 2 défauts bloquants », « Bloquée — vous êtes attendu »), montants en euros, durées « 1 h 12 ». Réserves mineures D1 à D6 |
| 3 | Navigation complète au clavier ; focus visible | oui | ✅ | Lien d'évitement, raccourcis `g` + lettre, `?`, Ctrl K ; anneau de focus visible en clair et sombre (captures de la recette) ; Échap rend le focus |
| 4 | Comparaison aux principes de `docs/DESIGN.md` | oui | ✅ | Voir tableau ci-dessous |
| 5 | Chaque critère d'acceptation vérifié par la recette | oui | ✅ | Voir tableau ci-dessous |
| — | Essais négatifs : titres très longs, 200 sessions, budget dépassé, aucune donnée | oui | ✅ | 96 pages sans débordement ni écran cassé ; budget à 113 % et 112 % en rouge « lancements suspendus » ; états vides qui disent quoi faire (« Déposez la spécification… ») |

### Principes de `docs/DESIGN.md`, point par point

| Principe | Résultat | Constat |
| --- | --- | --- |
| 1. Ce qui m'attend d'abord | ✅ | Chaque écran commence par les escalades qui le concernent ; badge sur « Escalades » (3, et 12 en extrême) |
| 2. Un état, une couleur, partout | ✅ (réserve D5) | Table unique `src/lib/etats.ts`, test qui relit le tableau de DESIGN.md ; mêmes couleurs dans graphe, liste, tableau, fiches |
| 3. Une action principale par écran, destructives confirmées | ✅ | Bouton principal en haut à droite (« Répondre à la plus urgente », « Lancer la correction », « Enregistrer »…) ; « Abandonner » et « Arrêt d'urgence » confirmés en nommant la conséquence (D4 : coquille de texte) |
| 4. Divulgation progressive | ✅ | Fiche de session en panneau latéral depuis le plan et la liste |
| 5. Temps réel calme | ✅ (non éprouvable) | Durées 150–200 ms en jetons, `prefers-reduced-motion` respecté ; pas de SSE avant la session 11 |
| 6. États vides, chargement, erreur dessinés | ✅ | Squelettes (`?latence=`), erreur avec « Réessayer » (`?erreur=1`), vides explicites |
| 7. Clavier d'abord | ✅ | Palette Ctrl/⌘ K, aide `?` listant les raccourcis |
| 8. Français clair | ✅ (réserves D3, D4) | Pas de jargon interne à l'écran |
| 9. Accessibilité AA | ✅ | 0 violation axe sur 48 + 96 pages ; icône + libellé pour chaque état |
| 10. Réactif 360–1920 px | ✅ | 390 px : tiroir de navigation, liste à la place du graphe, réponse à une escalade complète |

### Critères d'acceptation de `sessions/10-design-maquettes.md`

| Critère | Atteint | Preuve de la recette |
| --- | --- | --- |
| `pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test && pnpm build` | ✅ | Rejoué depuis un clone propre, code 0 à chaque étape |
| Aucune violation axe-core | ✅ | 48 analyses de la suite + 96 analyses de la recette (extrême, vide) : 0 violation |
| Captures clair et sombre, 1440 et 390 px, jointes à la PR | ✅ | Commentaire de la PR (12 écrans × 4) ; mêmes 48 images régénérées par la recette |
| Neuf états conformes (couleur, icône, libellé) | ✅ | `etats.ts` relu contre le tableau (icônes lucide identiques) ; test `etats.test.ts` ; badges vus dans le tableau Sessions et le plan |
| Parcours « répondre à une escalade » au clavier | ✅ | Script de la recette : Tab jusqu'à « Répondre », Entrée, Tab jusqu'aux options, ↓ coche l'option B, Tab vers le champ libre, saisie, Tab, Entrée → « Réponse enregistrée : B — Une séquence continue. » ; en clair et en sombre |
| CI verte ; rapport poussé ; aucun secret ni détail d'infrastructure | ✅ | 5 jobs verts ; `rapports/10-design-maquettes.md` présent et fidèle ; gitleaks et recherche manuelle |

## Défauts

Aucun défaut bloquant. Défauts mineurs (réserves) :

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | mineur | Cadrage initial du graphe du plan : les nœuds des extrémités sont coupés ; avec 200 sessions, seule une portion est visible et la mini-carte est illisible | `/plan` en 1440 px (nominal et `?scenario=extreme`) | Tout le plan visible à l'ouverture (ou vue d'ensemble regroupée par phase) | nœud « … et mig… » coupé à gauche, « 19 Scé… » à droite ; texte des nœuds petit (≈ 10 px) |
| D2 | mineur | Liserés verts aux coins gauches des cartes de défauts bloquants | `/sessions/08`, bloc « Défauts de la dernière recette » | Bordure orange uniforme | Coins haut et bas gauches teintés de vert |
| D3 | mineur | Heure du récapitulatif affichée au format anglais | `/reglages`, « Heure du récapitulatif quotidien » (Chromium, locale fr-FR) | « 08:00 » | « 08:00 AM » (champ natif `type=time`, dépend de la langue du navigateur) |
| D4 | mineur | Accord grammatical dans la confirmation d'abandon | `/sessions/08` → « Abandonner la session » | « La session 13 qui en dépend restera bloquée… » | « Les sessions 13 qui en dépendent resteront bloquées… » (`fiche-session.tsx:400`) |
| D5 | mineur | Libellés abrégés « En dév. » dans la légende, le graphe et la vue d'ensemble, alors que DESIGN.md fixe un libellé unique | `/`, `/plan` | « En développement » partout, ou abréviation validée | « En dév. » (choix à trancher, voir H05) |
| D6 | mineur | Incohérences des données fictives : « 20 sessions » en en-tête mais « 6 fusionnées sur 19 » (l'abandonnée est exclue sans le dire) ; en scénario extrême, « Passes en cours (0) » malgré 18 sessions « En dév. » ; page « Escalade introuvable » proposant « Réessayer » sans lien de retour | `/`, `/?scenario=extreme`, `/escalades/inconnue` | Chiffres cohérents ; lien « Toutes les escalades » sur la page introuvable | Voir description |

Typographie (sans numéro) : quelques coupures de ligne avant « : » ou après « « » (espace insécable absente), ex. titre « Numérotation des factures / : par année ou continue ? » sur la vue d'ensemble en 1440 px.

## Avis sur l'exigence du porteur : professionnelle, intuitive, moderne

- **Professionnelle** : oui. Style sobre et homogène (type Linear / Vercel), hiérarchie typographique nette, chiffres tabulaires, cartes et tableaux alignés, thème sombre soigné (pas un simple négatif). Les écrans Coûts, Agents et Réglages ont la densité d'un outil de pilotage sérieux.
- **Intuitive** : oui. Chaque écran dit d'abord ce qui attend le porteur, avec un bouton « Répondre » ; l'escalade se lit en dix secondes (contexte en trois lignes, « En attendant votre réponse », options avec conséquences, recommandation marquée). Les états vides disent quoi faire. Point faible : le graphe du plan (D1) demande de zoomer et déplacer dès qu'il dépasse une vingtaine de sessions.
- **Moderne** : oui. Palette de commandes, raccourcis, panneau latéral, mode sombre suivant le système, mobile réellement utilisable (réponse à une escalade depuis un téléphone).

## Choix d'écran à trancher par le porteur (jalon H05)

**Où voir les captures (clair et sombre, 1440 et 390 px)** :
- commentaire « Captures pour la validation des maquettes (jalon H05) » de la PR #5 (12 écrans, 4 images chacun, clic pour la taille réelle) ;
- branche d'images `captures/10-design-maquettes` (galerie dans son `README.md`) — **à conserver jusqu'à la levée de H05**, les images du commentaire y pointent ;
- artefact `captures-web` de chaque exécution du job CI `web` ;
- en local : `cd web && pnpm install && pnpm dev`, puis `http://localhost:5173` (`?scenario=extreme` ou `?scenario=vide` pour les cas limites, ou menu du compte).

**Choix à trancher** :

1. **Couleur de « À fusionner »** : cyan distinct (jeton ajouté `etat-info-cyan`) ou même bleu que « Prête » comme l'écrit DESIGN.md ? (recommandation de la recette : cyan, puis mettre DESIGN.md à jour.)
2. **Libellés abrégés** (« En dév. ») dans les légendes et le graphe : acceptés, ou libellé complet partout ? (D5)
3. **Graphe du plan** : vue par défaut sur ordinateur (graphe ou liste ?), cadrage initial, taille du texte des nœuds, mini-carte utile ou non, regroupement par phase pour les grands plans. (D1)
4. **Escalade** : l'option recommandée est **présélectionnée** ; un simple « Envoyer » valide donc la recommandation sans confirmation. À garder, ou aucune option cochée par défaut ?
5. **Bandeau « N décisions vous attendent »** en tête de chaque écran, rouge et filtré selon l'écran : intensité et place acceptées ? (assez massif en thème sombre).
6. **Vue d'ensemble** : ordre des blocs (escalades, avancement, budget, passes en cours, activité) et bouton principal « Répondre à la plus urgente ».
7. **Budgets** : seuils proposés 50 / 80 / 90 / 100 % en cases à cocher (80 et 100 cochés, 100 toujours actif).
8. **Notifications** : grille catégories × canaux (courriel, mobile, Slack ou Teams, issue GitHub), « immédiat » pour sécurité et budget, heure du récapitulatif quotidien (D3).
9. **Modèles** : deux interrupteurs par modèle « Autorisé » et « Imposé », sur l'écran Réglages, plus des cartes de mesures sur « Agents et modèles ».
10. **Barre supérieure** : interrupteur libellé « Lancements actifs » pour la pause, pastille « Projet en cours », recherche ; sur mobile, libellés masqués.
11. **Identité visuelle** : accent indigo, police Inter, thème selon le système par défaut (choix dans le menu du compte).

## Réserves et suites proposées

- D1 à D6 et la typographie ci-dessus : à corriger lors du branchement des écrans (sessions 11 à 13) ou selon les décisions H05.
- Reprises de la PR : découper le paquet JavaScript (1,4 Mo) à la session 11 ; TypeScript 7 et Playwright récent quand l'outillage le permet ; préciser le jeton cyan dans `docs/DESIGN.md` ; supprimer la branche `captures/10-design-maquettes` **après** H05.

## Problèmes rencontrés

- L'environnement a été redémarré pendant les essais extrêmes : serveur d'aperçu et script relancés, résultats complets obtenus.

## Conclusion

Sur le fond, fusionnable : tous les critères bloquants passent, CI verte sur le code recetté, aucun défaut bloquant ; les réserves sont des finitions et des choix d'écran qui relèvent du jalon H05. **Fusion non faite** : conflit avec `main` apparu après la fusion de S-02 (voir ci-dessous).

## Fusion : bloquée par un conflit

Juste avant la fusion (`docs/PROCESSUS.md` §7), la PR n'est plus fusionnable : `main` a reçu entre-temps la fusion de S-02 (#3, `6d59854`), qui modifie aussi `.github/workflows/ci.yml` (job `integration`) et `docs/DEVELOPPEMENT.md`. `git merge-tree origin/main HEAD` signale un conflit de contenu sur ces deux fichiers ; GitHub ne lance d'ailleurs plus la CI sur la tête de la PR (`0ff77de`, aucune exécution). L'agent de recette ne modifiant pas le code, **la PR n'est pas fusionnée**.

À faire : une passe 2 « mise à jour » (fusion de `main` dans `session/10-design-maquettes`, en gardant les jobs `integration` et `web` et les deux paragraphes de `docs/DEVELOPPEMENT.md`, CI verte), puis une recette n° 2 limitée à la résolution du conflit (CI verte, jobs présents, captures inchangées), puis la fusion. Le verdict de fond de cette recette (`VALIDÉE AVEC RÉSERVES`) reste acquis pour le code recetté.

## Prochaine étape

1. Passe 2 de mise à jour de la branche (agent de correction), puis recette n° 2 limitée à la résolution du conflit, puis fusion et mise à jour de `ROADMAP.md` et du `README.md` sur `main`.
2. **Jalon H05** : le porteur examine les captures et tranche les choix ci-dessus ; la session 11 démarre après H05 (et la session 09).

# Recette n° 2

| Champ | Valeur |
| --- | --- |
| PR | #5 |
| Commit recetté | `f5ade00` (dernier commit de code `5f77f6f`) |
| Date | 2026-12-07 |
| Environnement | `CLOUD` |
| Agent de recette | Session distincte de celles du développement et de la correction : oui (même agent que la recette n° 1, qui n'a ni développé ni corrigé) |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

Périmètre, conformément au journal : résolution du conflit avec `main`, non-régression de la CI des sessions 02 et 03, réserves levées par la passe 2 (D6 et typographie). Le fond a été recetté à la recette n° 1.

## Commandes rejouées

```bash
git merge-tree --write-tree origin/main HEAD          # aucun conflit ; GitHub : mergeable = true
git diff origin/main...HEAD -- .github/workflows/ci.yml docs/DEVELOPPEMENT.md
                                                      # ajouts seuls : job web, NODE_VERSION, ligne web du tableau,
                                                      # lien ADR 0005 ; jobs ruff, mypy, pytest, integration, gitleaks inchangés
# Clone propre de f5ade00, Node 22.23.5, pnpm 12.26.0
cd web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck   # code 0
pnpm test                                             # 64 tests, 0 échec
pnpm build                                            # code 0
PW_CHROMIUM_PATH=<Chromium préinstallé> pnpm test:e2e --trace off       # 59 tests, 0 échec, 48 captures
# Essai ciblé de la recette (vite preview) : pages introuvables et scénario extrême
```

CI sur `f5ade00` : 6 jobs verts (ruff, mypy, pytest, integration, gitleaks, web).

## Vérifications

| # | Point | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | Conflit résolu, PR fusionnable | ✅ | `merge-tree` sans conflit ; `mergeable: true` |
| 2 | Non-régression CI de S-02 et S-03 | ✅ | Job `integration` (PostgreSQL, Temporal) présent et vert ; diff de `ci.yml` limité à des ajouts |
| 3 | ADR web renuméroté `0005` (la `0002` est prise par S-02) | ✅ | `docs/adr/0005-outillage-web.md` ; plus aucune référence à `0002-outillage-web` hors rapport de recette n° 1 (historique) ; `ci.yml`, `DEVELOPPEMENT.md`, `web/README.md` à jour |
| 4 | Périmètre : seuls `web/`, `ci.yml`, `DEVELOPPEMENT.md`, ADR 0005 et rapports | ✅ | `git diff --name-only origin/main...HEAD` ; ni `ROADMAP.md` ni `README.md` ; rapport de recette n° 1 non modifié par la correction |
| 5 | D6 levée | ✅ | En-tête « 20 sessions dont 1 abandonnée · 32 % des sessions utiles fusionnées », « 6 sessions fusionnées sur 19 (hors abandonnées) » ; scénario extrême : « Passes en cours (35) » cohérent avec les sessions actives (test ajouté dans `api.test.ts`) ; pages « Escalade introuvable » et « Session 999 introuvable » avec liens « Toutes les escalades » / « Toutes les sessions » |
| 6 | Typographie levée | ✅ | Espaces insécables avant « : ? ; » et dans les guillemets ; titre « Numérotation des factures : / par année ou continue ? » ne coupe plus avant les deux-points (capture régénérée) ; règle ESLint `no-irregular-whitespace` réglée pour les accepter dans les chaînes |
| 7 | Accessibilité et captures | ✅ | 59 tests Playwright (axe-core sur 48 écrans) verts en local et en CI |

## Réserves maintenues

D1 à D5 (cadrage du graphe, liserés des cartes de défauts, heure « AM », accord de la confirmation d'abandon, « En dév. ») restent ouvertes, comme convenu : finitions ou décisions du porteur au jalon H05. Les 11 choix d'écran listés à la recette n° 1 sont inchangés. La branche `captures/10-design-maquettes` est à garder jusqu'à H05.

## Conclusion

Fusionnable : conflit résolu sans régression, CI verte, réserves D6 et typographie levées. Le jalon H05 ne bloque pas la fusion de S-10 ; il conditionne seulement le démarrage de S-11.
