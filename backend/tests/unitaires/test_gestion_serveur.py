"""Ce que le serveur accepte de l'API, et ce qu'il lui rend (session 41, ADR 0035)."""

import base64
import io
import re
import stat
import time
from pathlib import Path
from typing import get_args

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from cadence.api.routes.serveur import AVEC_CODE, Action, Service
from cadence.gestion_serveur import (
    ACTIONS,
    ACTIONS_PAR_HEURE,
    DEMANDES,
    JOURNAUX_MAX,
    LIGNE_LUE_MAX,
    LIGNE_MAX,
    LIGNES_MAX,
    REFUS_GARDES,
    SERVICES,
    Demande,
    DemandeRefusee,
    borner,
    cle_des_demandes,
    ecrire_demande,
    lire_demande,
    main,
    masquer_journaux,
    recevoir,
    valeurs_des_reglages,
)

INFRA = Path(__file__).resolve().parents[3] / "infra"
SCRIPT = (INFRA / "serveur" / "cadence.sh").read_text("utf-8")
CLE = cle_des_demandes("cle-de-session-d-essai")
T = 1_900_000_000


def _demande(action: str = "sauvegarder", numero: int = 1, quand: int = T) -> Demande:
    return Demande(action, f"{numero:032x}", quand, "porteur")


@pytest.fixture
def prive(tmp_path: Path) -> Path:
    (tmp_path / "cle").write_text(CLE.hex(), encoding="ascii")
    return tmp_path


def test_la_liste_fermee_est_la_meme_partout() -> None:
    assert set(get_args(Action)) == set(ACTIONS) and set(get_args(Service)) == set(SERVICES)
    assert set(AVEC_CODE) == {"mettre-a-jour", "revenir", "reprendre", "annuler"}
    recevoir_sh = SCRIPT[SCRIPT.index("\nrecevoir() {") :]
    branche = re.search(r"^  (mettre-a-jour \|.*)\)$", recevoir_sh, re.M)
    assert branche and branche[1].split(" | ") == list(ACTIONS)
    pile = yaml.safe_load((INFRA / "docker-compose.prod.yml").read_text("utf-8"))["services"]
    permanents = {n for n, s in pile.items() if s.get("restart", "no") != "no"}
    assert permanents == set(SERVICES)


def test_une_demande_signee_se_relit() -> None:
    for action in DEMANDES:
        demande = _demande(action)
        assert lire_demande(ecrire_demande(demande, CLE), CLE, T + 5) == demande


@pytest.mark.parametrize(
    ("recu", "raison"),
    [
        (b"", "illisible"),
        (b"mettre-a-jour\n", "illisible"),
        (ecrire_demande(_demande(), CLE) + b"rm -rf /\n", "illisible"),
        (ecrire_demande(_demande(), CLE)[:-1], "illisible"),
        (b"A" * 600, "illisible"),
        (ecrire_demande(_demande("restaurer"), CLE), "action inconnue"),
        (ecrire_demande(_demande("journaux-outils"), CLE), "action inconnue"),
        (ecrire_demande(_demande(), b"autre"), "ne vient pas de Cadence"),
        (ecrire_demande(_demande(quand=T - 61), CLE), "trop ancienne"),
        (ecrire_demande(_demande(quand=T + 61), CLE), "trop ancienne"),
        (
            ecrire_demande(_demande(), CLE).replace(b"sauvegarder", b"revenir"),
            "ne vient pas de Cadence",
        ),
    ],
)
def test_demande_refusee(recu: bytes, raison: str) -> None:
    with pytest.raises(DemandeRefusee, match=raison):
        lire_demande(recu, CLE, T)


@given(st.binary(max_size=700))
def test_aucun_contenu_ne_passe_sans_signature(recu: bytes) -> None:
    with pytest.raises(DemandeRefusee):
        lire_demande(recu, CLE, T)


