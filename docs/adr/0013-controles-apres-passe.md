# ADR 0013 — Contrôles après passe : gitleaks, osv-scanner, artefact JUnit et escalade Sécurité

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 16, en attente de recette) |
| Date | 2026-12-08 |
| Date de vérification | 2026-12-08 : gitleaks 8.30.1 (`gitleaks dir --help` exécuté), osv-scanner 2.7.1 (étiquette `v2.7.1` du 2026-11-09, documentation et sources lues : `docs/usage.md`, `docs/output.md`, `docs/scan-source.md`, `docs/supported_languages_and_lockfiles.md`, `pkg/models/results.go`), base OSV interrogée pour pyyaml 5.3 |
| Contexte | `spec/SPECIFICATION.md` § 3.5 (contrôles après passe), § 3.7 (secrets, dépendances), § 2.6 (escalade Sécurité), § 2.9 (RG-03, RG-08, RG-09) ; ADR 0012 (client GitHub) |
| Numérotation | ADR 0011 pris par la session 08 (PR #13) et 0012 par la session 14 ; aucune migration (voir § 5) |

## Contexte

Après chaque passe, Cadence doit vérifier lui-même, sans croire l'agent, que la PR respecte le périmètre et les règles : fichiers dans les zones déclarées, ni plan ni journal modifiés, nombre de tests non décroissant (artefact JUnit de la CI), aucun secret dans le diff, nouvelles dépendances vérifiées, taille du diff sous un plafond, rapport présent et conforme. Un secret ou une vulnérabilité critique déclenche une escalade Sécurité.

## Décisions

### 1. Règles pures, outils officiels, une activité

- `cadence.controles.regles` : un contrôle = une fonction pure qui rend `ResultatControle(nom, reussi, motif, details, alerte_securite)`. Elles réutilisent les gardes du domaine (`fichiers_interdits` pour RG-09, `est_rapport_de`) au lieu de les recopier.
- `cadence.controles.outils` : **gitleaks** et **osv-scanner** dans des processus séparés (`asyncio.create_subprocess_exec`, groupe de processus tué au délai dépassé). Rien de leur détection n'est réimplémenté.
- `cadence.pilotage.activites_controles.controler_passe` : une seule activité Temporal lit le dépôt, lance les outils, applique les règles, enregistre le bilan et le rend. Seul le bilan (quelques champs) traverse Temporal ; les contenus restent dans l'activité. Les reprises sont celles de Temporal ; l'événement a un identifiant fixé par le workflow (idempotence).
- `PasseWorkflow` appelle l'activité après `faits_passe`, pour toute passe sauf la recette (RG-03 est déjà vérifié sur la recette par `motif_invalidation`).

Un fait indisponible (artefact absent, outil en erreur) fait **échouer** le contrôle, avec son motif : une PR non vérifiée n'avance pas. L'échec suit le chemin existant d'une passe non conforme (relance, puis escalade technique au troisième échec, RG-06).

### 2. Machine à états : deux champs et une transition

`PasseTerminee` reçoit `controles_en_echec` et `alerte_securite`. `verifications_passe_ok` exige qu'aucun contrôle ne soit en échec et qu'il n'y ait pas d'alerte. Une nouvelle ligne `EN_DEVELOPPEMENT/PasseTerminee/alerte-securite` mène à `BLOQUEE` avec l'action `EscaladerAlerteSecurite`, **quel que soit le compte rendu** (un agent qui se déclare bloqué après avoir poussé un secret est quand même escaladé en Sécurité) ; les gardes `agent-bloque` et `non-conforme` l'excluent (table sans ambiguïté, vérifiée par les tests). La session ouvre une escalade `SECURITE`, envoyée immédiatement (ADR 0008), dont la question cite fichier, ligne et règle, jamais la valeur. La spécification prévoit « PR fermée ou session `BLOQUÉE` » : la session est bloquée ; fermer la PR reste une décision du porteur.

### 3. Secrets : gitleaks 8.30.1 sur les lignes ajoutées, configuration imposée

- Portée : les lignes `+` du `patch` de chaque fichier (`GET /pulls/{n}/files`), réécrites à leur numéro de ligne dans un dossier temporaire, pour que gitleaks donne la bonne ligne. Si GitHub ne rend pas de patch (diff trop gros), le fichier est lu en entier à la tête de la PR. Fichier supprimé ou binaire : rien à lire.
- Lecture du patch : quelques lignes (`controles/diff.py`, en-têtes `@@ -a,b +c,d @@`). La bibliothèque `unidiff` le ferait aussi, mais ajouter une dépendance pour lire des lignes `+` n'est pas justifié ; le code est couvert par ses tests.
- Commande : `gitleaks dir <dossier> --config <cadence/controles/gitleaks.toml> --gitleaks-ignore-path <dossier vide> --ignore-gitleaks-allow --exit-code 3 --report-format json --report-path <fichier>`. Constaté le 2026-12-08 avec gitleaks 8.30.1 : `--config` l'emporte sur un `.gitleaks.toml` déposé dans le dossier analysé, `--ignore-gitleaks-allow` ignore les commentaires `gitleaks:allow`, un fichier de configuration introuvable rend le code 1 (d'où `--exit-code 3` pour distinguer les fuites des erreurs), `--redact` remplace `Secret` et `Match` par `REDACTED` (option retirée depuis, voir § 8). La configuration imposée est `[extend] useDefault = true` (règles par défaut, sans exception). L'environnement du processus est réduit à `PATH` et `HOME` (pas de `GITLEAKS_CONFIG` hérité).
- Seuls `RuleID`, `File` et `StartLine` sont gardés.

