"""Appel de gitleaks et d'osv-scanner, avec des exécutables factices (session 16).

Les vrais outils sont essayés par `tests/integration/controles/test_outils_reels.py`. Ici,
des scripts tiennent leur place : on vérifie les arguments passés, la lecture des sorties
et le traitement des erreurs (absent, code inattendu, délai dépassé).
"""

import asyncio
import json
import os
import stat
from pathlib import Path
from typing import Any

import pytest

from cadence.controles.modele import Fuite, Manifeste, Paquet, Vulnerabilite
from cadence.controles.outils import (
    OutilEnErreur,
    Outils,
    analyser_dependances,
    chemin_sur,
    fuites_du_rapport,
    lire_osv,
    rechercher_secrets,
    valeur_comparable,
)

# Extrait de la sortie JSON d'osv-scanner 2.7.1 (format de `internal/output/__snapshots__`).
SORTIE_OSV: dict[str, Any] = {
    "results": [
        {
            "source": {"path": "/racine/uv.lock", "type": "lockfile"},
            "packages": [
                {"package": {"name": "jinja2", "version": "3.1.6", "ecosystem": "PyPI"}},
                {
                    "package": {"name": "pyyaml", "version": "5.3", "ecosystem": "PyPI"},
                    "groups": [
                        {
                            "ids": ["PYSEC-2021-142", "GHSA-8q59-q68h-6hv4"],
                            "aliases": ["CVE-2020-14343"],
                            "max_severity": "9.8",
                        },
                        {"ids": ["OSV-2"], "aliases": ["OSV-2"], "max_severity": ""},
                    ],
                },
            ],
        }
    ]
}


def script(dossier: Path, nom: str, corps: str) -> str:
    chemin = dossier / nom
    chemin.write_text("#!/bin/sh\n" + corps + "\n")
    chemin.chmod(chemin.stat().st_mode | stat.S_IEXEC)
    return str(chemin)


# --- gitleaks --------------------------------------------------------------------------------


def faux_gitleaks(dossier: Path, code: int, rapport: list[dict[str, object]]) -> str:
    """Écrit ses arguments, puis le rapport donné à l'emplacement de `--report-path`."""
    traces = dossier / "arguments.txt"
    contenu = json.dumps(rapport).replace("'", "'\\''")
    return script(
        dossier,
        "gitleaks",
        f'echo "$@" > {traces}\n'
        "while [ $# -gt 0 ]; do\n"
        '  if [ "$1" = "dir" ]; then arbre="$2"; fi\n'
        '  if [ "$1" = "--report-path" ]; then sortie="$2"; fi\n'
        "  shift\ndone\n"
        f"printf '%s' '{contenu}' | sed \"s#ARBRE#$arbre#g\" > \"$sortie\"\n"
        f"exit {code}",
    )


CLE = b"cle-factice"


async def test_gitleaks_arguments_imposes_et_fuites_lues(tmp_path: Path) -> None:
    rapport = [
        {"RuleID": "github-pat", "File": "ARBRE/src/a.py", "StartLine": 12, "Secret": "valeur-1"},
        {"RuleID": "aws", "File": "ARBRE/b.env", "StartLine": 1, "Secret": "valeur-2"},
    ]
    outils = Outils(gitleaks=faux_gitleaks(tmp_path, 3, rapport))
    fuites = await rechercher_secrets(
        [("src/a.py", ((12, "x"),)), ("b.env", ((1, "y"),)), ("vide.py", ())], outils, CLE
    )
    # La valeur sert à l'empreinte et ne sort pas du module.
    assert all(f.empreinte for f in fuites) and "valeur" not in repr(fuites)
    assert [(f.fichier, f.ligne, f.regle) for f in fuites] == [
        ("b.env", 1, "aws"),
        ("src/a.py", 12, "github-pat"),
    ]
    arguments = (tmp_path / "arguments.txt").read_text()
    for option in ("--config", "--ignore-gitleaks-allow", "--exit-code 3"):
        assert option in arguments
    assert "gitleaks.toml" in arguments


async def test_gitleaks_sans_fuite(tmp_path: Path) -> None:
    outils = Outils(gitleaks=faux_gitleaks(tmp_path, 0, []))
    assert await rechercher_secrets([("a.py", ((1, "x"),))], outils) == ()


async def test_gitleaks_rien_a_lire_ne_lance_pas_l_outil() -> None:
    assert await rechercher_secrets([("a.py", ())], Outils(gitleaks="/inexistant")) == ()


async def test_gitleaks_en_erreur(tmp_path: Path) -> None:
    outils = Outils(gitleaks=faux_gitleaks(tmp_path, 1, []))
    with pytest.raises(OutilEnErreur, match=r"gitleaks a échoué \(code 1\)"):
        await rechercher_secrets([("a.py", ((1, "x"),))], outils)


