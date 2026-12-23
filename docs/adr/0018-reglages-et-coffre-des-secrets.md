# ADR 0018 — Réglages : coffre chiffré des clés, test des accès, réglages transmis au pilotage

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 13, en attente de recette) |
| Date | 2026-12-14 |
| Date de vérification | 2026-12-14 (`cryptography` 50.0.2 déjà présent, `cryptography.fernet.MultiFernet` lu dans le paquet installé ; points de test des fournisseurs lus dans leur documentation, voir § 3) |
| Contexte | `spec/SPECIFICATION.md` § 2.7, 3.3, 3.7, 4.4 ; ADR 0011 (budgets), 0014 (API), 0015 (passerelle) |
| Numérotation | ADR 0017 pris par la session 20 ; migration **0008** chaînée sur la 0007 |

## Contexte

La session 13 permet au porteur de déclarer ses accès depuis l'écran Réglages : une clé d'API ou un jeton d'abonnement est saisi une fois, chiffré au repos, puis jamais réaffiché. Elle demande aussi que les plafonds saisis soient appliqués par l'ordonnancement et que l'arrêt d'urgence suspende tout lancement en moins de 5 secondes.

## Décisions

### 1. Chiffrement par `cryptography` (Fernet), pas de nouvelle dépendance

Le fichier de session demande « libsodium ou équivalent, clé maître hors base ». `cryptography`, déjà utilisé pour le second facteur (ADR 0014), fournit `Fernet` : chiffrement authentifié (AES-128-CBC puis HMAC-SHA256, vecteur aléatoire), donc équivalent pour ce besoin. Ajouter PyNaCl doublerait la brique sans gain. `MultiFernet` permet la **rotation** : `CADENCE_COFFRE_CLE` accepte plusieurs clés séparées par des virgules, la première chiffre, toutes déchiffrent.

La clé maître est distincte de celle du second facteur (`CADENCE_API_CLE_CHIFFREMENT`) : révoquer l'une ne touche pas l'autre. Elle est facultative au démarrage ; sans elle, l'API refuse d'enregistrer une clé (503, message qui nomme la variable).

### 2. Stockage : `secret_valeur` à côté de `secret_ref`

`secret_ref` reste ce que dit la spécification : un nom et un emplacement, **jamais** la valeur. La valeur chiffrée est rangée dans une nouvelle table `secret_valeur` (une ligne par référence, `organisation_id`, colonnes communes). `secret_ref.coffre_chemin` vaut `secret_valeur/<id>`. Un accès (`acces.secret_ref_id`) pointe vers sa référence ; la révocation **efface** la ligne chiffrée.

Aucun schéma de réponse ne lit `secret_valeur` ; les erreurs de validation (422) ne renvoient plus la saisie (`input` retiré par un gestionnaire global) ; ni l'audit ni le journal ne portent la valeur. Seul le test de validité déchiffre.

### 3. Test de validité dans un adaptateur, sans consommer de jetons

`adaptateurs/verification_acces.py` est le seul code qui connaît les fournisseurs pour ce test (`spec` § 3.5) :

| Fournisseur | Requête | Source |
| --- | --- | --- |
| Mistral (`cle_api`) | `GET https://api.mistral.ai/v1/models`, `Authorization: Bearer` | docs.mistral.ai, « List Models » |
| OpenRouter (`cle_api`) | `GET https://openrouter.ai/api/v1/key`, `Authorization: Bearer` ; 401 si l'authentification échoue | openrouter.ai, « Get current API key » |

**Non vérifié** : le code renvoyé par Mistral pour une clé invalide (la documentation ne publie que 200) ; 401 et 403 sont lus comme « clé refusée », tout autre code comme « fournisseur injoignable ». Les abonnements (Vibe, Claude Code) n'ont pas de point de lecture documenté : résultat `NON_TESTABLE` à l'enregistrement, jamais une réponse devinée. Depuis la session 30, le porteur peut les tester volontairement par leur CLI officielle (ADR 0011 § 10) : le jeton testé est celui du worker, pas celui du coffre. L'origine d'une clé d'API est aussi déclarée à la saisie ; une clé d'abonnement y est refusée (P2-9, `spec` § 3.5).

### 4. Réglages transmis au pilotage par Temporal

- **Budgets et seuils** : déjà relus en base à chaque tour (`etat_budget`, ADR 0011). Un nouveau signal `reglages_modifies` de `ProjetWorkflow` déclenche le tour aussitôt.
- **Parallélisme** : porté par le même signal et appliqué au tour suivant (il n'était lu qu'au démarrage).
- **Heure du récapitulatif** : `projet.heure_recapitulatif`, transmise au démarrage puis par le signal `heure_recapitulatif` de `RecapitulatifWorkflow`, qui recalcule son prochain envoi (minuterie interrompue par `wait_condition`).
- **Arrêt d'urgence** : `projet.arret_urgence` en base ; il met aussi le projet en pause et passe par le signal existant `interrupteur_arret`. Une requête `interrupteur` du workflow permet de vérifier son application. L'interruption des passes déjà lancées reste une suite (ADR 0014).

Rien n'est écrit à la main : ni file, ni boucle, ni table d'état de workflow.

### 5. Cohérence des saisies dans le domaine

`domaine.budgets.verifier_saisie` complète `verifier_plafonds` : plafond d'une passe ≤ budget mensuel ≤ budget total (un plafond vide n'est pas comparé), seuils en pourcentage (au plus 100 %) et distincts. L'API renvoie le message du domaine (422, en français) ; l'écran applique les mêmes règles avant l'envoi.

## Conséquences

- Une copie de la base seule ne permet pas de lire une clé ; perdre `CADENCE_COFFRE_CLE` rend les clés illisibles (à ressaisir).
- **Suite** : remettre les clés du coffre à la passerelle LiteLLM et au proxy de sortie (aujourd'hui fournies par variables d'environnement, ADR 0015 et 0017), puis masquer ces valeurs dans les journaux comme les autres secrets.