### 4. Dépendances : osv-scanner 2.7.1, différence avant/après

- Fichiers concernés : ceux dont le nom figure dans la liste des fichiers lus par osv-scanner (`docs/supported_languages_and_lockfiles.md` de la v2.7.1 : `uv.lock`, `pnpm-lock.yaml`, `package-lock.json`, `poetry.lock`, `Cargo.lock`, `go.mod`…).
- Commande, une fois sur les versions de la base, une fois sur celles de la tête : `osv-scanner scan source --format json --all-packages --lockfile=:<chemin>` (« : » devant le chemin : analyseur déduit du nom, d'après `docs/scan-source.md`). `--all-packages` fait figurer tous les paquets dans le JSON (`docs/usage.md`). Codes : 0 sans vulnérabilité, 1 avec, 128 aucun paquet, le reste est une erreur (`docs/output.md`, « Return Codes »).
- Nouvelles dépendances = paquets (écosystème, nom, version) de la tête absents de la base ; elles sont listées dans les détails du contrôle. Les vulnérabilités sont lues dans `packages[].groups[]` : `ids` et `max_severity`, score CVSS en texte, vide s'il est inconnu (`pkg/models/results.go`, `GroupInfo`). Seules celles des **nouvelles** dépendances comptent (une vulnérabilité déjà sur `main` n'est pas imputée à la passe).
- Échec si une nouvelle dépendance a une vulnérabilité connue ; **critique** (alerte Sécurité) si `max_severity` ≥ 9,0 (seuil « Critical » des échelles CVSS v3 et v4).
- osv-scanner interroge la base OSV (`api.osv.dev`) : le worker doit pouvoir la joindre.
- La spécification (§ 3.7) parle d'une liste des nouvelles dépendances « dans le compte rendu » de l'agent ; le compte rendu de la session 18 n'a pas ce champ. Cadence établit lui-même la liste depuis les manifestes, ce qui ne dépend pas de la parole de l'agent. Comparer cette liste à une déclaration de l'agent est une suite proposée.

### 5. Tests : artefact JUnit `junit`, sans migration

- Convention : la CI du dépôt piloté publie un artefact nommé `junit` (réglable : `CADENCE_CONTROLES_ARTEFACT_JUNIT`) contenant des rapports JUnit XML. La CI de Cadence le fait désormais (`pytest --junitxml`).
- `DepotGitHub` cherche les runs du commit (`GET /actions/runs?head_sha=`), du plus récent au plus ancien, puis leurs artefacts (`GET /actions/runs/{id}/artifacts`), et télécharge l'archive (`GET /actions/artifacts/{id}/zip`, redirection 302 suivie par githubkit ; httpx retire l'en-tête `Authorization` vers l'autre hôte, vérifié par un test). Avant = point de divergence de la branche avec `main` (comparaison), après = tête de la PR.
- Compte : tous les `testcase`, moins ceux qui contiennent `skipped`. Un test renommé ne fait pas baisser le compte ; un test supprimé ou désactivé, si. Les tests disparus sont nommés (`classe::nom`).
- Lecture du XML : `xml.etree.ElementTree` de la bibliothèque standard, sur une donnée non fiable. D'après la documentation de Python (« XML vulnerabilities »), il ne résout pas les entités externes et, avec expat ≥ 2.4.1, n'est vulnérable ni au « billion laughs » ni à l'explosion quadratique ; la version d'expat est vérifiée au chargement et des tests essaient les deux attaques. La taille décompressée de l'archive est plafonnée (64 Mio). `defusedxml` (0.7.1, 2021) n'apporte rien de plus ici ; `junitparser` non plus pour compter des balises.

### 6. Périmètre, rapport et taille

