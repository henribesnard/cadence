"""Le navigateur du porteur, face à un vrai serveur : il ne passe que par l'adresse de Cadence.

GitHub n'est pas joint par les essais : la session est signée par l'API elle-même, second facteur
compris. Tout le reste est vrai : Caddy, l'API, son socket, systemd et `sudo cadence`.
"""

import json
import subprocess
import time
from dataclasses import dataclass, field
from typing import Any

import pyotp

from serveur.banc import ADRESSE, PREPARER, RACINE, Site, sain
from serveur.machine import attendre, executer

CONNECTER = """
import asyncio, base64, json, time
import itsdangerous
from sqlalchemy import select
from cadence.api.contexte import ETAPE_CONNECTE
from cadence.api.identite import Coffre2FA
from cadence.config import charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.modeles import Projet, Utilisateur
LOGIN, ROLE, PROJET, SECRET, DUREE = {arguments}
async def main():
    reglages = charger_configuration()
    async with fabrique_de_sessions(creer_moteur(reglages))() as bd, bd.begin():
        porteur = await bd.scalar(select(Utilisateur).where(Utilisateur.login == "porteur-essai"))
        compte = await bd.scalar(select(Utilisateur).where(Utilisateur.login == LOGIN))
        if compte is None:
            compte = Utilisateur(organisation_id=porteur.organisation_id, login=LOGIN, role=ROLE)
            bd.add(compte)
        if SECRET:
            coffre = Coffre2FA(reglages.api_cle_chiffrement.get_secret_value())
            compte.totp_chiffre = coffre.chiffrer(SECRET)
        if PROJET:
            bd.add(Projet(organisation_id=porteur.organisation_id, nom=PROJET, depot="a/b"))
        await bd.flush()
        await bd.refresh(compte)
        donnees = {{"uid": str(compte.id), "gen": compte.generation_session, "login": compte.login,
                   "etape": ETAPE_CONNECTE, "expire": int(time.time()) + DUREE}}
    signeur = itsdangerous.TimestampSigner(reglages.api_cle_session.get_secret_value())
    print(signeur.sign(base64.b64encode(json.dumps(donnees).encode())).decode())
asyncio.run(main())
"""


def session(
    site: Site,
    login: str = "porteur-essai",
    role: str = "ADMIN",
    projet: str = "",
    secret: str = "",
    duree: int = 7200,
) -> str:
    """Cookie d'une session ouverte, second facteur passé."""
    programme = CONNECTER.format(arguments=repr((login, role, projet, secret, duree)))
    return site.serveur.reussir("docker exec -i cadence-api-1 python -", entree=programme).split()[
        -1
    ]


def demander(site: Site, chemin: str, cookie: str = "", *options: str) -> tuple[int, str]:
    """Code et corps, vus de l'extérieur ; rien n'est suivi ni corrigé. 0 : personne n'a répondu."""
    recu = executer(
        *("bash", "-c", 'curl "$@" || true', "curl", "-sk", "--noproxy", "*", "--path-as-is"),
        *("--max-time", "90", "-w", "\n%{http_code}"),
        *("--resolve", f"cadence.example.org:443:{site.serveur.adresse()}"),
        *(("-b", f"cadence_session={cookie}") if cookie else ()),
        *options,
        f"{ADRESSE}{chemin}",
    )
    corps, _, code = recu.rpartition("\n")
    return int(code), corps


def installer(site: Site, images: str = "") -> None:
    """Un serveur neuf en service, avec son porteur ; `images` : celles des agents à garder."""
    serveur, reglages = site.serveur, site.poste.reglages
    serveur.crochet("avant")
    assert "SERVEUR PRÊT." in serveur.reussir(PREPARER)
    serveur.crochet("apres")
    serveur.refuser(f"cadence installer {ADRESSE}")
    retires = "|".join(
        n for n in ("VIBE", "CLAUDE_CODE", "MOTEUR_NEUTRE") if n not in images.split()
    )
    serveur.reussir(
        f"sed -i -E '/^CADENCE_GITHUB_|^CADENCE_({retires})_IMAGE=/d' {RACINE}/.env && "
        f"cat >> {RACINE}/.env",
        entree="".join(
            f"{n}={v}\n" for n, v in reglages.items() if n.startswith("CADENCE_GITHUB_")
        ),
    )
    assert "CADENCE EST INSTALLÉ" in serveur.reussir("cadence installer", delai=1500)
    attendre(lambda: sain(site), "tous les services en marche")
    serveur.reussir("cadence utilisateur ajouter porteur-essai")


