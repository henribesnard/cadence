"""Client de l'API d'administration de la passerelle LiteLLM.

Seuls les points d'accès utiles à Cadence, vérifiés dans le code source de LiteLLM 1.112.3
(`litellm/proxy/management_endpoints/key_management_endpoints.py`,
`litellm/proxy/spend_tracking/spend_management_endpoints.py`) et par l'essai du
2026-12-08 contre l'image officielle :

- créer la clé d'une passe : `POST /key/generate` (`key`, `key_alias`, `models`,
  `max_budget`, `budget_limits`, `duration`, `metadata`, `allowed_routes`) ;
- restreindre les clés déjà émises : `GET /key/list` puis `POST /key/update` (`allowed_routes`) ;
- état et dépense d'une clé, même supprimée : `GET /key/info?key=<empreinte>`
  (`info.status`, `info.spend`, `info.budget_limits_usage`) ;
- révoquer : `POST /key/block` (`key` : empreinte), effet immédiat (401 « Key is blocked ») ;
  404 si la clé n'existe plus ;
- supprimer : `POST /key/delete` (`key_aliases`) ; 404 « No keys found » si déjà supprimée ;
- jetons de chaque appel : `GET /spend/logs/v2` (`api_key=<empreinte>`, `start_date`,
  `end_date`, `page`, `page_size`) ;
- noms de modèles servis : `GET /v1/models` (`data[].id`), lu avec la clé maîtresse : tous ceux de
  la configuration chargée (session 32, vérifié contre l'image officielle) ;
- modèles réglés par Cadence (session 34, ADR 0030, vérifié contre l'image officielle) :
  `POST /model/new`, `POST /model/delete` et `GET /model/info`, sans licence, avec
  `STORE_MODEL_IN_DB=True` ; extensions actives : `GET /active/callbacks`. Ces appels portent des
  clés d'API, et LiteLLM peut les recopier dans ses réponses : leur corps n'entre jamais dans un
  message d'erreur.

Le client HTTP est `httpx` (déjà présent par githubkit) ; les relances sont celles de
Temporal (les activités appelantes), aucune ici.
"""

from collections.abc import Container, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

import httpx

from cadence.domaine.masquage import couper
from cadence.passerelle.regles import (
    PREFIXE_ALIAS,
    PREFIXE_ALIAS_ASSISTANT,
    ROUTES_CONVERSATION,
    Appel,
    routes_de_passe,
)

TAILLE_PAGE = 1000
"""Taille de page maximale de `/spend/logs/v2` (LiteLLM 1.112.3 : `le=1000`)."""

FENETRE_COMPTAGE = "30d"
"""Fenêtre `budget_limits` de chaque clé : elle donne le compteur de dépense en temps réel
(`budget_limits_usage`), celui que LiteLLM applique, alors que `spend` et le journal des
dépenses ne sont écrits en base que par lots. 30 jours : plus long que toute passe."""

DELAI_LISTE_S = 5.0
"""Lire les modèles servis précède chaque choix : une passerelle muette ne le retarde pas."""

COMPTAGE_SANS_PLAFOND = Decimal(1_000_000_000)
"""Limite de la fenêtre de comptage d'une clé sans budget (projet sans plafond) : la fenêtre
ne sert alors qu'à compter, LiteLLM exigeant une limite pour toute fenêtre."""


PASSERELLE_A_METTRE_A_JOUR = (
    "La passerelle du serveur n'accepte pas encore les clés ajoutées ici : mettez-la à jour une "
    "seule fois (docs/DEVELOPPEMENT.md, « Mettre à jour la passerelle »)."
)


class ErreurPasserelle(Exception):
    """La passerelle a refusé la demande ; relancer n'y changerait rien."""


class PasserelleIndisponible(Exception):
    """La passerelle ne répond pas ou pas encore (erreur réseau, 5xx) : à relancer."""


@dataclass(frozen=True)
class EtatCle:
    """État d'une clé virtuelle vu par la passerelle."""

    statut: str
    """`active`, `expired`, `revoked` (bloquée) ou `deleted` (LiteLLM 1.112.3)."""
    depense: Decimal
    """Dépense écrite en base (par lots : en retard sur les derniers appels)."""
    budget: Decimal | None
    depense_temps_reel: Decimal | None = None
    """Compteur de la fenêtre de comptage, à jour à chaque appel ; absent après suppression."""

    @property
    def depense_courante(self) -> Decimal:
        """La dépense la plus à jour connue de la passerelle."""
        if self.depense_temps_reel is None:
            return self.depense
        return max(self.depense, self.depense_temps_reel)


