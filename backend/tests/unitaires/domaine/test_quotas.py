"""Quotas par accès et par modèle (session 30) : seuil d'arrêt, forfait, reprise."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from cadence.domaine.budgets import (
    EUR,
    POURCENT,
    Acces,
    BudgetInvalide,
    Depense,
    Enveloppe,
    Etalon,
    Fenetre,
    LimiteQuota,
    ModeQuota,
    Perimetre,
    PlafondsProjet,
    ReleveForfait,
    SignalementQuota,
    SourceMesure,
    TypeAcces,
    acces_epuises,
    arrets,
    blocage,
    enveloppe_bloquante,
    enveloppes,
    premier_libere,
    prochaine_reprise,
    quota_epuise,
    releves_sans_limite,
    reserver,
    seuils_franchis,
    texte_blocage,
    texte_escalade,
    verifier_acces_saisi,
    verifier_plafonds,
)

D = Decimal
PARIS = ZoneInfo("Europe/Paris")
MAINTENANT = datetime(2026, 12, 23, 12, tzinfo=UTC)
OPUS, SONNET = "claude-opus-5", "claude-sonnet-5"


def abonnement(*quotas: LimiteQuota, nom: str = "claude") -> Acces:
    return Acces(nom, TypeAcces.ABONNEMENT, "anthropic", frozenset({OPUS, SONNET}), quotas=quotas)


def forfait(fenetre: Fenetre = Fenetre.SEMAINE, nb: int = 1, **autres: Any) -> LimiteQuota:
    champs: dict[str, Any] = {"unite": "", "limite": None, **autres}
    return LimiteQuota(fenetre=fenetre, nb=nb, mode=ModeQuota.FORFAIT, **champs)


def conso(heures: float, quantite: str | None, modele: str = SONNET, acces: str = "claude") -> Any:
    return Depense(
        MAINTENANT - timedelta(hours=heures),
        D(0),
        acces,
        D(quantite) if quantite is not None else None,
        "usd_cli" if quantite is not None else None,
        modele,
    )


def releve(taux: str, heures: float = 1, **autres: Any) -> ReleveForfait:
    champs: dict[str, Any] = {
        "fenetre": Fenetre.SEMAINE,
        "nb": 1,
        "reinitialisation": MAINTENANT + timedelta(days=2),
        **autres,
    }
    return ReleveForfait(
        "claude", taux=D(taux), instant=MAINTENANT - timedelta(hours=heures), **champs
    )


def calculer(
    acces: Acces,
    depenses: list[Depense] | None = None,
    releves: list[ReleveForfait] | None = None,
    signalements: list[SignalementQuota] | None = None,
    maintenant: datetime = MAINTENANT,
) -> tuple[Enveloppe, ...]:
    return enveloppes(
        PlafondsProjet(acces=(acces,)),
        depenses or [],
        maintenant,
        PARIS,
        signalements or [],
        releves or [],
    )


# --- Seuil d'arrêt ---------------------------------------------------------------------


def test_un_abonnement_regle_a_80_s_arrete_a_80_et_reprend_seul() -> None:
    quota = LimiteQuota("usd_cli", D(30), Fenetre.SEMAINE, arret=D(80))
    depenses = [conso(24 * 6, "4"), conso(2, "19.99")]
    (avant,) = calculer(abonnement(quota), depenses)
    assert not avant.atteinte and avant.reinitialisation is None
    depenses.append(conso(1, "0.01"))
    (arretee,) = calculer(abonnement(quota), depenses)
    assert arretee.taux == 80 and arretee.atteinte
    # Les 4 premiers sortent de la fenêtre sept jours après leur passe.
    reprise = MAINTENANT + timedelta(days=1, minutes=1)
    assert arretee.reinitialisation == reprise
    assert prochaine_reprise([arretee], MAINTENANT) == reprise
    # À l'heure annoncée, sans rien faire, l'accès repart ; une minute avant, non.
    (juste_avant,) = calculer(
        abonnement(quota), depenses, maintenant=reprise - timedelta(minutes=1)
    )
    (apres,) = calculer(abonnement(quota), depenses, maintenant=reprise)
    assert juste_avant.atteinte and not apres.atteinte
    # Les autres accès continuent.
    assert enveloppe_bloquante([arretee], "claude", D(0), SONNET) is arretee
    assert enveloppe_bloquante([arretee], "vibe", D(0), "devstral") is None


def test_rg07_en_euros_sous_le_seuil_d_arret() -> None:
    cle = Acces("studio", TypeAcces.CLE_API, plafond_mensuel_eur=D(15), arret_pct=D(80))
    depense = Depense(MAINTENANT, D(10), "studio")
    (env,) = calculer(cle, [depense])
    assert env.plafond == 12 and not env.atteinte
    assert enveloppe_bloquante([env], "studio", D(2)) is None
    assert enveloppe_bloquante([env], "studio", D("2.01")) is env
    (engagee,) = reserver([env], "studio", D(2))
    assert engagee.atteinte


def test_limite_en_euros_par_semaine_et_par_modele_d_une_cle() -> None:
    cle = Acces(
        "studio",
        TypeAcces.CLE_API,
        modeles=frozenset({"a", "b"}),
        quotas=(LimiteQuota(EUR, D(5), Fenetre.SEMAINE, modele="a"),),
    )
    verifier_plafonds(PlafondsProjet(acces=(cle,)))
    depenses = [
        Depense(MAINTENANT, D(3), "studio", modele="a"),
        Depense(MAINTENANT, D(9), "studio", modele="b", mesuree=False),
    ]
    (env,) = calculer(cle, depenses)
    assert (env.consomme, env.source) == (D(3), SourceMesure.MESURE)
    assert enveloppe_bloquante([env], "studio", D(3), "a") is env
    assert enveloppe_bloquante([env], "studio", D(3), "b") is None
    assert "studio" in env.libelle and "modèle a" in env.libelle


def test_montant_estime_dit_estime() -> None:
    cle = Acces("studio", TypeAcces.CLE_API, plafond_mensuel_eur=D(15))
    (env,) = calculer(cle, [Depense(MAINTENANT, D(1), "studio", mesuree=False)])
    assert env.source is SourceMesure.ESTIME


def test_le_seuil_d_arret_est_aussi_un_seuil_d_alerte() -> None:
    quota = LimiteQuota("usd_cli", D(10), Fenetre.SEMAINE, arret=D(65))
    acces = abonnement(quota)
    liste = calculer(acces, [conso(1, "7")])
    (franchi,) = seuils_franchis(liste, (D(80), D(100)))
    assert franchi.seuil == 65
    texte = texte_escalade(franchi, liste, (acces,), MAINTENANT, PARIS)
    assert "Aucune nouvelle passe" in texte.bloque
    assert "Seuil d'arrêt : 65" in texte.contexte
    assert any(
        "Attendre la reprise automatique (le 30/12/2026 à 12:01)" in o for o in texte.options
    )


# --- Par modèle ------------------------------------------------------------------------


def test_une_limite_sur_un_modele_laisse_les_autres() -> None:
    quota = LimiteQuota("usd_cli", D(5), Fenetre.SEMAINE, modele=OPUS)
    liste = calculer(abonnement(quota), [conso(1, "6", OPUS), conso(1, "50", SONNET)])
    (env,) = liste
    assert env.consomme == 6
    assert enveloppe_bloquante(liste, "claude", D(0), OPUS) is env
    assert enveloppe_bloquante(liste, "claude", D(0), SONNET) is None
    (arret,) = arrets(liste)
    assert (arret.acces, arret.cible, arret.cle) == ("claude", OPUS, f"claude/{OPUS}")
    texte = texte_escalade(
        seuils_franchis(liste, (D(100),))[0], liste, (abonnement(quota),), MAINTENANT, PARIS
    )
    assert OPUS in texte.bloque


def test_quota_epuise_d_une_famille_n_arrete_que_ses_modeles() -> None:
    signal = SignalementQuota(
        "claude", MAINTENANT, MAINTENANT + timedelta(hours=3), modele=OPUS, famille="opus"
    )
    liste = calculer(abonnement(), signalements=[signal])
    assert quota_epuise(liste, "claude", OPUS)
    assert not quota_epuise(liste, "claude", SONNET)
    assert acces_epuises(liste) == frozenset()
    # Famille inconnue de l'accès : par prudence, tout l'accès.
    inconnue = SignalementQuota("claude", MAINTENANT, famille="haiku")
    assert acces_epuises(calculer(abonnement(), signalements=[inconnue])) == {"claude"}


# --- Forfait en pourcentage ------------------------------------------------------------


def test_le_pourcentage_publie_passe_avant_tout() -> None:
    quota = forfait(unite="usd_cli", limite=D(10), arret=D(80))
    (env,) = calculer(abonnement(quota), [conso(2, "1")], [releve("79"), releve("50", 5)])
    assert (env.consomme, env.unite, env.source) == (D(79), POURCENT, SourceMesure.PUBLIE)
    assert env.reinitialisation == MAINTENANT + timedelta(days=2)
    assert not env.atteinte
    (arretee,) = calculer(abonnement(quota), [], [releve("80")])
    assert arretee.atteinte
    # À l'heure du fournisseur, le relevé est échu : l'accès repart.
    (apres,) = calculer(
        abonnement(quota),
        [conso(2, "1")],
        [releve("80")],
        maintenant=MAINTENANT + timedelta(days=2),
    )
    assert not apres.atteinte
    # La passe précède la réinitialisation : elle ne compte plus, alors qu'elle est encore
    # dans la semaine glissante.
    assert (apres.consomme, apres.source) == (D(0), SourceMesure.ESTIME)


def test_releve_sans_heure_vaut_pour_la_periode_reglee() -> None:
    quota = forfait(ancre=datetime(2026, 12, 21, 9))
    sans_heure = releve("42", reinitialisation=None)
    (env,) = calculer(abonnement(quota), releves=[sans_heure])
    assert env.source is SourceMesure.PUBLIE
    assert env.reinitialisation == datetime(2026, 12, 28, 8, tzinfo=UTC)
    (apres,) = calculer(
        abonnement(quota), releves=[sans_heure], maintenant=MAINTENANT + timedelta(days=6)
    )
    assert apres.source is SourceMesure.ESTIME or apres.source is SourceMesure.NON_MESURE


def test_releve_d_une_famille_ou_d_une_autre_fenetre() -> None:
    limites = (forfait(), forfait(modele=OPUS), forfait(modele=SONNET), forfait(Fenetre.HEURE, 5))
    liste = calculer(
        abonnement(*limites),
        [conso(1, "1")],
        [releve("30"), releve("90", famille="opus")],
    )
    assert [(e.source, e.consomme) for e in liste] == [
        (SourceMesure.PUBLIE, D(30)),
        (SourceMesure.PUBLIE, D(90)),
        (SourceMesure.NON_MESURE, D(0)),
        (SourceMesure.NON_MESURE, D(0)),
    ]


def test_estimation_sur_l_allocation_declaree() -> None:
    quota = forfait(unite="usd_cli", limite=D(40))
    (env,) = calculer(abonnement(quota), [conso(1, "10"), conso(2, None)])
    assert (env.consomme, env.source, env.non_mesurees) == (D(25), SourceMesure.ESTIME, 1)
    assert (env.quantite, env.allocation, env.unite_quantite) == (D(10), D(40), "usd_cli")


def test_etalonnage_par_le_porteur() -> None:
    # Le fournisseur affichait 50 % quand Cadence avait mesuré 10 : allocation de 20.
    etalon = Etalon(D(50), MAINTENANT - timedelta(hours=3))
    quota = forfait(etalon=etalon)
    (env,) = calculer(abonnement(quota), [conso(4, "10"), conso(1, "2")])
    assert (env.consomme, env.allocation, env.source) == (D(60), D(20), SourceMesure.ESTIME)
    # Huit jours plus tard, l'étalon est sorti de la fenêtre mais l'allocation déduite reste.
    plus_tard = MAINTENANT + timedelta(days=8)
    tardive = Depense(plus_tard, D(0), "claude", D(5), "usd_cli", SONNET)
    (env,) = calculer(abonnement(quota), [conso(4, "10"), tardive], maintenant=plus_tard)
    assert env.consomme == 25
    # Rien de mesuré avant le relevé : le pourcentage affiché, et les passes d'après sont
    # dites non mesurées plutôt qu'inventées.
    (env,) = calculer(abonnement(quota), [conso(1, "2")])
    assert (env.consomme, env.allocation, env.non_mesurees) == (D(50), None, 1)


def test_consommation_inconnue_dite_non_mesuree() -> None:
    (sans_allocation,) = calculer(abonnement(forfait()), [conso(1, "3")])
    assert sans_allocation.source is SourceMesure.NON_MESURE
    assert sans_allocation.quantite == 3 and not sans_allocation.atteinte
    quantite = LimiteQuota("usd_cli", D(30), Fenetre.SEMAINE)
    (inconnue,) = calculer(abonnement(quantite), [conso(1, None)])
    assert (inconnue.source, inconnue.non_mesurees) == (SourceMesure.NON_MESURE, 1)
    # Aucune passe : zéro est la vérité, pas une inconnue.
    (vide,) = calculer(abonnement(quantite))
    assert (vide.source, vide.consomme) == (SourceMesure.MESURE, D(0))


def test_releves_sans_limite_pour_information() -> None:
    suivi = abonnement(forfait())
    opus = releve("12", famille="opus")
    echu = releve("9", fenetre=Fenetre.HEURE, nb=5, reinitialisation=MAINTENANT)
    ancien = releve("5", 9, famille="opus")
    plafonds = PlafondsProjet(acces=(suivi,))
    assert releves_sans_limite(plafonds, [releve("3"), opus, echu, ancien], MAINTENANT) == (opus,)


# --- Reprise ---------------------------------------------------------------------------


def test_deux_fenetres_atteintes_la_plus_tardive_fixe_la_reprise() -> None:
    cinq_heures = LimiteQuota("usd_cli", D(5), Fenetre.HEURE, 5)
    semaine = LimiteQuota("usd_cli", D(6), Fenetre.SEMAINE, ancre=datetime(2026, 12, 21, 9))
    depenses = [conso(1, "7")]
    liste = calculer(abonnement(cinq_heures, semaine), depenses)
    (arret,) = arrets(liste)
    fin_semaine = datetime(2026, 12, 28, 8, tzinfo=UTC)
    assert (arret.reprise, arret.nb_limites) == (fin_semaine, 2)
    # L'ordonnancement se réveille à la première, constate la seconde, et attend.
    premiere = prochaine_reprise(liste, MAINTENANT)
    assert premiere == MAINTENANT + timedelta(hours=4, minutes=1)
    (reste,) = arrets(calculer(abonnement(cinq_heures, semaine), depenses, maintenant=premiere))
    assert (reste.reprise, reste.nb_limites) == (fin_semaine, 1)
    assert not arrets(calculer(abonnement(cinq_heures, semaine), depenses, maintenant=fin_semaine))


def test_reprise_inconnue_l_emporte() -> None:
    nulle = LimiteQuota("usd_cli", D(0), Fenetre.HEURE, 5)
    semaine = LimiteQuota("usd_cli", D(1), Fenetre.SEMAINE)
    (arret,) = arrets(calculer(abonnement(nulle, semaine), [conso(1, "7")]))
    assert arret.reprise is None


@pytest.mark.parametrize(
    ("reprise", "forfait_epuise", "attendue"),
    [
        # L'heure du fournisseur passe avant la règle.
        (timedelta(hours=2), True, timedelta(hours=2)),
        # Dans le passé, trop lointaine ou absente : fin de la fenêtre réglée (28/12 à 9 h).
        (-timedelta(hours=1), True, timedelta(days=4, hours=20)),
        (timedelta(days=60), True, timedelta(days=4, hours=20)),
        (None, True, timedelta(days=4, hours=20)),
        # Simple limite de débit ou ancien signalement : une heure, comme avant.
        (None, False, timedelta(hours=1)),
    ],
)
def test_heure_du_fournisseur_puis_regle_configuree(
    reprise: timedelta | None, forfait_epuise: bool, attendue: timedelta
) -> None:
    quota = LimiteQuota("usd_cli", D(30), Fenetre.SEMAINE, ancre=datetime(2026, 12, 21, 9))
    signal = SignalementQuota(
        "claude",
        MAINTENANT,
        MAINTENANT + reprise if reprise is not None else None,
        forfait=forfait_epuise,
    )
    liste = calculer(abonnement(quota), signalements=[signal])
    (arret,) = arrets(liste)
    assert arret.reprise == MAINTENANT + attendue
    assert arret.enveloppe.perimetre is Perimetre.QUOTA_EPUISE


def test_la_regle_configuree_suit_la_fenetre_du_message() -> None:
    ancre = datetime(2026, 12, 21, 9)
    quotas = (forfait(ancre=ancre), forfait(Fenetre.MOIS))
    signal = SignalementQuota("claude", MAINTENANT, fenetre=Fenetre.MOIS, forfait=True)
    (arret,) = arrets(calculer(abonnement(*quotas), signalements=[signal]))
    assert arret.reprise == datetime(2026, 12, 31, 23, tzinfo=UTC)
    # Fenêtre du message non réglée : le délai d'une heure.
    cinq = SignalementQuota("claude", MAINTENANT, fenetre=Fenetre.HEURE, nb=5, forfait=True)
    (arret,) = arrets(calculer(abonnement(*quotas), signalements=[cinq]))
    assert arret.reprise == MAINTENANT + timedelta(hours=1)


# --- Quotas du poste après migration ----------------------------------------------------


def test_les_quotas_du_poste_gardent_leur_effet() -> None:
    """30 `usd_cli` par semaine, 50 millions de `jetons` par mois, 15 € par mois."""
    plafonds = PlafondsProjet(
        acces=(
            Acces(
                "claude",
                TypeAcces.ABONNEMENT,
                quotas=(LimiteQuota("usd_cli", D(30), Fenetre.SEMAINE),),
            ),
            Acces("vibe", TypeAcces.ABONNEMENT, quotas=(LimiteQuota("jetons", D(50_000_000)),)),
            Acces("studio", TypeAcces.CLE_API, plafond_mensuel_eur=D(15)),
        )
    )
    depenses = [
        conso(24 * 6.9, "12"),
        conso(24 * 7.1, "99"),
        Depense(datetime(2026, 11, 30, 22, 59, tzinfo=UTC), D(0), "vibe", D(9), "jetons"),
        Depense(datetime(2026, 11, 30, 23, tzinfo=UTC), D(0), "vibe", D(49_999_999), "jetons"),
        Depense(MAINTENANT, D("14.99"), "studio"),
    ]
    claude, vibe, studio = enveloppes(plafonds, depenses, MAINTENANT, PARIS)
    assert [e.cle for e in (claude, vibe, studio)] == [
        "QUOTA/claude/usd_cli/1SEMAINE/glissante",
        "QUOTA/vibe/jetons/2026-12",
        "ACCES_MENSUEL/studio/EUR/2026-12",
    ]
    assert (claude.consomme, vibe.consomme, studio.consomme) == (D(12), D(49_999_999), D("14.99"))
    assert not any(e.atteinte for e in (claude, vibe, studio))
    assert all(e.plafond == e.limite for e in (claude, vibe, studio))
    # Un relevé publié ne remplace pas une limite en quantité.
    avec_releve = enveloppes(plafonds, depenses, MAINTENANT, PARIS, (), [releve("99")])
    assert avec_releve == (claude, vibe, studio)


# --- Saisie ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("quota", "message"),
    [
        (LimiteQuota("usd_cli", None), "Quota invalide"),
        (forfait(limite=D(5)), "Quota invalide"),
        (LimiteQuota("usd_cli", D(5), arret=D(0)), "seuil d'arrêt"),
        (LimiteQuota("usd_cli", D(5), arret=D(101)), "seuil d'arrêt"),
        (LimiteQuota("usd_cli", D(5), modele="inconnu"), "n'est pas servi"),
        (LimiteQuota("EUR", D(5)), "pas en euros"),
        (LimiteQuota("usd_cli", D(0)), "supérieure à zéro"),
        (LimiteQuota("usd_cli", D(5), Fenetre.HEURE, 5, ancre=datetime(2026, 1, 1)), "glissante"),
        (LimiteQuota("usd_cli", D(5), Fenetre.MOIS, 2), "un seul mois"),
        (LimiteQuota("usd_cli", D(5), etalon=Etalon(D(5), MAINTENANT)), "pourcentage s'étalonne"),
        (forfait(etalon=Etalon(D(105), MAINTENANT)), "entre 0 et 100"),
        (forfait(etalon=Etalon(D(5), MAINTENANT + timedelta(days=1))), "plus tard"),
    ],
)
def test_saisie_refusee_avec_un_message_clair(quota: LimiteQuota, message: str) -> None:
    with pytest.raises(BudgetInvalide, match=message):
        verifier_acces_saisi(abonnement(quota), MAINTENANT)


def test_saisie_acceptee_et_doublons_refuses() -> None:
    verifier_acces_saisi(
        abonnement(forfait(), forfait(Fenetre.HEURE, 5), forfait(modele=OPUS)), MAINTENANT
    )
    with pytest.raises(BudgetInvalide, match="deux fois"):
        verifier_acces_saisi(abonnement(forfait(), forfait(ancre=datetime(2026, 1, 1))), MAINTENANT)
    with pytest.raises(BudgetInvalide, match="en euros"):
        verifier_acces_saisi(Acces("studio", TypeAcces.CLE_API, quotas=(forfait(),)), MAINTENANT)


def _limite(
    fin: datetime | None, fenetre: Fenetre | None = Fenetre.HEURE, **autres: Any
) -> Enveloppe:
    champs: dict[str, Any] = {
        "limite": D(10),
        "consomme": D(10),
        "unite": "usd_cli",
        "acces": "claude",
        **autres,
    }
    return Enveloppe(Perimetre.QUOTA, periode="p", fenetre=fenetre, reinitialisation=fin, **champs)


def test_blocage_la_limite_qui_se_libere_en_dernier() -> None:
    tot, tard = MAINTENANT + timedelta(hours=2), MAINTENANT + timedelta(days=2)
    liste = [_limite(tot), _limite(tard, Fenetre.SEMAINE)]
    bloque = blocage(liste, "claude", D(0), OPUS)
    assert bloque is not None and (bloque.reprise, bloque.porteur) == (tard, False)
    assert "Reprise automatique le 25/12/2026 à 13:00." in texte_blocage(bloque, PARIS)
    assert blocage(liste, "vibe", D(0), OPUS) is None

    # Budget total du projet : rien ne se libère seul, quoi que fassent les fenêtres.
    total = _limite(None, None, acces=None, unite=EUR)
    bloque = blocage([*liste, total], "claude", D(0), OPUS)
    assert bloque is not None and bloque.porteur and bloque.reprise is None
    assert "Relevez la limite dans Réglages" in texte_blocage(bloque, PARIS)


def test_blocage_marge_insuffisante() -> None:
    """Limite en euros pas encore atteinte, mais la passe ne tient pas dans la marge."""
    fin = MAINTENANT + timedelta(days=9)
    mois = _limite(fin, Fenetre.MOIS, unite=EUR, consomme=D(9))
    assert blocage([mois], "claude", D(1), OPUS) is None
    bloque = blocage([mois], "claude", D(2), OPUS)
    assert bloque is not None and bloque.reprise == fin
    # Une passe plus chère que la limite entière ne passera jamais seule.
    bloque = blocage([mois], "claude", D(11), OPUS)
    assert bloque is not None and bloque.porteur
    # Fenêtre glissante sans heure connue : la marge revient, on relit régulièrement.
    bloque = blocage([replace(mois, reinitialisation=None)], "claude", D(2), OPUS)
    assert bloque is not None and (bloque.reprise, bloque.porteur) == (None, False)
    assert "dès que la fenêtre glissante" in texte_blocage(bloque, PARIS)


def test_premier_acces_libere() -> None:
    tot, tard = MAINTENANT + timedelta(hours=2), MAINTENANT + timedelta(days=2)
    blocages = [
        b
        for e in (_limite(None, None), _limite(tard), _limite(None), _limite(tot))
        if (b := blocage([e], "claude", D(0), OPUS)) is not None
    ]
    premier = premier_libere(blocages)
    assert premier is not None and premier.reprise == tot
    assert premier_libere([]) is None


def test_releve_date_et_unite_differente() -> None:
    """R1 et R2 de la recette n° 1."""
    publie = ReleveForfait("claude", Fenetre.SEMAINE, 1, D(40), MAINTENANT - timedelta(hours=3))
    plafonds = PlafondsProjet(
        acces=(
            abonnement(
                forfait(unite="jetons", limite=D(100)),
                LimiteQuota("jetons", D(5), Fenetre.HEURE, 5),
                LimiteQuota("usd_cli", D(5), Fenetre.HEURE, 5),
            ),
        )
    )
    lues = enveloppes(plafonds, [conso(1, "2")], MAINTENANT, PARIS)
    assert [e.unite_rapportee for e in lues] == ["usd_cli", "usd_cli", None]
    assert [e.source for e in lues[:2]] == [SourceMesure.NON_MESURE] * 2
    avec = enveloppes(plafonds, [conso(1, "2")], MAINTENANT, PARIS, (), (publie,))
    assert avec[0].releve_le == publie.instant and avec[1].releve_le is None