async def test_outil_absent() -> None:
    with pytest.raises(OutilEnErreur, match="introuvable"):
        await rechercher_secrets([("a.py", ((1, "x"),))], Outils(gitleaks="/inexistant/gl"))


async def test_delai_depasse(tmp_path: Path) -> None:
    outils = Outils(gitleaks=script(tmp_path, "lent", "sleep 30"), delai_s=0.2)
    with pytest.raises(OutilEnErreur, match="délai dépassé"):
        await rechercher_secrets([("a.py", ((1, "x"),))], outils)


@pytest.mark.parametrize("chemin", ["../hors.py", "/etc/passwd", "a/../../b", ".", "a\x00b"])
def test_chemin_hors_du_dossier_refuse(chemin: str) -> None:
    with pytest.raises(OutilEnErreur):
        chemin_sur(chemin)


def test_chemin_normalise() -> None:
    assert chemin_sur("a/./b/../c.py") == "a/c.py"


def test_fuites_du_rapport_dedoublonnees(tmp_path: Path) -> None:
    entree = {"RuleID": "r", "File": str(tmp_path / "a.py"), "StartLine": 2}
    assert len(fuites_du_rapport([entree, entree], tmp_path)) == 1


def test_empreinte_d_une_fuite_suit_le_texte_pas_la_ligne(tmp_path: Path) -> None:
    def empreinte(debut: int, *textes: str, fichier: str = "a.py", regle: str = "r") -> str:
        fin = debut + len(textes) - 1
        entree: dict[str, Any] = {"RuleID": regle, "File": str(tmp_path / fichier)}
        entree |= {"StartLine": debut, "EndLine": fin, "Secret": "\n".join(textes)}
        lignes = {fichier: dict(enumerate(textes, start=debut))}
        (fuite,) = fuites_du_rapport([entree], tmp_path, lignes, CLE)
        return fuite.empreinte

    reference = empreinte(2, "debut", "valeur", "fin")
    assert empreinte(40, "debut", "valeur", "fin") == reference
    # Une clé sur plusieurs lignes : seul le milieu change, ce n'est plus la même alerte.
    assert empreinte(2, "debut", "autre", "fin") != reference
    assert empreinte(2, "debut", "valeur", "fin", fichier="b.py") != reference
    assert empreinte(2, "debut", "valeur", "fin", regle="s") != reference
    assert "valeur" not in reference


def test_l_empreinte_reunit_les_lignes_qui_portent_la_meme_valeur(tmp_path: Path) -> None:
    """B5 de la recette n° 3 de #42 : la valeur, pas la ligne, dit de quel secret il s'agit."""

    def fuites(cle: bytes) -> tuple[Fuite, ...]:
        lignes = {"a.py": {1: "JETON = v1"}, "b.py": {1: "  ACCES = v1", 2: "x = v1, v2"}}
        rapport = [
            {"RuleID": regle, "File": str(tmp_path / f), "StartLine": n, "Secret": valeur}
            for f, n, regle, valeur in (
                ("a.py", 1, "r", "v1"),
                ("b.py", 1, "autre-regle", "v1"),
                ("b.py", 2, "r", "v1"),
                ("b.py", 2, "r", "v2"),  # deux secrets sur une ligne : deux alertes
            )
        ]
        return fuites_du_rapport(rapport, tmp_path, lignes, cle)

    objets = [f.empreinte.partition(":")[0] for f in fuites(CLE)]
    assert objets[0] == objets[1] == objets[2] != objets[3]
    assert len({f.empreinte for f in fuites(CLE)}) == 4
    # Une autre clé donne une autre empreinte : sans elle, rien à vérifier par essais.
    autres = {f.empreinte.partition(":")[0] for f in fuites(b"autre")}
    assert not autres & set(objets)
    assert all(f.empreinte == "" for f in fuites(b""))


@pytest.mark.parametrize(
    "valeur",
    ["AB\r\nCD", "  AB\n  CD\n", "AB\\nCD", "AB\\r\\nCD", "AB\\\\nCD", "AB CD", "\tAB\n\tCD"],
)
def test_la_presentation_d_une_valeur_ne_la_change_pas(valeur: str) -> None:
    """B6 de la recette n° 4 de #42."""
    assert valeur_comparable(valeur) == valeur_comparable("AB\nCD") == "ABCD"
    assert valeur_comparable("AB\nCE") != "ABCD"