- Zones : celles de `fichiers_declares` (`docs/FORMAT-PLAN.md`), transmises par `ProjetWorkflow` à la session (`EntreeSession.zones`) puis à l'ordre de passe (`OrdreDePasse.zones`). `dossier/` = préfixe, motif à jokers = `fnmatch` (où `*` traverse aussi les `/`), sinon fichier exact. Toujours autorisé : le rapport `rapports/NN-….md` de la session. Les anciens chemins d'un renommage comptent. Le rapport de recette de la session est écarté sur une correction (il a été poussé par la recette), comme le fait déjà `evenement_de_fin` pour RG-09. Sans zone déclarée, le contrôle échoue.
- Rapport : présent dans la PR et contenant chaque titre `## …` de `rapports/MODELE.md` lu sur `main` (casse et espaces ignorés) ; sans modèle sur `main`, les titres du modèle de Cadence.
- Taille : lignes ajoutées plus supprimées (`additions + deletions`), fichiers de dépendances exclus (un `uv.lock` régénéré est gros sans être risqué). Plafond par défaut 5 000 (`CADENCE_CONTROLES_PLAFOND_DIFF`).

### 7. Enregistrement et affichage sans migration

Le bilan est enregistré dans le journal, en ajout seul, comme événement `passe.controles` (rattaché à la passe et à la session) : `reussi`, `en_echec`, `alerte_securite`, puis un objet par contrôle (`nom`, `libelle`, `reussi`, `motif`, `details`, `alerte_securite`). `PasseRepository.controles(passe_id)` le relit ; `presentation.en_markdown` le présente en français (tableau de bord à venir, issue ou commentaire GitHub). Aucune table ni migration : la session ne dépend pas de la migration 0005 de la session 08.

### 8. « Faux positif vérifié » : l'alerte est écartée pour la session

Réserve R2 de la recette de la PR #40 : la réponse « Faux positif vérifié » relançait la passe, mais la ligne signalée restait dans la PR et l'alerte revenait à chaque passe.

