"""Compte rendu structuré : schéma, cohérence, extraction et relance (`spec` § 3.5)."""

import copy
import json
from typing import Any

import pytest

from cadence.adaptateurs.compte_rendu import (
    LONGUEUR_CITATION_MAX,
    MARQUEUR_DEBUT,
    MARQUEUR_FIN,
    Accepte,
    BlocAbsent,
    CompteRenduInvalide,
    EchecTechnique,
    Relancer,
    decider,
    en_bloc,
    extraire,
    valider,
    vers_interface,
)
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict

DEV: dict[str, Any] = {
    "type_passe": "developpement",
    "etat": "terminée",
    "criteres": [
        {"code": "C1", "atteint": True, "preuve": "uv run pytest"},
        {"code": "C2", "atteint": True, "preuve": "test_x"},
    ],
    "non_verifie": ["option --foo de l'outil"],
    "commits": ["abc1234"],
}

RECETTE: dict[str, Any] = {
    "type_passe": "recette",
    "etat": "terminée",
    "criteres": [
        {"code": "C1", "atteint": True, "preuve": "rejoué"},
        {"code": "C2", "atteint": False, "preuve": "ZeroDivisionError", "bloquant": True},
    ],
    "defauts": [
        {
            "titre": "Liste vide",
            "etapes": "moyenne([])",
            "attendu": "ValueError",
            "obtenu": "ZeroDivisionError",
            "gravite": "bloquant",
        }
    ],
    "verdict": "REFUSÉE",
    "commits": ["def5678"],
}

BESOIN = {
    "categorie": "SECRET_OU_ACCES",
    "question": "Fournir CLE_API ?",
    "options": ["A : fournir", "B : simuler"],
    "recommandation": "A",
}


def modifie(base: dict[str, Any], **champs: Any) -> dict[str, Any]:
    donnees = copy.deepcopy(base)
    donnees.update(champs)
    return donnees


def champs_fautifs(donnees: Any) -> set[str]:
    with pytest.raises(CompteRenduInvalide) as erreur:
        valider(donnees)
    return set(erreur.value.champs)


def test_compte_rendu_valide_et_traduit() -> None:
    cr = valider(DEV)
    interface = vers_interface(cr)
    assert interface.type_passe is TypePasse.DEVELOPPEMENT
    assert interface.etat is EtatCompteRendu.TERMINEE
    assert interface.criteres_atteints == ("C1", "C2")
    assert interface.non_verifie == ("option --foo de l'outil",)
    assert interface.verdict is None
    assert interface.commits == ("abc1234",)


def test_recette_refusee_traduite() -> None:
    interface = vers_interface(valider(RECETTE))
    assert interface.verdict is Verdict.REFUSEE
    assert interface.criteres_bloquants_en_echec == 1
    assert interface.reserves == ()


def test_recette_finale_guide_et_defauts_traduits() -> None:
    """Session 29 : seule cette passe porte un guide ; toute recette garde ses défauts (RP-47)."""
    guide = [{"fonctionnalite": "Moyenne", "attendu": "2", "preparation": " ", "actions": ["x"]}]
    finale = modifie(RECETTE, type_passe="recette_finale", guide=guide)
    interface = vers_interface(valider(finale))
    assert interface.type_passe is TypePasse.RECETTE_FINALE
    assert interface.verdict is Verdict.REFUSEE
    assert [d.titre for d in interface.defauts] == [
        "Liste vide",
        next(c["preuve"] for c in RECETTE["criteres"] if c["code"] == "C2"),
    ]
    [point] = interface.guide
    assert (point.fonctionnalite, point.preparation, point.actions) == ("Moyenne", None, ("x",))
    de_session = vers_interface(valider(RECETTE))
    assert [d.titre for d in de_session.defauts] == [d.titre for d in interface.defauts]
    assert de_session.guide == ()
    assert champs_fautifs(modifie(RECETTE, guide=guide)) == {"guide"}
    assert champs_fautifs(modifie(finale, verdict=None)) == {"verdict"}


def test_compte_rendu_invalide_liste_tous_les_champs_fautifs() -> None:
    donnees = {
        "type_passe": "inconnu",
        "etat": "finie",
        "criteres": [{"code": "C1", "atteint": "oui", "preuve": ""}],
        "commits": ["pas-un-sha"],
        "en_trop": 1,
    }
    assert champs_fautifs(donnees) == {
        "type_passe",
        "etat",
        "criteres[0].atteint",
        "criteres[0].preuve",
        "commits[0]",
        "en_trop",
    }


