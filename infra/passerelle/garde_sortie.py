"""Garde de sortie de la passerelle LiteLLM (session 34, docs/adr/0030-fournisseurs-par-cle-d-api.md).

Extension officielle de LiteLLM (`CustomLogger`), chargée par `infra/passerelle/cadence.yaml`. Elle
ne concerne que les services ajoutés par leur adresse. LiteLLM ne connaît d'eux qu'une adresse
scellée, qui ne mène nulle part (`sortie_sure.sceller`) : **le refus est la règle**, pour toute
route de cette version ou d'une autre, et même si cette extension n'est pas chargée. La garde ne
lève ce refus que pour la conversation, par un client `sortie_sure` : HTTPS, adresses publiques
vérifiées à chaque connexion, aucune redirection suivie.

Elle lit aussi chaque demande faite avec une clé de Cadence (passe ou assistant), quel que soit
l'accès : seuls passent les champs qu'OpenHands et l'assistant emploient, sans paramètre dans
l'adresse, et pour les seuls modèles de la clé. Le modèle est relu au moment de l'envoi. Tout le
reste est refusé d'office.

Cadence vérifie que cette garde est chargée
(`GET /active/callbacks`) avant de mettre en service une adresse libre et avant chaque passe.
"""

import importlib.util
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import openai
from fastapi import HTTPException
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

CLES_DE_CADENCE = ("cadence-passe-", "cadence-assistant-")
"""Début du nom des clés émises par Cadence (`passerelle/regles.py`). Celles que le porteur
crée lui-même ne sont pas concernées."""

_COMMUNS = {
    "model",
    "tools",
    "tool_choice",
    "temperature",
    "top_p",
    "stream",
    "prompt_cache_key",
    "prompt_cache_retention",
}
CHAMPS_CONVERSATION = frozenset(
    _COMMUNS
    | {
        "messages",
        "max_tokens",
        "max_completion_tokens",
        "top_k",
        "stop",
        "seed",
        "reasoning_effort",
        "thinking",
        "stream_options",
    }
)
"""Relevés sur OpenHands 1.16.0 (SDK 1.21.0, `chat_options.py`, `llm.py`, `non_native_fc.py`) et sur
`cadence.passerelle.inference`, puis sur leurs demandes réelles."""
CHAMPS_REPONSES = frozenset(
    _COMMUNS | {"input", "instructions", "max_output_tokens", "store", "include", "reasoning"}
)
"""Idem, `responses_options.py`."""
POSES_PAR_LITELLM = frozenset(
    {
        "litellm_call_id",
        "litellm_logging_obj",
        "litellm_session_id",
        "litellm_trace_id",
        "proxy_server_request",
        "secret_fields",
        "allowed_model_region",
    }
)
"""Ajoutés par LiteLLM avant cette garde."""
USAGE_EN_FLUX = frozenset({"_litellm_stream_usage_injected", "_litellm_strip_stream_usage"})
"""Demande en flux sans `stream_options.include_usage` : LiteLLM l'ajoute et pose ces marques. Elle
les remet à faux quand elles viennent du client : seules les siennes sont vraies."""
SANS_OBJET = "provider_specific_header"
"""Traduction par LiteLLM d'un en-tête d'OpenHands propre à Claude : jamais utile ici, ôtée."""
METADONNEES_DE_LITELLM = frozenset(
    {
        "actor_agent_id",
        "agent_execution_mode",
        "agent_id",
        "billing_agent_id",
        "caller_tags",
        "endpoint",
        "global_max_parallel_requests",
        "headers",
        "inherited_tags",
        "litellm_api_version",
        "litellm_parent_otel_span",
        "litellm_received_at",
        "litellm_roi_estimator",
        "llm_api_timing_windows",
        "queue_time_seconds",
        "requester_ip_address",
        "requester_metadata",
        "target_agent_id",
        "used_client_oauth_token",
        "user_agent",
        "verified_human_user_id",
    }
)
"""Celles que LiteLLM écrit pour ses comptes, en plus des `user_api_*`. Le reste vient du client."""