def test_une_demande_ne_sert_qu_une_fois(prive: Path) -> None:
    ligne = ecrire_demande(_demande(), CLE)
    assert recevoir(ligne, prive, T).action == "sauvegarder"
    with pytest.raises(DemandeRefusee, match="déjà reçue"):
        recevoir(ligne, prive, T + 1)
    assert "déjà reçue" in (prive / "refusees").read_text("utf-8")
    assert stat.S_IMODE((prive / "cle").stat().st_mode) & 0o111 == 0


def test_rythme_borne_puis_rendu(prive: Path) -> None:
    for n in range(ACTIONS_PAR_HEURE):
        recevoir(ecrire_demande(_demande(numero=n), CLE), prive, T)
    with pytest.raises(DemandeRefusee, match="trop de demandes"):
        recevoir(ecrire_demande(_demande(numero=99), CLE), prive, T)
    # Lire un journal reste possible ; une heure après, agir aussi.
    recevoir(ecrire_demande(_demande("journaux-api", 100), CLE), prive, T)
    plus_tard = T + 3601
    recevoir(ecrire_demande(_demande(numero=101, quand=plus_tard), CLE), prive, plus_tard)
    assert len((prive / "acceptees").read_text("utf-8").splitlines()) == 1


def test_les_refus_gardes_sont_bornes(prive: Path) -> None:
    for _ in range(REFUS_GARDES + 5):
        with pytest.raises(DemandeRefusee):
            recevoir(b"x", prive, T)
    assert len((prive / "refusees").read_text("utf-8").splitlines()) == REFUS_GARDES


