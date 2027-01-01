"""Réglages d'un serveur (session 36, ADR 0032) : repris du poste, vérifiés, distribués."""

import base64
import os
import stat
from pathlib import Path

import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import make_url

from cadence import deploiement
from cadence.config import charger_configuration, cle_pem
from cadence.deploiement import DeploiementImpossible, lire
from cadence.gestion_serveur import cle_des_demandes

ADRESSE = "https://cadence.example.org"


def _pem() -> str:
    cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return cle.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def poste() -> dict[str, str]:
    """Poste du porteur : base et file de tâches à lui, abonnements, passerelle, Mailpit."""
    return {
        "PATH": "/usr/bin",
        "HOME": "/home/quelqu-un",
        "CADENCE_DATABASE_URL": "postgresql+asyncpg://cadence:local@127.0.0.1:5432/cadence_pilote",
        "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
        "CADENCE_TEMPORAL_TASK_QUEUE": "file-du-poste",
        "CADENCE_ORGANISATION_ID": "7a1c0f34-0000-4000-8000-000000000001",
        "CADENCE_COFFRE_CLE": base64.urlsafe_b64encode(b"c" * 32).decode(),
        "CADENCE_API_CLE_SESSION": "s" * 48,
        "CADENCE_API_CLE_CHIFFREMENT": base64.urlsafe_b64encode(b"d" * 32).decode(),
        "CADENCE_API_RACINE": "/api",
        "CADENCE_API_COOKIE_SECURISE": "false",
        "CADENCE_DASHBOARD_URL": "http://localhost:5173",
        "CADENCE_GITHUB_OAUTH_CLIENT_ID": "identifiant",
        "CADENCE_GITHUB_OAUTH_CLIENT_SECRET": "valeur-oauth",
        "CADENCE_GITHUB_ORCH_APP_ID": "1",
        "CADENCE_GITHUB_ORCH_PRIVATE_KEY": _pem(),
        "CADENCE_GITHUB_ORCH_INSTALLATION_ID": "2",
        "CADENCE_GITHUB_ORCH_LOGIN": "orchestrateur[bot]",
        "CADENCE_CLAUDE_CODE_JETON": "valeur-abonnement",
        "CADENCE_CLAUDE_CODE_IMAGE": "mon-image:locale",
        "CADENCE_MOTEUR_NEUTRE_IMAGE": "cadence-passe-openhands:test",
        "CADENCE_PASSERELLE_CLE_MAITRE": "sk-valeur-maitre-de-la-passerelle",
        "CADENCE_PASSERELLE_SEL_CLES": "z" * 48,
        "CADENCE_PASSERELLE_URL": "http://127.0.0.1:4000",
        "CADENCE_SMTP_HOST": "127.0.0.1",
        "CADENCE_SMTP_PORT": "1025",
        "CADENCE_EMAIL_TO": "porteur@exemple.test",
        "CADENCE_DEV_POSTGRES_PORT": "5432",
        "CADENCE_TEST_QUELQUE_CHOSE": "non",
        "CADENCE_SAUVEGARDES": "/home/quelqu-un/copies",
        "CADENCE_VIBE_CLE": "",
    }


@pytest.fixture
def racine(tmp_path: Path) -> Path:
    for nom in ("secrets", "reglages"):
        (tmp_path / nom).mkdir()
    return tmp_path


def _exporter(poste: dict[str, str], dossier: Path) -> dict[str, str]:
    dossier.mkdir(exist_ok=True)
    deploiement.exporter(poste, dossier, ADRESSE, dossier)
    return lire(dossier / "configuration.env")


def test_le_poste_garde_ce_qui_identifie_ses_projets(poste: dict[str, str], tmp_path: Path) -> None:
    exporte = _exporter(poste, tmp_path / "copie")
    for nom in ("COFFRE_CLE", "TEMPORAL_TASK_QUEUE", "ORGANISATION_ID", "PASSERELLE_SEL_CLES"):
        assert exporte[f"CADENCE_{nom}"] == poste[f"CADENCE_{nom}"]
    base = make_url(exporte["CADENCE_DATABASE_URL"])
    assert (base.database, base.host) == ("cadence_pilote", "postgres")
    assert base.password not in (None, "local")
    assert exporte["CADENCE_DASHBOARD_URL"] == ADRESSE
    assert exporte["CADENCE_PASSERELLE_URL"] == "http://passerelle-llm:4000"
    assert exporte["CADENCE_CLAUDE_CODE_IMAGE"] == "cadence-passe-claude-code"
    assert exporte["CADENCE_MOTEUR_NEUTRE_IMAGE"] == "cadence-passe-openhands"


