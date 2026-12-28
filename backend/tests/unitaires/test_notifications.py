"""Courriels et fichiers de décision : français, lien direct, et jamais de valeur de secret."""

import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from cadence.config import charger_configuration
from cadence.domaine.cloture import (
    defaut_du_critere,
    retour_du_defaut,
    titre_court,
    validation_commentee,
)
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.github.faux_depot import FauxDepot, FichierExistant
from cadence.github.protection import refus_de_protection
from cadence.notifications.courriel import Courriel, NotifieurSmtp
from cadence.notifications.gabarits import (
    FicheDecision,
    FicheEscalade,
    formater_duree,
    formater_instant,
    rendre_decision,
    rendre_escalade,
    rendre_recapitulatif,
    rendre_relance,
)
from cadence.notifications.masquage import MASQUE, couper, masquer
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel

LIEN = "http://tableau.exemple.test/escalades/0193a1b2-c3d4-7e5f-8a9b-0c1d2e3f4a5b"

# Valeurs de secret factices, aux formats usuels (aucune n'est réelle).
# Construits par concaténation : le texte du dépôt ne contient aucun jeton complet (gitleaks).
JETONS = [
    "sk-" + "proj-FAUXfauxFAUXfauxFAUX1234",
    "gh" + "p_FAUXfauxFAUXfauxFAUXfaux1234",
    "github" + "_pat_FAUX_fauxFAUXfauxFAUX1234",
    "xo" + "xb-0000000000-FAUXfaux",
    "AK" + "IA" + "FAUX" * 4,
    "AI" + "za" + "F" * 35,
    "ey" + "JhbGciOiJub25lIn0." + "ey" + "JzdWIiOiJmYXV4In0.ZmF1eHNpZ25hdHVyZQ",
]
PEM = "-----BEGIN " + "PRIVATE KEY-----\nRkFVWA==\n-----END " + "PRIVATE KEY-----"
SECRET_CONFIGURATION = "mot-de-passe-de-configuration-factice"  # noqa: S105 (factice)


def _fiche(texte_agent: str = "") -> FicheEscalade:
    return FicheEscalade(
        projet="Projet jouet",
        categorie="Secret ou accès",
        question=f"Il manque MISTRAL_API_KEY dans l'environnement de recette. {texte_agent}",
        contexte=f"La recette ne peut pas appeler le modèle.\n{texte_agent}",
        bloque="La session 01 est bloquée jusqu'à votre réponse ; les autres continuent.",
        cree_le=formater_instant(datetime(2026, 12, 8, 9, 15, tzinfo=UTC)),
        echeance=formater_instant(datetime(2026, 12, 11, 9, 15, tzinfo=UTC)),
        lien=LIEN,
        session="01 — Socle",
        options=[("A", "Ajouter la clé"), ("B", f"Utiliser {texte_agent}")],
        recommandation=f"A {texte_agent}",
    )


def _tous_les_rendus(texte_agent: str, secrets: list[str]) -> list[str]:
    fiche = _fiche(texte_agent)
    rendus = [
        *rendre_escalade(fiche, secrets),
        *rendre_relance(fiche, 1, 2, timedelta(hours=24), "le 11/12/2026", secrets),
        *rendre_relance(fiche, 2, 2, timedelta(hours=72), None, secrets),
        *rendre_recapitulatif("Projet jouet", "08/12/2026", [fiche], [fiche], LIEN, secrets),
        rendre_decision(
            FicheDecision(
                jour="08/12/2026",
                projet="Projet jouet",
                categorie="Secret ou accès",
                escalade_id="0193a1b2",
                question=fiche.question,
                contexte=fiche.contexte,
                decision=f"Option A : {texte_agent}",
                auteur="porteur",
                session="01 — Socle",
                options=fiche.options,
            ),
            secrets,
        ),
    ]
    return rendus


# --- Aucun secret --------------------------------------------------------------------


@pytest.mark.parametrize("jeton", [*JETONS, PEM])
def test_aucun_gabarit_ne_laisse_passer_un_jeton(jeton: str) -> None:
    rendus = _tous_les_rendus(f"la valeur {jeton} trouvée dans le journal", [])
    for rendu in rendus:
        assert jeton not in rendu
        # Aucun fragment non plus, y compris dans un sujet tronqué.
        assert "FAUX" not in rendu and "RkFVWA" not in rendu and "eyJ" not in rendu
        assert "FFFFFFFF" not in rendu
    assert all(MASQUE in rendu for rendu in rendus[1::2][:3])