def test_commande_recevoir(
    prive: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("time.time", lambda: T)
    assert main(["recevoir", str(prive)], io.BytesIO(ecrire_demande(_demande(), CLE))) == 0
    assert capsys.readouterr().out == f"ACCEPTEE\tsauvegarder\t{1:032x}\tporteur\n"
    assert main(["recevoir", str(prive)], io.BytesIO(b"\x00" * 9999)) == 0
    assert capsys.readouterr().out == "REFUSEE\tdemande illisible\n"
    assert main(["autre", str(prive)], io.BytesIO()) == 2


# --- Journaux ------------------------------------------------------------------------------------

MILIEU = "mIlIeU0123456789"
PRIVEE = (
    "-----BEGIN RSA PRIVATE KEY-----\n"  # gitleaks:allow (fictive)
    + "\n".join(f"{MILIEU}{i}{'A' * 40}" for i in range(4))
    + "\n-----END RSA PRIVATE KEY-----"
)
VALEURS = {
    "CADENCE_COFFRE_CLE": "valeur+du/coffre=essai",
    "CADENCE_SMTP_PASSWORD": "mot de passe &é",
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://cadence:secret-de-base@postgres/cadence",
    "CADENCE_NOTIFICATIONS_URL": "https://notif.example.org/sujet-prive",
    "CADENCE_GITHUB_ORCH_PRIVATE_KEY": base64.b64encode(PRIVEE.encode()).decode(),
}
PUBLICS = {
    "CADENCE_DASHBOARD_URL": "https://cadence.example.org",
    "CADENCE_VERSION": "abcdef123456",
}


def _valeurs() -> set[str]:
    textes = ["\n".join(f"{n}={v}" for n, v in {**VALEURS, **PUBLICS}.items())]
    return valeurs_des_reglages(
        [*textes, "# CADENCE_X_CLE=commentaire-ignore", "SECRET=fichier-seul"]
    )


@pytest.mark.parametrize(
    "ecrit",
    [
        *VALEURS.values(),
        "secret-de-base",
        "fichier-seul",
        "valeur%2Bdu%2Fcoffre%3Dessai",
        base64.b64encode(b"valeur+du/coffre=essai").decode(),
        PRIVEE.splitlines()[2],
        "ghp_" + "a1B2" * 9,
        "github_pat_" + "a1B2" * 12,
        "ghs_" + "a1B2" * 9,
        "sk-ant-api03-" + "x9Y8" * 12,
        "sk-proj-" + "x9Y8" * 12,
        "AKIA" + "ABCD" * 4,
        "xoxb-" + "1234567890-abcdef",
        "glpat-" + "a1B2" * 6,
        "hf_" + "a1B2" * 9,
        "sk_live_" + "a1B2" * 6,
        "AIza" + "a1B2" * 8 + "abc",
        "eyJhbGciOiJIUzI1NiJ9." + "a8Kd" * 9 + "." + "b7Lq" * 9,
        "gAAAAA" + "Bk3_" * 15,
        "AGE-SECRET-KEY-1" + "QPZRY9" * 9,
        "k9" * 40,
    ],
)
def test_aucun_secret_ne_sort(ecrit: str) -> None:
    rendu = masquer_journaux(f"avant\nérreur : <{ecrit}> fin\naprès", _valeurs())
    assert ecrit not in rendu and "avant" in rendu and "après" in rendu


@pytest.mark.parametrize(
    "gabarit",
    [
        "Authorization: Bearer {}",
        "GET /auth/rappel?code={}&state=x HTTP/1.1",
        "GET /x?a=1&access_token={} HTTP/1.1",
        "Cookie: cadence_session={}; autre=1",
        "set-cookie: cadence_session={}",
        "postgresql://cadence:{}@postgres/x",
    ],
)
def test_secret_inconnu_masque_d_apres_sa_place(gabarit: str) -> None:
    assert "opaque7inconnu" not in masquer_journaux(gabarit.format("opaque7inconnu"), ())


def test_ce_qui_aide_a_comprendre_reste() -> None:
    utile = (
        "2027-01-01T00:00:00Z GET /api/projets/0b0e7f2e-6a39-4f5e-9a8c-0c8f5f0f7a11 200\n"
        f"version {PUBLICS['CADENCE_VERSION']} https://cadence.example.org image sha256:{'ab' * 32}"
    )
    assert masquer_journaux(utile, _valeurs()) == utile


def test_journaux_bornes() -> None:
    rendu = borner("\n".join(f"{i} " + "x" * 5_000 for i in range(1_000)) + "\n\x1b[31mfin\x00")
    lignes = rendu.splitlines()
    assert len(rendu) <= JOURNAUX_MAX and len(lignes) <= LIGNES_MAX
    assert max(map(len, lignes)) <= LIGNE_MAX + 1
    assert lignes[-1] == " [31mfin " and lignes[-2].startswith("999 ")


def test_commande_masquer_lit_les_reglages_du_serveur(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".env").write_text("CADENCE_COFFRE_CLE=cle-du-coffre\n", encoding="utf-8")
    (tmp_path / "secrets" / "sauvegarde").mkdir(parents=True)
    (tmp_path / "secrets" / "sauvegarde" / "cle").write_text("cle-de-restic\n", encoding="utf-8")
    entree = io.BytesIO(b"cle-du-coffre \xff cle-de-restic visible\n")
    assert main(["masquer", str(tmp_path)], entree) == 0
    dit = capsys.readouterr().out
    assert "cle-du" not in dit and "restic" not in dit and "visible" in dit


@pytest.mark.parametrize("motif", ["z", "a.b-", "A1/", "eyJ", "sk-", "cle=", "password ", "a: "])
def test_un_journal_demesure_se_masque_vite(motif: str) -> None:
    """Un service qui écrit sans fin ne rend pas ses journaux illisibles."""
    ligne = (motif * 9000)[:9000]
    debut = time.monotonic()
    rendu = borner(masquer_journaux("\n".join([ligne] * 300), {"valeur-secrete"}))
    assert time.monotonic() - debut < 25
    assert len(rendu) <= JOURNAUX_MAX


def test_une_ligne_demesuree_ne_laisse_aucun_morceau_de_secret() -> None:
    jeton = "gh" + "p_" + "a1B2" * 9
    for place in range(LIGNE_LUE_MAX - 60, LIGNE_LUE_MAX + 5):
        rendu = masquer_journaux("m " * (place // 2) + jeton + " suite " * 50, set())
        assert "a1B2" not in rendu
    rendu = masquer_journaux("x" * 600 + jeton + " fin", set())
    assert "a1B2" not in rendu and rendu.endswith(" fin")