@dataclass
class Navigateur:
    site: Site
    cookie: str = ""
    secret: str = field(default_factory=pyotp.random_base32)
    dernier_pas: int = 0

    def ouvrir(self, **options: Any) -> None:
        self.cookie = session(self.site, secret=self.secret, **options)

    def code(self) -> str:
        """Le prochain code que l'application du porteur montre : chacun ne sert qu'une fois."""
        pas = max(self.dernier_pas + 1, int(time.time()) // 30)
        while pas > int(time.time()) // 30 + 1:
            time.sleep(1)
        self.dernier_pas = pas
        return pyotp.TOTP(self.secret).at(pas * 30)

    def lire(self) -> dict[str, Any] | None:
        """État montré à l'écran ; `None` pendant l'arrêt court."""
        code, corps = demander(self.site, "/api/serveur", self.cookie)
        if code in (0, 502, 503, 504):
            return None
        assert code == 200, f"{code} {corps}"
        lu: dict[str, Any] = json.loads(corps)
        return lu

    def envoyer(self, action: str, code: str | None = None, *options: str) -> tuple[int, str]:
        corps = {"action": action} | ({"code": code} if code is not None else {})
        return demander(
            self.site,
            "/api/serveur/actions",
            self.cookie,
            *("--json", json.dumps(corps)),
            *(options or ("-H", f"Origin: {ADRESSE}")),
        )

    def agir(self, action: str, avec_code: bool = False) -> str:
        statut, corps = self.envoyer(action, self.code() if avec_code else None)
        assert statut == 202, f"{statut} {corps}"
        return str(json.loads(corps)["id"])

    def attendre_fin(self, identifiant: str, delai: float = 900) -> dict[str, Any]:
        """Regarde l'écran jusqu'au résultat, à travers l'arrêt ; rend la ligne de l'historique."""
        trouvee: list[dict[str, Any]] = []
        self.vues: list[str] = []
        self.muet = 0

        def finie() -> bool:
            lu = self.lire()
            if lu is None:
                self.muet += 1
                return False
            action = lu["action"] or {}
            if action.get("id") == identifiant and action["etape"] not in self.vues[-1:]:
                self.vues.append(action["etape"])
            trouvee.extend(a for a in lu["historique"] if a["id"] == identifiant)
            return bool(trouvee)

        attendre(finie, f"fin de l'action {identifiant}", delai)
        return trouvee[0]


def connexion_ssh(site: Site, action: str) -> subprocess.Popen[str]:
    """`sudo cadence <action>` tapé par le porteur dans sa connexion, avec son terminal et son mot
    de passe ; rend la main dès que la commande est partie."""
    site.serveur.reussir("chpasswd", entree="cadence:mot-de-passe-d-essai\n")
    connexion = subprocess.Popen(
        [
            *("ssh", "-tt", "-i", str(site.cle_ssh), "-o", "StrictHostKeyChecking=no"),
            *("-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR"),
            *("-o", "BatchMode=yes", "-o", "ConnectTimeout=20"),
            *(f"cadence@{site.serveur.adresse()}", f"sudo -p INVITE: cadence {action}"),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert connexion.stdin is not None and connexion.stdout is not None
    dit = ""
    while "INVITE:" not in dit:  # sudo jette ce qui est tapé avant son invite
        lu = connexion.stdout.read(1)
        assert lu, f"connexion refusée : {dit}"
        dit += lu
    connexion.stdin.write("mot-de-passe-d-essai\n")
    connexion.stdin.flush()
    return connexion