- **Identité d'une alerte.** Secret, en deux parties : la **valeur** trouvée (champ `Secret` du rapport de gitleaks, sans blancs ni `\n`, `\r`, `\t` écrits littéralement, pour qu'une clé privée soit la même nue, indentée, en CRLF, dans une chaîne JSON ou un `.env` : B6 de la recette n° 4 de #42), puis son **emplacement** (fichier, règle, texte des lignes signalées de `StartLine` à `EndLine`, rang parmi les lignes identiques du fichier). Le numéro de ligne n'y entre pas. « Faux positif vérifié » porte sur l'emplacement exact ; « Secret réel » porte sur la valeur (B5 de la recette n° 3 de #42). Vulnérabilité : paquet, version et identifiant. Les empreintes intégrées de gitleaks (`.gitleaksignore`) ne conviennent pas : elles contiennent le numéro de ligne, qui change d'une passe à l'autre.
- **Aucune valeur enregistrée.** Seules des empreintes circulent entre activités et workflows. Pour un secret, les deux parties sont des HMAC-SHA256 : un simple condensat d'un secret court se retrouverait par essais. La clé est la clé privée de l'App GitHub « Orchestrateur » (`CADENCE_GITHUB_ORCH_PRIVATE_KEY`), avec un préfixe propre à cet usage : elle est déjà gérée par Cadence et présente dès qu'un vrai dépôt est contrôlé, sans nouvelle variable à poser. Sans elle (essais), la clé est tirée au hasard au démarrage du worker. Changer la clé fait reposer les questions déjà répondues. L'option `--redact` de gitleaks est retirée : la valeur n'est lue que dans le rapport du dossier temporaire, où les lignes analysées sont déjà en clair, effacé avec elles.
- **Portée.** La session seule, tenue par `SessionWorkflow`, et seulement les alertes **nommées** par l'escalade : au-delà de `DETAILS_MAX`, les suivantes sont soumises à la passe d'après. Un texte modifié, un autre fichier, une autre version de paquet ou un nouveau secret lèvent une nouvelle alerte.
- **Qui décide.** L'option choisie par le porteur en réponse à l'escalade Sécurité. Un commentaire libre, une autre option ou une option de même texte proposée par un agent n'écartent rien. Une session peut avoir plusieurs escalades ouvertes : la réponse n'écarte que les alertes de l'escalade à laquelle elle répond (défaut B1 de la recette n° 1 de #42). La PR ne peut toujours pas désactiver un contrôle.
- **Réponses contraires** (B3 de la recette n° 2 de #42). « Secret réel » l'emporte toujours, dans les deux ordres : il annule tout écart de la même valeur, dans tous les fichiers et quelle que soit la ligne, et « Faux positif vérifié » ne l'écarte plus de la session. Il en est de même de « Dépendance vulnérable » pour une vulnérabilité. Une réponse libre annule l'écart sans rien confirmer. « Secret réel » répondu à une alerte sans empreinte (levée avant la mise à jour) ne dit pas de quel secret il s'agit : dans le doute, plus aucun secret ne s'écarte dans cette session, dans les deux ordres de réponse (R1 de la recette n° 4). Ces règles sont du code pur (`domaine/alertes.py`). Si la réponse arrive après les contrôles, la fin de passe et la fusion en tiennent compte : la session se bloque, ou la PR repart en correction (`alerte-retablie`).
- **Alerte sans réponse** (B2 de la recette n° 2 de #42). Un secret retiré de la PR a tout de même été poussé : seul le porteur sait s'il faut le révoquer. L'escalade reste ouverte et la fusion attend (RG-04 complétée) ; l'attente est signalée comme les autres attentes de fusion. Une réponse donnée ailleurs pour la même alerte suffit. Une réponse reçue alors que la session avance est consignée (`securite.reponse_hors_blocage`) sans ouvrir d'escalade « transition interdite ». À l'abandon de la session, l'escalade est close avec un motif qui dit qu'elle est restée sans réponse et qu'une révocation peut être nécessaire.
- **Limites.** Si l'original écarté est supprimé et qu'une copie identique reste, elle prend son rang et n'alerte pas. Un « Secret réel » choisi par erreur ne s'annule pas : l'agent doit retirer la ligne ; répondu à une alerte sans empreinte, il vaut pour tous les secrets de la session. Une escalade de plus de `DETAILS_MAX` alertes contient une ligne sans empreinte (« autres alertes ») : « Secret réel » y a le même effet. Une valeur transformée (encodée, coupée en morceaux ou concaténée, lignes commentées une à une) n'est pas reconnue comme la même. Après un changement de clé, un « Secret réel » antérieur, ou répondu à une alerte antérieure, n'empêche pas d'écarter le même secret dans une nouvelle alerte : ne pas changer la clé de l'App pendant qu'une alerte est ouverte. Une réponse reçue pendant l'appel de fusion à GitHub arrive trop tard ; cette activité est relancée sans limite, la fenêtre dure donc autant qu'une panne de GitHub. Le journal le dit alors (`securite.reponse_trop_tardive`), parfois à tort : une réponse reçue pendant la lecture des conditions de fusion y figure aussi, alors qu'elle a été prise en compte ; borner l'activité laisserait planer un doute sur une fusion peut-être faite (R1 de la recette n° 3). « Faux positif vérifié » répondu pendant une passe déjà lancée n'atteint pas ses contrôles : la question est reposée une fois (R2).
- **Trace.** Le contrôle nomme à chaque passe les alertes écartées. Une vulnérabilité non critique d'une nouvelle dépendance fait toujours échouer le contrôle : elle se corrige, elle ne s'écarte pas.
- **Projets en cours.** Toute commande nouvelle, retirée ou déplacée passe par `workflow.patched` : fusion retenue, réponse tardive ou trop tardive, motif de clôture, et arrêt des relectures d'une attente déjà signalée (B4 de la recette n° 3 : cette minuterie retirée sans `patched` figeait la session). `patched` est demandé seulement quand la règle change la suite et numéroté par occurrence : une session déjà en attente de fusion applique les règles dès la lecture suivante. Une alerte levée par le code précédent ne porte pas d'empreinte : « Faux positif vérifié » ne l'écarte pas, elle revient une dernière fois à la passe suivante, puis plus ; mais elle attend, elle aussi, une réponse avant la fusion.

## Conséquences

- Le worker a besoin de `gitleaks` et d'`osv-scanner` (variables `CADENCE_CONTROLES_GITLEAKS` et `CADENCE_CONTROLES_OSV_SCANNER`, par défaut sur le `PATH`). Leur absence fait échouer les contrôles concernés, donc les passes : elle se voit tout de suite.
- La CI installe les deux binaires officiels, sommes SHA-256 vérifiées, pour le job d'intégration.
- L'agent simulé écrit sous le préfixe fixe de la première zone de la session et dépose un rapport conforme ; trois comportements nouveaux : `SECRET`, `SECRET_RETIRE`, `TEST_SUPPRIME`.
- Une CI encore en cours à la fin de la passe : artefact absent, contrôle en échec, passe relancée (même comportement que la CI non verte de `faits_passe`).

## Non vérifié

- osv-scanner n'a pas pu être exécuté dans l'environnement de développement de la session ; l'essai réel (`tests/integration/controles/test_outils_reels.py`) passe en CI (2026-12-08) : lecture d'un `uv.lock` minimal, paquets avant/après et vulnérabilité critique de pyyaml 5.3.
- Permission exacte exigée pour lister et télécharger les artefacts avec un jeton d'installation (Actions en lecture d'après la documentation des Apps ; essai réel avec H01).
- Comportement de l'API quand le patch est omis (seuil exact) : traité en lisant le fichier entier.