def test_aucun_gabarit_ne_laisse_passer_un_secret_de_la_configuration() -> None:
    configuration = charger_configuration(
        {
            "CADENCE_DATABASE_URL": f"postgresql+asyncpg://cadence:{SECRET_CONFIGURATION}@h/b",
            "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
            "CADENCE_SMTP_PASSWORD": "autre-secret-smtp-factice",
        }
    )
    secrets = list(configuration.valeurs_secretes())
    assert SECRET_CONFIGURATION in secrets and "autre-secret-smtp-factice" in secrets
    texte = f"connexion avec {SECRET_CONFIGURATION} et autre-secret-smtp-factice"
    for rendu in _tous_les_rendus(texte, secrets):
        assert SECRET_CONFIGURATION not in rendu
        assert "autre-secret-smtp-factice" not in rendu


# À part : écrit d'un bloc, l'exemple factice ressemble à un vrai en-tête pour gitleaks.
ENTETE = "Authorization: Bearer"


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("MISTRAL_API_KEY=valeur-tres-secrete", f"MISTRAL_API_KEY={MASQUE}"),
        ("password: hunter22", f"password: {MASQUE}"),
        ("CADENCE_SMTP_PASSWORD = 'abcd1234'", f"CADENCE_SMTP_PASSWORD = {MASQUE}"),
        ("postgresql://moi:motdepasse@hote/base", f"postgresql://moi:{MASQUE}@hote/base"),
        ("Authorization: Bearer essai-factice-42", f"Authorization: Bearer {MASQUE}"),
        (
            f"curl -H '{ENTETE} essai.factice.42'",
            f"curl -H '{ENTETE} {MASQUE}'",
        ),
        ("mot de passe : Essai-factice-42", f"mot de passe : {MASQUE}"),
        (
            "Le mot de passe de la base est essai42factice.",
            f"Le mot de passe de la base est {MASQUE}.",
        ),
        ("mot de passe : essai-tout-factice", f"mot de passe : {MASQUE}"),
        # Réserve A4 du lot 3 : les mêmes phrases en anglais.
        ("The password is Essai-factice-42.", f"The password is {MASQUE}."),
        ("password for the base is « essaifactice »", f"password for the base is « {MASQUE} »"),
        ("passphrase : essai-tout-factice", f"passphrase : {MASQUE}"),
        ("La passphrase est essai42factice.", f"La passphrase est {MASQUE}."),
        ("Mot de passe : « essaifactice »", f"Mot de passe : « {MASQUE} »"),
        ("mot de passe = `essaifactice`, puis valider", f"mot de passe = `{MASQUE}`, puis valider"),
        ("clé d'API : essai42factice", f"clé d'API : {MASQUE}"),
    ],
)
def test_masquage_garde_le_nom_et_retire_la_valeur(texte: str, attendu: str) -> None:
    assert masquer(texte) == attendu


@pytest.mark.parametrize(
    "texte",
    [
        "Il manque `MISTRAL_API_KEY` dans l'environnement de recette.",
        "Il ne contient jamais de valeur de secret : seuls les noms sont cités.",
        LIEN,
        "commit 3f48d48a9c34f6a021273fa22c0b0c1d2e3f4a5b",
        "Clé : MISTRAL_API_KEY",
        "Mot de passe : obligatoire, douze caractères au moins.",
        "Mot de passe : 12 caractères au moins.",
        "Le mot de passe est oublié, puis réinitialisé par courriel.",
        "La clé d'API est `CADENCE_CLE_ESSAI`, à déclarer dans Réglages.",
        "The password is required, then checked on every page.",
        "The password is case-sensitive.",
        "Passphrase : à demander au porteur.",
        "Mot de passe : CADENCE_ADMIN_MOT_DE_PASSE, à renseigner dans .env.",
        "Mot de passe oublié : la page renvoie une erreur 500.",
        "Le champ « mot de passe » : vide, il doit être refusé (C2).",
        "Jeton : expiré après 30 minutes.",
        "Bearer authentication est refusé avec un code 401.",
        "Le schéma Bearer est attendu dans l'en-tête.",
        "Clé d'API : voir https://docs.example.org/v1/cles",
    ],
)
def test_masquage_laisse_intact_un_texte_sans_secret(texte: str) -> None:
    assert masquer(texte) == texte


