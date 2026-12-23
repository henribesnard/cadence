"""Registre des alertes Sécurité d'une session (ADR 0013 § 8) : réponses croisées."""

from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.alertes import (
    ALERTE_NON_DETAILLEE,
    OPTION_DEPENDANCE,
    OPTION_FAUX_POSITIF,
    OPTION_SECRET_REEL,
    SUFFIXE_NON_NOMMEES,
    Alerte,
    RegistreAlertes,
)

A, B, C = (UUID(int=n) for n in (1, 2, 3))
X = Alerte("x:1", "a.py:2 (r)")
COPIE = Alerte("x:2", "b.py:2 (r)")
Y = Alerte("y:1", "c.py:2 (r)")
FAILLE = Alerte("f", "paquet : CVE (CVSS 9.8)", secret=False)
FAUX, REEL, DEP = (
    f"Option A : {o} : suite" for o in (OPTION_FAUX_POSITIF, OPTION_SECRET_REEL, OPTION_DEPENDANCE)
)


def registre(**soumises: tuple[Alerte, ...]) -> RegistreAlertes[UUID]:
    resultat = RegistreAlertes[UUID]()
    for nom, alertes in soumises.items():
        resultat.soumettre({"a": A, "b": B, "c": C}[nom], alertes)
    return resultat


def test_une_reponse_ne_vaut_que_pour_son_escalade() -> None:
    r = registre(a=(X,), b=(X, Y))
    assert r.repondre(A, FAUX)
    assert r.ecartees == ("x:1",)
    assert r.sans_reponse == (Y.libelle,)
    assert not r.repondre(A, REEL)  # une seule réponse par escalade
    assert not r.repondre(C, FAUX)  # pas une alerte


@pytest.mark.parametrize("ordre", [((A, FAUX), (B, REEL)), ((B, REEL), (A, FAUX))])
def test_secret_reel_l_emporte_dans_les_deux_ordres(ordre: tuple[tuple[UUID, str], ...]) -> None:
    r = registre(a=(X,), b=(X,))
    for escalade, reponse in ordre:
        r.repondre(escalade, reponse)
    assert not r.ecartees and r.est_confirmee(X)
    assert r.retablies((X, Y)) == (X, Y)


def test_confirmer_un_secret_vaut_pour_ses_copies() -> None:
    r = registre(a=(X, Y), b=(COPIE,))
    r.repondre(A, FAUX)
    r.repondre(B, REEL)
    assert r.ecartees == ("y:1",)
    assert r.retablies((X, Y)) == (X,)


def test_une_autre_reponse_annule_l_ecart_sans_confirmer() -> None:
    r = registre(a=(X,), b=(X,), c=(X,))
    r.repondre(A, FAUX)
    r.repondre(B, "Je regarde demain")
    assert not r.ecartees and not r.est_confirmee(X)
    r.repondre(C, FAUX)
    assert r.ecartees == ("x:1",)


def test_chaque_option_ne_confirme_que_ce_qu_elle_nomme() -> None:
    r = registre(a=(X, FAILLE))
    r.repondre(A, DEP)
    assert r.est_confirmee(FAILLE) and not r.est_confirmee(X)


def test_alerte_sans_detail_attend_sa_propre_reponse() -> None:
    """Alerte levée par un code antérieur : aucune empreinte, mais une réponse est due."""
    r = registre(a=(), b=(X,))
    r.repondre(B, FAUX)
    assert r.sans_reponse == (ALERTE_NON_DETAILLEE,)
    r.repondre(A, FAUX)
    assert not r.sans_reponse and r.ecartees == ("x:1",)


@pytest.mark.parametrize("ordre", [((A, REEL), (B, FAUX)), ((B, FAUX), (A, REEL))])
def test_secret_reel_sur_une_alerte_sans_empreinte(ordre: tuple[tuple[UUID, str], ...]) -> None:
    """R1 de la recette n° 4 de #42 : on ne sait pas quel secret est réel, aucun ne s'écarte."""
    r = registre(a=(), b=(X, FAILLE))
    for escalade, reponse in ordre:
        r.repondre(escalade, reponse)
    assert r.ecartees == (FAILLE.empreinte,)  # une vulnérabilité n'est pas un secret
    assert r.est_confirmee(X) and r.est_confirmee(Y) and not r.est_confirmee(FAILLE)
    assert r.retablies((X, FAILLE)) == (X,)


@pytest.mark.parametrize("ordre", [((A, DEP), (B, FAUX)), ((B, FAUX), (A, DEP))])
def test_dependance_vulnerable_l_emporte_aussi(ordre: tuple[tuple[UUID, str], ...]) -> None:
    r = registre(a=(FAILLE,), b=(FAILLE,))
    for escalade, reponse in ordre:
        r.repondre(escalade, reponse)
    assert not r.ecartees and r.est_confirmee(FAILLE)


def test_escalade_en_attente_dont_les_alertes_sont_jugees_ailleurs() -> None:
    r = registre(a=(X,), b=(X, Y), c=(Y,))
    r.repondre(B, REEL)
    assert r.sans_reponse == ()
    assert r.escalades_en_attente == ((A, False), (C, False))


@given(
    st.lists(st.sets(st.sampled_from([X, COPIE, Y]), min_size=1), min_size=3, max_size=3),
    st.permutations([A, B, C]),
    st.lists(st.sampled_from([FAUX, REEL, "autre"]), min_size=3, max_size=3),
)
def test_trois_alertes_reponses_croisees(
    nommees: list[set[Alerte]], ordre: list[UUID], reponses: list[str]
) -> None:
    """Quel que soit l'ordre : réel l'emporte, et rien n'est écarté sans « Faux positif »."""
    r = RegistreAlertes[UUID]()
    soumises = dict(zip((A, B, C), nommees, strict=True))
    for escalade, alertes in soumises.items():
        r.soumettre(escalade, alertes)
    donnees = dict(zip(ordre, reponses, strict=True))
    for escalade in ordre:
        r.repondre(escalade, donnees[escalade])
    assert r.sans_reponse == ()
    for alerte in (X, COPIE, Y):
        reels = {a.objet for e, s in soumises.items() if donnees[e] == REEL for a in s}
        declarees_fausses = {a for e, s in soumises.items() if donnees[e] == FAUX for a in s}
        assert r.est_confirmee(alerte) == (alerte.objet in reels)
        if alerte.empreinte in r.ecartees:
            assert alerte in declarees_fausses and alerte.objet not in reels


def test_secret_reel_parmi_des_alertes_non_nommees() -> None:
    """R1 de la recette n° 5 de #42 : la cause du doute n'est pas une mise à jour."""
    reste = Alerte("", f"gitleaks : 5 {SUFFIXE_NON_NOMMEES}")
    r = registre(a=(X, reste))
    r.repondre(A, REEL)
    assert r.secret_reel_inconnu and r.parmi_les_non_nommees
    ancienne = registre(a=())
    ancienne.repondre(A, REEL)
    assert ancienne.secret_reel_inconnu and not ancienne.parmi_les_non_nommees
