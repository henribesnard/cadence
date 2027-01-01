"""Serveur déjà préparé, qui sert d'autres applications (ADR 0032, décision 14).

    cd backend && uv run pytest tests/serveur/test_partage.py --no-cov -v

Cadence s'ajoute à côté d'un Caddy, d'un Docker et d'un ufw en place : rien de ce qui tournait n'est
modifié, redémarré, ni visible d'une passe. Les essais se suivent.
"""

import json
import re

from serveur.banc import ADRESSE, ICI, LONG, PASSES, PREPARER, RACINE, Site, sain
from serveur.machine import DEPOT, attendre, executer

pytestmark = LONG

COMPOSE = (DEPOT / "infra" / "docker-compose.prod.yml").read_text("utf-8")
CADDY = re.findall(r"caddy:\S+@sha256:\w+", COMPOSE)[0]
COURRIEL = re.findall(
    r"axllent/mailpit:\S+", (DEPOT / "infra" / "docker-compose.dev.yml").read_text("utf-8")
)[0]
CADDYFILE = """{
	local_certs
}
# Application déjà en place.
application.example.org {
	log {
		output file /var/log/caddy/application.log
	}
	reverse_proxy 127.0.0.1:8100
}
"""
VOISINS = (
    "systemctl show -p MainPID,ActiveEnterTimestamp caddy docker ssh voisin-4000 voisin-8480; "
    "docker inspect --format '{{.Name}} {{.State.StartedAt}} {{.RestartCount}}' "
    "application relais; "
    "sha256sum /etc/docker/daemon.json /etc/ssh/sshd_config /etc/ufw/user.rules; "
    "dpkg-query -W caddy docker-ce containerd.io ufw openssh-server; swapon --show=NAME,SIZE"
)


def _site(site: Site, nom: str, chemin: str = "/") -> str:
    """Corps servi en HTTPS par le Caddy de l'hôte, vu de l'extérieur."""
    return executer(
        *("curl", "-sk", "--noproxy", "*", "--max-time", "10"),
        *("--resolve", f"{nom}:443:{site.serveur.adresse()}", f"https://{nom}{chemin}"),
    )


def _pont(site: Site) -> str:
    """Adresse du serveur vue de ses conteneurs."""
    return site.serveur.reussir(
        "docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'"
    ).strip()


def test_la_preparation_ajoute_sans_rien_defaire(site: Site) -> None:
    serveur = site.serveur
    serveur.crochet("avant")
    # Le serveur du porteur, tel que Cadence le trouve.
    serveur.reussir(
        "export DEBIAN_FRONTEND=noninteractive; apt-get -qq update && "
        "apt-get -yqq --no-install-recommends install ca-certificates curl caddy ufw && "
        "install -d /etc/apt/keyrings /etc/docker && "
        "curl -fsSL https://download.docker.com/linux/ubuntu/gpg "
        "-o /etc/apt/keyrings/docker.asc && "
        "echo 'deb [signed-by=/etc/apt/keyrings/docker.asc] "
        "https://download.docker.com/linux/ubuntu noble stable' "
        "> /etc/apt/sources.list.d/docker.list && "
        'echo \'{"log-driver": "local"}\' > /etc/docker/daemon.json && apt-get -qq update && '
        "apt-get -yqq --no-install-recommends install docker-ce docker-ce-cli containerd.io && "
        "ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable"
    )
    serveur.reussir("cat > /etc/caddy/Caddyfile", entree=CADDYFILE)
    serveur.reussir(
        "systemctl restart caddy docker && "
        # Un service de l'hôte, sur les ports que Cadence prendrait volontiers.
        "for port in 4000 5432 8480; do systemd-run --quiet --unit voisin-$port "
        "caddy respond --listen 127.0.0.1:$port voisin; done && "
        "docker run -d --name application --restart unless-stopped -p 127.0.0.1:8100:80 "
        f"{CADDY} caddy respond --listen :80 application-en-place && "
        "docker run -d --name relais --restart unless-stopped -p 1025:1025 "
        f"-p 127.0.0.1:8025:8025 {COURRIEL} --smtp-auth-accept-any --smtp-auth-allow-insecure"
    )
    attendre(
        lambda: _site(site, "application.example.org") == "application-en-place",
        "l'application en place répond",
    )
    avant = serveur.reussir(VOISINS)

    for _ in range(2):
        dit = serveur.reussir(PREPARER)
        assert "SERVEUR PRÊT." in dit and "serveur partagé" in dit
        assert "à revoir pour relais" in dit  # publié sur toutes les adresses, devant ufw
        assert serveur.reussir(VOISINS) == avant
    serveur.crochet("apres")
    assert _site(site, "application.example.org") == "application-en-place"
    assert "réglages SSH sont les vôtres" in serveur.refuser(f"{PREPARER} verrouiller-ssh")
    table = serveur.reussir("nft list table inet cadence")
    assert "chain passes" in table and "chain arrivee" not in table
    site.recuperation = avant  # comparé jusqu'au dernier essai


