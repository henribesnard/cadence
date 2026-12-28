"""Garde de sortie de la passerelle LiteLLM (session 34, docs/adr/0030-fournisseurs-par-cle-d-api.md).

Extension officielle de LiteLLM (`CustomLogger`), chargée par `infra/passerelle/cadence.yaml`. Elle
ne concerne que les services ajoutés par leur adresse. LiteLLM ne connaît d'eux qu'une adresse
scellée, qui ne mène nulle part (`sortie_sure.sceller`) : **le refus est la règle**, pour toute
route de cette version ou d'une autre, et même si cette extension n'est pas chargée. La garde ne
lève ce refus que pour la conversation, par un client `sortie_sure` : HTTPS, adresses publiques
vérifiées à chaque connexion, aucune redirection suivie.

Les autres modèles ne changent en rien. Cadence vérifie que cette garde est chargée
(`GET /active/callbacks`) avant de mettre en service une adresse libre et avant chaque passe.
"""

import importlib.util
from pathlib import Path
from typing import Any

import openai
from litellm.integrations.custom_logger import CustomLogger

_spec = importlib.util.spec_from_file_location(
    "sortie_sure", Path(__file__).with_name("sortie_sure.py")
)
assert _spec is not None and _spec.loader is not None  # noqa: S101
sortie_sure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sortie_sure)

MARQUE = "cadence_adresse_libre"
CONVERSATION = frozenset({"completion", "acompletion"})
REPONSES = frozenset({"responses", "aresponses"})
"""« Responses » d'OpenAI : LiteLLM en fait une conversation (`use_chat_completions_api`), qui
repasse ici. OpenHands l'emploie d'après le nom du modèle."""


def adresse_libre(kwargs: dict[str, Any]) -> bool:
    """L'appel vise un service ajouté par son adresse."""
    infos = kwargs.get("model_info")
    marque = isinstance(infos, dict) and bool(infos.get(MARQUE))
    return marque or sortie_sure.est_scellee(kwargs.get("api_base"))


class GardeSortie(CustomLogger):
    """Le nom de cette classe est celui que Cadence cherche parmi les extensions actives."""

    def __init__(self) -> None:
        super().__init__()
        self._http: Any = None

    async def async_pre_call_deployment_hook(
        self, kwargs: dict[str, Any], call_type: Any
    ) -> dict[str, Any] | None:
        if not adresse_libre(kwargs):
            return None
        genre = getattr(call_type, "value", call_type)
        if genre in REPONSES and kwargs.get("use_chat_completions_api") is True:
            return None
        if genre not in CONVERSATION:
            raise ValueError("Ce service n'est servi que pour la conversation.")
        adresse = sortie_sure.desceller(str(kwargs.get("api_base") or ""))
        if self._http is None or self._http.is_closed:
            self._http = sortie_sure.client_public(None)
        # Paramètre `client` de LiteLLM : le client officiel d'OpenAI, avec notre transport.
        # Lui seul reçoit la vraie adresse ; `api_base` reste scellée.
        client = openai.AsyncOpenAI(
            api_key=str(kwargs.get("api_key") or ""),
            base_url=adresse,
            http_client=self._http,
            timeout=kwargs.get("timeout") or 600,
            max_retries=0,
        )
        return {**kwargs, "client": client}


garde = GardeSortie()
