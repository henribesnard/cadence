"""Pile de production (session 36, ADR 0032) : ce qui est joignable, borné, et figé."""

import base64
import hashlib
import ipaddress
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from cadence.bac_a_sable.configuration import IMAGE_PROXY
from cadence.passerelle import regles

INFRA = Path(__file__).resolve().parents[3] / "infra"
PROD: dict[str, Any] = yaml.safe_load((INFRA / "docker-compose.prod.yml").read_text("utf-8"))
DEV: dict[str, Any] = yaml.safe_load((INFRA / "docker-compose.dev.yml").read_text("utf-8"))
SERVICES: dict[str, dict[str, Any]] = PROD["services"]
PERMANENTS = {n: s for n, s in SERVICES.items() if "restart" in s and s["restart"] != "no"}
LOCALE = (INFRA / "docker-compose.facade-locale.yml").read_text("utf-8")
FACADE = (INFRA / "serveur/caddy/cadence.routes").read_text("utf-8")
INTERNE = (INFRA / "serveur/caddy-passerelle/Caddyfile").read_text("utf-8")


def _octets(limite: str) -> int:
    nombre, unite = re.fullmatch(r"(\d+)([mg])", limite.lower()).groups()  # type: ignore[union-attr]
    return int(nombre) * (1024**2 if unite == "m" else 1024**3)


def test_seul_le_reverse_proxy_publie_des_ports_sur_toutes_les_adresses() -> None:
    publies = {n: [str(p) for p in s["ports"]] for n, s in SERVICES.items() if "ports" in s}
    ouverts = {
        n: ports
        for n, ports in publies.items()
        if any(not p.startswith(("127.", "${CADENCE_IP_PASSERELLE")) for p in ports)
    }
    assert list(ouverts) == ["caddy"]
    assert [p.rsplit(":", 1)[1] for p in ouverts["caddy"]] == ["80", "443"]
    assert not any(s.get("network_mode") == "host" for s in SERVICES.values())


def test_aucun_service_ne_recoit_le_socket_principal_de_docker() -> None:
    for nom, service in SERVICES.items():
        for volume in service.get("volumes", []):
            assert "/run/docker.sock" not in str(volume), nom
        assert not service.get("privileged"), nom


def test_services_permanents_bornes_surveilles_et_relances() -> None:
    assert {"caddy", "api", "worker", "web", "postgres", "temporal", "passerelle-llm"} <= set(
        PERMANENTS
    )
    for nom, service in PERMANENTS.items():
        assert service["restart"] == "unless-stopped", nom
        assert "mem_limit" in service, nom
        journal = service["logging"]["options"]
        assert journal["max-size"] and journal["max-file"], nom
        assert "healthcheck" in service, nom


def test_la_memoire_des_services_laisse_la_place_de_deux_passes() -> None:
    """24 Go : 12 Go au plus pour les services et le système, le reste aux passes (4 Go chacune)."""
    total = sum(_octets(str(s["mem_limit"])) for s in PERMANENTS.values())
    assert total <= 12 * 1024**3


def test_images_figees_et_identiques_a_celles_du_poste() -> None:
    for nom, service in SERVICES.items():
        image = str(service["image"])
        if image.startswith("cadence-"):
            assert "${CADENCE_VERSION" in image, nom
        else:
            assert re.search(r":[\w.-]+@sha256:[0-9a-f]{64}$", image), nom
    # Le serveur reprend l'historique du poste : même PostgreSQL, même Temporal.
    for nom in ("postgres", "temporal"):
        assert str(SERVICES[nom]["image"]).startswith(DEV["services"][nom]["image"] + "@"), nom
    assert "@sha256:" in IMAGE_PROXY


def test_la_passerelle_ne_montre_aux_passes_que_les_routes_de_leurs_cles() -> None:
    [routes] = re.findall(r"@inference path (.+)", INTERNE)
    toutes = {r for modele in ("mistral-large", "gpt-5") for r in regles.routes_de_passe(modele)}
    assert set(routes.split()) == toutes


def test_les_deux_facades_servent_les_memes_routes() -> None:
    for nom in ("Caddyfile", "facade-locale.Caddyfile"):
        texte = (INFRA / "serveur/caddy" / nom).read_text("utf-8")
        assert texte.count("import cadence.routes") == 1, nom
        assert "reverse_proxy" not in texte, nom


def test_derriere_un_autre_reverse_proxy_un_seul_port_et_local() -> None:
    publies = re.findall(r'^\s+- "(.+)"$', LOCALE, re.M)
    assert "ports: !override" in LOCALE
    assert publies == ["127.0.0.1:${CADENCE_PORT_LOCAL:?lancer par « cadence »}:80"]