def test_installation_derriere_le_caddy_en_place(site: Site) -> None:
    serveur, reglages = site.serveur, site.poste.reglages
    # Le conflit est nommé avant toute construction.
    dit = serveur.refuser(f"cadence installer {ADRESSE}")
    assert "80 et 443 sont tenus par caddy" in dit and "port 8480 est déjà pris par caddy" in dit
    assert "déjà pris par le conteneur application" in serveur.refuser("cadence port 8100")
    serveur.reussir("cadence port 8481")

    assert "sudo cadence regler" in serveur.refuser(f"cadence installer {ADRESSE}")
    jeton = "jeton-du-relais-d-essai"
    saisis = {n: v for n, v in reglages.items() if n.startswith("CADENCE_GITHUB_")} | {
        "CADENCE_SMTP_HOST": _pont(site),
        "CADENCE_SMTP_PORT": "1025",
        "CADENCE_SMTP_SECURITY": "aucune",
        "CADENCE_SMTP_USERNAME": "compte",
        "CADENCE_SMTP_PASSWORD": jeton,
        "CADENCE_EMAIL_FROM": "cadence@cadence.example.org",
        "CADENCE_EMAIL_TO": "porteur@example.org",
    }
    noms = "|".join([*saisis, "CADENCE_(VIBE|CLAUDE_CODE|MOTEUR_NEUTRE)_IMAGE"])
    serveur.reussir(
        f"sed -i -E '/^({noms})=/d' {RACINE}/.env && cat >> {RACINE}/.env",
        entree="".join(f"{n}={v}\n" for n, v in saisis.items()),
    )
    dit = serveur.reussir("cadence installer", delai=1500)
    assert "CADENCE EST INSTALLÉ" in dit and "cadence relier-caddy" in dit
    assert "COURRIEL ENVOYÉ" in dit and jeton not in dit
    recu = serveur.reussir("curl -s --noproxy '*' http://127.0.0.1:8025/api/v1/messages")
    [courriel] = json.loads(recu)["messages"]
    assert [a["Address"] for a in courriel["To"]] == ["porteur@example.org"]
    attendre(lambda: sain(site), "tous les services en marche")
    ecoute = serveur.reussir("docker ps --filter name=cadence- --format '{{.Ports}}'")
    assert "127.0.0.1:8481->80/tcp" in ecoute and "0.0.0.0:" not in ecoute


def test_un_seul_bloc_ajoute_au_caddyfile(site: Site) -> None:
    serveur, fichier = site.serveur, "/etc/caddy/Caddyfile"
    for abime, attendu in (
        (CADDYFILE + "application.example.net {\n", "déjà refusé par Caddy"),
        (CADDYFILE + "cadence.example.org {\n}\n", "hors du bloc de Cadence"),
    ):
        serveur.reussir(f"cat > {fichier}", entree=abime)
        assert attendu in serveur.refuser("cadence relier-caddy", entree="oui\n")
        assert serveur.reussir(f"cat {fichier}") == abime
    serveur.reussir(f"cat > {fichier}", entree=CADDYFILE)
    serveur.refuser("cadence relier-caddy", entree="non\n")
    assert serveur.reussir(f"cat {fichier}") == CADDYFILE

    assert "CADDY RELIÉ" in serveur.reussir("cadence relier-caddy", entree="oui\n")
    ecrit = serveur.reussir(f"cat {fichier}")
    assert ecrit.startswith(CADDYFILE) and ecrit.count("reverse_proxy 127.0.0.1:8481") == 1
    assert "déjà relié" in serveur.reussir("cadence relier-caddy")
    assert serveur.reussir("find /etc/caddy -name '.cadence.*'") == ""
    # Les journaux du service restent à lui.
    assert serveur.reussir("find /var/log/caddy ! -user caddy") == ""

    attendre(lambda: _site(site, "cadence.example.org", "/api/sante") != "", "Cadence en HTTPS")
    assert "<html" in _site(site, "cadence.example.org")
    assert "<html" not in _site(site, "cadence.example.org", "/api/docs")
    assert _site(site, "application.example.org") == "application-en-place"
    # Suivi technique : mêmes routes derrière ce Caddy, et rien sans connexion.
    assert _site(site, "cadence.example.org", "/temporal") == (
        '{"detail":"Authentification requise : connectez-vous."}'
    )