def _refus(quoi: str) -> HTTPException:
    return HTTPException(400, {"error": f"Demande refusée par Cadence : {quoi}."})


def controler_demande(data: dict[str, Any], genre: str) -> None:
    """Refuse ce que les agents de Cadence n'envoient jamais. Modifie `data` sur place."""
    if genre in CONVERSATION:
        champs, compte = CHAMPS_CONVERSATION, "metadata"
    elif genre in REPONSES:
        champs, compte = CHAMPS_REPONSES, "litellm_metadata"
    else:
        raise _refus("cette clé ne sert qu'à la conversation")
    data.pop(SANS_OBJET, None)
    if (cache := data.get("cache")) is not None and not (
        # En-tête `cache-control` de la demande, traduit par LiteLLM.
        isinstance(cache, dict)
        and set(cache) <= {"no-cache", "no-store"}
        and all(v is True for v in cache.values())
    ):
        raise _refus("champ « cache » non reconnu")
    if any(data.get(marque) is not True for marque in USAGE_EN_FLUX & set(data)):
        raise _refus("champ réservé à la passerelle")
    connus = champs | POSES_PAR_LITELLM | USAGE_EN_FLUX | {compte, "cache"}
    if inconnus := sorted(set(data) - connus):
        raise _refus(f"champ « {inconnus[0][:60]} » non reconnu")
    metadonnees = data.get(compte)
    if isinstance(metadonnees, dict):
        for nom in list(metadonnees):
            if nom not in METADONNEES_DE_LITELLM and not str(nom).startswith("user_api_"):
                del metadonnees[nom]
    outils = data.get("tools") or []
    if not isinstance(outils, list) or any(
        not isinstance(o, dict) or o.get("type") != "function" for o in outils
    ):
        raise _refus("seuls les outils de type « function » sont acceptés")


def controler_modele(cle: Any, modele: Any) -> None:
    """Seuls les modèles de la clé, comparés au nom que LiteLLM va servir."""
    if modele not in (getattr(cle, "models", None) or ()):
        raise _refus("ce modèle n'est pas celui de la clé")


def controler_adresse(data: dict[str, Any]) -> None:
    """OpenHands et l'assistant n'écrivent rien après « ? »."""
    recue = data.get("proxy_server_request")
    adresse = recue.get("url") if isinstance(recue, dict) else None
    if not isinstance(adresse, str) or urlsplit(adresse).query:
        raise _refus("aucun paramètre n'est accepté dans l'adresse")


def cle_de_cadence(cle: Any) -> bool:
    return (getattr(cle, "key_alias", None) or "").startswith(CLES_DE_CADENCE)


def controler_envoi(kwargs: dict[str, Any]) -> None:
    """Service choisi, juste avant l'envoi : repli, alias ou répartition n'y changent rien."""
    comptes = [c for n in ("metadata", "litellm_metadata") if isinstance(c := kwargs.get(n), dict)]
    cles = [c["user_api_key_auth"] for c in comptes if "user_api_key_auth" in c]
    for cle in filter(cle_de_cadence, cles):
        # Le nom demandé, puis celui du service que LiteLLM a retenu.
        for nom in ("model_group", "deployment_model_name"):
            for servi in {c[nom] for c in comptes if nom in c} or {None}:
                controler_modele(cle, servi)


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

    async def async_pre_call_hook(
        self, user_api_key_dict: Any, cache: Any, data: dict[str, Any], call_type: Any
    ) -> None:
        """Avant tout choix de service, pour chaque demande reçue par la passerelle."""
        if cle_de_cadence(user_api_key_dict):
            controler_adresse(data)
            controler_modele(user_api_key_dict, data.get("model"))
            controler_demande(data, str(getattr(call_type, "value", call_type)))

    async def async_pre_call_deployment_hook(
        self, kwargs: dict[str, Any], call_type: Any
    ) -> dict[str, Any] | None:
        controler_envoi(kwargs)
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