def test_tous_les_services_partagent_un_plafond_de_memoire() -> None:
    assert {s.get("cgroup_parent") for s in SERVICES.values()} == {"cadence.slice"}


def test_la_facade_cache_les_pages_internes_de_l_api() -> None:
    [internes] = re.findall(r"@interne path (.+)", FACADE)
    assert internes.split() == ["/api/metrics*", "/api/docs*", "/api/redoc*", "/api/openapi.json*"]


def test_la_politique_de_contenu_connait_le_script_de_la_page() -> None:
    page = (INFRA.parent / "web/index.html").read_text("utf-8")
    politique = "\n".join(f.read_text("utf-8") for f in (INFRA / "images/web").iterdir())
    for script in re.findall(r"<script>(.*?)</script>", page, re.S):
        empreinte = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        assert f"'sha256-{empreinte}'" in politique


@pytest.mark.parametrize("fichier", sorted((INFRA / "serveur").rglob("*")), ids=lambda f: f.name)
def test_aucune_adresse_publique_dans_le_depot(fichier: Path) -> None:
    if not fichier.is_file():
        return
    # Plages réservées (RFC 6890) : jamais une machine d'Internet.
    for adresse in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", fichier.read_text("utf-8")):
        lue = ipaddress.ip_address(adresse)
        assert lue.is_multicast or not lue.is_global, adresse


def test_aucun_volume_sans_nom_ne_s_accumule() -> None:
    """L'image de PostgreSQL déclare un volume : chaque service qui s'en sert doit le nommer."""
    donnees = "/var/lib/postgresql/data"
    for nom, service in SERVICES.items():
        if str(service["image"]).startswith("postgres:"):
            assert donnees in str([service.get("volumes"), service.get("tmpfs")]), nom


# --- Suivi technique : l'interface de Temporal (session 40, ADR 0034) -------------------------


def test_l_interface_de_temporal_est_seule_entre_le_reverse_proxy_et_temporal() -> None:
    interface = SERVICES["temporal-ui"]
    assert "ports" not in interface and "volumes" not in interface and "profiles" not in interface
    assert interface["networks"] == ["suivi", "moteur"]
    membres = {
        reseau: {n for n, s in SERVICES.items() if reseau in s.get("networks", [])}
        for reseau in ("suivi", "moteur")
    }
    assert membres == {"suivi": {"caddy", "temporal-ui"}, "moteur": {"temporal", "temporal-ui"}}
    assert all(PROD["networks"][r] == {"internal": True} for r in membres)
    # Caddy, exposé à Internet, ne joint ni Temporal, qui accepte les écritures, ni les bases.
    assert not {"donnees", "moteur"} & set(SERVICES["caddy"]["networks"])


def test_l_interface_de_temporal_ne_laisse_que_lire() -> None:
    reglages = SERVICES["temporal-ui"]["environment"]
    assert reglages["TEMPORAL_DISABLE_WRITE_ACTIONS"] == "true"
    # L'interface intégrée au serveur de développement, elle, permet d'écrire : éteinte.
    assert "--headless" in SERVICES["temporal"]["command"]
    assert not [o for o in SERVICES["temporal"]["command"] if "ui" in str(o)]


def test_rien_de_temporal_ne_passe_avant_l_accord_de_l_api() -> None:
    chemin = SERVICES["api"]["environment"]["CADENCE_SUIVI_TECHNIQUE"]
    assert SERVICES["temporal-ui"]["environment"]["TEMPORAL_UI_PUBLIC_PATH"] == chemin
    assert f"@suivi path {chemin} {chemin}/*\n" in FACADE
    [bloc] = re.findall(r"^handle @suivi \{\n(.+?)^\}", FACADE, re.S | re.M)
    assert FACADE.count("temporal-ui:") == bloc.count("temporal-ui:") == 1
    # `route` garde l'ordre écrit : l'accord, puis le refus des écritures, puis l'interface.
    ordre = ["\troute {", "forward_auth api:8000", "error @ecriture 405", "reverse_proxy temporal"]
    assert [bloc.index(x) for x in ordre] == sorted(bloc.index(x) for x in ordre)
    assert "@ecriture not method GET\n" in bloc


def test_seule_l_api_voit_la_gestion_du_serveur_et_sans_ecrire() -> None:
    """ADR 0035 : le dossier public seulement, en lecture, et jamais la partie privée."""
    montes = {
        nom: [str(v) for v in service.get("volumes", []) if "gestion" in str(v)]
        for nom, service in SERVICES.items()
    }
    assert {nom for nom, volumes in montes.items() if volumes} == {"api"}
    [volume] = montes["api"]
    assert volume.endswith("/gestion/public:/run/cadence-gestion:ro")