GARDE_DE_SORTIE = "GardeSortie"
"""Classe de l'extension de LiteLLM qui protège les adresses libres
(`infra/passerelle/garde_sortie.py`), telle que `/active/callbacks` la nomme."""

INFO_ACCES = "cadence_acces"
INFO_ADRESSE_LIBRE = "cadence_adresse_libre"
"""Champs de `model_info` posés par Cadence ; le second est lu par la garde de sortie."""


@dataclass(frozen=True)
class ModeleRegle:
    """Un modèle à poser dans la passerelle. Sa clé ne s'affiche pas."""

    id: str
    nom: str
    acces_id: str
    parametres: Mapping[str, Any] = field(repr=False)
    adresse_libre: bool = False


@dataclass(frozen=True)
class ModelePose:
    """Un modèle réglé par Cadence, tel que la passerelle le connaît (sans sa clé)."""

    id: str
    nom: str
    acces_id: str


class Passerelle(Protocol):
    """Ce que Cadence demande à la passerelle (client réel, ou faux client des tests)."""

    async def creer_cle(
        self,
        cle: str,
        alias: str,
        modele: str,
        budget_eur: Decimal | None,
        duree: str,
        metadonnees: Mapping[str, str],
        routes: Sequence[str] = ROUTES_CONVERSATION,
    ) -> None: ...

    async def restreindre_cles(self) -> int:
        """Ramène les clés de Cadence encore valides à leurs seules routes ; rend leur nombre."""
        ...

    async def etat_cle(self, empreinte: str) -> EtatCle | None: ...

    async def bloquer_cle(self, empreinte: str) -> bool: ...

    async def supprimer_cle(self, alias: str) -> bool: ...

    async def appels(self, empreinte: str, debut: datetime, fin: datetime) -> list[Appel]: ...

    async def modeles_servis(self) -> Container[str]:
        """Noms (`regles.modele_passerelle`) que la passerelle sait servir à cet instant."""
        ...

    async def modeles_poses(self) -> list[ModelePose]:
        """Modèles réglés par Cadence, hors réglage par fichier."""
        ...

    async def poser_modele(self, modele: ModeleRegle) -> None: ...

    async def oter_modele(self, identifiant: str) -> None: ...

    async def garde_active(self) -> bool:
        """La passerelle protège-t-elle les adresses libres ?"""
        ...


async def lire_servis(passerelle: Passerelle | None) -> Container[str] | None:
    """Modèles servis, ou `None` si rien ne permet de le dire : pas de passerelle, ou elle ne
    répond pas. On n'en déduit alors rien : aucun modèle n'est écarté."""
    if passerelle is None:
        return None
    try:
        return await passerelle.modeles_servis()
    except (PasserelleIndisponible, ErreurPasserelle):
        return None


def _decimal(valeur: Any) -> Decimal:
    return Decimal(str(valeur)) if valeur is not None else Decimal(0)


def _date(instant: datetime) -> str:
    return instant.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