def test_rien_de_propre_au_poste_ne_part(poste: dict[str, str], tmp_path: Path) -> None:
    exporte = _exporter(poste, tmp_path / "copie")
    assert not {
        "PATH",
        "HOME",
        "CADENCE_API_RACINE",
        "CADENCE_API_COOKIE_SECURISE",
        "CADENCE_TEMPORAL_ADDRESS",
        "CADENCE_DEV_POSTGRES_PORT",
        "CADENCE_TEST_QUELQUE_CHOSE",
        "CADENCE_SAUVEGARDES",
        "CADENCE_VIBE_CLE",
        "CADENCE_SMTP_HOST",
        "CADENCE_EMAIL_TO",
    } & set(exporte)


def test_l_export_n_affiche_aucune_valeur(
    poste: dict[str, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exporte = _exporter(poste, tmp_path / "copie")
    dit = capsys.readouterr().out
    assert "Mailpit" in dit and "CADENCE_SMTP_HOST" in dit
    assert not [n for n, v in exporte.items() if len(v) > 3 and v in dit]
    assert stat.S_IMODE((tmp_path / "copie" / "configuration.env").stat().st_mode) == 0o600


def test_cle_privee_en_plusieurs_lignes_lisible_sur_le_serveur(
    poste: dict[str, str], tmp_path: Path
) -> None:
    exporte = _exporter(poste, tmp_path / "copie")
    assert "\n" not in exporte["CADENCE_GITHUB_ORCH_PRIVATE_KEY"]
    lue = charger_configuration(exporte | {"CADENCE_TEMPORAL_ADDRESS": "temporal:7233"})
    assert lue.github_orch_private_key is not None
    assert "BEGIN RSA PRIVATE KEY" in cle_pem(lue.github_orch_private_key.get_secret_value())


def test_fichiers_designes_par_le_poste_suivent(poste: dict[str, str], tmp_path: Path) -> None:
    (tmp_path / "grille.yaml").write_text("tarifs: []\n")
    (tmp_path / "modeles.yaml").write_text("model_list: []\n")
    (tmp_path / "cles.env").write_text("CADENCE_PASSERELLE_CLE_ESSAI=valeur\n")
    poste |= {
        "CADENCE_GRILLE_TARIFAIRE": str(tmp_path / "grille.yaml"),
        "CADENCE_PASSERELLE_CONFIG": str(tmp_path / "modeles.yaml"),
        "CADENCE_PASSERELLE_FICHIER_CLES": str(tmp_path / "cles.env"),
    }
    exporte = _exporter(poste, tmp_path / "copie")
    assert exporte["CADENCE_GRILLE_TARIFAIRE"] == "/etc/cadence/grille-tarifaire.yaml"
    assert {f.name for f in (tmp_path / "copie").iterdir()} == {
        "configuration.env",
        "grille-tarifaire.yaml",
        "passerelle.yaml",
        "passerelle-cles.env",
    }
    poste["CADENCE_PASSERELLE_CONFIG"] = str(tmp_path / "absent.yaml")
    with pytest.raises(DeploiementImpossible, match="CADENCE_PASSERELLE_CONFIG"):
        _exporter(poste, tmp_path / "copie")


@pytest.mark.parametrize(
    "adresse",
    [
        "cadence.example.org",
        "http://cadence.example.org",
        "https://cadence.example.org:8443",
        "https://cadence.example.org/cadence",
        "https://moi@cadence.example.org",
        "https://localhost",
        "https://exa{mple.org",
        "",
    ],
)
def test_adresse_refusee(adresse: str) -> None:
    with pytest.raises(DeploiementImpossible, match="sous la forme"):
        deploiement.adresse_du_serveur(adresse)


def test_adresse_acceptee() -> None:
    assert deploiement.adresse_du_serveur(" https://Cadence.example.org/ ") == ADRESSE


@pytest.mark.parametrize("ligne", ["export NOM=valeur", "NOM", 'NOM="valeur"', "NOM ='x'"])
def test_ligne_que_docker_lirait_autrement_refusee(tmp_path: Path, ligne: str) -> None:
    (tmp_path / ".env").write_text(f"# commentaire\n\nAUTRE=1\n{ligne}\n")
    with pytest.raises(DeploiementImpossible, match="ligne 4"):
        lire(tmp_path / ".env")


def test_installation_neuve_dit_ce_qui_manque(
    racine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert deploiement.main(["initialiser", str(racine), ADRESSE]) == 0
    premier = lire(racine / ".env")
    assert deploiement.main(["verifier", str(racine), ADRESSE]) == 1
    dit = capsys.readouterr()
    assert "CADENCE_GITHUB_OAUTH_CLIENT_ID" in dit.err and "Orchestrateur" in dit.err
    assert "aucune alerte" in dit.out
    assert not [n for n, v in premier.items() if len(v) > 20 and v in dit.err + dit.out]
    # Relancer ne change aucun secret : la clé du coffre surtout.
    deploiement.initialiser(racine, ADRESSE)
    assert lire(racine / ".env") == premier


def test_installation_complete_acceptee(racine: Path, poste: dict[str, str]) -> None:
    deploiement.initialiser(racine, ADRESSE)
    valeurs = lire(racine / ".env")
    for nom in list(valeurs):
        if nom.startswith("CADENCE_GITHUB") and nom in poste:
            valeurs[nom] = poste[nom]
    valeurs |= {"CADENCE_SMTP_HOST": "smtp.example.org", "CADENCE_EMAIL_TO": "moi@example.org"}
    bloquants, avis = deploiement.verifier(valeurs, ADRESSE)
    assert bloquants == []
    assert avis == ["CADENCE_GITHUB_AGENTS_* incomplètes : aucune passe ne pourra partir"]
    assert deploiement.verifier(valeurs, "https://autre.example.org")[0] == [
        "CADENCE_DASHBOARD_URL : doit être l'adresse du serveur, https://autre.example.org"
    ]


def _importer(poste: dict[str, str], racine: Path) -> None:
    copie = racine / "copie"
    _exporter(poste, copie)
    (copie / "passerelle-cles.env").write_text("CADENCE_PASSERELLE_CLE_ESSAI=valeur-acces\n")
    deploiement.reprendre(copie, racine)
    deploiement.initialiser(racine, ADRESSE)


def _distribuer(racine: Path) -> dict[str, dict[str, str]]:
    deploiement.distribuer(racine, Path("/var/lib/cadence"), 995, "10.213.7.2", 1)
    return {f.stem: lire(f) for f in (racine / "secrets").glob("*.env")}


def test_chaque_service_ne_recoit_que_ses_secrets(poste: dict[str, str], racine: Path) -> None:
    _importer(poste, racine)
    services = _distribuer(racine)
    assert set(services) == {"api", "worker", "postgres", "passerelle", "passerelle-base"}
    assert not deploiement.RESERVEES_AU_WORKER & set(services["api"])
    assert not deploiement.RESERVEES_A_L_API & set(services["worker"])
    assert "CADENCE_PASSERELLE_CLE_ESSAI" not in services["api"]
    assert services["passerelle"]["CADENCE_PASSERELLE_CLE_ESSAI"] == "valeur-acces"
    assert set(services["postgres"]) == {"POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"}
    assert services["postgres"]["POSTGRES_DB"] == "cadence_pilote"
    # La passerelle a son compte : le mot de passe de Cadence n'y est ni donné ni déductible.
    base = services["passerelle-base"]
    assert base["BASE_UTILISATEUR"] == "litellm"
    assert len(base["BASE_MOT_DE_PASSE"]) == 64
    mot = services["postgres"]["POSTGRES_PASSWORD"]
    for nom in ("passerelle", "passerelle-base"):
        assert mot not in "".join(services[nom].values())
    assert _distribuer(racine)["passerelle-base"] == base
    # Les secrets communs restent identiques des deux côtés : même base, même coffre.
    for nom in ("CADENCE_COFFRE_CLE", "CADENCE_DATABASE_URL", "CADENCE_TEMPORAL_TASK_QUEUE"):
        assert services["api"][nom] == services["worker"][nom]
    for fichier in (racine / "secrets").glob("*.env"):
        assert stat.S_IMODE(fichier.stat().st_mode) == 0o600


def test_chaque_service_demarre_avec_ce_qu_il_recoit(poste: dict[str, str], racine: Path) -> None:
    _importer(poste, racine)
    services = _distribuer(racine)
    charger_configuration(services["api"]).exiger_api()
    worker = charger_configuration(services["worker"])
    assert worker.temporal_task_queue == "file-du-poste"
    assert worker.passerelle_sel_cles is not None


def test_worker_regle_pour_le_docker_des_passes(poste: dict[str, str], racine: Path) -> None:
    _importer(poste, racine)
    worker = _distribuer(racine)["worker"]
    prefixe = "CADENCE_BAC_A_SABLE_"
    assert {n.removeprefix(prefixe): v for n, v in worker.items() if n.startswith(prefixe)} == {
        "DOSSIER_ETAT": "/var/lib/cadence/bac-a-sable",
        "GROUPE_PARTAGE": "995",
        "UTILISATEUR_PROXY": "0:0",
        "CA_AMONT": "/var/lib/cadence/autorites/ca-amont.pem",
        "HOTES_INTERNES": "passerelle.cadence.internal=10.213.7.2",
        "MEMOIRE_RESERVE_MO": "512",
        "PASSES_SIMULTANEES_MAX": "1",
    }


def test_la_cle_des_demandes_suit_celle_des_sessions_et_reste_privee(
    poste: dict[str, str], racine: Path
) -> None:
    """ADR 0035 : déduite de la clé que seule l'API reçoit, jamais égale à elle."""
    _importer(poste, racine)
    services = _distribuer(racine)
    cle = racine / "gestion" / "prive" / "cle"
    session = services["api"]["CADENCE_API_CLE_SESSION"]
    assert cle.read_text("utf-8").strip() == cle_des_demandes(session).hex()
    assert session not in cle.read_text("utf-8")
    assert cle.stat().st_mode & 0o077 == 0 and cle.parent.stat().st_mode & 0o077 == 0
    assert all("CADENCE_API_CLE_SESSION" not in s for n, s in services.items() if n != "api")


def test_le_porteur_peut_depasser_les_passes_conseillees(
    poste: dict[str, str], racine: Path
) -> None:
    """Le réglage du poste ne vaut pas pour le serveur ; celui écrit sur le serveur, si."""
    nom = "CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX"
    _importer(poste | {nom: "4"}, racine)
    assert _distribuer(racine)["worker"][nom] == "1"
    deploiement.ecrire(racine / ".env", deploiement.lignes(lire(racine / ".env") | {nom: "2"}))
    worker = _distribuer(racine)["worker"]
    assert worker[nom] == "2"
    assert worker["CADENCE_BAC_A_SABLE_MEMOIRE_RESERVE_MO"] == "512"


def test_l_adresse_de_surveillance_reste_hors_des_services(
    poste: dict[str, str], racine: Path
) -> None:
    _importer(poste, racine)
    valeurs = lire(racine / ".env") | {"CADENCE_SURVEILLANCE_URL": "https://ping.example.org/abc"}
    deploiement.ecrire(racine / ".env", deploiement.lignes(valeurs))
    assert not [s for s in _distribuer(racine).values() if "CADENCE_SURVEILLANCE_URL" in s]


def test_reprendre_garde_le_mot_de_passe_de_postgres_et_les_complements(
    poste: dict[str, str], racine: Path
) -> None:
    deploiement.initialiser(racine, ADRESSE)
    avant = lire(racine / ".env")
    avant["CADENCE_SMTP_HOST"] = "smtp.example.org"
    deploiement.ecrire(racine / ".env", deploiement.lignes(avant))
    _importer(poste, racine)
    apres = lire(racine / ".env")
    base = make_url(apres["CADENCE_DATABASE_URL"])
    assert base.password == make_url(avant["CADENCE_DATABASE_URL"]).password
    assert base.database == "cadence_pilote"
    assert apres["CADENCE_SMTP_HOST"] == "smtp.example.org"
    assert apres["CADENCE_COFFRE_CLE"] == poste["CADENCE_COFFRE_CLE"]


def test_courriel_a_remplir_apres_un_transfert(poste: dict[str, str], racine: Path) -> None:
    _importer(poste, racine)
    contenu = (racine / ".env").read_text(encoding="utf-8")
    lignes = contenu.splitlines()
    for nom in deploiement.COURRIEL:
        assert lignes.count(f"{nom}=") == 1, nom
        assert lignes[lignes.index(f"{nom}=") - 1].startswith("# "), nom


def test_completer_un_serveur_en_service_n_ecrase_rien(racine: Path) -> None:
    """Serveur transféré avant la correction, à moitié rempli à la main par le porteur."""
    avant = (
        "# mes notes\nCADENCE_COFFRE_CLE=secret\nCADENCE_SMTP_HOST=smtp.example.org\n"
        "#CADENCE_SMTP_PORT=2525\nCADENCE_EMAIL_TO=\nCADENCE_SMTP_PASSWORD='a b=c'"
    )
    chemin = racine / ".env"
    deploiement.ecrire(chemin, avant)
    assert deploiement.main(["completer", str(racine)]) == 0
    apres = chemin.read_text(encoding="utf-8")
    assert apres.startswith(avant + "\n")
    ajoutees = [x for x in apres[len(avant) :].splitlines() if x and not x.startswith("#")]
    assert ajoutees == [
        "CADENCE_SMTP_SECURITY=",
        "CADENCE_SMTP_USERNAME=",
        "CADENCE_EMAIL_FROM=",
    ]
    assert stat.S_IMODE(chemin.stat().st_mode) == 0o600
    # Chaque mise à jour repasse par là.
    assert deploiement.main(["completer", str(racine)]) == 0
    assert chemin.read_text(encoding="utf-8") == apres


def test_reprendre_refuse_une_copie_sans_configuration(
    racine: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert deploiement.main(["reprendre", str(racine), str(racine)]) == 1
    assert "make migrer-vers-serveur" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("securite", "attendu"),
    [("starttls", {"require_tls": True}), ("tls", {"force_implicit_tls": True})],
)
def test_alertes_par_courriel_sans_mot_de_passe_dans_le_reglage(
    poste: dict[str, str], racine: Path, securite: str, attendu: dict[str, bool]
) -> None:
    _importer(poste, racine)
    valeurs = lire(racine / ".env") | {
        "CADENCE_SMTP_HOST": "smtp.example.org",
        "CADENCE_SMTP_PORT": "465",
        "CADENCE_SMTP_SECURITY": securite,
        "CADENCE_SMTP_USERNAME": "cadence",
        "CADENCE_SMTP_PASSWORD": "valeur-smtp",
        "CADENCE_EMAIL_FROM": "cadence@example.org",
        "CADENCE_EMAIL_TO": "moi@example.org",
    }
    deploiement.ecrire(racine / ".env", deploiement.lignes(valeurs))
    _distribuer(racine)
    texte = (racine / "secrets/alertes/alertmanager.yml").read_text()
    [envoi] = yaml.safe_load(texte)["receivers"][0]["email_configs"]
    assert envoi["smarthost"] == "smtp.example.org:465" and envoi["to"] == "moi@example.org"
    assert attendu.items() <= envoi.items()
    assert "valeur-smtp" not in texte
    assert (racine / "secrets/alertes/mot-de-passe").read_text() == "valeur-smtp"
    assert stat.S_IMODE((racine / "secrets").stat().st_mode) == 0o700


def test_sans_courriel_les_alertes_restent_consultables(
    poste: dict[str, str], racine: Path
) -> None:
    _importer(poste, racine)
    _distribuer(racine)
    regle = yaml.safe_load((racine / "secrets/alertes/alertmanager.yml").read_text())
    assert regle["receivers"] == [{"name": "porteur"}]


def test_erreurs_dites_sans_trace(
    racine: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert deploiement.main(["inconnue"]) == 1
    assert deploiement.main(["adresse", "http://x"]) == 1
    capsys.readouterr()
    assert deploiement.main(["adresse", ADRESSE]) == 0
    assert capsys.readouterr().out.strip() == ADRESSE
    monkeypatch.delenv("CADENCE_DATABASE_URL", raising=False)
    assert deploiement.main(["exporter", str(racine), ADRESSE, os.curdir]) == 1
    assert "CADENCE_DATABASE_URL" in capsys.readouterr().err