# --- Contenu des courriels -------------------------------------------------------------


def test_courriel_d_escalade_en_francais_avec_lien_direct() -> None:
    sujet, corps = rendre_escalade(_fiche())
    assert sujet.startswith("[Cadence · Projet jouet] Secret ou accès : Il manque")
    for attendu in (
        "Cadence a besoin de votre décision.",
        "Contexte",
        "Question",
        "Options\n  A. Ajouter la clé\n",
        "Recommandation : A",
        "En attendant votre réponse\nLa session 01 est bloquée",
        f"Répondre : {LIEN}",
        "Dernier rappel prévu le : 11/12/2026 à 10:15 (heure de Paris)",
        "Une décision n'est jamais déduite du silence",
    ):
        assert attendu in corps


def test_courriel_du_plan_mene_au_plan() -> None:
    """RP-49 : lien direct vers l'écran où relire le plan ; absent des autres questions."""
    activites = ActivitesEscalade.__new__(ActivitesEscalade)
    activites.parametres = ParametresCourriel("https://cadence.exemple.test")

    def corps(categorie: CategorieEscalade) -> str:
        fiche = activites._fiche(
            *("Projet jouet", uuid.uuid4(), categorie, "Approuver ?", None, None, [], None, None),
            *(datetime(2026, 12, 8, 9, 15, tzinfo=UTC), None, "Europe/Paris"),
        )
        return rendre_escalade(fiche)[1]

    lien = "Relire le plan : https://cadence.exemple.test/plan/approbation\nRépondre : "
    assert lien in corps(CategorieEscalade.VALIDATION_PLAN)
    assert "Relire le plan" not in corps(CategorieEscalade.CHOIX_TECHNIQUE)


def test_code_en_ligne_lisible_en_texte_brut() -> None:
    sujet, corps = rendre_escalade(_fiche("Voir `tests/test_a.py` et `make verifier`."))
    assert "`" not in sujet + corps
    assert "Voir « tests/test_a.py » et « make verifier »." in corps


def test_relances_et_derniere_relance() -> None:
    _, premiere = rendre_relance(_fiche(), 1, 2, timedelta(hours=24), "le 11/12/2026", ())
    assert "Relance n° 1 : cette question attend votre réponse depuis 24 h." in premiere
    assert "une nouvelle relance partira le 11/12/2026" in premiere
    sujet, derniere = rendre_relance(_fiche(), 2, 2, timedelta(hours=72), None, ())
    assert sujet.startswith("[Cadence · Projet jouet] Relance n° 2 : ")
    assert "depuis 3 jours" in derniere
    assert "rien n'est décidé à votre place" in derniere


def test_recapitulatif_singulier_et_pluriel() -> None:
    sujet, corps = rendre_recapitulatif("P", "08/12/2026", [_fiche()], [], LIEN)
    assert sujet == "[Cadence · P] Récapitulatif du 08/12/2026 : 1 question pour vous"
    assert "1 nouvelle question attend votre décision" in corps
    assert "Toujours en attente" not in corps
    sujet, corps = rendre_recapitulatif("P", "08/12/2026", [_fiche(), _fiche()], [_fiche()], LIEN)
    assert sujet.endswith("2 questions pour vous")
    assert "2 nouvelles questions attendent votre décision" in corps
    assert "Question 2 sur 2" in corps and "Toujours en attente de votre réponse" in corps


def test_sujet_tronque_les_questions_longues() -> None:
    sujet, _ = rendre_escalade(_fiche("x " * 100))
    assert sujet.endswith("…") and len(sujet) < 140


