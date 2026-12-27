"""Ce qu'un plan laisse avancer ensemble (RP-5)."""

from itertools import combinations

from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.ordonnancement import zones_se_recouvrent
from cadence.domaine.parallelisme import FichierPartage, parallelisme
from cadence.domaine.plan.modele import Critere, Environnement, Phase, Plan, SessionPlan


def _plan(*sessions: tuple[str, tuple[str, ...], tuple[str, ...]]) -> Plan:
    return Plan(
        "Salles",
        (Phase("A", "Socle"),),
        (),
        tuple(
            SessionPlan(
                numero=numero,
                nom="essai",
                titre=f"Session {numero}",
                phase="A",
                chemin=f"sessions/{numero}-essai.md",
                recette=f"sessions/{numero}-essai.recette.md",
                environnement=Environnement.CLOUD,
                complexite=1,
                fichiers_declares=fichiers,
                criteres=(Critere(1, "`make test` passe"),),
                depend_de=depend_de,
            )
            for numero, depend_de, fichiers in sessions
        ),
    )


def test_fichier_partage_par_des_sessions_independantes() -> None:
    """Le plan v1 du projet d'essai : 06 et 07 déclaraient toutes deux `app/main.py`."""
    resultat = parallelisme(
        _plan(
            ("05", (), ("app/",)),
            ("06", ("05",), ("app/main.py", "app/salles.py")),
            ("07", ("05",), ("app/main.py", "app/creneaux.py")),
            ("08", ("07",), ("app/main.py",)),
        )
    )
    assert resultat.etapes == (("05",), ("07",), ("06",), ("08",))
    assert resultat.partages == (FichierPartage("app/main.py", ("06", "07", "08")),)


def test_points_d_extension_les_sessions_avancent_ensemble() -> None:
    resultat = parallelisme(
        _plan(
            ("05", (), ("app/main.py",)),
            ("06", ("05",), ("app/routes/salles.py",)),
            ("07", ("05",), ("app/routes/creneaux.py",)),
        )
    )
    assert resultat.etapes == (("05",), ("06", "07"))
    assert resultat.partages == ()


def test_sessions_finales_ignorees_et_dossier_contre_fichier() -> None:
    plan = _plan(("01", (), ("a.py",)), ("02", (), ("app/",)), ("03", ("01",), ("app/x.py",)))
    resultat = parallelisme(plan, finales={"01"})
    assert resultat.etapes == (("02",), ("03",))
    assert resultat.partages == (FichierPartage("app/x.py", ("02", "03")),)


@given(
    st.lists(
        st.tuples(
            st.sets(st.integers(0, 6), max_size=3),
            st.sets(st.sampled_from(["a/x.py", "a/", "b/y.py", "c.md"]), min_size=1, max_size=2),
        ),
        max_size=7,
    )
)
def test_toutes_les_sessions_une_fois_et_jamais_deux_sur_un_fichier(
    brut: list[tuple[set[int], set[str]]],
) -> None:
    sessions = [
        (f"{i:02d}", tuple(f"{d:02d}" for d in sorted(deps) if d < i), tuple(sorted(zones)))
        for i, (deps, zones) in enumerate(brut)
    ]
    etapes = parallelisme(_plan(*sessions)).etapes
    rang = {n: i for i, etape in enumerate(etapes) for n in etape}
    assert sorted(n for etape in etapes for n in etape) == [n for n, _, _ in sessions]
    zones = {n: z for n, _, z in sessions}
    for etape in etapes:
        assert not any(zones_se_recouvrent(zones[a], zones[b]) for a, b in combinations(etape, 2))
    assert all(rang[d] < rang[n] for n, deps, _ in sessions for d in deps)
