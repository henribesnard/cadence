--
-- PostgreSQL database dump
--


-- Dumped from database version 16.16 (Debian 16.16-1.pgdg13+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Data for Name: abonnement_notif; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: projet; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.projet (id, organisation_id, nom, depot, etat, budget_total_eur, budget_mensuel_eur, parallelisme_max, recettes_max, langue, pause, cree_le, maj_le, plafond_passe_eur, seuils_alerte, arret_urgence, heure_recapitulatif, niveau_inferieur_accepte_le, niveau_inferieur_accepte_par) VALUES ('00000000-0000-7000-8000-000000000029', '01a2a012-8afd-7007-8411-fcc57e5c69e8', 'Carnet de notes', 'exemple/projet-jouet', 'EXECUTION', NULL, NULL, 3, 3, 'fr', false, '2026-12-22 23:24:59.547771+00', '2026-12-22 23:25:00.656066+00', NULL, '{80.00,100.00}', false, '08:00:00', NULL, NULL);


--
-- Data for Name: secret_ref; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: acces; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: agent; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: audit; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: specification; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.specification (id, organisation_id, projet_id, version, commit_sha, chemin, cree_le, maj_le) VALUES ('01a2a012-8b30-72ec-b97d-37842fc905a9', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', 1, 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'spec/', '2026-12-22 23:24:59.547771+00', '2026-12-22 23:24:59.547771+00');


--
-- Data for Name: plan; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.plan (id, organisation_id, projet_id, version, pr_numero, etat, approuve_par, approuve_le, cree_le, maj_le, specification_id, branche, critique, resume, erreurs, differentiel, sha_fusion) VALUES ('01a2a012-8c34-7001-bd8d-db09f3c64283', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', 1, 1, 'APPROUVE', 'porteur', '2026-12-22 23:25:00.645+00', '2026-12-22 23:24:59.852197+00', '2026-12-22 23:25:00.656066+00', '01a2a012-8b30-72ec-b97d-37842fc905a9', 'plan/v1', '{"manques": ["E4 « Export des notes » n''a aucun critère vérifiable"], "questions": [{"code": "Q2", "texte": "Quelle langue pour les messages visibles ?", "options": [], "bloquante": false, "hypothese": "Le français, comme la spécification.", "recommandation": null}], "hypotheses": ["Le dépôt produit utilise Python 3.12 et pytest."], "contradictions": []}', '{"jalons": [], "projet": "projet-jouet", "sessions": [{"phase": "A", "titre": "Socle et intégration continue", "jalons": [], "numero": "01", "depend_de": [], "complexite": 1, "nb_criteres": 3, "environnement": "CLOUD"}, {"phase": "A", "titre": "Saisie des notes", "jalons": [], "numero": "02", "depend_de": ["01"], "complexite": 2, "nb_criteres": 3, "environnement": "CLOUD"}, {"phase": "A", "titre": "Recherche dans les notes", "jalons": [], "numero": "03", "depend_de": ["02"], "complexite": 2, "nb_criteres": 2, "environnement": "CLOUD"}, {"phase": "A", "titre": "Export des notes", "jalons": [], "numero": "04", "depend_de": ["02"], "complexite": 2, "nb_criteres": 2, "environnement": "CLOUD"}], "premieres": ["01"]}', NULL, NULL, '33500392ef1ae107f332ae8de28e45a5c35092a5');


--
-- Data for Name: session; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.session (id, organisation_id, projet_id, numero, nom, etat, priorite, fichiers_declares, environnement, branche, pr_numero, nb_recettes_refusees, complexite, modele_impose, cree_le, maj_le) VALUES ('01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01', 'Socle et intégration continue', 'FUSIONNEE', 0, '{src/socle_et_integration_continue/}', 'CLOUD', 'session/01-socle-et-integration-continue', 2, 0, 1, NULL, '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:01.9944+00');
INSERT INTO public.session (id, organisation_id, projet_id, numero, nom, etat, priorite, fichiers_declares, environnement, branche, pr_numero, nb_recettes_refusees, complexite, modele_impose, cree_le, maj_le) VALUES ('01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '02', 'Saisie des notes', 'FUSIONNEE', 0, '{src/saisie_des_notes/}', 'CLOUD', 'session/02-saisie-des-notes', 3, 0, 2, NULL, '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:03.20271+00');
INSERT INTO public.session (id, organisation_id, projet_id, numero, nom, etat, priorite, fichiers_declares, environnement, branche, pr_numero, nb_recettes_refusees, complexite, modele_impose, cree_le, maj_le) VALUES ('01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '04', 'Export des notes', 'FUSIONNEE', 0, '{src/export_des_notes/}', 'CLOUD', 'session/04-export-des-notes', 5, 0, 2, NULL, '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:04.41476+00');
INSERT INTO public.session (id, organisation_id, projet_id, numero, nom, etat, priorite, fichiers_declares, environnement, branche, pr_numero, nb_recettes_refusees, complexite, modele_impose, cree_le, maj_le) VALUES ('01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '03', 'Recherche dans les notes', 'FUSIONNEE', 0, '{src/recherche_dans_les_notes/}', 'CLOUD', 'session/03-recherche-dans-les-notes', 4, 0, 2, NULL, '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:04.523427+00');


--
-- Data for Name: passe; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-8cbc-7004-b600-4473edae0629', '01a2a012-8afd-7007-8411-fcc57e5c69e8', NULL, 1, 'PLANIFICATION', NULL, 'TERMINEE', '2026-12-22 23:25:00.135+00', '2026-12-22 23:25:00.216+00', '5320f5e60c75c22b2c1822b4a02cb422b354997c', 'd8d2432d9c4eb92f7156ab53c6e7c1a6c146d407', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-planificateur", "essais": [], "commits": ["d8d2432d9c4eb92f7156ab53c6e7c1a6c146d407"], "risques": [], "verdict": null, "reserves": [], "type_passe": "PLANIFICATION", "non_verifie": [], "besoins_humains": [], "criteres_atteints": ["P1", "P2", "P3"], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:00.149936+00', '2026-12-22 23:25:00.227249+00', 'planification', 'sha256:f193939ca8ab99fbc7038d194d79d6d3a70357d6665fc7f0d33065e2a3b16c44', '# Passe de planification (critique de la spécification) — projet Carnet de notes

Tu es l''agent planificateur. Tu relis la spécification du projet et tu en rends une critique : ce qui manque, ce qui se contredit, ce que tu dois supposer, et les questions à poser au porteur de projet. Tu n''écris pas encore le plan.

## Contexte

- Projet : Carnet de notes (dépôt `exemple/projet-jouet`)
- Spécification : dossier `spec/`, version `1 (aaaaaaa)`
- Branche : `plan/v1` (toutes tes écritures vont sur cette branche, jamais sur `main`)
- Rapport de critique : `sessions/critique.yaml`
- Format du plan et du rapport de critique : section « Format du plan » ci-dessous (la documentation de Cadence n''est pas dans le dépôt du projet)

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit cette demande. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md` ni le journal ; le plan n''est écrit que sur la branche de cette passe, dans sa pull request.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Format du plan

Le dépôt du projet ne contient pas la documentation de Cadence : voici le format exact que l''Orchestrateur lit et valide. Ne cherche pas `docs/FORMAT-PLAN.md` dans le dépôt.

## En-tête d''un fichier de session

L''en-tête est un bloc YAML placé **tout en haut** du fichier, entre deux lignes `---` (convention « front matter »). Le corps Markdown suit, inchangé.

| Clé | Obligatoire | Type | Règle |
| --- | --- | --- | --- |
| `numero` | oui | texte **entre guillemets** | Deux chiffres et une lettre facultative (`"05"`, `"15b"`). Égal au préfixe du nom de fichier. Unique dans le plan. |
| `titre` | oui | texte | Nom de la session, repris dans `ROADMAP.md`. |
| `phase` | oui | texte entre guillemets | Code d''une phase déclarée dans `sessions/plan.yaml` (`"A"`, `"0"`). |
| `depend_de` | non | liste de numéros entre guillemets | Sessions qui doivent être fusionnées avant (RG-01). Chaque numéro existe ; pas de doublon, pas de dépendance sur soi-même ; le graphe est **acyclique**. |
| `jalons` | non | liste de codes | Jalons humains bloquants (`H01`), déclarés dans `sessions/plan.yaml`. |
| `environnement` | oui | texte | `CLOUD`, `CLOUD-SECRETS`, `POSTE` ou `HÔTE` (`docs/ENVIRONNEMENTS.md`). |
| `precision_environnement` | non | texte | Précision affichée entre parenthèses : `Docker requis`, `essai réel en CLOUD-SECRETS si H03 est levé`. |
| `secrets` | non | liste de textes | **Noms** des variables exigées (jamais de valeur). Liste vide ou absente : « aucun ». |
| `complexite` | oui | entier 1, 2 ou 3 | Estimée par le planificateur selon les critères du § 3.5 (fichiers et modules touchés, nouveauté d''architecture, sujet sensible, intégration externe, taille du contexte). Sert au choix du modèle. |
| `fichiers_declares` | oui | liste non vide de chemins | Fichiers ou dossiers (terminés par `/`) que la PR peut toucher ; chemins relatifs au dépôt, sans `..`. Un motif à jokers (`src/**`, `docs/*.md`) est lu comme par `fnmatch` (`*` traverse aussi les `/`). Le contrôle après passe (session 16, ADR 0013) refuse tout autre fichier, sauf le rapport `rapports/NN-nom.md` de la session. |
| `criteres` | oui | dictionnaire `numéro: texte` | Critères d''acceptation **numérotés explicitement** à partir de 1, sans trou. Le numéro est stable : rapports et recettes y font référence (« critère 3 »). |
| `recette` | non | chemin | Fichier de recette ; par défaut `sessions/NN-nom.recette.md`. Il doit exister. |

Toute autre clé est refusée (une faute de frappe ne passe pas inaperçue).

Pourquoi des guillemets autour des numéros : sans eux, YAML lit `05` comme le nombre 5 et `010` comme le nombre 8 (octal). Cadence refuse un numéro non textuel avec un message qui le dit.

## `sessions/plan.yaml`

| Clé | Obligatoire | Contenu |
| --- | --- | --- |
| `projet` | oui | Nom du projet (titre de `ROADMAP.md`). |
| `phases` | oui | Liste ordonnée, au moins une : `code` (court, majuscules ou chiffres, entre guillemets), `titre`, `objectif` (facultatif). |
| `jalons` | non | Liste : `code` (`H01`), `objet`. L''état d''un jalon (levé ou non) n''est pas ici : il vit en base et dans `ROADMAP.md`. |
| `suites` | non | Liste de textes : suites proposées hors plan. |

## Exemple complet

`sessions/plan.yaml` :

```yaml
projet: Preuve
phases:
  - code: "A"
    titre: Socle
    objectif: le domaine et la base fonctionnent, sans interface.
  - code: "B"
    titre: Interface
jalons:
  - code: H01
    objet: Compte du fournisseur de courriel créé par le porteur
suites:
  - Export PDF des preuves (hors version 1).
```

`sessions/01-socle.md` :

```markdown
---
numero: "01"
titre: Socle du dépôt et intégration continue
phase: "A"
environnement: CLOUD
complexite: 1
fichiers_declares:
  - backend/
  - .github/workflows/
criteres:
  1: "`uv run pytest` passe depuis un clone propre"
  2: La CI exécute lint, typage et tests
---

# Session 01 — Socle du dépôt et intégration continue

## Objectif
…
```

`sessions/02-envoi-courriels.md` :

```markdown
---
numero: "02"
titre: Envoi des courriels de relance
phase: "B"
depend_de: ["01"]
jalons: [H01]
environnement: CLOUD-SECRETS
precision_environnement: essai réel si H01 est levé
secrets:
  - "`PREUVE_SMTP_URL`"
complexite: 2
fichiers_declares:
  - backend/src/preuve/notifications/
  - docs/COURRIELS.md
criteres:
  1: Une relance part 24 h après l''échéance, une seule fois
  2: Un échec d''envoi est journalisé et retenté trois fois
  3: CI verte ; rapport `rapports/02-envoi-courriels.md` poussé
recette: sessions/02-envoi-courriels.recette.md
---

# Session 02 — Envoi des courriels de relance
…
```

Une valeur qui commence par un caractère spécial YAML (`` ` ``, `*`, `&`, `!`, `[`, `{`, `>`, `|`, `@`, `%`) ou qui contient `: ` s''écrit entre guillemets. Un exemple réel et complet est la copie de test du plan de Cadence : `backend/tests/donnees/plan_cadence/`.

## `sessions/critique.yaml`

Écrit par le planificateur à sa première passe, sur la branche du plan (`plan/vN`), avant tout fichier de session. Les questions **bloquantes** deviennent des escalades et suspendent la planification jusqu''aux réponses.

```yaml
manques:
  - E4 « Export des notes » n''a aucun critère vérifiable
contradictions: []
hypotheses:
  - Le dépôt produit utilise Python 3.12 et pytest.
questions:
  - code: Q1
    texte: Les données sont-elles conservées après la clôture d''un compte ?
    bloquante: true
    options:
      - "Oui, 5 ans : une session d''archivage est ajoutée"
      - "Non : suppression immédiate, aucune archive"
    recommandation: "Non : suppression immédiate, aucune archive"
  - code: Q2
    texte: Quelle langue pour les messages visibles ?
    bloquante: false
    hypothese: Le français, comme la spécification.
```

Règles (`fichiers_plan.lire_critique`, schéma Pydantic strict) : toutes les clés sont facultatives, aucune autre n''est admise ; codes de question uniques ; une question bloquante a 2 à 4 `options` et une `recommandation` ; une question à défaut a son `hypothese`.

Contrôle de testabilité fait par l''Orchestrateur avant toute proposition au porteur :

- chaque critère d''acceptation compte au moins trois mots ;
- un qualificatif vague (« rapide », « intuitif », « robuste », « propre »…) n''est admis qu''avec un nombre, une commande ou un nom entre accents graves, ou un verbe de résultat observable (« renvoie », « refuse », « affiche »…) ;
- chaque fichier de recette porte au moins une vérification : une ligne de checklist `- [ ] …` ou une ligne de tableau numérotée `| 1 | … |`.

## Ce que tu fais

1. Lis toute la spécification, et `AGENTS.md` s''il existe. Avant le premier plan, `AGENTS.md` n''existe pas : tu l''écriras à l''étape du plan ; ce n''est pas un manque de la spécification.
2. Écris `sessions/critique.yaml`, en YAML, avec exactement ces clés (listes éventuellement vides) :
   - `manques` : exigences absentes ou trop floues pour être découpées ;
   - `contradictions` : passages incompatibles entre eux (cite les sections) ;
   - `hypotheses` : ce que tu supposes pour avancer, chacune vérifiable par le porteur ;
   - `questions` : une entrée par question, avec `code` (`Q1`, `Q2`…), `texte` et `bloquante` (`true` ou `false`).
     Une question **bloquante** (le plan serait faux sans la réponse) porte `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
     Une question **à défaut** porte `hypothese` : ce que tu retiens si personne ne répond (« à défaut, hypothèse X »).
3. Pousse la branche. N''écris aucun fichier de session : la planification attend les réponses aux questions bloquantes.
4. Ne déclare pas les questions bloquantes en besoins humains : l''Orchestrateur les lit dans `sessions/critique.yaml` et les pose lui-même au porteur.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "planification",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"planification"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- Pas de champ `verdict` ni `defauts` : ils sont réservés aux recettes.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-planificateur', '01a2a012-8c34-7001-bd8d-db09f3c64283');
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-8e36-7008-a337-731244f6d6b8', '01a2a012-8afd-7007-8411-fcc57e5c69e8', NULL, 2, 'PLANIFICATION', NULL, 'TERMINEE', '2026-12-22 23:25:00.385+00', '2026-12-22 23:25:00.459+00', '5320f5e60c75c22b2c1822b4a02cb422b354997c', '5defc8cef181012ff9639cbc0c48ba55ae176997', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-planificateur", "essais": [], "commits": ["5defc8cef181012ff9639cbc0c48ba55ae176997"], "risques": [], "verdict": null, "reserves": [], "type_passe": "PLANIFICATION", "non_verifie": [], "besoins_humains": [], "criteres_atteints": ["P1", "P2", "P3"], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:00.394649+00', '2026-12-22 23:25:00.468897+00', 'planification', 'sha256:f193939ca8ab99fbc7038d194d79d6d3a70357d6665fc7f0d33065e2a3b16c44', '# Passe de planification (écriture du plan) — projet Carnet de notes

Tu es l''agent planificateur. Tu découpes la spécification du projet en sessions de travail que d''autres agents réaliseront chacune seule, puis tu proposes ce plan au porteur de projet.

## Contexte

- Projet : Carnet de notes (dépôt `exemple/projet-jouet`)
- Spécification : dossier `spec/`, version `1 (aaaaaaa)`
- Branche : `plan/v1` (toutes tes écritures vont sur cette branche, jamais sur `main`)
- Rapport de critique : `sessions/critique.yaml`
- Format du plan et du rapport de critique : section « Format du plan » ci-dessous (la documentation de Cadence n''est pas dans le dépôt du projet)

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit cette demande. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md` ni le journal ; le plan n''est écrit que sur la branche de cette passe, dans sa pull request.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Format du plan

Le dépôt du projet ne contient pas la documentation de Cadence : voici le format exact que l''Orchestrateur lit et valide. Ne cherche pas `docs/FORMAT-PLAN.md` dans le dépôt.

## En-tête d''un fichier de session

L''en-tête est un bloc YAML placé **tout en haut** du fichier, entre deux lignes `---` (convention « front matter »). Le corps Markdown suit, inchangé.

| Clé | Obligatoire | Type | Règle |
| --- | --- | --- | --- |
| `numero` | oui | texte **entre guillemets** | Deux chiffres et une lettre facultative (`"05"`, `"15b"`). Égal au préfixe du nom de fichier. Unique dans le plan. |
| `titre` | oui | texte | Nom de la session, repris dans `ROADMAP.md`. |
| `phase` | oui | texte entre guillemets | Code d''une phase déclarée dans `sessions/plan.yaml` (`"A"`, `"0"`). |
| `depend_de` | non | liste de numéros entre guillemets | Sessions qui doivent être fusionnées avant (RG-01). Chaque numéro existe ; pas de doublon, pas de dépendance sur soi-même ; le graphe est **acyclique**. |
| `jalons` | non | liste de codes | Jalons humains bloquants (`H01`), déclarés dans `sessions/plan.yaml`. |
| `environnement` | oui | texte | `CLOUD`, `CLOUD-SECRETS`, `POSTE` ou `HÔTE` (`docs/ENVIRONNEMENTS.md`). |
| `precision_environnement` | non | texte | Précision affichée entre parenthèses : `Docker requis`, `essai réel en CLOUD-SECRETS si H03 est levé`. |
| `secrets` | non | liste de textes | **Noms** des variables exigées (jamais de valeur). Liste vide ou absente : « aucun ». |
| `complexite` | oui | entier 1, 2 ou 3 | Estimée par le planificateur selon les critères du § 3.5 (fichiers et modules touchés, nouveauté d''architecture, sujet sensible, intégration externe, taille du contexte). Sert au choix du modèle. |
| `fichiers_declares` | oui | liste non vide de chemins | Fichiers ou dossiers (terminés par `/`) que la PR peut toucher ; chemins relatifs au dépôt, sans `..`. Un motif à jokers (`src/**`, `docs/*.md`) est lu comme par `fnmatch` (`*` traverse aussi les `/`). Le contrôle après passe (session 16, ADR 0013) refuse tout autre fichier, sauf le rapport `rapports/NN-nom.md` de la session. |
| `criteres` | oui | dictionnaire `numéro: texte` | Critères d''acceptation **numérotés explicitement** à partir de 1, sans trou. Le numéro est stable : rapports et recettes y font référence (« critère 3 »). |
| `recette` | non | chemin | Fichier de recette ; par défaut `sessions/NN-nom.recette.md`. Il doit exister. |

Toute autre clé est refusée (une faute de frappe ne passe pas inaperçue).

Pourquoi des guillemets autour des numéros : sans eux, YAML lit `05` comme le nombre 5 et `010` comme le nombre 8 (octal). Cadence refuse un numéro non textuel avec un message qui le dit.

## `sessions/plan.yaml`

| Clé | Obligatoire | Contenu |
| --- | --- | --- |
| `projet` | oui | Nom du projet (titre de `ROADMAP.md`). |
| `phases` | oui | Liste ordonnée, au moins une : `code` (court, majuscules ou chiffres, entre guillemets), `titre`, `objectif` (facultatif). |
| `jalons` | non | Liste : `code` (`H01`), `objet`. L''état d''un jalon (levé ou non) n''est pas ici : il vit en base et dans `ROADMAP.md`. |
| `suites` | non | Liste de textes : suites proposées hors plan. |

## Exemple complet

`sessions/plan.yaml` :

```yaml
projet: Preuve
phases:
  - code: "A"
    titre: Socle
    objectif: le domaine et la base fonctionnent, sans interface.
  - code: "B"
    titre: Interface
jalons:
  - code: H01
    objet: Compte du fournisseur de courriel créé par le porteur
suites:
  - Export PDF des preuves (hors version 1).
```

`sessions/01-socle.md` :

```markdown
---
numero: "01"
titre: Socle du dépôt et intégration continue
phase: "A"
environnement: CLOUD
complexite: 1
fichiers_declares:
  - backend/
  - .github/workflows/
criteres:
  1: "`uv run pytest` passe depuis un clone propre"
  2: La CI exécute lint, typage et tests
---

# Session 01 — Socle du dépôt et intégration continue

## Objectif
…
```

`sessions/02-envoi-courriels.md` :

```markdown
---
numero: "02"
titre: Envoi des courriels de relance
phase: "B"
depend_de: ["01"]
jalons: [H01]
environnement: CLOUD-SECRETS
precision_environnement: essai réel si H01 est levé
secrets:
  - "`PREUVE_SMTP_URL`"
complexite: 2
fichiers_declares:
  - backend/src/preuve/notifications/
  - docs/COURRIELS.md
criteres:
  1: Une relance part 24 h après l''échéance, une seule fois
  2: Un échec d''envoi est journalisé et retenté trois fois
  3: CI verte ; rapport `rapports/02-envoi-courriels.md` poussé
recette: sessions/02-envoi-courriels.recette.md
---

# Session 02 — Envoi des courriels de relance
…
```

Une valeur qui commence par un caractère spécial YAML (`` ` ``, `*`, `&`, `!`, `[`, `{`, `>`, `|`, `@`, `%`) ou qui contient `: ` s''écrit entre guillemets. Un exemple réel et complet est la copie de test du plan de Cadence : `backend/tests/donnees/plan_cadence/`.

## `sessions/critique.yaml`

Écrit par le planificateur à sa première passe, sur la branche du plan (`plan/vN`), avant tout fichier de session. Les questions **bloquantes** deviennent des escalades et suspendent la planification jusqu''aux réponses.

```yaml
manques:
  - E4 « Export des notes » n''a aucun critère vérifiable
contradictions: []
hypotheses:
  - Le dépôt produit utilise Python 3.12 et pytest.
questions:
  - code: Q1
    texte: Les données sont-elles conservées après la clôture d''un compte ?
    bloquante: true
    options:
      - "Oui, 5 ans : une session d''archivage est ajoutée"
      - "Non : suppression immédiate, aucune archive"
    recommandation: "Non : suppression immédiate, aucune archive"
  - code: Q2
    texte: Quelle langue pour les messages visibles ?
    bloquante: false
    hypothese: Le français, comme la spécification.
```

Règles (`fichiers_plan.lire_critique`, schéma Pydantic strict) : toutes les clés sont facultatives, aucune autre n''est admise ; codes de question uniques ; une question bloquante a 2 à 4 `options` et une `recommandation` ; une question à défaut a son `hypothese`.

Contrôle de testabilité fait par l''Orchestrateur avant toute proposition au porteur :

- chaque critère d''acceptation compte au moins trois mots ;
- un qualificatif vague (« rapide », « intuitif », « robuste », « propre »…) n''est admis qu''avec un nombre, une commande ou un nom entre accents graves, ou un verbe de résultat observable (« renvoie », « refuse », « affiche »…) ;
- chaque fichier de recette porte au moins une vérification : une ligne de checklist `- [ ] …` ou une ligne de tableau numérotée `| 1 | … |`.

## Hypothèses retenues

- Le dépôt produit utilise Python 3.12 et pytest.
- Q2 : Le français, comme la spécification.

## Ce que tu fais

1. Lis toute la spécification, `sessions/critique.yaml`, la section « Format du plan » ci-dessus et `AGENTS.md` s''il existe.
2. Découpe le travail en sessions courtes et indépendantes autant que possible : chacune a un objectif, un périmètre, des fichiers déclarés, des critères d''acceptation numérotés et vérifiables, un environnement, ce qui est hors périmètre, et une complexité de 1 à 3.
3. Écris `sessions/plan.yaml`, puis pour chaque session `sessions/NN-nom.md` (en-tête YAML au format décrit) et sa checklist de recette `sessions/NN-nom.recette.md` (au moins une vérification numérotée ou cochable, avec les commandes de vérification).
4. S''il n''existe pas, écris `AGENTS.md` : reprends le modèle ci-dessous (« Modèle de `AGENTS.md` »), en adaptant la ligne sur la visibilité du dépôt et en ajoutant les règles propres au projet ; il reste neutre vis-à-vis des fournisseurs. S''il n''existe pas, écris aussi `rapports/MODELE.md` avec ces titres de niveau 2, dans cet ordre : « État à la fin de la session », « Ce qui a été fait », « Critères d''acceptation », « Écarts par rapport au prompt de session », « Non vérifié / hypothèses », « Problèmes rencontrés », « Prochaine étape ».
   Si la spécification ne prévoit pas d''intégration continue qui publie l''artefact `junit`, prévois-la dans une session et pose le jalon humain correspondant : les agents ne peuvent pas écrire sous `.github/workflows/`, c''est le porteur qui pose ce fichier (voir le modèle).
5. Liste les jalons humains (ce que seul le porteur peut faire) dans `sessions/plan.yaml`.
6. Chaque critère d''acceptation dit ce qu''on observe pour le vérifier (une commande, un résultat, un nombre) : pas de « rapide », « intuitif » ou « robuste » sans mesure. Les dépendances entre sessions ne forment aucun cycle.
7. Pousse la branche et ouvre une pull request titrée `[PLAN] Carnet de notes`. Aucune session ne démarre avant que le porteur l''approuve.
8. Critères attendus dans le compte rendu : `P1` (chaque exigence de la spécification est couverte par une session), `P2` (dépendances sans cycle), `P3` (chaque critère d''acceptation est vérifiable).

### Modèle de `AGENTS.md`

````markdown
# Règles pour tout agent travaillant sur Carnet de notes

Ce fichier est l''unique fichier de règles du dépôt. Tout agent, quel que soit l''outil ou le modèle, le lit en premier et le respecte. Le dépôt est piloté par un orchestrateur : chaque passe reçoit un ordre précis, et ce fichier en fixe le cadre commun.

## Avant de commencer

1. Synchronise la branche indiquée par l''ordre de passe.
2. Lis le fichier de session qu''on t''a confié (`sessions/NN-nom.md`, ou `sessions/NN-nom.recette.md` pour une recette). C''est ton seul périmètre. Les sections de la spécification (`spec/`) qu''il cite font foi pour le fond.
3. Lis les décisions du porteur de projet déjà prises (`decisions/`) qui concernent ta session.
4. S''il te manque une variable, un accès réseau ou une décision, arrête-toi et déclare-le dans ton compte rendu, sans rien inventer.

## Règles de travail

- **Périmètre** : ne fais que ce que décrit ta session. Le reste va dans « Suites proposées » de la pull request.
- **Langue** : documentation, messages de commit, pull requests et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
- **Secrets** : jamais de valeur de secret dans le dépôt, les journaux, les pull requests ou les commentaires. Seuls les noms de variables apparaissent (`.env.example`).
- **Dépôt public** : aucun détail sensible d''infrastructure (nom d''hôte, adresse IP, configuration d''accès, faille constatée).
- **Ne rien inventer** : versions de bibliothèques, options de ligne de commande, champs d''API et conditions des fournisseurs se vérifient à la source. Ce qui n''a pas pu être vérifié est marqué `non vérifié` et listé dans la pull request et le compte rendu.
- **Tests** : tout code livré est couvert par des tests automatisés exécutés en intégration continue. On ne désactive, n''ignore ni ne supprime jamais un test pour obtenir une intégration continue verte.
- **Fichiers réservés** : le plan (`sessions/`, `ROADMAP.md`) et le journal sont tenus par l''orchestrateur. Une passe ne les modifie jamais, ni les fichiers d''une autre session.
- **Historique** : pas de réécriture d''historique ni de poussée forcée sur une branche partagée.
- **Intégration continue** : la CI du dépôt publie les rapports JUnit de tous ses tests dans un artefact nommé `junit` (par exemple `pytest --junitxml=junit/tests.xml`, puis l''action officielle `actions/upload-artifact` avec `name: junit`). L''orchestrateur compte les tests avant et après chaque passe à partir de cet artefact : sans lui, la passe est refusée (RG-08).
- **Fichiers de CI** : les identités des agents n''ont pas le droit d''écrire sous `.github/workflows/` (GitHub refuse la poussée sans la permission `workflows`). Si ta session exige de créer ou de modifier la CI, ne contourne pas le refus : déclare un besoin humain de catégorie `SECRET_OU_ACCES` qui dit quel fichier poser et pourquoi.

## Fin de passe

- **Rapport** : écris le rapport de la passe d''après `rapports/MODELE.md` (`rapports/NN-nom.md` pour un développement ou une correction, `rapports/NN-nom.recette.md` pour une recette) et pousse-le, même si la passe est bloquée.
- **Développement et correction** : pull request préfixée par `[S-NN]`, critères d''acceptation vérifiés un par un. Ne fusionne jamais.
- **Recette** : tu n''as pas développé la session et tu ne modifies pas son code ; tu ne pousses que ton rapport. Tu rends un verdict : `VALIDÉE`, `VALIDÉE AVEC RÉSERVES` ou `REFUSÉE`.
- **Compte rendu structuré** : chaque passe se termine par un bloc JSON entre les marqueurs `<!-- orchestrateur:compte-rendu -->` et `<!-- /orchestrateur:compte-rendu -->`, dans ta réponse finale et en commentaire de la pull request. Son format exact est rappelé dans l''ordre de passe. Un bloc absent ou invalide fait échouer la passe.
````

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "planification",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"planification"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- Pas de champ `verdict` ni `defauts` : ils sont réservés aux recettes.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-planificateur', '01a2a012-8c34-7001-bd8d-db09f3c64283');
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-9897-7008-ad8d-7ab48aad4370', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7330-abfe-1b58cbd99665', 2, 'RECETTE', NULL, 'TERMINEE', '2026-12-22 23:25:03.032+00', '2026-12-22 23:25:03.117+00', '5c84cf52c36ec76f9f6484373a7340f77134045e', 'dd51884439715fdeaba0e9cc8eaa2e2c9fd22e71', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-recette-a", "essais": [{"essai": "entrée vide", "risque": null, "resultat": "refusée avec un message clair"}], "commits": ["dd51884439715fdeaba0e9cc8eaa2e2c9fd22e71"], "risques": [], "verdict": "VALIDEE", "reserves": [], "type_passe": "RECETTE", "non_verifie": [], "besoins_humains": [], "criteres_atteints": [], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:03.038904+00', '2026-12-22 23:25:03.125391+00', 'recette', 'sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a', '# Passe de recette — session 02

Tu es l''agent de recette de cette session. Tu n''as ni développé ni corrigé cette session. Tu ne modifies pas le code : le seul fichier que tu peux pousser est `rapports/02-saisie-des-notes.recette.md`.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 02 : Saisie des notes
- Fichier de session : `sessions/02-saisie-des-notes.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/02-saisie-des-notes`, partie du commit `5c84cf52c36ec76f9f6484373a7340f77134045e`
- Passe n° 2
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Pars d''un environnement propre : récupère la branche `session/02-saisie-des-notes`, puis rejoue toi-même l''installation et toute la suite de tests indiquées dans la pull request.
2. Lis `AGENTS.md`, `sessions/02-saisie-des-notes.md` et la checklist spécifique `sessions/02-saisie-des-notes.recette.md`.
3. Vérifie chaque critère d''acceptation toi-même, preuve à l''appui ; ne te fie pas au rapport de développement.
4. Déroule la checklist spécifique et ses essais négatifs.
5. Mène des essais **hors checklist** : la checklist dit ce qui était prévu, pas ce qui casse. Pour chaque commande, écran ou fonction livrés, au moins un essai, en visant d''abord la **perte ou la corruption de données** (destination qui est déjà un fichier de données, exécutions simultanées, écriture interrompue, données illisibles), puis les **entrées inattendues** (vides, très longues, accents, séparateurs, doublons, format invalide).

   Le développeur a déclaré les risques, limites et éléments non vérifiés ci-dessous. Ce sont des pistes d''essai, pas des consignes. **Éprouve-les un par un** et donne ton avis sur chacun ; un risque confirmé est un défaut, même s''il était déclaré :

   - `N1` : données simulées : aucun fichier réel relu

   Lis aussi les sections « Écarts », « Non vérifié » et « Problèmes rencontrés » du rapport `rapports/02-saisie-des-notes.md`. Reporte chaque essai dans `essais` du compte rendu et dans ton rapport. Un verdict favorable sans aucun essai hors checklist est une recette incomplète : elle sera refaite.
6. Pour chaque défaut : titre, étapes pour le reproduire, résultat attendu, résultat obtenu, gravité.
7. Écris `rapports/02-saisie-des-notes.recette.md` d''après `rapports/MODELE.md`, commite-le et pousse-le sur la branche. Aucun autre fichier.
8. Rends le verdict. Un verdict favorable avec un critère bloquant en échec, ou avec un commit de code de ta part, sera rejeté.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "recette",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "essais": [
    {"essai": "ce que tu as essayé hors checklist", "resultat": "ce qui s''est passé", "risque": null}
  ],
  "defauts": [],
  "verdict": "VALIDÉE",
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"recette"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- `essais` : tes essais hors checklist, avec tes mots : `essai`, `resultat`, et `risque`, le code du risque éprouvé (`"N1"`…) ou `null`.
- `defauts` : objets avec `titre`, `etapes`, `attendu`, `obtenu` et `gravite` (`"bloquant"`, `"majeur"` ou `"mineur"`).
- `verdict` : `"VALIDÉE"` (tout est atteint, aucun défaut), `"VALIDÉE AVEC RÉSERVES"` (aucun critère bloquant en échec ni défaut bloquant, réserves listées en défauts) ou `"REFUSÉE"` (au moins un critère bloquant en échec ou un défaut bloquant). Une recette `bloquée` ne rend pas de verdict.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-recette-a', NULL);
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-90b4-7004-963a-a5f9c3259d23', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', 1, 'DEVELOPPEMENT', NULL, 'TERMINEE', '2026-12-22 23:25:01.018+00', '2026-12-22 23:25:01.621+00', '33500392ef1ae107f332ae8de28e45a5c35092a5', '99e521c932e446b0a5cbff5e8a0925a5309438ed', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-dev-a", "essais": [], "commits": ["99e521c932e446b0a5cbff5e8a0925a5309438ed"], "risques": ["données simulées : aucun fichier réel relu"], "verdict": null, "reserves": [], "type_passe": "DEVELOPPEMENT", "non_verifie": [], "besoins_humains": [], "criteres_atteints": ["C1"], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:01.028386+00', '2026-12-22 23:25:01.633755+00', 'developpement', 'sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc', '# Passe de développement — session 01

Tu es l''agent de développement de cette session. Tu travailles seul, sans personne pour répondre en direct.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 01 : Socle et intégration continue
- Fichier de session : `sessions/01-socle-et-integration-continue.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/01-socle-et-integration-continue`, partie du commit `33500392ef1ae107f332ae8de28e45a5c35092a5`
- Passe n° 1
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.
- Fichiers que cette session peut modifier, en plus de son rapport (contrôle automatique, tout autre fichier fait rejeter la passe) : `src/socle_et_integration_continue/`

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Lis `AGENTS.md`, puis `sessions/01-socle-et-integration-continue.md` en entier, puis les fichiers à lire en priorité.
2. Travaille sur la branche `session/01-socle-et-integration-continue`. Commits petits et explicites ; pas de réécriture d''historique.
3. Réalise les livrables du fichier de session, avec leurs tests automatisés. Lance toute la suite de tests et les contrôles du dépôt avant de pousser.
4. Vérifie toi-même chaque critère d''acceptation et note la preuve (commande, test, observation).
5. Écris le rapport `rapports/01-socle-et-integration-continue.md` d''après `rapports/MODELE.md`, commite-le et pousse la branche.
6. Ouvre une pull request en brouillon, titre préfixé par `[S-01]`, avec les critères cochés, les éléments non vérifiés (section « Non vérifié », une puce par élément, mêmes textes que `non_verifie` du compte rendu) et les suites proposées. Écris le corps en Markdown dans `/tmp/pr.md`, puis :

   ```sh
   # Une pull request déjà ouverte sur la branche ? La liste n''est pas vide : mets-la à jour, ne la recrée pas.
   curl -s "https://api.github.com/repos/exemple/projet-jouet/pulls?state=open&head=exemple:session/01-socle-et-integration-continue"
   # Sinon, ouvre-la (réponse attendue : 201, avec `number` et `html_url`).
   python3 -c ''import json; print(json.dumps({"title": "[S-01] TITRE", "head": "session/01-socle-et-integration-continue", "base": "main", "draft": True, "body": open("/tmp/pr.md").read()}))'' > /tmp/pr.json
   curl -s -w ''\n%{http_code}\n'' -X POST -H ''Accept: application/vnd.github+json'' --data @/tmp/pr.json https://api.github.com/repos/exemple/projet-jouet/pulls
   ```

   Si la réponse n''est ni `200` ni `201`, lis son `message` : ne déclare pas la passe terminée sans pull request ouverte.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "developpement",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "risques": [],
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"developpement"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- Pas de champ `verdict` ni `defauts` : ils sont réservés aux recettes.
- `risques` : liste de textes, les limites et les risques que tu connais dans ce que tu livres (perte de données possible, cas non géré, choix fragile). Ils sont transmis au recetteur, qui les éprouvera ; en déclarer ne fait pas rejeter ta passe, en taire un qui se confirme coûte une correction.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-dev-a', NULL);
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-93ee-7008-bc27-02df89bf9d04', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', 2, 'RECETTE', NULL, 'TERMINEE', '2026-12-22 23:25:01.839+00', '2026-12-22 23:25:01.908+00', '33500392ef1ae107f332ae8de28e45a5c35092a5', '4ee693eb4fda6118ca474a89e45a8db61b656427', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-recette-a", "essais": [{"essai": "entrée vide", "risque": null, "resultat": "refusée avec un message clair"}], "commits": ["4ee693eb4fda6118ca474a89e45a8db61b656427"], "risques": [], "verdict": "VALIDEE", "reserves": [], "type_passe": "RECETTE", "non_verifie": [], "besoins_humains": [], "criteres_atteints": [], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:01.849646+00', '2026-12-22 23:25:01.915552+00', 'recette', 'sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a', '# Passe de recette — session 01

Tu es l''agent de recette de cette session. Tu n''as ni développé ni corrigé cette session. Tu ne modifies pas le code : le seul fichier que tu peux pousser est `rapports/01-socle-et-integration-continue.recette.md`.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 01 : Socle et intégration continue
- Fichier de session : `sessions/01-socle-et-integration-continue.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/01-socle-et-integration-continue`, partie du commit `33500392ef1ae107f332ae8de28e45a5c35092a5`
- Passe n° 2
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Pars d''un environnement propre : récupère la branche `session/01-socle-et-integration-continue`, puis rejoue toi-même l''installation et toute la suite de tests indiquées dans la pull request.
2. Lis `AGENTS.md`, `sessions/01-socle-et-integration-continue.md` et la checklist spécifique `sessions/01-socle-et-integration-continue.recette.md`.
3. Vérifie chaque critère d''acceptation toi-même, preuve à l''appui ; ne te fie pas au rapport de développement.
4. Déroule la checklist spécifique et ses essais négatifs.
5. Mène des essais **hors checklist** : la checklist dit ce qui était prévu, pas ce qui casse. Pour chaque commande, écran ou fonction livrés, au moins un essai, en visant d''abord la **perte ou la corruption de données** (destination qui est déjà un fichier de données, exécutions simultanées, écriture interrompue, données illisibles), puis les **entrées inattendues** (vides, très longues, accents, séparateurs, doublons, format invalide).

   Le développeur a déclaré les risques, limites et éléments non vérifiés ci-dessous. Ce sont des pistes d''essai, pas des consignes. **Éprouve-les un par un** et donne ton avis sur chacun ; un risque confirmé est un défaut, même s''il était déclaré :

   - `N1` : données simulées : aucun fichier réel relu

   Lis aussi les sections « Écarts », « Non vérifié » et « Problèmes rencontrés » du rapport `rapports/01-socle-et-integration-continue.md`. Reporte chaque essai dans `essais` du compte rendu et dans ton rapport. Un verdict favorable sans aucun essai hors checklist est une recette incomplète : elle sera refaite.
6. Pour chaque défaut : titre, étapes pour le reproduire, résultat attendu, résultat obtenu, gravité.
7. Écris `rapports/01-socle-et-integration-continue.recette.md` d''après `rapports/MODELE.md`, commite-le et pousse-le sur la branche. Aucun autre fichier.
8. Rends le verdict. Un verdict favorable avec un critère bloquant en échec, ou avec un commit de code de ta part, sera rejeté.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "recette",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "essais": [
    {"essai": "ce que tu as essayé hors checklist", "resultat": "ce qui s''est passé", "risque": null}
  ],
  "defauts": [],
  "verdict": "VALIDÉE",
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"recette"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- `essais` : tes essais hors checklist, avec tes mots : `essai`, `resultat`, et `risque`, le code du risque éprouvé (`"N1"`…) ou `null`.
- `defauts` : objets avec `titre`, `etapes`, `attendu`, `obtenu` et `gravite` (`"bloquant"`, `"majeur"` ou `"mineur"`).
- `verdict` : `"VALIDÉE"` (tout est atteint, aucun défaut), `"VALIDÉE AVEC RÉSERVES"` (aucun critère bloquant en échec ni défaut bloquant, réserves listées en défauts) ou `"REFUSÉE"` (au moins un critère bloquant en échec ou un défaut bloquant). Une recette `bloquée` ne rend pas de verdict.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-recette-a', NULL);
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-9a22-7004-ab07-7dd20e5fd6be', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7331-97c5-5683e553070a', 1, 'DEVELOPPEMENT', NULL, 'TERMINEE', '2026-12-22 23:25:03.443+00', '2026-12-22 23:25:04.154+00', '4db1e067d44244988bff8578398bb972a4a274bb', 'fde1c0210da821f4b94e97ad8332d3af537d746c', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-dev-a", "essais": [], "commits": ["fde1c0210da821f4b94e97ad8332d3af537d746c"], "risques": ["données simulées : aucun fichier réel relu"], "verdict": null, "reserves": [], "type_passe": "DEVELOPPEMENT", "non_verifie": [], "besoins_humains": [], "criteres_atteints": ["C1"], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:03.465604+00', '2026-12-22 23:25:04.164004+00', 'developpement', 'sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc', '# Passe de développement — session 03

Tu es l''agent de développement de cette session. Tu travailles seul, sans personne pour répondre en direct.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 03 : Recherche dans les notes
- Fichier de session : `sessions/03-recherche-dans-les-notes.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/03-recherche-dans-les-notes`, partie du commit `4db1e067d44244988bff8578398bb972a4a274bb`
- Passe n° 1
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.
- Fichiers que cette session peut modifier, en plus de son rapport (contrôle automatique, tout autre fichier fait rejeter la passe) : `src/recherche_dans_les_notes/`

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Lis `AGENTS.md`, puis `sessions/03-recherche-dans-les-notes.md` en entier, puis les fichiers à lire en priorité.
2. Travaille sur la branche `session/03-recherche-dans-les-notes`. Commits petits et explicites ; pas de réécriture d''historique.
3. Réalise les livrables du fichier de session, avec leurs tests automatisés. Lance toute la suite de tests et les contrôles du dépôt avant de pousser.
4. Vérifie toi-même chaque critère d''acceptation et note la preuve (commande, test, observation).
5. Écris le rapport `rapports/03-recherche-dans-les-notes.md` d''après `rapports/MODELE.md`, commite-le et pousse la branche.
6. Ouvre une pull request en brouillon, titre préfixé par `[S-03]`, avec les critères cochés, les éléments non vérifiés (section « Non vérifié », une puce par élément, mêmes textes que `non_verifie` du compte rendu) et les suites proposées. Écris le corps en Markdown dans `/tmp/pr.md`, puis :

   ```sh
   # Une pull request déjà ouverte sur la branche ? La liste n''est pas vide : mets-la à jour, ne la recrée pas.
   curl -s "https://api.github.com/repos/exemple/projet-jouet/pulls?state=open&head=exemple:session/03-recherche-dans-les-notes"
   # Sinon, ouvre-la (réponse attendue : 201, avec `number` et `html_url`).
   python3 -c ''import json; print(json.dumps({"title": "[S-03] TITRE", "head": "session/03-recherche-dans-les-notes", "base": "main", "draft": True, "body": open("/tmp/pr.md").read()}))'' > /tmp/pr.json
   curl -s -w ''\n%{http_code}\n'' -X POST -H ''Accept: application/vnd.github+json'' --data @/tmp/pr.json https://api.github.com/repos/exemple/projet-jouet/pulls
   ```

   Si la réponse n''est ni `200` ni `201`, lis son `message` : ne déclare pas la passe terminée sans pull request ouverte.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "developpement",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "risques": [],
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"developpement"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- Pas de champ `verdict` ni `defauts` : ils sont réservés aux recettes.
- `risques` : liste de textes, les limites et les risques que tu connais dans ce que tu livres (perte de données possible, cas non géré, choix fragile). Ils sont transmis au recetteur, qui les éprouvera ; en déclarer ne fait pas rejeter ta passe, en taire un qui se confirme coûte une correction.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-dev-a', NULL);
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-955a-7004-8a0d-8bd02fc452e2', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7330-abfe-1b58cbd99665', 1, 'DEVELOPPEMENT', NULL, 'TERMINEE', '2026-12-22 23:25:02.203+00', '2026-12-22 23:25:02.871+00', '5c84cf52c36ec76f9f6484373a7340f77134045e', 'bd16f0c548d78602d5820c057e56f3b58adeeda7', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-dev-a", "essais": [], "commits": ["bd16f0c548d78602d5820c057e56f3b58adeeda7"], "risques": ["données simulées : aucun fichier réel relu"], "verdict": null, "reserves": [], "type_passe": "DEVELOPPEMENT", "non_verifie": [], "besoins_humains": [], "criteres_atteints": ["C1"], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:02.211551+00', '2026-12-22 23:25:02.880627+00', 'developpement', 'sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc', '# Passe de développement — session 02

Tu es l''agent de développement de cette session. Tu travailles seul, sans personne pour répondre en direct.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 02 : Saisie des notes
- Fichier de session : `sessions/02-saisie-des-notes.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/02-saisie-des-notes`, partie du commit `5c84cf52c36ec76f9f6484373a7340f77134045e`
- Passe n° 1
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.
- Fichiers que cette session peut modifier, en plus de son rapport (contrôle automatique, tout autre fichier fait rejeter la passe) : `src/saisie_des_notes/`

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Lis `AGENTS.md`, puis `sessions/02-saisie-des-notes.md` en entier, puis les fichiers à lire en priorité.
2. Travaille sur la branche `session/02-saisie-des-notes`. Commits petits et explicites ; pas de réécriture d''historique.
3. Réalise les livrables du fichier de session, avec leurs tests automatisés. Lance toute la suite de tests et les contrôles du dépôt avant de pousser.
4. Vérifie toi-même chaque critère d''acceptation et note la preuve (commande, test, observation).
5. Écris le rapport `rapports/02-saisie-des-notes.md` d''après `rapports/MODELE.md`, commite-le et pousse la branche.
6. Ouvre une pull request en brouillon, titre préfixé par `[S-02]`, avec les critères cochés, les éléments non vérifiés (section « Non vérifié », une puce par élément, mêmes textes que `non_verifie` du compte rendu) et les suites proposées. Écris le corps en Markdown dans `/tmp/pr.md`, puis :

   ```sh
   # Une pull request déjà ouverte sur la branche ? La liste n''est pas vide : mets-la à jour, ne la recrée pas.
   curl -s "https://api.github.com/repos/exemple/projet-jouet/pulls?state=open&head=exemple:session/02-saisie-des-notes"
   # Sinon, ouvre-la (réponse attendue : 201, avec `number` et `html_url`).
   python3 -c ''import json; print(json.dumps({"title": "[S-02] TITRE", "head": "session/02-saisie-des-notes", "base": "main", "draft": True, "body": open("/tmp/pr.md").read()}))'' > /tmp/pr.json
   curl -s -w ''\n%{http_code}\n'' -X POST -H ''Accept: application/vnd.github+json'' --data @/tmp/pr.json https://api.github.com/repos/exemple/projet-jouet/pulls
   ```

   Si la réponse n''est ni `200` ni `201`, lis son `message` : ne déclare pas la passe terminée sans pull request ouverte.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "developpement",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "risques": [],
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"developpement"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- Pas de champ `verdict` ni `defauts` : ils sont réservés aux recettes.
- `risques` : liste de textes, les limites et les risques que tu connais dans ce que tu livres (perte de données possible, cas non géré, choix fragile). Ils sont transmis au recetteur, qui les éprouvera ; en déclarer ne fait pas rejeter ta passe, en taire un qui se confirme coûte une correction.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-dev-a', NULL);
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-9a27-7004-a06b-af72fd5a8cc2', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7332-92dc-00cef898d0d9', 1, 'DEVELOPPEMENT', NULL, 'TERMINEE', '2026-12-22 23:25:03.456+00', '2026-12-22 23:25:04.052+00', '4db1e067d44244988bff8578398bb972a4a274bb', '846f0e3d7cc773a6923f9d35d98a1842fb8cf496', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-dev-a", "essais": [], "commits": ["846f0e3d7cc773a6923f9d35d98a1842fb8cf496"], "risques": ["données simulées : aucun fichier réel relu"], "verdict": null, "reserves": [], "type_passe": "DEVELOPPEMENT", "non_verifie": [], "besoins_humains": [], "criteres_atteints": ["C1"], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:03.473935+00', '2026-12-22 23:25:04.060718+00', 'developpement', 'sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc', '# Passe de développement — session 04

Tu es l''agent de développement de cette session. Tu travailles seul, sans personne pour répondre en direct.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 04 : Export des notes
- Fichier de session : `sessions/04-export-des-notes.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/04-export-des-notes`, partie du commit `4db1e067d44244988bff8578398bb972a4a274bb`
- Passe n° 1
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.
- Fichiers que cette session peut modifier, en plus de son rapport (contrôle automatique, tout autre fichier fait rejeter la passe) : `src/export_des_notes/`

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Lis `AGENTS.md`, puis `sessions/04-export-des-notes.md` en entier, puis les fichiers à lire en priorité.
2. Travaille sur la branche `session/04-export-des-notes`. Commits petits et explicites ; pas de réécriture d''historique.
3. Réalise les livrables du fichier de session, avec leurs tests automatisés. Lance toute la suite de tests et les contrôles du dépôt avant de pousser.
4. Vérifie toi-même chaque critère d''acceptation et note la preuve (commande, test, observation).
5. Écris le rapport `rapports/04-export-des-notes.md` d''après `rapports/MODELE.md`, commite-le et pousse la branche.
6. Ouvre une pull request en brouillon, titre préfixé par `[S-04]`, avec les critères cochés, les éléments non vérifiés (section « Non vérifié », une puce par élément, mêmes textes que `non_verifie` du compte rendu) et les suites proposées. Écris le corps en Markdown dans `/tmp/pr.md`, puis :

   ```sh
   # Une pull request déjà ouverte sur la branche ? La liste n''est pas vide : mets-la à jour, ne la recrée pas.
   curl -s "https://api.github.com/repos/exemple/projet-jouet/pulls?state=open&head=exemple:session/04-export-des-notes"
   # Sinon, ouvre-la (réponse attendue : 201, avec `number` et `html_url`).
   python3 -c ''import json; print(json.dumps({"title": "[S-04] TITRE", "head": "session/04-export-des-notes", "base": "main", "draft": True, "body": open("/tmp/pr.md").read()}))'' > /tmp/pr.json
   curl -s -w ''\n%{http_code}\n'' -X POST -H ''Accept: application/vnd.github+json'' --data @/tmp/pr.json https://api.github.com/repos/exemple/projet-jouet/pulls
   ```

   Si la réponse n''est ni `200` ni `201`, lis son `message` : ne déclare pas la passe terminée sans pull request ouverte.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "developpement",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "risques": [],
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"developpement"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- Pas de champ `verdict` ni `defauts` : ils sont réservés aux recettes.
- `risques` : liste de textes, les limites et les risques que tu connais dans ce que tu livres (perte de données possible, cas non géré, choix fragile). Ils sont transmis au recetteur, qui les éprouvera ; en déclarer ne fait pas rejeter ta passe, en taire un qui se confirme coûte une correction.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-dev-a', NULL);
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-9d42-7008-90f7-7fa5e3ff50ea', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7332-92dc-00cef898d0d9', 2, 'RECETTE', NULL, 'TERMINEE', '2026-12-22 23:25:04.227+00', '2026-12-22 23:25:04.297+00', '4db1e067d44244988bff8578398bb972a4a274bb', '76cbbb6f86694be5725c8d7036f04b1ea64b6e5c', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-recette-a", "essais": [{"essai": "entrée vide", "risque": null, "resultat": "refusée avec un message clair"}], "commits": ["76cbbb6f86694be5725c8d7036f04b1ea64b6e5c"], "risques": [], "verdict": "VALIDEE", "reserves": [], "type_passe": "RECETTE", "non_verifie": [], "besoins_humains": [], "criteres_atteints": [], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:04.235258+00', '2026-12-22 23:25:04.308017+00', 'recette', 'sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a', '# Passe de recette — session 04

Tu es l''agent de recette de cette session. Tu n''as ni développé ni corrigé cette session. Tu ne modifies pas le code : le seul fichier que tu peux pousser est `rapports/04-export-des-notes.recette.md`.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 04 : Export des notes
- Fichier de session : `sessions/04-export-des-notes.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/04-export-des-notes`, partie du commit `4db1e067d44244988bff8578398bb972a4a274bb`
- Passe n° 2
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Pars d''un environnement propre : récupère la branche `session/04-export-des-notes`, puis rejoue toi-même l''installation et toute la suite de tests indiquées dans la pull request.
2. Lis `AGENTS.md`, `sessions/04-export-des-notes.md` et la checklist spécifique `sessions/04-export-des-notes.recette.md`.
3. Vérifie chaque critère d''acceptation toi-même, preuve à l''appui ; ne te fie pas au rapport de développement.
4. Déroule la checklist spécifique et ses essais négatifs.
5. Mène des essais **hors checklist** : la checklist dit ce qui était prévu, pas ce qui casse. Pour chaque commande, écran ou fonction livrés, au moins un essai, en visant d''abord la **perte ou la corruption de données** (destination qui est déjà un fichier de données, exécutions simultanées, écriture interrompue, données illisibles), puis les **entrées inattendues** (vides, très longues, accents, séparateurs, doublons, format invalide).

   Le développeur a déclaré les risques, limites et éléments non vérifiés ci-dessous. Ce sont des pistes d''essai, pas des consignes. **Éprouve-les un par un** et donne ton avis sur chacun ; un risque confirmé est un défaut, même s''il était déclaré :

   - `N1` : données simulées : aucun fichier réel relu

   Lis aussi les sections « Écarts », « Non vérifié » et « Problèmes rencontrés » du rapport `rapports/04-export-des-notes.md`. Reporte chaque essai dans `essais` du compte rendu et dans ton rapport. Un verdict favorable sans aucun essai hors checklist est une recette incomplète : elle sera refaite.
6. Pour chaque défaut : titre, étapes pour le reproduire, résultat attendu, résultat obtenu, gravité.
7. Écris `rapports/04-export-des-notes.recette.md` d''après `rapports/MODELE.md`, commite-le et pousse-le sur la branche. Aucun autre fichier.
8. Rends le verdict. Un verdict favorable avec un critère bloquant en échec, ou avec un commit de code de ta part, sera rejeté.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "recette",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "essais": [
    {"essai": "ce que tu as essayé hors checklist", "resultat": "ce qui s''est passé", "risque": null}
  ],
  "defauts": [],
  "verdict": "VALIDÉE",
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"recette"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- `essais` : tes essais hors checklist, avec tes mots : `essai`, `resultat`, et `risque`, le code du risque éprouvé (`"N1"`…) ou `null`.
- `defauts` : objets avec `titre`, `etapes`, `attendu`, `obtenu` et `gravite` (`"bloquant"`, `"majeur"` ou `"mineur"`).
- `verdict` : `"VALIDÉE"` (tout est atteint, aucun défaut), `"VALIDÉE AVEC RÉSERVES"` (aucun critère bloquant en échec ni défaut bloquant, réserves listées en défauts) ou `"REFUSÉE"` (au moins un critère bloquant en échec ou un défaut bloquant). Une recette `bloquée` ne rend pas de verdict.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-recette-a', NULL);
INSERT INTO public.passe (id, organisation_id, session_id, numero, type, agent_id, etat, debut, fin, commit_debut, commit_fin, compte_rendu, cout_eur, jetons_entree, jetons_sortie, motif_echec, cree_le, maj_le, gabarit, gabarit_version, prompt, modele, plan_id) VALUES ('01a2a012-9dd8-7008-a609-6342ec1a8b79', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7331-97c5-5683e553070a', 2, 'RECETTE', NULL, 'TERMINEE', '2026-12-22 23:25:04.374+00', '2026-12-22 23:25:04.449+00', '4db1e067d44244988bff8578398bb972a4a274bb', 'c1ced32a485e5a8b47f62cf463ff217b500490d1', '{"etat": "TERMINEE", "type": "CompteRendu", "agent": "simule-recette-a", "essais": [{"essai": "entrée vide", "risque": null, "resultat": "refusée avec un message clair"}], "commits": ["c1ced32a485e5a8b47f62cf463ff217b500490d1"], "risques": [], "verdict": "VALIDEE", "reserves": [], "type_passe": "RECETTE", "non_verifie": [], "besoins_humains": [], "criteres_atteints": [], "criteres_bloquants_en_echec": 0}', 0.1000, NULL, NULL, NULL, '2026-12-22 23:25:04.389263+00', '2026-12-22 23:25:04.457058+00', 'recette', 'sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a', '# Passe de recette — session 03

Tu es l''agent de recette de cette session. Tu n''as ni développé ni corrigé cette session. Tu ne modifies pas le code : le seul fichier que tu peux pousser est `rapports/03-recherche-dans-les-notes.recette.md`.

## Contexte

- Projet : projet-jouet (dépôt `exemple/projet-jouet`)
- Session 03 : Recherche dans les notes
- Fichier de session : `sessions/03-recherche-dans-les-notes.md` (seul périmètre ; les sections de la spécification qu''il cite font foi pour le fond)
- Branche : `session/03-recherche-dans-les-notes`, partie du commit `4db1e067d44244988bff8578398bb972a4a274bb`
- Passe n° 2
- Tests : lance-les dans ce conteneur avant de pousser. Le résultat de la CI d''un commit poussé se lit par l''API GitHub : `curl -s https://api.github.com/repos/exemple/projet-jouet/commits/COMMIT/check-runs` (l''accès est posé pour toi). Les journaux des jobs et les artefacts de la CI sont sur un autre domaine, non joignable : n''essaie pas de les télécharger.
- GitHub : le client `gh` n''est pas installé ; `git` et `curl` suffisent, et l''accès aux deux est posé pour toi (aucun jeton à chercher ni à écrire). Pour le vérifier : `curl -s -o /dev/null -w ''%{http_code}\n'' https://api.github.com/repos/exemple/projet-jouet` rend `200`. N''utilise pas `https://api.github.com/user` : il rend `403` avec cet accès, même quand tout va bien.

## Règles communes

1. Lis d''abord `AGENTS.md` à la racine du dépôt : il fait foi pour tout ce qui suit.
2. Périmètre : ne fais que ce que décrit le fichier de session. Ce qui dépasse va dans « Suites proposées » de la PR.
3. Langue : documentation, messages de commit, PR et textes visibles en français. Identifiants de code en anglais, sauf les termes métier du projet.
4. Secrets : n''écris jamais la valeur d''un secret dans le dépôt, les journaux, la PR ou un commentaire. Seuls les noms de variables apparaissent. Aucun secret n''est disponible pour cette passe.
5. Ne rien inventer : versions de bibliothèques, options de ligne de commande et champs d''API se vérifient à la source. Ce qui n''a pas pu être vérifié est listé dans `non_verifie` du compte rendu.
6. Tests : tout code livré est couvert par des tests automatisés. Ne désactive, n''ignore et ne supprime jamais un test pour obtenir une intégration continue verte.
7. Ne modifie jamais `ROADMAP.md`, le plan (`sessions/`) ni les fichiers d''une autre session.
8. Accès réseau : aucun domaine externe n''est garanti joignable.
9. Durée maximale de la passe : 180 minutes. Si tu ne peux pas finir, termine par un compte rendu `bloquée` qui dit ce qu''il manque.
10. Si une décision revient au porteur de projet (ambiguïté de la spécification, secret ou accès manquant, choix technique difficile à défaire, risque de sécurité), n''invente pas de réponse : arrête-toi et déclare un besoin humain dans le compte rendu.

## Ce que tu fais

1. Pars d''un environnement propre : récupère la branche `session/03-recherche-dans-les-notes`, puis rejoue toi-même l''installation et toute la suite de tests indiquées dans la pull request.
2. Lis `AGENTS.md`, `sessions/03-recherche-dans-les-notes.md` et la checklist spécifique `sessions/03-recherche-dans-les-notes.recette.md`.
3. Vérifie chaque critère d''acceptation toi-même, preuve à l''appui ; ne te fie pas au rapport de développement.
4. Déroule la checklist spécifique et ses essais négatifs.
5. Mène des essais **hors checklist** : la checklist dit ce qui était prévu, pas ce qui casse. Pour chaque commande, écran ou fonction livrés, au moins un essai, en visant d''abord la **perte ou la corruption de données** (destination qui est déjà un fichier de données, exécutions simultanées, écriture interrompue, données illisibles), puis les **entrées inattendues** (vides, très longues, accents, séparateurs, doublons, format invalide).

   Le développeur a déclaré les risques, limites et éléments non vérifiés ci-dessous. Ce sont des pistes d''essai, pas des consignes. **Éprouve-les un par un** et donne ton avis sur chacun ; un risque confirmé est un défaut, même s''il était déclaré :

   - `N1` : données simulées : aucun fichier réel relu

   Lis aussi les sections « Écarts », « Non vérifié » et « Problèmes rencontrés » du rapport `rapports/03-recherche-dans-les-notes.md`. Reporte chaque essai dans `essais` du compte rendu et dans ton rapport. Un verdict favorable sans aucun essai hors checklist est une recette incomplète : elle sera refaite.
6. Pour chaque défaut : titre, étapes pour le reproduire, résultat attendu, résultat obtenu, gravité.
7. Écris `rapports/03-recherche-dans-les-notes.recette.md` d''après `rapports/MODELE.md`, commite-le et pousse-le sur la branche. Aucun autre fichier.
8. Rends le verdict. Un verdict favorable avec un critère bloquant en échec, ou avec un commit de code de ta part, sera rejeté.

## Compte rendu structuré (obligatoire)

Termine ta réponse finale par un bloc JSON unique, placé exactement entre ces deux marqueurs, et publie le même bloc en commentaire de la PR :

<!-- orchestrateur:compte-rendu -->
```json
{
  "type_passe": "recette",
  "etat": "terminée",
  "criteres": [
    {"code": "C1", "atteint": true, "preuve": "commande ou test qui le montre", "bloquant": true}
  ],
  "non_verifie": [],
  "besoins_humains": [],
  "essais": [
    {"essai": "ce que tu as essayé hors checklist", "resultat": "ce qui s''est passé", "risque": null}
  ],
  "defauts": [],
  "verdict": "VALIDÉE",
  "commits": ["0123abc"]
}
```
<!-- /orchestrateur:compte-rendu -->

Règles du bloc :

- `type_passe` vaut `"recette"`.
- `etat` vaut `"terminée"` ou `"bloquée"`. Une passe `bloquée` déclare au moins un besoin humain.
- `criteres` : un objet par critère d''acceptation, avec `code`, `atteint` (`true` ou `false`), `preuve` (texte non vide) et `bloquant` (`true` par défaut).
- `non_verifie` : liste de textes, ce qui n''a pas pu être vérifié à la source ou par un test.
- `besoins_humains` : objets avec `categorie` (`"DECISION_PRODUIT"`, `"SECRET_OU_ACCES"`, `"CHOIX_TECHNIQUE"`, `"SECURITE"` ou `"TECHNIQUE"`), `question`, `options` (2 à 4 textes, chacun avec sa conséquence) et `recommandation`.
- `essais` : tes essais hors checklist, avec tes mots : `essai`, `resultat`, et `risque`, le code du risque éprouvé (`"N1"`…) ou `null`.
- `defauts` : objets avec `titre`, `etapes`, `attendu`, `obtenu` et `gravite` (`"bloquant"`, `"majeur"` ou `"mineur"`).
- `verdict` : `"VALIDÉE"` (tout est atteint, aucun défaut), `"VALIDÉE AVEC RÉSERVES"` (aucun critère bloquant en échec ni défaut bloquant, réserves listées en défauts) ou `"REFUSÉE"` (au moins un critère bloquant en échec ou un défaut bloquant). Une recette `bloquée` ne rend pas de verdict.
- `commits` : identifiants des commits poussés pendant la passe (7 à 40 caractères hexadécimaux).
- Aucun autre champ. Un bloc absent ou invalide fait échouer la passe.
', 'simule-recette-a', NULL);


--
-- Data for Name: cout; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-8db8-7004-8617-2d5097e95106', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8cbc-7004-b600-4473edae0629', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:00.227249+00', '2026-12-22 23:25:00.227249+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-8eab-7004-b93c-025150e5946a', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8e36-7008-a337-731244f6d6b8', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:00.468897+00', '2026-12-22 23:25:00.468897+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-9335-7005-b46b-ede3c4348ac4', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-90b4-7004-963a-a5f9c3259d23', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:01.633755+00', '2026-12-22 23:25:01.633755+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-9454-7004-999a-5c3b45b090c7', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-93ee-7008-bc27-02df89bf9d04', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:01.915552+00', '2026-12-22 23:25:01.915552+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-9817-7005-8399-a6ca0359def0', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-955a-7004-8a0d-8bd02fc452e2', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:02.880627+00', '2026-12-22 23:25:02.880627+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-990d-7004-a744-f36790a4a9a3', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-9897-7008-ad8d-7ab48aad4370', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:03.125391+00', '2026-12-22 23:25:03.125391+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-9cb4-7005-b790-77198ecedc58', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-9a27-7004-a06b-af72fd5a8cc2', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:04.060718+00', '2026-12-22 23:25:04.060718+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-9d1a-7005-8f42-d5c6d76c1104', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-9a22-7004-ab07-7dd20e5fd6be', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:04.164004+00', '2026-12-22 23:25:04.164004+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-9da9-7004-a39a-c629421df1ff', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-9d42-7008-90f7-7fa5e3ff50ea', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:04.308017+00', '2026-12-22 23:25:04.308017+00', NULL);
INSERT INTO public.cout (id, organisation_id, projet_id, passe_id, fournisseur, montant_eur, quantite, unite, source, cree_le, maj_le, acces_id) VALUES ('01a2a012-9e41-7004-a24a-d5742cb91a95', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-9dd8-7008-a609-6342ec1a8b79', 'simule', 0.100000, NULL, NULL, 'ESTIME', '2026-12-22 23:25:04.457058+00', '2026-12-22 23:25:04.457058+00', NULL);


--
-- Data for Name: escalade; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.escalade (id, organisation_id, projet_id, session_id, categorie, question, options, recommandation, etat, echeance, reponse, repondu_par, repondu_le, issue_numero, cree_le, maj_le, contexte, bloque) VALUES ('01a2a012-8f07-700b-ac8c-557c8e5dfdda', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, 'VALIDATION_PLAN', 'Approuvez-vous le plan proposé dans la PR [PLAN] #1 ?', '["Approuver le plan tel qu''il est dans la PR [PLAN]", "Je modifie la PR [PLAN] moi-même, puis je l''approuve (écran ou revue GitHub)"]', 'Approuver le plan tel qu''il est dans la PR [PLAN]', 'ANNULEE', '2026-12-25 23:25:00.555+00', NULL, NULL, NULL, NULL, '2026-12-22 23:25:00.571924+00', '2026-12-22 23:25:00.725508+00', 'Le plan a passé les contrôles de format, d''acyclicité et de testabilité. Relisez la critique et le plan à l''écran Plan ou dans la PR.', 'Aucune session ne démarre avant votre approbation.');


--
-- Data for Name: decision; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: dependance; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.dependance (id, organisation_id, session_id, depend_de_session_id, cree_le, maj_le) VALUES ('01a2a012-8f81-731b-b902-172f91704a72', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:00.656066+00');
INSERT INTO public.dependance (id, organisation_id, session_id, depend_de_session_id, cree_le, maj_le) VALUES ('01a2a012-8f81-731c-850b-0790bc4b316d', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:00.656066+00');
INSERT INTO public.dependance (id, organisation_id, session_id, depend_de_session_id, cree_le, maj_le) VALUES ('01a2a012-8f81-731d-9dd9-5f0b0bb9f258', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:00.656066+00');


--
-- Data for Name: evenement; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8c34-7002-a495-f12332044c76', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'planification.demarree', 'orchestrateur', '{"branche": "plan/v1", "horodatage": "2026-12-22T23:24:59.828000+00:00", "plan_version": 1, "specification_version": 1}', '2026-12-22 23:24:59.852197+00', '2026-12-22 23:24:59.852197+00', '1342', 1);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8ca4-7003-a6bd-1005d05840fb', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "etape": "critique", "modele": "simule-planificateur", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-c"}], "candidats": ["simule-planificateur"], "adaptateur": "simule", "complexite": 1, "horodatage": "2026-12-22T23:24:59.940000+00:00", "type_passe": "PLANIFICATION", "justification": "Modèle retenu : simule-planificateur (simule, adaptateur simule).\nPlanification : meilleur niveau disponible (3), puis coût attendu le plus bas (0,20 € par session validée).\nÉcartés : simule-dev-a (adaptateur simule sans ce rôle) ; simule-dev-b (adaptateur simule sans ce rôle) ; simule-recette-a (adaptateur simule sans ce rôle) ; simule-recette-b (adaptateur simule sans ce rôle) ; simule-recette-c (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:24:59.953578+00', '2026-12-22 23:24:59.953578+00', '1343', 2);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8d67-7001-b4bd-b50e712bdfca', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, '01a2a012-8cbc-7004-b600-4473edae0629', 'passe.lancee', 'orchestrateur', '{"agent": "simule-planificateur", "modele": "simule-planificateur", "numero": 1, "gabarit": "planification", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:00.135000+00:00", "type_passe": "PLANIFICATION", "gabarit_version": "sha256:f193939ca8ab99fbc7038d194d79d6d3a70357d6665fc7f0d33065e2a3b16c44"}', '2026-12-22 23:25:00.149936+00', '2026-12-22 23:25:00.149936+00', '1344', 3);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8db8-7003-b5ff-2af7edaba911', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, '01a2a012-8cbc-7004-b600-4473edae0629', 'passe.terminee', 'simule-planificateur', '{"etat": "TERMINEE", "verdict": null, "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:00.216000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:00.227249+00', '2026-12-22 23:25:00.227249+00', '1345', 4);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8dda-7005-97a4-5454010a2b1c', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'planification.critique', 'orchestrateur', '{"manques": 1, "horodatage": "2026-12-22T23:25:00.250000+00:00", "hypotheses": 1, "plan_version": 1, "contradictions": 0, "questions_a_defaut": ["Q2"], "questions_bloquantes": []}', '2026-12-22 23:25:00.268336+00', '2026-12-22 23:25:00.268336+00', '1346', 5);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8df6-7006-b349-547cfbacd955', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'planification.plan_demande', 'orchestrateur', '{"horodatage": "2026-12-22T23:25:00.278000+00:00", "plan_version": 1}', '2026-12-22 23:25:00.288358+00', '2026-12-22 23:25:00.288358+00', '1347', 6);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8e22-7007-9258-340ee2c6cbc5', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "etape": "plan", "modele": "simule-planificateur", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-c"}], "candidats": ["simule-planificateur"], "adaptateur": "simule", "complexite": 1, "horodatage": "2026-12-22T23:25:00.322000+00:00", "type_passe": "PLANIFICATION", "justification": "Modèle retenu : simule-planificateur (simule, adaptateur simule).\nPlanification : meilleur niveau disponible (3), puis coût attendu le plus bas (0,20 € par session validée).\nÉcartés : simule-dev-a (adaptateur simule sans ce rôle) ; simule-dev-b (adaptateur simule sans ce rôle) ; simule-recette-a (adaptateur simule sans ce rôle) ; simule-recette-b (adaptateur simule sans ce rôle) ; simule-recette-c (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:00.330299+00', '2026-12-22 23:25:00.330299+00', '1348', 7);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8e61-7001-b713-5bf47960109a', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, '01a2a012-8e36-7008-a337-731244f6d6b8', 'passe.lancee', 'orchestrateur', '{"agent": "simule-planificateur", "modele": "simule-planificateur", "numero": 2, "gabarit": "planification", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:00.385000+00:00", "type_passe": "PLANIFICATION", "gabarit_version": "sha256:f193939ca8ab99fbc7038d194d79d6d3a70357d6665fc7f0d33065e2a3b16c44"}', '2026-12-22 23:25:00.394649+00', '2026-12-22 23:25:00.394649+00', '1349', 8);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8eab-7003-8d08-40634b8f3fb2', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, '01a2a012-8e36-7008-a337-731244f6d6b8', 'passe.terminee', 'simule-planificateur', '{"etat": "TERMINEE", "verdict": null, "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:00.459000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:00.468897+00', '2026-12-22 23:25:00.468897+00', '1350', 9);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8ecd-7009-b10f-ea660bb778e3', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'plan.controle', 'orchestrateur', '{"valide": true, "erreurs": [], "sessions": 4, "horodatage": "2026-12-22T23:25:00.493000+00:00", "plan_version": 1}', '2026-12-22 23:25:00.51412+00', '2026-12-22 23:25:00.51412+00', '1351', 10);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8ef5-700a-9122-240af4ea5f2b', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'plan.propose', 'orchestrateur', '{"titre": "[PLAN] Carnet de notes", "sessions": 4, "pr_numero": 1, "horodatage": "2026-12-22T23:25:00.533000+00:00", "plan_version": 1}', '2026-12-22 23:25:00.538688+00', '2026-12-22 23:25:00.538688+00', '1352', 11);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8f0b-7001-b710-b2d648697bd8', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'escalade.creee', 'orchestrateur', '{"envoi": "RECAPITULATIF", "escalade": "01a2a012-8f07-700b-ac8c-557c8e5dfdda", "question": "Approuvez-vous le plan proposé dans la PR [PLAN] #1 ?", "categorie": "VALIDATION_PLAN", "horodatage": "2026-12-22T23:25:00.555000+00:00"}', '2026-12-22 23:25:00.571924+00', '2026-12-22 23:25:00.571924+00', '1353', 12);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8f47-700c-affe-09b008eb4b9d', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'plan.controle', 'orchestrateur', '{"valide": true, "erreurs": [], "sessions": 4, "horodatage": "2026-12-22T23:25:00.615000+00:00", "plan_version": 1}', '2026-12-22 23:25:00.632379+00', '2026-12-22 23:25:00.632379+00', '1354', 13);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8f89-7068-b5eb-8f45b4d8caf1', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'plan.importe', 'import-plan', '{"jalons_crees": 0, "jalons_modifies": 0, "sessions_creees": 4, "sessions_modifiees": 0, "dependances_ajoutees": 3, "dependances_retirees": 0, "liens_jalons_ajoutes": 0, "liens_jalons_retires": 0, "lignes_journal_ajoutees": 0, "sessions_absentes_du_plan": []}', '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:00.656066+00', '1355', 14);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8f65-700d-ab66-79389be53e67', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'plan.approuve', 'porteur', '{"source": "interface", "pr_numero": 1, "premieres": ["01"], "horodatage": "2026-12-22T23:25:00.645000+00:00", "sha_fusion": "33500392ef1ae107f332ae8de28e45a5c35092a5", "plan_version": 1, "sessions_creees": 4, "sessions_modifiees": 0, "sessions_absentes_du_plan": []}', '2026-12-22 23:25:00.656066+00', '2026-12-22 23:25:00.656066+00', '1355', 15);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8f9b-7002-acab-c118f9673a93', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'escalade.annulee', 'orchestrateur', '{"motif": "sans objet : la session ou le projet est terminé", "escalade": "01a2a012-8f07-700b-ac8c-557c8e5dfdda", "horodatage": "2026-12-22T23:25:00.699000+00:00"}', '2026-12-22 23:25:00.725508+00', '2026-12-22 23:25:00.725508+00', '1356', 16);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-8fc4-7001-a7c5-cda7975d0bd4', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'projet.demarre', 'orchestrateur', '{"sessions": ["01", "02", "03", "04"], "horodatage": "2026-12-22T23:25:00.740000+00:00"}', '2026-12-22 23:25:00.750755+00', '2026-12-22 23:25:00.750755+00', '1357', 17);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9039-7001-8577-4b73f7b0ffff', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'session.transition', 'orchestrateur', '{"de": "PLANIFIEE", "vers": "PRETE", "actions": [], "evenement": {"type": "DependancesEvaluees", "jalons_leves": [true], "etats_dependances": []}, "horodatage": "2026-12-22T23:25:00.857000+00:00", "transition": "PLANIFIEE/DependancesEvaluees/satisfaites", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:00.867242+00', '2026-12-22 23:25:00.867242+00', '1358', 18);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-90da-7001-9483-14d0b32347cb', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-90b4-7004-963a-a5f9c3259d23', 'passe.lancee', 'orchestrateur', '{"agent": "simule-dev-a", "modele": "simule-dev-a", "numero": 1, "gabarit": "developpement", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:01.018000+00:00", "type_passe": "DEVELOPPEMENT", "gabarit_version": "sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc"}', '2026-12-22 23:25:01.028386+00', '2026-12-22 23:25:01.028386+00', '1362', 22);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9335-7004-a2f6-19d67061203e', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-90b4-7004-963a-a5f9c3259d23', 'passe.terminee', 'simule-dev-a', '{"etat": "TERMINEE", "verdict": null, "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:01.621000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:01.633755+00', '2026-12-22 23:25:01.633755+00', '1364', 24);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9472-7009-bb14-b5d160286399', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-93ee-7008-bc27-02df89bf9d04', 'session.transition', 'simule-recette-a', '{"de": "EN_RECETTE", "vers": "A_FUSIONNER", "passe": 2, "actions": [{"type": "VerifierConditionsFusion"}], "evenement": {"type": "VerdictRendu", "valeur": "VALIDEE", "agent_recette": "simule-recette-a", "fichiers_modifies": ["rapports/01-session.recette.md"], "agents_ayant_touche": ["simule-dev-a"], "criteres_bloquants_en_echec": 0}, "horodatage": "2026-12-22T23:25:01.938000+00:00", "transition": "EN_RECETTE/VerdictRendu/validee", "type_passe": "RECETTE", "recettes_refusees": 0, "echecs_consecutifs": 0, "risques_non_eprouves": ["données simulées : aucun fichier réel relu"]}', '2026-12-22 23:25:01.946144+00', '2026-12-22 23:25:01.946144+00', '1371', 31);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-94b5-700b-b283-e72400fdbd96', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'session.fusionnee', 'orchestrateur', '{"pr": 2, "commit": "5c84cf52c36ec76f9f6484373a7340f77134045e", "branche": "session/01-socle-et-integration-continue", "horodatage": "2026-12-22T23:25:02.005000+00:00", "tete_verifiee": "4ee693eb4fda6118ca474a89e45a8db61b656427"}', '2026-12-22 23:25:02.011517+00', '2026-12-22 23:25:02.011517+00', '1373', 33);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-953b-7002-b06e-70d19752897c', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'session.transition', 'orchestrateur', '{"de": "PRETE", "vers": "EN_DEVELOPPEMENT", "actions": [{"type": "LancerPasse", "type_passe": "DEVELOPPEMENT"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.1000"}, "horodatage": "2026-12-22T23:25:02.139000+00:00", "transition": "PRETE/CreneauLibre/lancement", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:02.148319+00', '2026-12-22 23:25:02.148319+00', '1376', 36);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9830-7005-b98b-3062b76a7d55', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-955a-7004-8a0d-8bd02fc452e2', 'session.transition', 'simule-dev-a', '{"de": "EN_DEVELOPPEMENT", "vers": "EN_RECETTE", "passe": 1, "actions": [{"type": "PasserPrPrete"}], "evenement": {"type": "PasseTerminee", "ci_verte": true, "detail_ci": "", "pr_presente": true, "compte_rendu": "TERMINEE", "nb_tests_apres": 12, "nb_tests_avant": 11, "alerte_securite": null, "non_verifies_pr": [], "rapport_present": true, "motifs_controles": [], "fichiers_modifies": ["rapports/02-session.md", "src/saisie_des_notes/module_1.py", "src/saisie_des_notes/test_module_1.py"], "controles_en_echec": [], "non_verifies_compte_rendu": [], "code_modifie_hors_resolution": true}, "horodatage": "2026-12-22T23:25:02.896000+00:00", "transition": "EN_DEVELOPPEMENT/PasseTerminee/vers-recette", "type_passe": "DEVELOPPEMENT", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:02.908225+00', '2026-12-22 23:25:02.908225+00', '1381', 41);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-988d-7007-9e45-6e277ff35140', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-recette-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-b"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-c"}], "candidats": ["simule-recette-a", "simule-recette-b", "simule-recette-c"], "adaptateur": "simule", "complexite": 2, "horodatage": "2026-12-22T23:25:02.989000+00:00", "type_passe": "RECETTE", "numero_passe": 2, "justification": "Modèle retenu : simule-recette-a (simule, adaptateur simule).\nComplexité 2 ; niveau du modèle en recette : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 3 candidats, à égalité avec d''autres.\nDistinct des modèles qui ont développé la session : simule-dev-a (RG-02).\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-recette-b, simule-recette-c.\nÉcartés : simule-dev-a (adaptateur simule sans ce rôle) ; simule-dev-b (adaptateur simule sans ce rôle) ; simule-planificateur (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:02.994717+00', '2026-12-22 23:25:02.994717+00', '1383', 43);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-990d-7003-a380-54622753d8ac', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-9897-7008-ad8d-7ab48aad4370', 'passe.terminee', 'simule-recette-a', '{"etat": "TERMINEE", "verdict": "VALIDEE", "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:03.117000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:03.125391+00', '2026-12-22 23:25:03.125391+00', '1385', 45);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-906c-7002-8f08-91ee1b7e9160', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'budget.estimation_par_defaut', 'orchestrateur', '{"agent": "simule-dev-a", "source": "DEFAUT_GRILLE", "session": "01", "horodatage": "2026-12-22T23:25:00.908000+00:00", "type_passe": "DEVELOPPEMENT", "montant_eur": "0.10"}', '2026-12-22 23:25:00.91443+00', '2026-12-22 23:25:00.91443+00', '1359', 19);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-909f-7003-a052-3d3942320a68', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-dev-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-c"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-dev-b"}], "candidats": ["simule-dev-a", "simule-dev-b"], "adaptateur": "simule", "complexite": 1, "horodatage": "2026-12-22T23:25:00.959000+00:00", "type_passe": "DEVELOPPEMENT", "numero_passe": 1, "justification": "Modèle retenu : simule-dev-a (simule, adaptateur simule).\nComplexité 1 ; niveau du modèle en développement : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 2 candidats, à égalité avec d''autres.\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-dev-b.\nÉcartés : simule-planificateur (adaptateur simule sans ce rôle) ; simule-recette-a (adaptateur simule sans ce rôle) ; simule-recette-b (adaptateur simule sans ce rôle) ; simule-recette-c (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:00.966166+00', '2026-12-22 23:25:00.966166+00', '1361', 21);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-911e-7003-9f0c-4d169489a2c7', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-90b4-7004-963a-a5f9c3259d23', 'passe.controles', 'orchestrateur', '{"reussi": true, "en_echec": [], "resultats": [{"nom": "perimetre", "motif": "3 fichier(s), tous dans les zones", "reussi": true, "details": [], "libelle": "Fichiers dans les zones déclarées", "alerte_securite": false}, {"nom": "plan_et_journal", "motif": "aucun fichier de plan ou de journal modifié", "reussi": true, "details": [], "libelle": "Plan et journal non modifiés (RG-09)", "alerte_securite": false}, {"nom": "nombre_de_tests", "motif": "10 test(s) exécuté(s) avant, 11 après", "reussi": true, "details": [], "libelle": "Nombre de tests non décroissant (RG-08)", "alerte_securite": false}, {"nom": "secrets", "motif": "aucun secret détecté dans les lignes ajoutées", "reussi": true, "details": [], "libelle": "Aucun secret dans le diff", "alerte_securite": false}, {"nom": "dependances", "motif": "aucun fichier de dépendances modifié", "reussi": true, "details": [], "libelle": "Nouvelles dépendances vérifiées", "alerte_securite": false}, {"nom": "taille_du_diff", "motif": "31 ligne(s) modifiée(s) pour un plafond de 5000", "reussi": true, "details": [], "libelle": "Taille du diff sous le plafond", "alerte_securite": false}, {"nom": "rapport", "motif": "rapports/01-session.md présent et conforme au modèle", "reussi": true, "details": [], "libelle": "Rapport présent et conforme au modèle", "alerte_securite": false}], "horodatage": "2026-12-22T23:25:01.086000+00:00", "alerte_securite": null}', '2026-12-22 23:25:01.614763+00', '2026-12-22 23:25:01.614763+00', '1363', 23);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9353-7005-814a-c38f0b99493d', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-90b4-7004-963a-a5f9c3259d23', 'session.transition', 'simule-dev-a', '{"de": "EN_DEVELOPPEMENT", "vers": "EN_RECETTE", "passe": 1, "actions": [{"type": "PasserPrPrete"}], "evenement": {"type": "PasseTerminee", "ci_verte": true, "detail_ci": "", "pr_presente": true, "compte_rendu": "TERMINEE", "nb_tests_apres": 11, "nb_tests_avant": 10, "alerte_securite": null, "non_verifies_pr": [], "rapport_present": true, "motifs_controles": [], "fichiers_modifies": ["rapports/01-session.md", "src/socle_et_integration_continue/module_1.py", "src/socle_et_integration_continue/test_module_1.py"], "controles_en_echec": [], "non_verifies_compte_rendu": [], "code_modifie_hors_resolution": true}, "horodatage": "2026-12-22T23:25:01.651000+00:00", "transition": "EN_DEVELOPPEMENT/PasseTerminee/vers-recette", "type_passe": "DEVELOPPEMENT", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:01.663917+00', '2026-12-22 23:25:01.663917+00', '1365', 25);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-93e1-7007-973e-5cba17a12ccb', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-recette-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-b"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-c"}], "candidats": ["simule-recette-a", "simule-recette-b", "simule-recette-c"], "adaptateur": "simule", "complexite": 1, "horodatage": "2026-12-22T23:25:01.793000+00:00", "type_passe": "RECETTE", "numero_passe": 2, "justification": "Modèle retenu : simule-recette-a (simule, adaptateur simule).\nComplexité 1 ; niveau du modèle en recette : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 3 candidats, à égalité avec d''autres.\nDistinct des modèles qui ont développé la session : simule-dev-a (RG-02).\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-recette-b, simule-recette-c.\nÉcartés : simule-dev-a (adaptateur simule sans ce rôle) ; simule-dev-b (adaptateur simule sans ce rôle) ; simule-planificateur (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:01.800396+00', '2026-12-22 23:25:01.800396+00', '1368', 28);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-940f-7001-b865-e92dcc0fbea6', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-93ee-7008-bc27-02df89bf9d04', 'passe.lancee', 'orchestrateur', '{"agent": "simule-recette-a", "modele": "simule-recette-a", "numero": 2, "gabarit": "recette", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:01.839000+00:00", "type_passe": "RECETTE", "gabarit_version": "sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a"}', '2026-12-22 23:25:01.849646+00', '2026-12-22 23:25:01.849646+00', '1369', 29);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-94a3-700a-af91-e912b27f4ed3', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'session.transition', 'orchestrateur', '{"de": "A_FUSIONNER", "vers": "FUSIONNEE", "actions": [{"type": "Fusionner"}, {"type": "RelacherDependantes"}], "evenement": {"type": "ConditionsFusionEvaluees", "conflit": false, "ci_verte": true, "detail_ci": "", "rapports_presents": true, "verdict_sur_dernier_commit_de_code": true}, "horodatage": "2026-12-22T23:25:01.987000+00:00", "transition": "A_FUSIONNER/ConditionsFusionEvaluees/fusion", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:01.9944+00', '2026-12-22 23:25:01.9944+00', '1372', 32);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9090-7002-8c2b-2417a77eff64', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'session.transition', 'orchestrateur', '{"de": "PRETE", "vers": "EN_DEVELOPPEMENT", "actions": [{"type": "LancerPasse", "type_passe": "DEVELOPPEMENT"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.10"}, "horodatage": "2026-12-22T23:25:00.944000+00:00", "transition": "PRETE/CreneauLibre/lancement", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:00.953523+00', '2026-12-22 23:25:00.953523+00', '1360', 20);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9395-7003-a635-add3bfb379cd', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'budget.estimation_par_defaut', 'orchestrateur', '{"agent": "simule-recette-a", "source": "DEFAUT_GRILLE", "session": "01", "horodatage": "2026-12-22T23:25:01.717000+00:00", "type_passe": "RECETTE", "montant_eur": "0.10"}', '2026-12-22 23:25:01.723849+00', '2026-12-22 23:25:01.723849+00', '1366', 26);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-93d1-7006-9458-24026df61d6a', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'session.transition', 'orchestrateur', '{"de": "EN_RECETTE", "vers": "EN_RECETTE", "actions": [{"type": "LancerPasse", "type_passe": "RECETTE"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.10"}, "horodatage": "2026-12-22T23:25:01.777000+00:00", "transition": "EN_RECETTE/CreneauLibre/recette", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:01.785752+00', '2026-12-22 23:25:01.785752+00', '1367', 27);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9454-7003-b47c-0cf7a13e5e67', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', '01a2a012-93ee-7008-bc27-02df89bf9d04', 'passe.terminee', 'simule-recette-a', '{"etat": "TERMINEE", "verdict": "VALIDEE", "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:01.908000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:01.915552+00', '2026-12-22 23:25:01.915552+00', '1370', 30);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-94c0-700c-b591-cb5be5d24034', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-732f-9c4c-20f2d58a73e6', NULL, 'session.dependantes_relachees', 'orchestrateur', '{"horodatage": "2026-12-22T23:25:02.016000+00:00"}', '2026-12-22 23:25:02.031907+00', '2026-12-22 23:25:02.031907+00', '1374', 34);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-957b-7001-9466-1a06fd95f83a', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-955a-7004-8a0d-8bd02fc452e2', 'passe.lancee', 'orchestrateur', '{"agent": "simule-dev-a", "modele": "simule-dev-a", "numero": 1, "gabarit": "developpement", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:02.203000+00:00", "type_passe": "DEVELOPPEMENT", "gabarit_version": "sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc"}', '2026-12-22 23:25:02.211551+00', '2026-12-22 23:25:02.211551+00', '1378', 38);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9817-7004-96ba-04b436c8f755', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-955a-7004-8a0d-8bd02fc452e2', 'passe.terminee', 'simule-dev-a', '{"etat": "TERMINEE", "verdict": null, "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:02.871000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:02.880627+00', '2026-12-22 23:25:02.880627+00', '1380', 40);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9880-7006-9562-883a1606a9a0', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'session.transition', 'orchestrateur', '{"de": "EN_RECETTE", "vers": "EN_RECETTE", "actions": [{"type": "LancerPasse", "type_passe": "RECETTE"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.1000"}, "horodatage": "2026-12-22T23:25:02.976000+00:00", "transition": "EN_RECETTE/CreneauLibre/recette", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:02.982129+00', '2026-12-22 23:25:02.982129+00', '1382', 42);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9969-700b-bf72-7546280978ea', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'session.fusionnee', 'orchestrateur', '{"pr": 3, "commit": "4db1e067d44244988bff8578398bb972a4a274bb", "branche": "session/02-saisie-des-notes", "horodatage": "2026-12-22T23:25:03.209000+00:00", "tete_verifiee": "dd51884439715fdeaba0e9cc8eaa2e2c9fd22e71"}', '2026-12-22 23:25:03.215863+00', '2026-12-22 23:25:03.215863+00', '1388', 48);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-99a1-7001-a6d8-caec51fd59e7', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'session.transition', 'orchestrateur', '{"de": "PLANIFIEE", "vers": "PRETE", "actions": [], "evenement": {"type": "DependancesEvaluees", "jalons_leves": [true], "etats_dependances": ["FUSIONNEE"]}, "horodatage": "2026-12-22T23:25:03.265000+00:00", "transition": "PLANIFIEE/DependancesEvaluees/satisfaites", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:03.274501+00', '2026-12-22 23:25:03.274501+00', '1390', 50);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-99ff-7002-b338-76026298dee5', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'session.transition', 'orchestrateur', '{"de": "PRETE", "vers": "EN_DEVELOPPEMENT", "actions": [{"type": "LancerPasse", "type_passe": "DEVELOPPEMENT"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.1000"}, "horodatage": "2026-12-22T23:25:03.359000+00:00", "transition": "PRETE/CreneauLibre/lancement", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:03.370288+00', '2026-12-22 23:25:03.370288+00', '1393', 53);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9a53-7001-87ec-143d726a894a', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-9a22-7004-ab07-7dd20e5fd6be', 'passe.lancee', 'orchestrateur', '{"agent": "simule-dev-a", "modele": "simule-dev-a", "numero": 1, "gabarit": "developpement", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:03.443000+00:00", "type_passe": "DEVELOPPEMENT", "gabarit_version": "sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc"}', '2026-12-22 23:25:03.465604+00', '2026-12-22 23:25:03.465604+00', '1396', 56);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9ab4-7003-b718-2e32601846e0', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-9a27-7004-a06b-af72fd5a8cc2', 'passe.controles', 'orchestrateur', '{"reussi": true, "en_echec": [], "resultats": [{"nom": "perimetre", "motif": "3 fichier(s), tous dans les zones", "reussi": true, "details": [], "libelle": "Fichiers dans les zones déclarées", "alerte_securite": false}, {"nom": "plan_et_journal", "motif": "aucun fichier de plan ou de journal modifié", "reussi": true, "details": [], "libelle": "Plan et journal non modifiés (RG-09)", "alerte_securite": false}, {"nom": "nombre_de_tests", "motif": "12 test(s) exécuté(s) avant, 13 après", "reussi": true, "details": [], "libelle": "Nombre de tests non décroissant (RG-08)", "alerte_securite": false}, {"nom": "secrets", "motif": "aucun secret détecté dans les lignes ajoutées", "reussi": true, "details": [], "libelle": "Aucun secret dans le diff", "alerte_securite": false}, {"nom": "dependances", "motif": "aucun fichier de dépendances modifié", "reussi": true, "details": [], "libelle": "Nouvelles dépendances vérifiées", "alerte_securite": false}, {"nom": "taille_du_diff", "motif": "31 ligne(s) modifiée(s) pour un plafond de 5000", "reussi": true, "details": [], "libelle": "Taille du diff sous le plafond", "alerte_securite": false}, {"nom": "rapport", "motif": "rapports/04-session.md présent et conforme au modèle", "reussi": true, "details": [], "libelle": "Rapport présent et conforme au modèle", "alerte_securite": false}], "horodatage": "2026-12-22T23:25:03.540000+00:00", "alerte_securite": null}', '2026-12-22 23:25:04.045974+00', '2026-12-22 23:25:04.045974+00', '1405', 58);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-94f3-7001-ab4e-cb3a6124697f', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'session.transition', 'orchestrateur', '{"de": "PLANIFIEE", "vers": "PRETE", "actions": [], "evenement": {"type": "DependancesEvaluees", "jalons_leves": [true], "etats_dependances": ["FUSIONNEE"]}, "horodatage": "2026-12-22T23:25:02.067000+00:00", "transition": "PLANIFIEE/DependancesEvaluees/satisfaites", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:02.074247+00', '2026-12-22 23:25:02.074247+00', '1375', 35);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-954a-7003-b57c-48240046fb94', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-dev-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-c"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-dev-b"}], "candidats": ["simule-dev-a", "simule-dev-b"], "adaptateur": "simule", "complexite": 2, "horodatage": "2026-12-22T23:25:02.154000+00:00", "type_passe": "DEVELOPPEMENT", "numero_passe": 1, "justification": "Modèle retenu : simule-dev-a (simule, adaptateur simule).\nComplexité 2 ; niveau du modèle en développement : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 2 candidats, à égalité avec d''autres.\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-dev-b.\nÉcartés : simule-planificateur (adaptateur simule sans ce rôle) ; simule-recette-a (adaptateur simule sans ce rôle) ; simule-recette-b (adaptateur simule sans ce rôle) ; simule-recette-c (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:02.160576+00', '2026-12-22 23:25:02.160576+00', '1377', 37);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-95c0-7003-ab44-dff7be818e72', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-955a-7004-8a0d-8bd02fc452e2', 'passe.controles', 'orchestrateur', '{"reussi": true, "en_echec": [], "resultats": [{"nom": "perimetre", "motif": "3 fichier(s), tous dans les zones", "reussi": true, "details": [], "libelle": "Fichiers dans les zones déclarées", "alerte_securite": false}, {"nom": "plan_et_journal", "motif": "aucun fichier de plan ou de journal modifié", "reussi": true, "details": [], "libelle": "Plan et journal non modifiés (RG-09)", "alerte_securite": false}, {"nom": "nombre_de_tests", "motif": "11 test(s) exécuté(s) avant, 12 après", "reussi": true, "details": [], "libelle": "Nombre de tests non décroissant (RG-08)", "alerte_securite": false}, {"nom": "secrets", "motif": "aucun secret détecté dans les lignes ajoutées", "reussi": true, "details": [], "libelle": "Aucun secret dans le diff", "alerte_securite": false}, {"nom": "dependances", "motif": "aucun fichier de dépendances modifié", "reussi": true, "details": [], "libelle": "Nouvelles dépendances vérifiées", "alerte_securite": false}, {"nom": "taille_du_diff", "motif": "31 ligne(s) modifiée(s) pour un plafond de 5000", "reussi": true, "details": [], "libelle": "Taille du diff sous le plafond", "alerte_securite": false}, {"nom": "rapport", "motif": "rapports/02-session.md présent et conforme au modèle", "reussi": true, "details": [], "libelle": "Rapport présent et conforme au modèle", "alerte_securite": false}], "horodatage": "2026-12-22T23:25:02.272000+00:00", "alerte_securite": null}', '2026-12-22 23:25:02.865118+00', '2026-12-22 23:25:02.865118+00', '1379', 39);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-98b8-7001-9e90-cc86084c42ee', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-9897-7008-ad8d-7ab48aad4370', 'passe.lancee', 'orchestrateur', '{"agent": "simule-recette-a", "modele": "simule-recette-a", "numero": 2, "gabarit": "recette", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:03.032000+00:00", "type_passe": "RECETTE", "gabarit_version": "sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a"}', '2026-12-22 23:25:03.038904+00', '2026-12-22 23:25:03.038904+00', '1384', 44);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-992b-7009-8006-6493133d0c97', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', '01a2a012-9897-7008-ad8d-7ab48aad4370', 'session.transition', 'simule-recette-a', '{"de": "EN_RECETTE", "vers": "A_FUSIONNER", "passe": 2, "actions": [{"type": "VerifierConditionsFusion"}], "evenement": {"type": "VerdictRendu", "valeur": "VALIDEE", "agent_recette": "simule-recette-a", "fichiers_modifies": ["rapports/02-session.recette.md"], "agents_ayant_touche": ["simule-dev-a"], "criteres_bloquants_en_echec": 0}, "horodatage": "2026-12-22T23:25:03.147000+00:00", "transition": "EN_RECETTE/VerdictRendu/validee", "type_passe": "RECETTE", "recettes_refusees": 0, "echecs_consecutifs": 0, "risques_non_eprouves": ["données simulées : aucun fichier réel relu"]}', '2026-12-22 23:25:03.154825+00', '2026-12-22 23:25:03.154825+00', '1386', 46);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-995a-700a-92a7-04896f7e3d51', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'session.transition', 'orchestrateur', '{"de": "A_FUSIONNER", "vers": "FUSIONNEE", "actions": [{"type": "Fusionner"}, {"type": "RelacherDependantes"}], "evenement": {"type": "ConditionsFusionEvaluees", "conflit": false, "ci_verte": true, "detail_ci": "", "rapports_presents": true, "verdict_sur_dernier_commit_de_code": true}, "horodatage": "2026-12-22T23:25:03.194000+00:00", "transition": "A_FUSIONNER/ConditionsFusionEvaluees/fusion", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:03.20271+00', '2026-12-22 23:25:03.20271+00', '1387', 47);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9974-700c-89af-c70b62a34426', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7330-abfe-1b58cbd99665', NULL, 'session.dependantes_relachees', 'orchestrateur', '{"horodatage": "2026-12-22T23:25:03.220000+00:00"}', '2026-12-22 23:25:03.225907+00', '2026-12-22 23:25:03.225907+00', '1389', 49);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-99a7-7001-99f2-cce1a941b940', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'session.transition', 'orchestrateur', '{"de": "PLANIFIEE", "vers": "PRETE", "actions": [], "evenement": {"type": "DependancesEvaluees", "jalons_leves": [true], "etats_dependances": ["FUSIONNEE"]}, "horodatage": "2026-12-22T23:25:03.271000+00:00", "transition": "PLANIFIEE/DependancesEvaluees/satisfaites", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:03.282663+00', '2026-12-22 23:25:03.282663+00', '1391', 51);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-99f5-7002-95c7-02c784375cd3', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'session.transition', 'orchestrateur', '{"de": "PRETE", "vers": "EN_DEVELOPPEMENT", "actions": [{"type": "LancerPasse", "type_passe": "DEVELOPPEMENT"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.1000"}, "horodatage": "2026-12-22T23:25:03.349000+00:00", "transition": "PRETE/CreneauLibre/lancement", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:03.361977+00', '2026-12-22 23:25:03.361977+00', '1392', 52);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9a0d-7003-8504-9215bf062e8f', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-dev-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-c"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-dev-b"}], "candidats": ["simule-dev-a", "simule-dev-b"], "adaptateur": "simule", "complexite": 2, "horodatage": "2026-12-22T23:25:03.373000+00:00", "type_passe": "DEVELOPPEMENT", "numero_passe": 1, "justification": "Modèle retenu : simule-dev-a (simule, adaptateur simule).\nComplexité 2 ; niveau du modèle en développement : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 2 candidats, à égalité avec d''autres.\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-dev-b.\nÉcartés : simule-planificateur (adaptateur simule sans ce rôle) ; simule-recette-a (adaptateur simule sans ce rôle) ; simule-recette-b (adaptateur simule sans ce rôle) ; simule-recette-c (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:03.381869+00', '2026-12-22 23:25:03.381869+00', '1394', 54);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9a60-7001-b39d-11f12bf50f94', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-9a27-7004-a06b-af72fd5a8cc2', 'passe.lancee', 'orchestrateur', '{"agent": "simule-dev-a", "modele": "simule-dev-a", "numero": 1, "gabarit": "developpement", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:03.456000+00:00", "type_passe": "DEVELOPPEMENT", "gabarit_version": "sha256:fab0dc9019be07fb23ad4c9bed754212f041eef514171437f156dab09341a2dc"}', '2026-12-22 23:25:03.473935+00', '2026-12-22 23:25:03.473935+00', '1397', 57);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9cb4-7004-a306-ca71926ffe5f', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-9a27-7004-a06b-af72fd5a8cc2', 'passe.terminee', 'simule-dev-a', '{"etat": "TERMINEE", "verdict": null, "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:04.052000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:04.060718+00', '2026-12-22 23:25:04.060718+00', '1406', 59);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9d2f-7007-93e0-38b9f4442ed0', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-recette-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-b"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-c"}], "candidats": ["simule-recette-a", "simule-recette-b", "simule-recette-c"], "adaptateur": "simule", "complexite": 2, "horodatage": "2026-12-22T23:25:04.175000+00:00", "type_passe": "RECETTE", "numero_passe": 2, "justification": "Modèle retenu : simule-recette-a (simule, adaptateur simule).\nComplexité 2 ; niveau du modèle en recette : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 3 candidats, à égalité avec d''autres.\nDistinct des modèles qui ont développé la session : simule-dev-a (RG-02).\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-recette-b, simule-recette-c.\nÉcartés : simule-dev-a (adaptateur simule sans ce rôle) ; simule-dev-b (adaptateur simule sans ce rôle) ; simule-planificateur (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:04.180998+00', '2026-12-22 23:25:04.180998+00', '1411', 64);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9dbf-7006-a637-799d829d5175', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'session.transition', 'orchestrateur', '{"de": "EN_RECETTE", "vers": "EN_RECETTE", "actions": [{"type": "LancerPasse", "type_passe": "RECETTE"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.1000"}, "horodatage": "2026-12-22T23:25:04.319000+00:00", "transition": "EN_RECETTE/CreneauLibre/recette", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:04.32558+00', '2026-12-22 23:25:04.32558+00', '1415', 68);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e19-700a-a449-b3a17918fa56', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'session.transition', 'orchestrateur', '{"de": "A_FUSIONNER", "vers": "FUSIONNEE", "actions": [{"type": "Fusionner"}, {"type": "RelacherDependantes"}], "evenement": {"type": "ConditionsFusionEvaluees", "conflit": false, "ci_verte": true, "detail_ci": "", "rapports_presents": true, "verdict_sur_dernier_commit_de_code": true}, "horodatage": "2026-12-22T23:25:04.409000+00:00", "transition": "A_FUSIONNER/ConditionsFusionEvaluees/fusion", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:04.41476+00', '2026-12-22 23:25:04.41476+00', '1419', 72);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e41-7003-b310-cc372d1b8392', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-9dd8-7008-a609-6342ec1a8b79', 'passe.terminee', 'simule-recette-a', '{"etat": "TERMINEE", "verdict": "VALIDEE", "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:04.449000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:04.457058+00', '2026-12-22 23:25:04.457058+00', '1422', 75);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e92-700b-87a2-483db3512702', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'session.fusionnee', 'orchestrateur', '{"pr": 4, "commit": "37650e601c762f0535ca94b85b1886d83535db2c", "branche": "session/03-recherche-dans-les-notes", "horodatage": "2026-12-22T23:25:04.530000+00:00", "tete_verifiee": "c1ced32a485e5a8b47f62cf463ff217b500490d1"}', '2026-12-22 23:25:04.536672+00', '2026-12-22 23:25:04.536672+00', '1425', 78);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9a0f-7003-9f24-b55c6540fdf1', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-dev-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-recette-c"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-dev-b"}], "candidats": ["simule-dev-a", "simule-dev-b"], "adaptateur": "simule", "complexite": 2, "horodatage": "2026-12-22T23:25:03.375000+00:00", "type_passe": "DEVELOPPEMENT", "numero_passe": 1, "justification": "Modèle retenu : simule-dev-a (simule, adaptateur simule).\nComplexité 2 ; niveau du modèle en développement : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 2 candidats, à égalité avec d''autres.\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-dev-b.\nÉcartés : simule-planificateur (adaptateur simule sans ce rôle) ; simule-recette-a (adaptateur simule sans ce rôle) ; simule-recette-b (adaptateur simule sans ce rôle) ; simule-recette-c (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:03.384508+00', '2026-12-22 23:25:03.384508+00', '1395', 55);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9ccd-7005-8670-616efb329e71', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-9a27-7004-a06b-af72fd5a8cc2', 'session.transition', 'simule-dev-a', '{"de": "EN_DEVELOPPEMENT", "vers": "EN_RECETTE", "passe": 1, "actions": [{"type": "PasserPrPrete"}], "evenement": {"type": "PasseTerminee", "ci_verte": true, "detail_ci": "", "pr_presente": true, "compte_rendu": "TERMINEE", "nb_tests_apres": 13, "nb_tests_avant": 12, "alerte_securite": null, "non_verifies_pr": [], "rapport_present": true, "motifs_controles": [], "fichiers_modifies": ["rapports/04-session.md", "src/export_des_notes/module_1.py", "src/export_des_notes/test_module_1.py"], "controles_en_echec": [], "non_verifies_compte_rendu": [], "code_modifie_hors_resolution": true}, "horodatage": "2026-12-22T23:25:04.077000+00:00", "transition": "EN_DEVELOPPEMENT/PasseTerminee/vers-recette", "type_passe": "DEVELOPPEMENT", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:04.090835+00', '2026-12-22 23:25:04.090835+00', '1407', 60);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9d1a-7004-8c0b-7ca6af0e268e', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-9a22-7004-ab07-7dd20e5fd6be', 'passe.terminee', 'simule-dev-a', '{"etat": "TERMINEE", "verdict": null, "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:04.154000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:04.164004+00', '2026-12-22 23:25:04.164004+00', '1409', 63);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9d63-7001-b0fe-64d7c6205436', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-9d42-7008-90f7-7fa5e3ff50ea', 'passe.lancee', 'orchestrateur', '{"agent": "simule-recette-a", "modele": "simule-recette-a", "numero": 2, "gabarit": "recette", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:04.227000+00:00", "type_passe": "RECETTE", "gabarit_version": "sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a"}', '2026-12-22 23:25:04.235258+00', '2026-12-22 23:25:04.235258+00', '1413', 66);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9dc9-7009-95ca-b2b06d88e6dc', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-9d42-7008-90f7-7fa5e3ff50ea', 'session.transition', 'simule-recette-a', '{"de": "EN_RECETTE", "vers": "A_FUSIONNER", "passe": 2, "actions": [{"type": "VerifierConditionsFusion"}], "evenement": {"type": "VerdictRendu", "valeur": "VALIDEE", "agent_recette": "simule-recette-a", "fichiers_modifies": ["rapports/04-session.recette.md"], "agents_ayant_touche": ["simule-dev-a"], "criteres_bloquants_en_echec": 0}, "horodatage": "2026-12-22T23:25:04.329000+00:00", "transition": "EN_RECETTE/VerdictRendu/validee", "type_passe": "RECETTE", "recettes_refusees": 0, "echecs_consecutifs": 0, "risques_non_eprouves": ["données simulées : aucun fichier réel relu"]}', '2026-12-22 23:25:04.33801+00', '2026-12-22 23:25:04.33801+00', '1416', 70);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e30-700c-981a-2cc96cf2d889', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'session.dependantes_relachees', 'orchestrateur', '{"horodatage": "2026-12-22T23:25:04.432000+00:00"}', '2026-12-22 23:25:04.439707+00', '2026-12-22 23:25:04.439707+00', '1421', 74);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e5d-7009-b3e9-4b24aae4210d', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-9dd8-7008-a609-6342ec1a8b79', 'session.transition', 'simule-recette-a', '{"de": "EN_RECETTE", "vers": "A_FUSIONNER", "passe": 2, "actions": [{"type": "VerifierConditionsFusion"}], "evenement": {"type": "VerdictRendu", "valeur": "VALIDEE", "agent_recette": "simule-recette-a", "fichiers_modifies": ["rapports/03-session.recette.md"], "agents_ayant_touche": ["simule-dev-a"], "criteres_bloquants_en_echec": 0}, "horodatage": "2026-12-22T23:25:04.477000+00:00", "transition": "EN_RECETTE/VerdictRendu/validee", "type_passe": "RECETTE", "recettes_refusees": 0, "echecs_consecutifs": 0, "risques_non_eprouves": ["données simulées : aucun fichier réel relu"]}', '2026-12-22 23:25:04.48529+00', '2026-12-22 23:25:04.48529+00', '1423', 76);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e84-700a-836a-d2bd004ae717', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'session.transition', 'orchestrateur', '{"de": "A_FUSIONNER", "vers": "FUSIONNEE", "actions": [{"type": "Fusionner"}, {"type": "RelacherDependantes"}], "evenement": {"type": "ConditionsFusionEvaluees", "conflit": false, "ci_verte": true, "detail_ci": "", "rapports_presents": true, "verdict_sur_dernier_commit_de_code": true}, "horodatage": "2026-12-22T23:25:04.516000+00:00", "transition": "A_FUSIONNER/ConditionsFusionEvaluees/fusion", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:04.523427+00', '2026-12-22 23:25:04.523427+00', '1424', 77);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e9e-700c-9335-760987868784', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'session.dependantes_relachees', 'orchestrateur', '{"horodatage": "2026-12-22T23:25:04.542000+00:00"}', '2026-12-22 23:25:04.546564+00', '2026-12-22 23:25:04.546564+00', '1426', 79);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9ab2-7003-8fe0-5ac2e060ffb1', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-9a22-7004-ab07-7dd20e5fd6be', 'passe.controles', 'orchestrateur', '{"reussi": true, "en_echec": [], "resultats": [{"nom": "perimetre", "motif": "3 fichier(s), tous dans les zones", "reussi": true, "details": [], "libelle": "Fichiers dans les zones déclarées", "alerte_securite": false}, {"nom": "plan_et_journal", "motif": "aucun fichier de plan ou de journal modifié", "reussi": true, "details": [], "libelle": "Plan et journal non modifiés (RG-09)", "alerte_securite": false}, {"nom": "nombre_de_tests", "motif": "12 test(s) exécuté(s) avant, 13 après", "reussi": true, "details": [], "libelle": "Nombre de tests non décroissant (RG-08)", "alerte_securite": false}, {"nom": "secrets", "motif": "aucun secret détecté dans les lignes ajoutées", "reussi": true, "details": [], "libelle": "Aucun secret dans le diff", "alerte_securite": false}, {"nom": "dependances", "motif": "aucun fichier de dépendances modifié", "reussi": true, "details": [], "libelle": "Nouvelles dépendances vérifiées", "alerte_securite": false}, {"nom": "taille_du_diff", "motif": "31 ligne(s) modifiée(s) pour un plafond de 5000", "reussi": true, "details": [], "libelle": "Taille du diff sous le plafond", "alerte_securite": false}, {"nom": "rapport", "motif": "rapports/03-session.md présent et conforme au modèle", "reussi": true, "details": [], "libelle": "Rapport présent et conforme au modèle", "alerte_securite": false}], "horodatage": "2026-12-22T23:25:03.538000+00:00", "alerte_securite": null}', '2026-12-22 23:25:04.147704+00', '2026-12-22 23:25:04.147704+00', '1408', 61);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9d1d-7006-bfec-bbf6d2f997d7', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'session.transition', 'orchestrateur', '{"de": "EN_RECETTE", "vers": "EN_RECETTE", "actions": [{"type": "LancerPasse", "type_passe": "RECETTE"}], "evenement": {"type": "CreneauLibre", "budget_eur": null, "ci_main_verte": true, "cout_engage_eur": "0", "plafond_passe_eur": null, "interrupteur_arret": false, "cout_estime_passe_eur": "0.1000"}, "horodatage": "2026-12-22T23:25:04.157000+00:00", "transition": "EN_RECETTE/CreneauLibre/recette", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:04.16725+00', '2026-12-22 23:25:04.16725+00', '1410', 62);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9d34-7005-86eb-39eee6e443d0', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-9a22-7004-ab07-7dd20e5fd6be', 'session.transition', 'simule-dev-a', '{"de": "EN_DEVELOPPEMENT", "vers": "EN_RECETTE", "passe": 1, "actions": [{"type": "PasserPrPrete"}], "evenement": {"type": "PasseTerminee", "ci_verte": true, "detail_ci": "", "pr_presente": true, "compte_rendu": "TERMINEE", "nb_tests_apres": 13, "nb_tests_avant": 12, "alerte_securite": null, "non_verifies_pr": [], "rapport_present": true, "motifs_controles": [], "fichiers_modifies": ["rapports/03-session.md", "src/recherche_dans_les_notes/module_1.py", "src/recherche_dans_les_notes/test_module_1.py"], "controles_en_echec": [], "non_verifies_compte_rendu": [], "code_modifie_hors_resolution": true}, "horodatage": "2026-12-22T23:25:04.180000+00:00", "transition": "EN_DEVELOPPEMENT/PasseTerminee/vers-recette", "type_passe": "DEVELOPPEMENT", "recettes_refusees": 0, "echecs_consecutifs": 0}', '2026-12-22 23:25:04.196132+00', '2026-12-22 23:25:04.196132+00', '1412', 65);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9da9-7003-bd90-fa62bf31e64b', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', '01a2a012-9d42-7008-90f7-7fa5e3ff50ea', 'passe.terminee', 'simule-recette-a', '{"etat": "TERMINEE", "verdict": "VALIDEE", "cout_eur": "0.10", "horodatage": "2026-12-22T23:25:04.297000+00:00", "motif_echec": null, "motifs_rejet": []}', '2026-12-22 23:25:04.308017+00', '2026-12-22 23:25:04.308017+00', '1414', 67);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9dce-7007-8b03-7a505357a4c6', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', NULL, 'modele.choisi', 'orchestrateur', '{"acces": null, "modele": "simule-recette-a", "ecartes": [{"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-a"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-dev-b"}, {"motif": "ROLE", "detail": "adaptateur simule sans ce rôle", "modele": "simule-planificateur"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-b"}, {"motif": "EGALITE", "detail": "même niveau (3) et même coût attendu (0,20 € par session validée) : départagé par l''ordre alphabétique du nom du modèle", "modele": "simule-recette-c"}], "candidats": ["simule-recette-a", "simule-recette-b", "simule-recette-c"], "adaptateur": "simule", "complexite": 2, "horodatage": "2026-12-22T23:25:04.334000+00:00", "type_passe": "RECETTE", "numero_passe": 2, "justification": "Modèle retenu : simule-recette-a (simule, adaptateur simule).\nComplexité 2 ; niveau du modèle en recette : 3.\nCoût attendu par session validée : 0,20 € (passe estimée à 0,10 €, taux de validation 50 % (par défaut, pas encore mesuré)) ; le plus bas des 3 candidats, à égalité avec d''autres.\nDistinct des modèles qui ont développé la session : simule-dev-a (RG-02).\nÀ égalité de niveau et de coût attendu, départagé par l''ordre alphabétique du nom du modèle : simule-recette-b, simule-recette-c.\nÉcartés : simule-dev-a (adaptateur simule sans ce rôle) ; simule-dev-b (adaptateur simule sans ce rôle) ; simule-planificateur (adaptateur simule sans ce rôle).", "en_attente_budget": false}', '2026-12-22 23:25:04.339545+00', '2026-12-22 23:25:04.339545+00', '1417', 69);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9df6-7001-bfd5-5d0834b71b58', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7331-97c5-5683e553070a', '01a2a012-9dd8-7008-a609-6342ec1a8b79', 'passe.lancee', 'orchestrateur', '{"agent": "simule-recette-a", "modele": "simule-recette-a", "numero": 2, "gabarit": "recette", "adaptateur": "simule", "horodatage": "2026-12-22T23:25:04.374000+00:00", "type_passe": "RECETTE", "gabarit_version": "sha256:8c09ed9ef61d933c77e255e4450237f44c63a3698eb0d11d857f2ec45a8a9d6a"}', '2026-12-22 23:25:04.389263+00', '2026-12-22 23:25:04.389263+00', '1418', 71);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9e25-700b-9aa7-2bda10ca79f9', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', '01a2a012-8f7b-7332-92dc-00cef898d0d9', NULL, 'session.fusionnee', 'orchestrateur', '{"pr": 5, "commit": "b9d36d3a3ece411063cb4da4bb17a6442d064120", "branche": "session/04-export-des-notes", "horodatage": "2026-12-22T23:25:04.421000+00:00", "tete_verifiee": "76cbbb6f86694be5725c8d7036f04b1ea64b6e5c"}', '2026-12-22 23:25:04.428041+00', '2026-12-22 23:25:04.428041+00', '1420', 73);
INSERT INTO public.evenement (id, organisation_id, projet_id, session_id, passe_id, type, acteur, donnees, cree_le, maj_le, xact, rang) OVERRIDING SYSTEM VALUE VALUES ('01a2a012-9eb7-7004-8034-b2b78fbcfe1f', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '00000000-0000-7000-8000-000000000029', NULL, NULL, 'projet.termine', 'orchestrateur', '{"etats": {"01": "FUSIONNEE", "02": "FUSIONNEE", "03": "FUSIONNEE", "04": "FUSIONNEE"}, "passes": 8, "horodatage": "2026-12-22T23:25:04.567000+00:00"}', '2026-12-22 23:25:04.574241+00', '2026-12-22 23:25:04.574241+00', '1427', 80);


--
-- Data for Name: jalon; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: secret_valeur; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: session_jalon; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: utilisateur; Type: TABLE DATA; Schema: public; Owner: cadence
--



--
-- Data for Name: verdict; Type: TABLE DATA; Schema: public; Owner: cadence
--

INSERT INTO public.verdict (id, organisation_id, passe_id, valeur, defauts, commit_recette, cree_le, maj_le) VALUES ('01a2a012-9464-752f-a0af-ea812967c4b4', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-93ee-7008-bc27-02df89bf9d04', 'VALIDEE', '[]', '4ee693eb4fda6118ca474a89e45a8db61b656427', '2026-12-22 23:25:01.915552+00', '2026-12-22 23:25:01.915552+00');
INSERT INTO public.verdict (id, organisation_id, passe_id, valeur, defauts, commit_recette, cree_le, maj_le) VALUES ('01a2a012-9920-76a6-9533-5ed3ff664b1b', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-9897-7008-ad8d-7ab48aad4370', 'VALIDEE', '[]', 'dd51884439715fdeaba0e9cc8eaa2e2c9fd22e71', '2026-12-22 23:25:03.125391+00', '2026-12-22 23:25:03.125391+00');
INSERT INTO public.verdict (id, organisation_id, passe_id, valeur, defauts, commit_recette, cree_le, maj_le) VALUES ('01a2a012-9dbd-75a8-8f45-b15f84a2f774', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-9d42-7008-90f7-7fa5e3ff50ea', 'VALIDEE', '[]', '76cbbb6f86694be5725c8d7036f04b1ea64b6e5c', '2026-12-22 23:25:04.308017+00', '2026-12-22 23:25:04.308017+00');
INSERT INTO public.verdict (id, organisation_id, passe_id, valeur, defauts, commit_recette, cree_le, maj_le) VALUES ('01a2a012-9e52-7130-8fec-526e6a904096', '01a2a012-8afd-7007-8411-fcc57e5c69e8', '01a2a012-9dd8-7008-a609-6342ec1a8b79', 'VALIDEE', '[]', 'c1ced32a485e5a8b47f62cf463ff217b500490d1', '2026-12-22 23:25:04.457058+00', '2026-12-22 23:25:04.457058+00');


--
-- Name: evenement_rang_seq; Type: SEQUENCE SET; Schema: public; Owner: cadence
--

SELECT pg_catalog.setval('public.evenement_rang_seq', 80, true);


--
-- PostgreSQL database dump complete
--


