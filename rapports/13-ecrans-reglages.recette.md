# Rapport de recette — [S-13] Écran Réglages : budgets, accès, modèles et notifications

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/13-ecrans-reglages.recette.md` |
| Type | Recette n° 1 (passe 1) |
| PR | #26 |
| Commit recetté | `23bebc0` (dernier commit de la PR ; code identique à `e181b84`, seul le rapport diffère) |
| Date | 2026-12-15 |
| Agent | Claude Code, session distincte de celle du développement : oui |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun (clés fictives générées par les tests) |
| Branche | `session/13-ecrans-reglages` |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la recette

Recette `VALIDÉE AVEC RÉSERVES` : les trois critères bloquants sont vérifiés par la recette elle-même. Les réserves R1 à R4 sont mineures.

### Commandes rejouées

```bash
# Outils de la CI, sommes de contrôle vérifiées (mêmes variables que ci.yml)
gitleaks 8.30.1 : OK ; osv-scanner 2.7.1 : OK
dockerd lancé à la main ; uv 0.13.15 (version exigée >=0.13.13,<0.14)

cd backend && make infra-up && make migrer                         # OK, révision 0008
uv run pytest --no-cov tests/integration/api/test_reglages.py \
  tests/integration/pilotage/test_api_pilotage.py tests/unitaires/test_coffre.py \
  tests/unitaires/adaptateurs/test_verification_acces.py tests/unitaires/domaine/test_budgets.py \
  tests/integration/test_migrations.py tests/integration/test_schema.py \
  tests/integration/test_evenement_ajout_seul.py                    # 112 réussis
uv run pytest --no-cov tests/unitaires tests/integration/api tests/integration/test_*.py \
  tests/integration/pilotage tests/integration/controles            # 1 357 réussis, 0 échec
# Arrêt d'urgence + plafonds appliqués, rejoués 10 fois de suite              # 10/10