def test_ni_une_passe_ni_cadence_ne_genent_les_autres(site: Site) -> None:
    serveur = site.serveur
    serveur.reussir(
        f"{PASSES} build -q $CADENCE_CONSTRUIRE_OPTIONS -t cadence-passe-python:test "
        f"{RACINE}/depot/infra/images/passe-python"
    )
    application = serveur.reussir(
        "docker inspect --format '{{.NetworkSettings.Networks.bridge.IPAddress}}' application"
    ).strip()
    interdits = [f"{application}:80", f"{serveur.adresse()}:443", f"{_pont(site)}:1025"]
    interdits += [f"{hote}:{port}" for hote in ("10.0.2.2", "127.0.0.1") for port in (4000, 8100)]
    lu = serveur.reussir(
        f"docker exec -i cadence-worker-1 python - {' '.join(interdits)}",
        entree=(ICI / "sonde_passe.py").read_text(encoding="utf-8"),
    )
    assert json.loads(lu.splitlines()[-1])["joint"] == []

    # Une passe à la fois ; sans mémoire libre, elle attend au lieu de partir.
    site.lancer_passe(1200)
    lancer = """
import asyncio, uuid
from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.runner import OrdreExecution, Runner
ordre = OrdreExecution(uuid.uuid4(), "cadence-passe-python:test", ("true",))
asyncio.run(Runner(ConfigurationBacASable({})).demarrer(ordre))
"""
    for options, attendu in (
        ("", "1 passe(s) déjà en cours"),
        ("passes_simultanees_max=2, memoire_reserve_mo=999999", "Mo de mémoire disponible"),
    ):
        dit = serveur.refuser(
            "docker exec -i cadence-worker-1 python -", entree=lancer.replace("{}", options)
        )
        assert "CapaciteAtteinte" in dit and attendu in dit


def test_un_service_qui_s_emballe_ne_prend_rien_aux_autres(site: Site) -> None:
    """Demande une machine en cgroup v2, comme tout Ubuntu 24.04 (et la CI)."""
    serveur = site.serveur
    pilote = serveur.reussir("docker info --format '{{.CgroupDriver}} {{.CgroupVersion}}'").strip()
    assert pilote == "systemd 2", "machine d'essai sans cgroup v2 : le plafond commun est inopérant"
    plafond = int(serveur.reussir("cat /sys/fs/cgroup/cadence.slice/memory.max"))
    dedans = serveur.reussir("cat /sys/fs/cgroup/cadence.slice/*/cgroup.procs | wc -l")
    assert plafond in {4 * 1024**3, 8 * 1024**3} and int(dedans) > 10
    glouton = serveur.lancer(
        "docker run --rm --cgroup-parent cadence.slice --network none --entrypoint python "
        f"$(docker inspect --format '{{{{.Config.Image}}}}' cadence-api-1) -c "
        f"'b = bytearray({plafond}); b[::4096] = bytes(len(b[::4096]))'"
    )
    assert glouton.code == 137
    attendre(lambda: sain(site), "Cadence toujours en marche")
    assert _site(site, "application.example.org") == "application-en-place"


def test_mesures_lisibles(site: Site) -> None:
    serveur = site.serveur

    def lues() -> bool:
        serveur.reussir("cadence surveiller")
        # Le total du serveur est lu à la minute ronde : une de plus que le premier relevé.
        return "serveur entier, 1 passe(s)" in serveur.lancer("cadence mesures 1").texte

    attendre(lues, "le relevé arrive dans Prometheus", 240)
    dit = serveur.reussir("cadence mesures 1")
    for attendu in (
        *("passerelle-llm", "postgres", "temporal-ui", "worker"),
        *("proxy-sortie", "docker-des-passes"),
    ):
        assert re.search(rf"^  {attendu} .* (Mo|Go) .* cœur$", dit, re.M), dit
    assert re.search(r"Disque : [1-9]\S* Go libres", dit), dit
    assert "passe(s) ensemble" in dit and "Une passe de plus" in dit


def test_redemarrage_et_voisins_inchanges(site: Site) -> None:
    serveur = site.serveur
    assert serveur.reussir(VOISINS) == site.recuperation
    executer("docker", "restart", serveur.nom)
    serveur.attendre_systeme()
    attendre(lambda: sain(site), "Cadence repart seul", 240)
    attendre(
        lambda: _site(site, "application.example.org") == "application-en-place",
        "l'application en place repart",
    )
    assert "<html" in _site(site, "cadence.example.org")
