"""gitleaks et osv-scanner réels (session 16).

Les exécutables sont ceux du `PATH`, ou ceux de `CADENCE_CONTROLES_GITLEAKS` et
`CADENCE_CONTROLES_OSV_SCANNER` ; la CI les installe (versions et sommes de contrôle dans
`.github/workflows/ci.yml`). osv-scanner interroge la base OSV (`api.osv.dev`).
"""

import os

from aides.secrets_factices import fausse_cle_privee
from cadence.adaptateurs.simule import faux_secret
from cadence.controles.modele import Manifeste, Paquet
from cadence.controles.outils import Outils, analyser_dependances, rechercher_secrets
from cadence.controles.regles import SEUIL_CRITIQUE

OUTILS = Outils(
    gitleaks=os.environ.get("CADENCE_CONTROLES_GITLEAKS", "gitleaks"),
    osv_scanner=os.environ.get("CADENCE_CONTROLES_OSV_SCANNER", "osv-scanner"),
)

CLE = b"cle-factice"

UV_LOCK = """version = 1
requires-python = ">=3.12"

[[package]]
name = "{nom}"
version = "{version}"
source = {{ registry = "https://pypi.org/simple" }}
"""


async def test_gitleaks_trouve_le_secret_factice_a_sa_ligne() -> None:
    lignes = ((7, "x = 1"), (8, f'JETON = "{faux_secret()}"'))
    fuites = await rechercher_secrets([("src/config.py", lignes)], OUTILS)
    assert [(f.fichier, f.ligne, f.regle) for f in fuites] == [("src/config.py", 8, "github-pat")]


async def test_empreinte_stable_quand_la_ligne_se_deplace() -> None:
    secret = f'JETON = "{faux_secret()}"'
    avant = await rechercher_secrets([("src/a.py", ((8, secret),))], OUTILS, CLE)
    apres = await rechercher_secrets([("src/a.py", ((1, "x = 1"), (30, secret)))], OUTILS, CLE)
    autre = await rechercher_secrets([("src/a.py", ((8, secret + "  # x"),))], OUTILS, CLE)
    assert avant[0].empreinte and avant[0].empreinte == apres[0].empreinte
    assert autre[0].empreinte != avant[0].empreinte


async def test_meme_valeur_sur_des_lignes_differentes() -> None:
    """B5 de la recette n° 3 de #42 : le champ `Secret` de gitleaks relie les copies."""
    secret = faux_secret()
    fichiers = [
        ("src/a.py", ((1, f'JETON = "{secret}"'),)),
        ("src/b.py", ((1, f'    JETON = "{secret}"'), (2, f"acces: {secret}  # essai"))),
    ]
    fuites = await rechercher_secrets(fichiers, OUTILS, CLE)
    assert len(fuites) == 3 and len({f.empreinte for f in fuites}) == 3
    assert len({f.empreinte.partition(":")[0] for f in fuites}) == 1
    assert secret not in repr(fuites)


async def test_meme_cle_privee_presentee_autrement() -> None:
    """B6 de la recette n° 4 de #42 : indentée, CRLF, dans une chaîne JSON ou un `.env`."""
    cle = fausse_cle_privee().splitlines()
    formes = {
        "nue.pem": cle,
        "crlf.pem": [f"{ligne}\r" for ligne in cle],
        "bloc.yaml": ["cle: |", *(f"    {ligne}" for ligne in cle)],
        "onglets.txt": [f"\t{ligne}" for ligne in cle],
        "compte.json": ['{"cle": "' + "\\n".join(cle) + '\\n"}'],
        "app.env": ['CLE="' + "\\r\\n".join(cle) + '"'],
    }
    fichiers = [(nom, tuple(enumerate(lignes, start=1))) for nom, lignes in formes.items()]
    fuites = await rechercher_secrets(fichiers, OUTILS, CLE)
    assert {f.fichier for f in fuites if f.regle == "private-key"} == set(formes)
    assert len({f.empreinte.partition(":")[0] for f in fuites}) == 1
    assert len({f.empreinte for f in fuites}) == len(formes)  # l'emplacement, lui, est exact
    autre = await rechercher_secrets(
        [("nue.pem", tuple(enumerate(fausse_cle_privee("autre").splitlines(), start=1)))],
        OUTILS,
        CLE,
    )
    assert autre[0].empreinte.partition(":")[0] != fuites[0].empreinte.partition(":")[0]


async def test_l_agent_ne_peut_pas_desactiver_gitleaks() -> None:
    """Commentaire `gitleaks:allow`, `.gitleaks.toml` et `.gitleaksignore` de la PR : sans effet."""
    fichiers = [
        ("src/a.py", ((1, f'JETON = "{faux_secret()}"  # gitleaks:allow'),)),
        (".gitleaks.toml", ((1, "[allowlist]"), (2, 'paths = [".*"]'))),
        (".gitleaksignore", ((1, "src/a.py:github-pat:1"),)),
    ]
    fuites = await rechercher_secrets(fichiers, OUTILS)
    assert [(f.fichier, f.regle) for f in fuites] == [("src/a.py", "github-pat")]


async def test_gitleaks_sans_secret() -> None:
    assert await rechercher_secrets([("src/a.py", ((1, "x = 1"),))], OUTILS) == ()


async def test_osv_scanner_nouvelle_dependance_critique() -> None:
    """pyyaml 5.3 : CVE-2020-14343 (GHSA-8q59-q68h-6hv4), CVSS 3.1 de 9,8 dans la base OSV."""
    manifeste = Manifeste(
        "backend/uv.lock",
        UV_LOCK.format(nom="jinja2", version="3.1.6"),
        UV_LOCK.format(nom="pyyaml", version="5.3"),
    )
    analyse = await analyser_dependances([manifeste], OUTILS)
    yaml = Paquet("PyPI", "pyyaml", "5.3")
    assert analyse.paquets_avant == {Paquet("PyPI", "jinja2", "3.1.6")}
    assert analyse.paquets_apres == {yaml}
    critiques = [
        v for v in analyse.vulnerabilites if v.severite is not None and v.severite >= SEUIL_CRITIQUE
    ]
    assert critiques and all(v.paquet == yaml for v in critiques)
