"""Résumé des mesures du serveur (session 36) : ce qu'il lit et ce qu'il conclut."""

import re

import httpx
import pytest

from cadence.mesures_serveur import analyser, interroger, resumer

GO = 1024**3
MO = 1024**2


def _lire(releve: dict[str, dict[str, float]]):  # type: ignore[no-untyped-def]
    """Faux Prometheus : la première clé dont le motif se trouve dans l'expression répond."""

    def lire(expression: str) -> dict[str, float]:
        for motif, valeurs in releve.items():
            if re.search(motif, expression):
                return valeurs
        return {}

    return lire


def _releve(*, libre_avec_une_passe: float, heures: float = 100) -> dict[str, dict[str, float]]:
    total = 12 * GO
    return {
        r"== 0.*": {"": 2 * GO},
        r"^avg.*MemTotal.*== 1": {"": total - libre_avec_une_passe - GO},
        r"^max.*MemTotal.*== 1": {"": total - libre_avec_une_passe},
        r"== 1": {"": 4 * GO},
        r"^count_over_time": {"": heures * 60},
        r"^max_over_time\(sum\(cadence_passes": {"": 1},
        r"^avg.*passe_memoire": {"aaaaaaaa": 500 * MO, "bbbbbbbb": 1500 * MO},
        r"^max.*passe_memoire": {"aaaaaaaa": 900 * MO, "bbbbbbbb": 2 * GO},
        r"^avg.*cadence_memoire": {"api": 128 * MO, "passerelle-llm": GO},
        r"^max.*cadence_memoire": {"api": 200 * MO, "passerelle-llm": 1.5 * GO},
        r"^rate": {"api": 0.05},
        r"filesystem": {"": 120 * GO},
        r"^sum\(node_memory_MemTotal_bytes\)$": {"": total},
    }


def test_resume_par_service_par_passe_et_selon_les_passes() -> None:
    dit = resumer(_lire(_releve(libre_avec_une_passe=6 * GO)), 7)
    lignes = {" ".join(ligne.split()) for ligne in dit.splitlines()}
    assert "Relevé de 100 h sur les 7 derniers jours, une mesure par minute." in lignes
    assert "passerelle-llm 1,0 Go 1,5 Go 0,00 cœur" in lignes
    assert "api 128 Mo 200 Mo 0,05 cœur" in lignes
    assert "2 passe(s) ensemble 1000 Mo 2,0 Go" in lignes
    assert "passe bbbbbbbb 1,5 Go 2,0 Go" in lignes
    assert "Cadence, 1 passe(s) 4,0 Go 4,0 Go" in lignes
    assert "serveur entier, 1 passe(s) 5,0 Go 6,0 Go" in lignes
    assert "Mémoire du serveur : 12,0 Go. Disque : 120,0 Go libres au plus bas." in lignes
    # Le plus gros d'abord.
    assert dit.index("passerelle-llm") < dit.index("api")


@pytest.mark.parametrize(
    ("libre", "heures", "attendu", "prudence"),
    [
        (3.1, 100, "Une passe de plus tiendrait.", False),
        (2.9, 100, "ne tiendrait pas sans agrandir", False),
        (6, 5, "Une passe de plus tiendrait.", True),
    ],
)
def test_conclusion(libre: float, heures: float, attendu: str, prudence: bool) -> None:
    """Plus grosse passe : 2 Go, et 1 Go gardé libre."""
    dit = resumer(_lire(_releve(libre_avec_une_passe=libre * GO, heures=heures)), 7)
    assert attendu in dit
    assert ("Moins d'un jour" in dit) is prudence


def test_sans_passe_ou_sans_releve_aucune_conclusion() -> None:
    releve = {k: v for k, v in _releve(libre_avec_une_passe=6 * GO).items() if "passe_mem" not in k}
    dit = resumer(_lire(releve), 7)
    assert "aucune passe pendant ce temps" in dit and "relancer cette commande" in dit
    assert "tiendrait" not in dit
    assert "Aucun relevé" in resumer(_lire({}), 7)


def test_interroge_prometheus_et_nomme_les_series() -> None:
    def repondre(demande: httpx.Request) -> httpx.Response:
        assert demande.url.params["query"] == "x"
        resultat = [
            {"metric": {"service": "api"}, "value": [0, "12"]},
            {"metric": {"passe": "aaaaaaaa"}, "value": [0, "3.5"]},
            {"metric": {}, "value": [0, "1"]},
        ]
        return httpx.Response(200, json={"data": {"result": resultat}})

    with httpx.Client(base_url="http://p", transport=httpx.MockTransport(repondre)) as client:
        assert interroger(client, "x") == {"api": 12, "aaaaaaaa": 3.5, "": 1}


def _prometheus(demande: httpx.Request) -> httpx.Response:
    """Faux Prometheus complet : les mesures de `_releve`, une alerte active, une passée."""
    chemin, params = demande.url.path, demande.url.params
    if chemin.endswith("/rules"):
        regles = [
            {
                "name": "ServiceArrete",
                "annotations": {
                    "resume": "Le service {{ $labels.service }} est arrêté",
                    "description": "Le relancer. Depuis {{ $value }} s.",
                },
            },
            {"name": "DisquePlein", "annotations": {"resume": "Disque presque plein"}},
        ]
        return httpx.Response(200, json={"data": {"groups": [{"rules": regles}]}})
    if chemin.endswith("/alerts"):
        alertes = [
            {
                "state": etat,
                "labels": {"alertname": nom, "severite": "critique"},
                "annotations": {"resume": "Disque presque plein"},
            }
            for nom, etat in (("DisquePlein", "firing"), ("EnAttente", "pending"))
        ]
        return httpx.Response(200, json={"data": {"alerts": alertes}})
    if "ALERTS" in params["query"]:
        vues = [
            ({"alertname": "ServiceArrete", "service": "worker"}, "1000"),
            ({"alertname": "DisquePlein", "severite": "critique"}, "900"),
        ]
        resultat = [{"metric": m, "value": [0, v]} for m, v in vues]
    else:
        lus = _lire(_releve(libre_avec_une_passe=5 * GO))(params["query"])
        resultat = [{"metric": {"service": n}, "value": [0, str(v)]} for n, v in lus.items()]
    return httpx.Response(200, json={"data": {"result": resultat}})


def test_mesures_et_alertes_de_l_ecran() -> None:
    with httpx.Client(base_url="http://p", transport=httpx.MockTransport(_prometheus)) as client:
        mesures = analyser(client, 7)
    assert [s.service for s in mesures.services] == ["passerelle-llm", "api"]
    assert mesures.services[1].processeur == 0.05
    assert mesures.passe_maximum == 2 * GO and mesures.avis
    active, passee = mesures.alertes
    assert (active.nom, active.active, active.critique) == ("DisquePlein", True, True)
    # Alerte passée : ses étiquettes sont remises, la valeur d'alors n'est pas inventée.
    assert passee.resume == "Le service worker est arrêté"
    assert passee.description == "Le relancer."
    assert not passee.active and passee.derniere_fois.timestamp() == 1000


def test_mesures_illisibles_ne_passent_pas_pour_vides() -> None:
    def panne(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    with (
        httpx.Client(base_url="http://p", transport=httpx.MockTransport(panne)) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        analyser(client, 7)