def test_formats_de_date_et_de_duree() -> None:
    assert formater_instant(datetime(2026, 7, 1, 7, 5, tzinfo=UTC)) == (
        "01/07/2026 à 09:05 (heure de Paris)"
    )
    assert formater_instant(datetime(2026, 7, 1, tzinfo=UTC), "America/New_York").endswith(
        "(heure de New York)"
    )
    assert formater_duree(timedelta(hours=5)) == "5 h"
    assert formater_duree(timedelta(hours=24)) == "24 h"
    assert formater_duree(timedelta(hours=48)) == "2 jours"
    assert formater_duree(timedelta(hours=53)) == "2 jours et 5 h"


def test_fichier_de_decision_au_format_adr() -> None:
    contenu = rendre_decision(
        FicheDecision(
            jour="08/12/2026",
            projet="Projet jouet",
            categorie="Décision produit",
            escalade_id="0193",
            question="Un utilisateur peut-il appartenir à deux organisations ?",
            contexte="La spécification ne le dit pas.",
            decision="Option B : Non",
            auteur="porteur",
            options=[("A", "Oui"), ("B", "Non")],
            recommandation="B",
        )
    )
    assert contenu.startswith("# Décision — Un utilisateur peut-il appartenir")
    for section in ("## Contexte", "## Question", "## Options envisagées", "## Décision"):
        assert section in contenu
    assert "| Session | projet entier |" in contenu
    assert "Option B : Non" in contenu and "- **B.** Non" in contenu
    assert "RG-11" in contenu


# --- Envoi SMTP et faux dépôt ------------------------------------------------------------


def test_message_smtp_entetes_et_message_id_stable() -> None:
    configuration = charger_configuration(
        {
            "CADENCE_DATABASE_URL": "postgresql+asyncpg://u:p@h/b",
            "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
            "CADENCE_SMTP_HOST": "127.0.0.1",
            "CADENCE_EMAIL_FROM": "cadence@exemple.test",
        }
    )
    notifieur = NotifieurSmtp(configuration)
    assert notifieur.actif
    courriel = Courriel(("a@exemple.test", "b@exemple.test"), "Sujet é", "Corps é", "cadence-1")
    message = notifieur.message(courriel)
    assert message["From"] == "cadence@exemple.test"
    assert message["To"] == "a@exemple.test, b@exemple.test"
    assert message["Message-ID"] == "<cadence-1@exemple.test>"
    assert message["Content-Language"] == "fr"
    assert message.get_content().strip() == "Corps é"
    sans_serveur = charger_configuration(
        {"CADENCE_DATABASE_URL": "postgresql+asyncpg://u:p@h/b", "CADENCE_TEMPORAL_ADDRESS": "t"}
    )
    assert not NotifieurSmtp(sans_serveur).actif


def test_faux_depot_ecrit_sur_main_de_facon_idempotente() -> None:
    depot = FauxDepot()
    sha = depot.ecrire_sur_main("decisions/a.md", "contenu")
    assert re.fullmatch(r"[0-9a-f]{40}", sha)
    assert depot.ecrire_sur_main("decisions/a.md", "contenu") == sha
    assert depot.sha_main == sha
    with pytest.raises(FichierExistant):
        depot.ecrire_sur_main("decisions/a.md", "autre contenu")


SECRETS_COUPES = [
    pytest.param("sk-" + "essai" * 6, (), id="jeton"),
    pytest.param("valeur connue de cadence", ("valeur connue de cadence",), id="configuration"),
    pytest.param("mot de passe : Essai-factice-42", (), id="phrase"),
]


@pytest.mark.parametrize(("secret", "connues"), SECRETS_COUPES)
def test_un_secret_a_cheval_sur_la_coupe_reste_masque(
    secret: str, connues: tuple[str, ...]
) -> None:
    """Recette du lot 3, D2 : coupé avant d'être masqué, le début du secret restait lisible."""
    marque = secret.split(" : ")[-1][:9]
    for avant in range(60, 120):
        texte = f"{'x' * avant} {secret} puis la suite du constat, assez longue pour être coupée"
        assert marque not in couper(texte, 120, connues)
        constat = defaut_du_critere("C1", texte)
        assert marque not in titre_court(constat, connues)
        assert marque not in retour_du_defaut(constat, connues).titre
        assert len(titre_court(constat, connues)) <= 120
        assert connues or marque not in validation_commentee(texte)
        assert connues or marque not in str(refus_de_protection(422, texte * 3))