def test_messages_en_francais() -> None:
    with pytest.raises(CompteRenduInvalide) as erreur:
        valider({"etat": "terminée"})
    assert "`type_passe` : champ obligatoire absent" in str(erreur.value)


def test_json_illisible() -> None:
    with pytest.raises(CompteRenduInvalide, match="JSON illisible"):
        valider("{pas du json")


def test_codes_de_criteres_uniques() -> None:
    donnees = modifie(DEV, criteres=[DEV["criteres"][0], DEV["criteres"][0]])
    assert champs_fautifs(donnees) == {"criteres[1].code"}


def test_passe_bloquee_sans_besoin_humain_rejetee() -> None:
    assert champs_fautifs(modifie(DEV, etat="bloquée")) == {"besoins_humains"}
    assert valider(modifie(DEV, etat="bloquée", besoins_humains=[BESOIN])).etat == "bloquée"


@pytest.mark.parametrize("options", [[], ["seule"], ["a", "b", "c", "d", "e"]])
def test_besoin_humain_deux_a_quatre_options(options: list[str]) -> None:
    besoin = dict(BESOIN, options=options)
    donnees = modifie(DEV, etat="bloquée", besoins_humains=[besoin])
    assert champs_fautifs(donnees) == {"besoins_humains[0].options"}


def test_refus_motive_par_un_critere_bloquant_sans_defaut() -> None:
    """D2 (S-29) : la raison d'un refus ne se perd pas, même sans défaut listé."""
    criteres = [
        {"code": "C1", "atteint": False, "bloquant": True, "preuve": "20 ajouts, 7 notes"},
        {"code": "C2", "atteint": False, "bloquant": False, "preuve": "aide incomplète"},
    ]
    donnees = modifie(
        RECETTE, type_passe="recette_finale", verdict="REFUSÉE", criteres=criteres, defauts=[]
    )
    interface = vers_interface(valider(donnees))
    assert [(d.titre, d.obtenu, d.gravite) for d in interface.defauts] == [
        ("20 ajouts, 7 notes", "20 ajouts, 7 notes", "bloquant")
    ]
    assert interface.reserves == ("C2 : aide incomplète",)


def test_verdict_et_defauts_reserves_a_la_recette() -> None:
    donnees = modifie(DEV, verdict="VALIDÉE", defauts=RECETTE["defauts"])
    assert champs_fautifs(donnees) == {"verdict", "defauts"}


def test_recette_terminee_sans_verdict_rejetee() -> None:
    donnees = modifie(RECETTE)
    del donnees["verdict"]
    assert champs_fautifs(donnees) == {"verdict"}


def test_recette_bloquee_sans_verdict() -> None:
    donnees = modifie(RECETTE, etat="bloquée", besoins_humains=[BESOIN])
    assert champs_fautifs(donnees) == {"verdict"}
    del donnees["verdict"]
    assert valider(donnees).verdict is None


@pytest.mark.parametrize("verdict", ["VALIDÉE", "VALIDÉE AVEC RÉSERVES"])
def test_verdict_favorable_avec_critere_bloquant_en_echec_rejete(verdict: str) -> None:
    """Essai négatif de la recette : verdict favorable et critère bloquant en échec."""
    donnees = modifie(RECETTE, verdict=verdict, defauts=[])
    assert champs_fautifs(donnees) == {"criteres[1].atteint"}


def test_verdict_favorable_avec_defaut_bloquant_rejete() -> None:
    criteres = [dict(c, atteint=True) for c in RECETTE["criteres"]]
    donnees = modifie(RECETTE, verdict="VALIDÉE AVEC RÉSERVES", criteres=criteres)
    assert champs_fautifs(donnees) == {"defauts[0].gravite"}


def test_validee_exige_aucun_defaut_ni_critere_manque() -> None:
    criteres = [
        {"code": "C1", "atteint": True, "preuve": "ok"},
        {"code": "C2", "atteint": False, "preuve": "cosmétique", "bloquant": False},
    ]
    defaut = dict(RECETTE["defauts"][0], gravite="mineur")
    donnees = modifie(RECETTE, verdict="VALIDÉE", criteres=criteres, defauts=[defaut])
    assert champs_fautifs(donnees) == {"criteres[1].atteint", "verdict"}
    reserves = valider(modifie(donnees, verdict="VALIDÉE AVEC RÉSERVES"))
    assert vers_interface(reserves).reserves == ("Liste vide", "C2 : cosmétique")