class ClientPasserelle:
    """Client réel : API d'administration de LiteLLM, authentifiée par la clé maîtresse."""

    def __init__(
        self,
        url: str,
        cle_maitre: str,
        transport: httpx.AsyncBaseTransport | None = None,
        delai: float = 30.0,
    ) -> None:
        self._url = url.rstrip("/")
        self._cle_maitre = cle_maitre
        self._transport = transport
        self._delai = delai

    async def _requete(
        self,
        methode: str,
        chemin: str,
        *,
        json: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
        delai: float | None = None,
        erreur_serveur: bool = True,
    ) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                base_url=self._url, transport=self._transport, timeout=delai or self._delai
            ) as client:
                reponse = await client.request(
                    methode,
                    chemin,
                    json=json,
                    params=params,
                    headers={"Authorization": f"Bearer {self._cle_maitre}"},
                )
        except httpx.HTTPError as erreur:
            raise PasserelleIndisponible(
                f"passerelle LLM injoignable ({type(erreur).__name__})"
            ) from None
        if erreur_serveur and reponse.status_code >= 500:
            raise PasserelleIndisponible(f"passerelle LLM : erreur {reponse.status_code}")
        return reponse

    def _message(self, reponse: httpx.Response) -> str:
        try:
            corps = reponse.json()
        except ValueError:
            return couper(reponse.text, 200, (self._cle_maitre,))
        erreur = corps.get("error", corps) if isinstance(corps, dict) else corps
        if isinstance(erreur, dict):
            return couper(str(erreur.get("message", erreur)), 200, (self._cle_maitre,))
        return couper(str(erreur), 200, (self._cle_maitre,))

    async def creer_cle(
        self,
        cle: str,
        alias: str,
        modele: str,
        budget_eur: Decimal | None,
        duree: str,
        metadonnees: Mapping[str, str],
        routes: Sequence[str] = ROUTES_CONVERSATION,
    ) -> None:
        corps: dict[str, Any] = {
            "key": cle,
            "key_alias": alias,
            "models": [modele],
            "duration": duree,
            "metadata": dict(metadonnees),
            "allowed_routes": list(routes),
        }
        if budget_eur is not None:
            corps["max_budget"] = float(budget_eur)
        corps["budget_limits"] = [
            {
                "max_budget": float(
                    budget_eur if budget_eur is not None else COMPTAGE_SANS_PLAFOND
                ),
                "budget_duration": FENETRE_COMPTAGE,
            }
        ]
        reponse = await self._requete("POST", "/key/generate", json=corps)
        if reponse.status_code != 200:
            raise ErreurPasserelle(
                f"création de la clé {alias} refusée ({reponse.status_code}) : "
                f"{self._message(reponse)}"
            )

    async def restreindre_cles(self) -> int:
        nombre = 0
        for prefixe in (PREFIXE_ALIAS, PREFIXE_ALIAS_ASSISTANT):
            for cle in await self._cles_valides(prefixe):
                modeles = [str(m) for m in cle.get("models") or ()]
                routes = (
                    list(routes_de_passe(modeles[0] if modeles else ""))
                    if prefixe == PREFIXE_ALIAS
                    else list(ROUTES_CONVERSATION)
                )
                if cle.get("allowed_routes") == routes:
                    continue
                reponse = await self._requete(
                    "POST",
                    "/key/update",
                    json={"key": str(cle.get("token")), "allowed_routes": routes},
                )
                if reponse.status_code == 404:
                    continue  # supprimée entre-temps
                if reponse.status_code != 200:
                    raise ErreurPasserelle(f"restriction d'une clé refusée ({reponse.status_code})")
                nombre += 1
        return nombre

    async def _cles_valides(self, prefixe: str) -> list[dict[str, Any]]:
        cles: list[dict[str, Any]] = []
        page = 1
        while True:
            reponse = await self._requete(
                "GET",
                "/key/list",
                params={
                    "key_alias": prefixe,
                    "substring_matching": "true",
                    "return_full_object": "true",
                    "status": "active",
                    "sort_by": "created_at",
                    "size": "100",
                    "page": str(page),
                },
            )
            if reponse.status_code != 200:
                raise ErreurPasserelle(f"liste des clés refusée ({reponse.status_code})")
            try:
                corps = reponse.json()
                cles.extend(c for c in corps["keys"] if str(c.get("key_alias")).startswith(prefixe))
                pages = int(corps.get("total_pages") or 1)
            except (ValueError, KeyError, TypeError, AttributeError):
                raise ErreurPasserelle("liste des clés illisible") from None
            if page >= pages:
                return cles
            page += 1

    async def etat_cle(self, empreinte: str) -> EtatCle | None:
        reponse = await self._requete("GET", "/key/info", params={"key": empreinte})
        if reponse.status_code in (400, 404):
            return None
        if reponse.status_code != 200:
            raise ErreurPasserelle(
                f"lecture de la clé refusée ({reponse.status_code}) : {self._message(reponse)}"
            )
        info = reponse.json().get("info", {})
        budget = info.get("max_budget")
        fenetres = info.get("budget_limits_usage") or {}
        compteurs = [
            _decimal(f.get("current_spend")) for f in fenetres.values() if isinstance(f, dict)
        ]
        return EtatCle(
            statut=str(info.get("status", "active")),
            depense=_decimal(info.get("spend")),
            budget=_decimal(budget) if budget is not None else None,
            depense_temps_reel=max(compteurs) if compteurs else None,
        )

    async def bloquer_cle(self, empreinte: str) -> bool:
        reponse = await self._requete("POST", "/key/block", json={"key": empreinte})
        if reponse.status_code == 200:
            return True
        if reponse.status_code == 404:
            return False  # clé déjà supprimée : rien à bloquer
        raise ErreurPasserelle(
            f"révocation de la clé refusée ({reponse.status_code}) : {self._message(reponse)}"
        )

    async def supprimer_cle(self, alias: str) -> bool:
        reponse = await self._requete("POST", "/key/delete", json={"key_aliases": [alias]})
        if reponse.status_code == 200:
            return True
        if reponse.status_code == 404:
            return False  # déjà supprimée : la suppression est idempotente
        raise ErreurPasserelle(
            f"suppression de la clé {alias} refusée ({reponse.status_code}) : "
            f"{self._message(reponse)}"
        )

    async def appels(self, empreinte: str, debut: datetime, fin: datetime) -> list[Appel]:
        appels: list[Appel] = []
        page = 1
        while True:
            reponse = await self._requete(
                "GET",
                "/spend/logs/v2",
                params={
                    "api_key": empreinte,
                    "start_date": _date(debut),
                    "end_date": _date(fin),
                    "page": page,
                    "page_size": TAILLE_PAGE,
                },
            )
            if reponse.status_code != 200:
                raise ErreurPasserelle(
                    f"journal des dépenses refusé ({reponse.status_code}) : "
                    f"{self._message(reponse)}"
                )
            corps = reponse.json()
            for ligne in corps.get("data", []):
                appels.append(
                    Appel(
                        modele=str(ligne.get("model_group") or ligne.get("model") or ""),
                        jetons_entree=int(ligne.get("prompt_tokens") or 0),
                        jetons_sortie=int(ligne.get("completion_tokens") or 0),
                        depense=_decimal(ligne.get("spend")),
                    )
                )
            if page >= int(corps.get("total_pages") or 1):
                return appels
            page += 1

    async def modeles_servis(self) -> frozenset[str]:
        reponse = await self._requete("GET", "/v1/models", delai=DELAI_LISTE_S)
        if reponse.status_code != 200:
            raise ErreurPasserelle(
                f"liste des modèles refusée ({reponse.status_code}) : {self._message(reponse)}"
            )
        try:
            return frozenset(str(m["id"]) for m in reponse.json()["data"])
        except (ValueError, KeyError, TypeError):
            raise ErreurPasserelle("liste des modèles illisible") from None

    async def modeles_poses(self) -> list[ModelePose]:
        reponse = await self._requete("GET", "/model/info")
        if reponse.status_code != 200:
            raise ErreurPasserelle(f"lecture des modèles refusée ({reponse.status_code})")
        poses = []
        try:
            for m in reponse.json()["data"]:
                infos = m.get("model_info") or {}
                if infos.get(INFO_ACCES):
                    poses.append(
                        ModelePose(str(infos["id"]), str(m["model_name"]), str(infos[INFO_ACCES]))
                    )
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ErreurPasserelle("liste des modèles illisible") from None
        return poses

    async def poser_modele(self, modele: ModeleRegle) -> None:
        corps = {
            "model_name": modele.nom,
            "litellm_params": dict(modele.parametres),
            "model_info": {
                "id": modele.id,
                INFO_ACCES: modele.acces_id,
                INFO_ADRESSE_LIBRE: modele.adresse_libre,
            },
        }
        reponse = await self._requete("POST", "/model/new", json=corps, erreur_serveur=False)
        if reponse.status_code >= 500 and "STORE_MODEL_IN_DB" not in reponse.text:
            # Clé maîtresse changée : LiteLLM ne sert plus ce modèle, illisible, mais garde sa ligne
            # et refuse de le poser une seconde fois. On ôte la ligne, puis on pose.
            await self.oter_modele(modele.id)
            reponse = await self._requete("POST", "/model/new", json=corps, erreur_serveur=False)
        if reponse.status_code == 200:
            return
        # 500 avec un nom de variable : la passerelle n'a pas été recréée depuis la session 34.
        if "STORE_MODEL_IN_DB" in reponse.text:
            raise ErreurPasserelle(PASSERELLE_A_METTRE_A_JOUR)
        if reponse.status_code >= 500:
            raise PasserelleIndisponible(f"passerelle LLM : erreur {reponse.status_code}")
        raise ErreurPasserelle(f"ajout du modèle refusé ({reponse.status_code})")

    async def oter_modele(self, identifiant: str) -> None:
        reponse = await self._requete("POST", "/model/delete", json={"id": identifiant})
        # 400 « not found in db » ou 404 : déjà ôté.
        if reponse.status_code not in (200, 400, 404):
            raise ErreurPasserelle(f"retrait du modèle refusé ({reponse.status_code})")

    async def garde_active(self) -> bool:
        reponse = await self._requete("GET", "/active/callbacks")
        if reponse.status_code != 200:
            raise ErreurPasserelle(f"lecture des extensions refusée ({reponse.status_code})")
        return GARDE_DE_SORTIE in reponse.text
