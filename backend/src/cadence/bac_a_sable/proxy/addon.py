"""Addon mitmproxy du proxy de sortie de Cadence (ADR 0009).

Chargé par `mitmdump -s addon.py` dans le conteneur officiel de mitmproxy. Il :

1. authentifie chaque client par le couple « identifiant de passe : jeton de passe » de
   l'en-tête `Proxy-Authorization` (comme l'addon `proxyauth` de mitmproxy, mais avec un
   jeton propre à chaque passe, lu dans le fichier de configuration de la passe) ;
2. refuse toute connexion ou requête vers un hôte hors de la liste de la passe
   (`regles.decider`) et l'écrit dans le journal des refus de la passe ;
3. pose sur chaque requête autorisée les en-têtes secrets prévus pour son domaine, en
   remplaçant la valeur factice envoyée par le conteneur.

La configuration des passes est relue à chaque connexion : une passe terminée (fichier
retiré par le runner) n'a plus d'accès, même sur une connexion déjà ouverte.
"""

from __future__ import annotations

import logging
import uuid
import weakref
from collections.abc import MutableMapping
from datetime import UTC, datetime
from pathlib import Path

from mitmproxy import connection, http
from mitmproxy.addonmanager import Loader
from mitmproxy.addons.proxyauth import make_auth_required_response, parse_http_basic_auth

try:  # Dans le dépôt : module du paquet.
    from cadence.bac_a_sable.proxy import regles
except ModuleNotFoundError:  # pragma: no cover - dans le conteneur : module voisin.
    import regles  # type: ignore[import-not-found,no-redef]

journal = logging.getLogger(__name__)

ENTETE_AUTH = "Proxy-Authorization"


class ProxySortie:
    """Filtrage par passe et injection d'en-têtes."""

    def __init__(self) -> None:
        self.dossier_passes = Path("/etc/cadence/passes")
        self.dossier_journal = Path("/var/log/cadence-proxy")
        # Connexions authentifiées par un CONNECT : les requêtes du tunnel héritent de la passe.
        self.authentifies: MutableMapping[connection.Client, uuid.UUID] = (
            weakref.WeakKeyDictionary()
        )

    def load(self, loader: Loader) -> None:
        loader.add_option(
            "cadence_passes", str, str(self.dossier_passes), "Dossier des configurations de passe."
        )
        loader.add_option(
            "cadence_journal", str, str(self.dossier_journal), "Dossier du journal des refus."
        )

    def configure(self, updated: set[str]) -> None:
        from mitmproxy import ctx

        if "cadence_passes" in updated:
            self.dossier_passes = Path(ctx.options.cadence_passes)
        if "cadence_journal" in updated:
            self.dossier_journal = Path(ctx.options.cadence_journal)

    # --- Configuration et authentification ---------------------------------------------

    def charger(self, passe_id: uuid.UUID) -> regles.ConfigurationPasse | None:
        chemin = self.dossier_passes / f"{passe_id}.json"
        try:
            return regles.ConfigurationPasse.depuis_json(chemin.read_text(encoding="utf-8"))
        except (OSError, regles.ConfigurationProxyInvalide):
            return None

    def authentifier(
        self, flux: http.HTTPFlow
    ) -> tuple[uuid.UUID | None, regles.ConfigurationPasse | None]:
        """Lit et retire `Proxy-Authorization` ; rend la passe et sa configuration si valides."""
        valeur = flux.request.headers.get(ENTETE_AUTH, "")
        flux.request.headers.pop(ENTETE_AUTH, None)
        try:
            _, utilisateur, jeton = parse_http_basic_auth(valeur)
        except ValueError:
            return None, None
        passe_id = regles.identifiant_passe(utilisateur)
        if passe_id is None:
            return None, None
        configuration = self.charger(passe_id)
        if configuration is None or not configuration.verifier_jeton(jeton):
            # Jeton faux : le refus va au journal sans passe, pas à celui de la passe annoncée.
            return None, None
        return passe_id, configuration

    # --- Points d'accroche de mitmproxy ------------------------------------------------

    def http_connect(self, flux: http.HTTPFlow) -> None:
        """Ouverture d'un tunnel (HTTPS) : authentification puis filtrage de la destination."""
        passe_id, configuration = self.authentifier(flux)
        if configuration is None:
            self.refuser(flux, passe_id, "authentification de passe absente ou invalide", 407)
            return
        decision = regles.decider(
            configuration, flux.request.host, flux.request.port, en_clair=False
        )
        if not decision.autorisee:
            self.refuser(flux, passe_id, decision.raison)
            return
        self.authentifies[flux.client_conn] = configuration.passe_id

    def requestheaders(self, flux: http.HTTPFlow) -> None:
        """Requête dans un tunnel, ou requête HTTP en clair : filtrage et injection."""
        if flux.response is not None:
            return
        passe_id = self.authentifies.get(flux.client_conn)
        if passe_id is None:
            passe_id, configuration = self.authentifier(flux)
            if configuration is None:
                self.refuser(flux, passe_id, "authentification de passe absente ou invalide", 407)
                return
        else:
            # Relue à chaque requête : une passe terminée perd l'accès sur un tunnel ouvert.
            flux.request.headers.pop(ENTETE_AUTH, None)
            configuration = self.charger(passe_id)
        # Chiffrée seulement si le client a établi TLS avec le proxy et parle HTTPS : une
        # requête en clair dans un tunnel (CONNECT puis HTTP) compte comme en clair.
        chiffree = flux.request.scheme == "https" and flux.client_conn.tls_established
        decision = regles.decider(
            configuration,
            flux.request.host,
            flux.request.port,
            flux.request.host_header,
            en_clair=not chiffree,
        )
        if not decision.autorisee or configuration is None:
            self.refuser(flux, passe_id, decision.raison)
            return
        if not chiffree:  # Défense en profondeur : `decider` a déjà refusé ce cas.
            return
        for injection in configuration.injections_pour(flux.request.host):
            flux.request.headers[injection.entete] = injection.valeur

    # --- Refus et journal --------------------------------------------------------------

    def refuser(
        self,
        flux: http.HTTPFlow,
        passe_id: uuid.UUID | None,
        raison: str,
        statut: int = 403,
    ) -> None:
        refus = regles.RequeteRefusee(
            horodatage=datetime.now(UTC),
            passe_id=passe_id,
            methode=flux.request.method,
            hote=flux.request.host,
            port=flux.request.port,
            raison=raison,
        )
        self.journaliser(refus)
        if statut == 407:
            flux.response = make_auth_required_response(is_proxy=True)
        else:
            flux.response = http.Response.make(
                statut,
                f"Cadence : requête refusée par le proxy de sortie ({raison}).\n",
                {"Content-Type": "text/plain; charset=utf-8"},
            )

    def journaliser(self, refus: regles.RequeteRefusee) -> None:
        nom = f"{refus.passe_id}.jsonl" if refus.passe_id else "sans-passe.jsonl"
        journal.warning("refus : %s", refus.vers_json())
        try:
            self.dossier_journal.mkdir(parents=True, exist_ok=True)
            with (self.dossier_journal / nom).open("a", encoding="utf-8") as fichier:
                fichier.write(refus.vers_json() + "\n")
        except OSError:  # pragma: no cover - le refus reste dans le journal de mitmproxy.
            journal.exception("journal des refus inaccessible")


addons = [ProxySortie()]