cd ../web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test   # 113 Vitest
pnpm build && pnpm test:e2e                                         # 59 réussis (maquettes)
pnpm test:e2e:api                                                   # 69 réussis (API réelle)
```

Les tests du bac à sable, du moteur neutre et des CLI d'abonnement n'ont pas été rejoués ici. Les images de passe ne se construisent pas dans ce conteneur sans la procédure hors dépôt de `docs/DEVELOPPEMENT.md`. La PR ne touche pas ces modules, et le job CI `integration` (suite complète et couverture) est vert sur `23bebc0`.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-12 `✅ Fusionnée` (#24), H05 levé. |
| Périmètre respecté | ✅ | 46 fichiers, tous dans le périmètre de S-13. Passerelle réelle (S-17) non touchée. |
| CI verte, tests rejoués | ✅ | Le premier passage de `web-api` sur `23bebc0` a échoué sur `3-coupure.spec.ts` : l'API de test ne s'est pas arrêtée en 15 s (`couperApi`). Ce test n'a pas de lien avec S-13. Le même code était vert sur `e181b84`, et il passe en local (69/69). Le job en échec a été relancé, sans aucune modification, et il est vert (voir R2). |
| Aucun test désactivé | ✅ | Aucun `skip`, `xfail` ni test supprimé dans le diff. |
| Aucun secret | ✅ | Le job `gitleaks` est vert, et `gitleaks` local sur `origin/main..HEAD` ne trouve aucune fuite. Recherche manuelle des motifs KEY, SECRET, TOKEN, PASSWORD et BEGIN PRIVATE : seules apparaissent des clés fictives de test (`sk-fictive-…`). `.env.example` ne porte que le nom `CADENCE_COFFRE_CLE`. |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | Le code de refus de Mistral et l'absence de test des abonnements sont listés dans la PR et dans `verification_acces.py`. |
| Journal de `ROADMAP.md` sur `main` complet ; PR sans `ROADMAP.md` ni bloc d'état du README | ✅ | |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | ✅ | `secret_valeur.organisation_id` est non nul et indexé (migration 0008). L'écran passe axe-core sans violation (e2e) et existe en clair et en sombre. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Clé fictive saisie : absente en clair des réponses API, des journaux et de la base | oui | ✅ | Essai jetable de la recette (non poussé) : une clé `sk-RECETTE-…` est saisie puis remplacée, testée, refusée (négative, doublon 409, abonnement en euros, valeur vide, nom trop long). Elle n'apparaît dans aucune réponse : accès, secrets, journal, journal CSV, projet, réglages, sessions, audit, OpenAPI. Elle n'apparaît pas non plus dans les journaux Python au niveau DEBUG, y compris le SQL et les paramètres de SQLAlchemy, ni dans aucune ligne d'aucune table. Enfin, elle est absente de `pg_dumpall` complet de PostgreSQL et du journal du conteneur PostgreSQL, alors que le dump contient bien un jeton Fernet `gAAAAA…`. Les erreurs 422 ne renvoient pas `input` (gestionnaire `saisie_invalide`). Côté écran, `5-reglages.spec.ts` contrôle le HTML et toutes les réponses reçues. |
| 2 | Modifier un budget et vérifier l'effet sur l'ordonnancement | oui | ✅ | `test_plafonds_saisis_dans_les_reglages_appliques_par_l_ordonnancement` (vrai `ProjetWorkflow` Temporal, API réelle), rejoué 10/10. Avec un budget total de 0,05 €, aucune passe ne démarre et `budget.lancements_refuses` est journalisé. Une fois le budget relevé, la session repart jusqu'à `FUSIONNEE`. Le parallélisme ramené à 1 après le démarrage ne laisse plus jamais deux passes se chevaucher. Le signal `reglages_modifies` relance un tour aussitôt, et les budgets sont relus en base à chaque tour. |
| 3 | Chaque critère d'acceptation vérifié par la recette | oui | ✅ | (a) Secret jamais rendu : voir le point 1. (b) Plafonds appliqués : voir le point 2. (c) Arrêt d'urgence en moins de 5 s : une copie instrumentée du test mesure, sur l'horloge réelle, le délai entre la requête API et la requête Temporal `interrupteur = vrai`. Sur 5 essais, il vaut de 0,024 à 0,057 s. Ensuite, aucune passe ne démarre même une fois le jalon levé, et la reprise relance le projet. (d) CI verte, rapport poussé, aucun secret ni détail d'infrastructure. |
| N | Essai négatif : seuils incohérents (alerte > plafond) | — | ✅ | Seuil à 120 % : 422. Seuils en double : 422 « Les seuils d'alerte doivent être distincts. ». Budget mensuel supérieur au total : 422 en français. Plafond de passe supérieur au budget mensuel : 422 en français. Budget négatif ou liste de seuils vide : 422. L'écran bloque ces saisies avant l'envoi, en français. Voir R1 pour la langue de certains messages de l'API. |

### Interface (consigne du pilote)

L'écran réel en mode démonstration a été comparé à la maquette H05 (build de `main`), à 1440 px, en clair et en sombre.

- **Fidélité** : mêmes sections dans le même ordre (Budgets et seuils, Parallélisme, Accès, Modèles, Notifications, Arrêt d'urgence), même mise en page en deux colonnes, mêmes composants shadcn/ui et mêmes jetons de couleur. Les ajouts sont cohérents avec la maquette :
  - plafond par passe ;
  - état de chaque clé (« Clé valide · dans 5 jours », « Enregistrée, non testée », « Sans test possible », « Clé manquante ») et menu « Gérer » ;
  - « Ajouter un accès » ;
  - adresse de courriel ;
  - modèle imposé par session.
- **Cohérence avec S-11 et S-12** : même coquille, même en-tête (interrupteur « Lancements actifs »), même bandeau de décisions, mêmes badges.
- **Lisibilité** : textes en français clair. Les écarts de comportement sont dits à l'écran : l'arrêt d'urgence vaut pour ce projet et les passes déjà lancées vont à leur terme ; la note sur les canaux mobile, Slack ou Teams et GitHub est affichée.
- **Arrêt d'urgence** : confirmation forte (nom du projet à retaper) dans une boîte d'alerte.
- **Verdict** : l'écran est professionnel, moderne et fidèle à la maquette. Le sombre est lisible et contrasté.
- **Réserve de confort** : la liste du modèle imposé par session s'allonge avec le plan (R3).

### Écarts annoncés : jugement

1. **Arrêt d'urgence sans coupure des passes déjà lancées : acceptable.**
   - La spécification (§ 1.4 point 5 et § 2.7) définit l'interrupteur d'arrêt comme ce qui « suspend tout lancement ».
   - Le critère d'acceptation de S-13 est « suspend tout lancement en moins de 5 secondes ».
   - L'interruption d'une passe en cours n'existe pas dans le domaine (ADR 0014), et la coder ici sortirait du périmètre.
   - L'écran le dit sans ambiguïté, alors que la maquette promettait l'inverse. La suite est déjà proposée.
2. **Passerelle qui ne lit pas encore le coffre : acceptable.**
   - La passerelle LiteLLM réelle relève de S-17 (hors périmètre explicite de S-13).
   - Le livrable 6 (chiffrement au repos, clé maître hors base) est atteint.
   - Le seul déchiffrement actuel sert au test de validité, dans l'adaptateur.
   - La suite « remettre les clés du coffre à la passerelle et au proxy » est à rattacher à S-17.
3. **Modèle imposé par session et non par modèle** : conforme au livrable 3 (« modèle imposé par session »). Sa consommation par la sélection relève de S-21.
4. **Notifications : seul le courriel se règle ici** : les destinations relèvent de S-25. Les choix sont déjà enregistrés.

### « Ne pas réinventer »

- **Orchestration** : Temporal la porte entièrement. Signal `reglages_modifies`, signal `heure_recapitulatif` vers le `RecapitulatifWorkflow` avec `wait_condition` borné, requête `interrupteur`. Il n'y a ni file, ni boucle, ni table d'état maison.
- **Chiffrement** : `cryptography.MultiFernet`, avec rotation par liste de clés (ADR 0018).
- **Test de validité** : httpx, dans un adaptateur (§ 3.5 respecté : aucun appel fournisseur hors `adaptateurs/`).
- **Validation** : Pydantic `SecretStr` et domaine `verifier_saisie`.
- **Interface** : TanStack Query et shadcn/ui (`AlertDialog`).
- **Validation dupliquée dans `web/src/lib/reglages.ts`** : elle ne sert qu'à prévenir avant l'envoi, et le serveur reste seul juge. C'est acceptable.

### Défauts

Aucun défaut bloquant.

### Réserves et suites proposées

- **R1 (mineur)** : certaines erreurs 422 de l'API sont en anglais, celles produites par Pydantic sur les bornes (seuil supérieur à 100, montant négatif, liste de seuils vide). Exemple : « Input should be less than or equal to 100 ». L'écran ne permet pas ces saisies (cases 50/80/90/100, contrôle en français avant l'envoi), mais un appel direct à l'API reçoit un message anglais. Suite : traduire les messages de validation, ou faire porter ces bornes par `verifier_saisie`.
- **R2 (mineur, hors S-13)** : `web/e2e-api/3-coupure.spec.ts` est instable. Une fois sur deux exécutions CI de ce code, `couperApi` attend plus de 15 s l'arrêt de l'API de test (probablement l'arrêt gracieux d'uvicorn, qui attend la fin des flux SSE ouverts). Suite : arrêter l'API par `SIGKILL` ou par `timeout_graceful_shutdown` dans le serveur e2e.
- **R3 (confort)** : la liste « Modèle imposé par session » affiche toutes les sessions non terminées. Pour un grand plan, prévoir un filtre, ou ne montrer que les sessions dont le modèle est imposé, avec un ajout.
- **R4 (déjà proposé par la PR)** : un coffre non configuré (503) est affiché comme « serveur injoignable ».
- Suites de la PR reprises : clés du coffre remises à la passerelle et au proxy (S-17) ; interruption des passes en cours à l'arrêt d'urgence ; destinations S-25 ; `modele_impose` consommé par S-21 ; test réel des clés quand H03 sera levé.
- Branche `captures/13-ecrans-reglages` à supprimer après la fusion (signalé par le développeur).

### Problèmes rencontrés

- `uv` 0.11 dans l'image, alors que le projet exige `>=0.13.13,<0.14`. La recette a installé uv 0.13.15 dans `/usr/local/bin`.
- Images du bac à sable non construites ici : ces tests n'ont pas été rejoués (voir plus haut).

### Fusion : bloquée

Juste avant la fusion, la PR est en conflit avec `main` (`mergeable_state: dirty`). S-21 (#25, `52357b6`) a été fusionnée pendant la recette. Quatre fichiers sont en conflit :

- `backend/src/cadence/pilotage/types.py` ;
- `backend/tests/unitaires/domaine/test_budgets.py` ;
- `web/src/api/openapi.json` et `web/src/api/schema.d.ts` (générés).

Il n'y a pas de collision de migration : `main` s'arrête à 0007, la PR ajoute 0008.

Comme l'agent de recette ne modifie pas le code, la PR n'est **pas fusionnée** (`docs/PROCESSUS.md` §7). La suite est une passe de mise à jour, qui intègre `main` dans la branche, résout les conflits en gardant S-13 et S-21, régénère l'OpenAPI et le client, et remet la CI au vert. Une recette d'intégration courte suivra, sur le diff combiné, puis la fusion.

### Conclusion

Sur le fond, la PR est fusionnable : les trois critères bloquants sont vérifiés par la recette, les écarts annoncés sont conformes à la spécification et au périmètre, et les réserves sont mineures. La fusion attend la passe de mise à jour (conflits avec `main`).