def test_une_copie_de_la_ligne_ecartee_est_une_autre_alerte(tmp_path: Path) -> None:
    """M1 de la recette n° 2 de #42 : même ligne, même fichier, une occurrence de plus."""

    def empreintes(*numeros: int) -> list[str]:
        rapport = [
            {"RuleID": "r", "File": str(tmp_path / "a.py"), "StartLine": n, "Secret": "valeur"}
            for n in numeros
        ]
        lignes = {"a.py": dict.fromkeys(numeros, "x = valeur")}
        fuites = fuites_du_rapport(rapport, tmp_path, lignes, CLE)
        return [f.empreinte for f in fuites]

    (premiere,) = empreintes(2)
    assert empreintes(9) == [premiere]  # la ligne se décale : même alerte
    deux = empreintes(2, 9)
    assert deux[0] == premiere and deux[1] != premiere  # une copie : à juger
    assert empreintes(5, 30) == deux  # les deux se décalent : rien de nouveau
    # Où que soit la copie, elle porte le même objet : la confirmer vaut pour toutes.
    assert len({e.partition(":")[0] for e in deux}) == 1


# --- osv-scanner ------------------------------------------------------------------------------


def test_lire_osv() -> None:
    paquets, vulnerabilites = lire_osv(SORTIE_OSV)
    yaml = Paquet("PyPI", "pyyaml", "5.3")
    assert paquets == {Paquet("PyPI", "jinja2", "3.1.6"), yaml}
    assert vulnerabilites == (
        Vulnerabilite(yaml, "GHSA-8q59-q68h-6hv4", 9.8),
        Vulnerabilite(yaml, "OSV-2", None),
    )
    assert lire_osv({"results": None}) == (frozenset(), ())


def faux_osv(dossier: Path, avant: Any, apres: Any) -> str:
    """Rend `apres` si le manifeste lu contient « APRES », `avant` sinon (code 1 si vulnérable)."""
    (dossier / "avant.json").write_text(json.dumps(avant))
    (dossier / "apres.json").write_text(json.dumps(apres))
    return script(
        dossier,
        "osv-scanner",
        f'echo "$@" >> {dossier}/arguments.txt\n'
        'fichier=$(echo "$@" | sed "s/.*--lockfile=://")\n'
        f'if grep -q APRES "$fichier"; then cat {dossier}/apres.json; exit 1; fi\n'
        f"cat {dossier}/avant.json",
    )


async def test_analyser_dependances_avant_et_apres(tmp_path: Path) -> None:
    avant = {"results": [{"packages": [SORTIE_OSV["results"][0]["packages"][0]]}]}
    outils = Outils(osv_scanner=faux_osv(tmp_path, avant, SORTIE_OSV))
    analyse = await analyser_dependances([Manifeste("backend/uv.lock", "AVANT", "APRES")], outils)
    assert analyse.paquets_avant == {Paquet("PyPI", "jinja2", "3.1.6")}
    assert Paquet("PyPI", "pyyaml", "5.3") in analyse.paquets_apres
    assert len(analyse.vulnerabilites) == 2
    arguments = (tmp_path / "arguments.txt").read_text()
    assert "scan source --format json --all-packages --lockfile=:" in arguments
    assert arguments.count("backend/uv.lock") == 2


async def test_manifeste_nouveau_ou_supprime(tmp_path: Path) -> None:
    outils = Outils(osv_scanner=faux_osv(tmp_path, {"results": []}, SORTIE_OSV))
    analyse = await analyser_dependances([Manifeste("uv.lock", None, "APRES")], outils)
    assert analyse.paquets_avant == frozenset() and analyse.paquets_apres
    analyse = await analyser_dependances([Manifeste("uv.lock", "AVANT", None)], outils)
    assert analyse.paquets_apres == frozenset()


@pytest.mark.parametrize(
    ("corps", "message"),
    [
        ("exit 128", None),
        ("exit 127", r"osv-scanner a échoué \(code 127\)"),
        ("echo pas du json", "sortie d'osv-scanner illisible"),
    ],
)
async def test_osv_codes_de_sortie(tmp_path: Path, corps: str, message: str | None) -> None:
    outils = Outils(osv_scanner=script(tmp_path, "osv", corps))
    manifestes = [Manifeste("uv.lock", None, "x")]
    if message is None:  # 128 : aucun paquet trouvé
        assert (await analyser_dependances(manifestes, outils)).paquets_apres == frozenset()
        return
    with pytest.raises(OutilEnErreur, match=message):
        await analyser_dependances(manifestes, outils)


async def test_outil_arrete_quand_l_activite_est_annulee(tmp_path: Path) -> None:
    """R3 de la recette n° 5 de #42 : gitleaks ne finit pas seul après l'annulation."""
    pid = tmp_path / "pid"
    lent = script(tmp_path, "lent", f"echo $$ > {pid}\nexec sleep 60")
    tache = asyncio.create_task(rechercher_secrets([("a.py", ((1, "x"),))], Outils(gitleaks=lent)))
    async with asyncio.timeout(10):
        while not (pid.exists() and pid.read_text().strip()):
            await asyncio.sleep(0.01)
    tache.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tache
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)