def test_reserves_sans_defaut_rejetees() -> None:
    criteres = [dict(c, atteint=True) for c in RECETTE["criteres"]]
    donnees = modifie(RECETTE, verdict="VALIDÉE AVEC RÉSERVES", criteres=criteres, defauts=[])
    assert champs_fautifs(donnees) == {"defauts"}


def test_refusee_sans_motif_bloquant_rejetee() -> None:
    criteres = [dict(c, atteint=True) for c in RECETTE["criteres"]]
    donnees = modifie(RECETTE, criteres=criteres, defauts=[])
    assert champs_fautifs(donnees) == {"verdict"}


def test_planification_traduite_pour_le_workflow_de_planification() -> None:
    """D-P3-4 : la planification n'est pas une passe de session, mais son compte rendu est
    lu par `PlanificationWorkflow` ; il ne doit pas être refusé par les adaptateurs réels."""
    cr = valider(modifie(DEV, type_passe="planification"))
    interface = vers_interface(cr)
    assert interface.type_passe is TypePasse.PLANIFICATION
    assert interface.etat is EtatCompteRendu.TERMINEE
    assert interface.criteres_atteints == ("C1", "C2")
    assert interface.commits == ("abc1234",)


def test_planification_bloquee_garde_ses_questions() -> None:
    besoin = {
        "categorie": "DECISION_PRODUIT",
        "question": "Quel stockage ?",
        "options": ["fichier", "base"],
        "recommandation": "fichier",
    }
    cr = valider(modifie(DEV, type_passe="planification", etat="bloquée", besoins_humains=[besoin]))
    interface = vers_interface(cr)
    assert interface.etat is EtatCompteRendu.BLOQUEE
    assert interface.besoins_humains[0].question == "Quel stockage ?"


# --- Extraction --------------------------------------------------------------------------


def test_extraction_depuis_sortie_et_commentaire() -> None:
    bloc = en_bloc(valider(DEV))
    sortie = f"J'ai terminé.\n\n{bloc}\n"
    assert extraire(sortie) == valider(DEV)
    sans_cloture = f"{MARQUEUR_DEBUT}\n{json.dumps(DEV)}\n{MARQUEUR_FIN}"
    assert extraire(sans_cloture).commits == ["abc1234"]


def test_le_dernier_bloc_l_emporte() -> None:
    premier = en_bloc(valider(modifie(DEV, commits=["1111111"])))
    second = en_bloc(valider(DEV))
    assert extraire(premier + "\ncorrection :\n" + second).commits == ["abc1234"]


def test_bloc_absent_ou_non_ferme() -> None:
    with pytest.raises(BlocAbsent, match="compte rendu absent"):
        extraire("Rien ici")
    with pytest.raises(BlocAbsent, match="marqueur de fin"):
        extraire(f"{MARQUEUR_DEBUT}\n{json.dumps(DEV)}")


def test_bloc_present_mais_invalide() -> None:
    texte = f"{MARQUEUR_DEBUT}\n{json.dumps(modifie(DEV, etat='finie'))}\n{MARQUEUR_FIN}"
    with pytest.raises(CompteRenduInvalide) as erreur:
        extraire(texte)
    assert erreur.value.champs == ("etat",)


# --- Relance -----------------------------------------------------------------------------


def test_relance_unique_puis_echec_technique() -> None:
    faux = f"{MARQUEUR_DEBUT}\n{json.dumps(modifie(DEV, etat='finie'))}\n{MARQUEUR_FIN}"
    decision = decider(["sortie sans bloc", faux], relances_faites=0)
    assert isinstance(decision, Relancer)
    assert [e.champ for e in decision.erreurs] == ["etat"]  # le bloc faux renseigne mieux
    echec = decider(["sortie sans bloc", faux], relances_faites=1)
    assert isinstance(echec, EchecTechnique)
    assert echec.motif.startswith("compte rendu absent ou invalide après relance")


def test_decision_accepte_la_premiere_sortie_valide() -> None:
    decision = decider(["rien", en_bloc(valider(DEV))], relances_faites=1)
    assert isinstance(decision, Accepte)


def test_aucune_sortie() -> None:
    decision = decider([], relances_faites=0)
    assert isinstance(decision, Relancer)
    assert decision.erreurs[0].message == "aucune sortie à lire"
    absent = decider(["rien"], relances_faites=0)
    assert isinstance(absent, Relancer)
    assert "absent" in absent.erreurs[0].message


# --- Correction n° 1 : aucune valeur brute de l'agent dans les messages (R3, R4) --------

FAUX_JETON = "sk-" + "Zz9" * 10  # forme de jeton masquée par `masquer`, valeur factice


def test_cle_inconnue_masquee_dans_le_message() -> None:
    with pytest.raises(CompteRenduInvalide) as erreur:
        valider(modifie(DEV, **{FAUX_JETON: 1}))
    message = str(erreur.value)
    assert FAUX_JETON not in message
    assert "[valeur masquée]" in message and "champ inconnu" in message


def test_cle_inconnue_longue_tronquee() -> None:
    longue = "x" * 200
    with pytest.raises(CompteRenduInvalide) as erreur:
        valider(modifie(DEV, **{longue: 1}))
    [fautif] = erreur.value.erreurs
    assert len(fautif.champ) == LONGUEUR_CITATION_MAX
    assert fautif.champ.endswith("…")


def test_code_en_double_masque() -> None:
    critere = {"code": FAUX_JETON, "atteint": True, "preuve": "ok"}
    with pytest.raises(CompteRenduInvalide) as erreur:
        valider(modifie(DEV, criteres=[critere, critere]))
    assert FAUX_JETON not in str(erreur.value)
    assert "en double" in str(erreur.value)


def test_echec_technique_sans_valeur_brute() -> None:
    bloc = f"{MARQUEUR_DEBUT}\n{json.dumps(modifie(DEV, **{FAUX_JETON: 1}))}\n{MARQUEUR_FIN}"
    echec = decider([bloc], relances_faites=1)
    assert isinstance(echec, EchecTechnique)
    assert FAUX_JETON not in echec.motif


def test_valeurs_admises_en_francais() -> None:
    with pytest.raises(CompteRenduInvalide) as erreur:
        valider(modifie(RECETTE, verdict="VALIDEE"))
    message = str(erreur.value)
    assert message.endswith(
        "`verdict` : valeur refusée, attendu : "
        "« VALIDÉE », « VALIDÉE AVEC RÉSERVES » ou « REFUSÉE »"
    )
    assert " or " not in message
    with pytest.raises(CompteRenduInvalide, match="attendu : « terminée » ou « bloquée »"):
        valider(modifie(DEV, etat="finie"))


def test_risques_et_essais_traduits_et_facultatifs() -> None:
    """Un bloc sans ces champs reste valide : c'est la recette qui est refaite, pas le bloc."""
    essais = [
        {"essai": "coupure en écriture", "resultat": "fichier perdu", "risque": "N1"},
        {"essai": "nom accentué", "resultat": "ok", "risque": None},
        {"essai": "fichier vide", "resultat": "ok"},
    ]
    recette = vers_interface(valider({**RECETTE, "essais": essais}))
    assert [e.risque for e in recette.essais] == ["N1", None, None]
    assert vers_interface(valider(RECETTE)).essais == ()
    dev = {"type_passe": "developpement", "etat": "terminée", "risques": ["réécriture entière"]}
    assert vers_interface(valider(dev)).risques == ("réécriture entière",)


def test_un_defaut_et_son_critere_comptes_une_seule_fois() -> None:
    """R3 (S-29) : cité par l'agent, le critère n'ajoute pas un second défaut ; sinon, son
    texte dit ce qui est attendu."""
    criteres = [
        {"code": "C1", "atteint": False, "preuve": "7 notes sur 20", "texte": "Rien ne se perd."},
        {"code": "C10", "atteint": False, "preuve": "aide absente", "texte": "L'aide s'affiche."},
    ]
    defaut = {
        "titre": "Notes perdues",
        "etapes": "20 ajouts simultanés",
        "attendu": "20 notes",
        "obtenu": "7 notes",
        "gravite": "bloquant",
    }

    def constates(**ajout: str) -> list[tuple[str, str]]:
        donnees = modifie(
            RECETTE,
            type_passe="recette_finale",
            verdict="REFUSÉE",
            criteres=criteres,
            defauts=[{**defaut, **ajout}],
        )
        return [(d.titre, d.attendu) for d in vers_interface(valider(donnees)).defauts]

    aide = ("aide absente", "L'aide s'affiche.")
    assert constates(critere="C1") == [("Notes perdues", "20 notes"), aide]
    assert constates(titre="Notes perdues (C1)") == [("Notes perdues (C1)", "20 notes"), aide]
    assert constates(critere="C1, C10") == [("Notes perdues", "20 notes")]
    assert constates() == [
        ("Notes perdues", "20 notes"),
        ("7 notes sur 20", "Rien ne se perd."),
        aide,
    ]
