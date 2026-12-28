"""Adaptateur `claude_code` : Claude Code CLI officielle, accès par abonnement (§ 3.5, S-20).

Une passe est un conteneur du bac à sable qui exécute l'image `infra/images/passe-claude-code`
(paquet npm `@anthropic-ai/claude-code` 2.1.346, non modifié). Le point d'entrée lance :

    claude -p --output-format stream-json --verbose --permission-mode bypassPermissions
           [--max-turns <n>] [--model <modèle>] < <ordre>

(options vérifiées dans la documentation officielle, « Run Claude Code programmatically »
et « CLI reference », et par `claude --help` de la version épinglée :
`docs/adr/0017-cli-abonnement.md`).

- **Authentification** : jeton d'un an créé par `claude setup-token` (abonnement du porteur),
  lu dans `CLAUDE_CODE_OAUTH_TOKEN`, qui reçoit une valeur factice ; le proxy pose
  `Authorization: Bearer <jeton>` vers `api.anthropic.com` seulement (en-tête constaté par
  essai avec la version épinglée). `ANTHROPIC_API_KEY` n'est jamais posée : elle passerait
  avant le jeton en mode `-p` (documentation, « Authentication precedence »).
- **Sortie** : flux d'objets JSON, un par ligne, dont le point d'entrée ne garde que `result`
  (`is_error`, `result`, `num_turns`, `total_cost_usd`, `api_error_status`,
  `terminal_reason`) et `rate_limit_event`, recopiés en base64. L'objet `result` seul (image
  antérieure à la session 30) est lu aussi.
- **Quota** : consommation rapportée `total_cost_usd` (indicatif, unité `usd_cli`) ; épuisement
  d'après le message de limite de l'abonnement (voir `quota_claude`).
- **Forfait** (session 30) : `rate_limit_event` publie, par fenêtre, le taux consommé et
  l'heure de réinitialisation (voir `releves_claude`).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from cadence.adaptateurs.cli_abonnement import (
    UNITE_COUT_CLI,
    AdaptateurCliAbonnement,
    Marqueurs,
    ProfilCli,
    SortieCli,
    decimal_ou_none,
)
from cadence.adaptateurs.interface import Capacites, OrdreDePasse, QuotaEpuise, RelevePublie
from cadence.adaptateurs.reprise import reprise_annoncee
from cadence.bac_a_sable.runner import ResultatExecution
from cadence.catalogue.sources import ListeInvalide, ModeleDecouvert
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.fenetres import Fenetre
from cadence.domaine.masquage import couper

NOM = "claude_code"

PROFIL = ProfilCli(
    nom=NOM,
    domaine="api.anthropic.com",
    variable="CLAUDE_CODE_OAUTH_TOKEN",
    commande=("cadence-passe-claude-code",),
)

PREFIXES_LIMITE = ("You've hit your", "Claude AI usage limit reached")
"""Messages de limite de l'abonnement. « You've hit your session limit / weekly limit /
Opus limit » : page « Errors » de la documentation ; « You've hit your 5-hour limit ·
resets … » : constaté avec la version épinglée face à une réponse 429 de limite du forfait.
« Claude AI usage limit reached » : ancienne forme, `non vérifié`."""

PAS_LE_QUOTA = "not your usage limit"
"""Constaté : une 429 de limitation de débit du serveur est présentée comme « Server is
temporarily limiting requests (not your usage limit) » : ce n'est pas un quota épuisé."""

LONGUEUR_MESSAGE_MAX = 300


Portee = tuple[Fenetre, int, str | None]
"""Fenêtre, nombre d'unités, famille de modèles (`None` : tous)."""

FENETRES_FORFAIT: Mapping[str, Portee] = {
    "five_hour": (Fenetre.HEURE, 5, None),
    "seven_day": (Fenetre.SEMAINE, 1, None),
    "seven_day_opus": (Fenetre.SEMAINE, 1, "opus"),
    "seven_day_sonnet": (Fenetre.SEMAINE, 1, "sonnet"),
}
"""`rate_limit_type` documentés (Agent SDK, `RateLimitInfo`). `overage` (crédit au-delà du
forfait) n'est pas une fenêtre du forfait ; un type inconnu est ignoré."""

_LIMITE = re.compile(r"You've hit your (?P<nom>[\w-]+)(?: usage)? limit", re.IGNORECASE)
_LIMITES_NOMMEES: Mapping[str, Portee] = {
    "session": FENETRES_FORFAIT["five_hour"],
    "5-hour": FENETRES_FORFAIT["five_hour"],
    "weekly": FENETRES_FORFAIT["seven_day"],
    "opus": FENETRES_FORFAIT["seven_day_opus"],
    "sonnet": FENETRES_FORFAIT["seven_day_sonnet"],
}
"""Limites nommées par les messages documentés (« Errors »). Les limites de session et
hebdomadaire valent pour tous les modèles, celles d'Opus et de Sonnet pour leur famille."""


TAUX_MAX = Decimal(1000)
"""Au-delà, la valeur est tenue pour illisible (unité changée)."""


def _instant(secondes: Any) -> datetime | None:
    """`resetsAt` : secondes Unix (documenté)."""
    if isinstance(secondes, bool) or not isinstance(secondes, int | float):
        return None
    try:
        return datetime.fromtimestamp(secondes, UTC)
    except (OverflowError, ValueError, OSError):
        return None


def releves_claude(evenements: Iterable[Mapping[str, Any]]) -> tuple[RelevePublie, ...]:
    """Taux publiés par `rate_limit_event`, le dernier de chaque fenêtre.

    Champs documentés d'abord (`rateLimitType`, `utilization`, `resetsAt`, `status`). La
    version épinglée y joint `unifiedWindows`, avec le taux de chaque fenêtre : constaté,
    `non documenté`, donc lu en complément et sans jamais y compter.
    """
    derniers: dict[Portee, RelevePublie] = {}

    def lire(nom: Any, valeurs: Any) -> None:
        portee = FENETRES_FORFAIT.get(nom) if isinstance(nom, str) else None
        if portee is None or not isinstance(valeurs, Mapping):
            return
        taux = decimal_ou_none(valeurs.get("utilization"))
        if taux is not None:
            taux = (taux * 100).quantize(Decimal("0.01"))
        if valeurs.get("status") == "rejected":
            taux = max(taux or Decimal(0), Decimal(100))
        if taux is None or taux >= TAUX_MAX:
            return
        fenetre, nb, famille = portee
        derniers[portee] = RelevePublie(
            fenetre, nb, taux, _instant(valeurs.get("resetsAt")), famille
        )

    for evenement in evenements:
        info = evenement.get("rate_limit_info")
        if not isinstance(info, Mapping):
            continue
        fenetres = info.get("unifiedWindows")
        if isinstance(fenetres, Mapping):
            for nom, valeurs in fenetres.items():
                lire(nom, valeurs)
        lire(info.get("rateLimitType"), info)
    return tuple(derniers.values())


def quota_claude(
    resultat: Mapping[str, Any],
    releves: tuple[RelevePublie, ...] = (),
    instant: datetime | None = None,
) -> QuotaEpuise | None:
    """Quota de l'abonnement épuisé d'après l'objet `result`, ou `None`.

    Heure de reprise : celle de l'évènement structuré, sinon celle du message, sinon aucune.
    """
    if not resultat.get("is_error"):
        return None
    texte = str(resultat.get("result") or "").strip()
    message = couper(texte, LONGUEUR_MESSAGE_MAX)
    if any(texte.startswith(p) for p in PREFIXES_LIMITE):
        nommee = _LIMITE.search(texte)
        portee = _LIMITES_NOMMEES.get(nommee["nom"].lower()) if nommee is not None else None
        atteints = [
            r
            for r in releves
            if r.taux >= 100
            and r.reinitialisation is not None
            and portee in (None, (r.fenetre, r.nb, r.famille))
        ]
        publiee = max((r.reinitialisation for r in atteints if r.reinitialisation), default=None)
        lue = reprise_annoncee(texte, instant) if instant is not None else None
        fenetre, nb, famille = portee if portee is not None else (None, 1, None)
        return QuotaEpuise(message, publiee or lue, famille, fenetre, nb, forfait=True)
    if resultat.get("api_error_status") == 429 and PAS_LE_QUOTA not in texte:
        return QuotaEpuise(message or "erreur 429 de l'API")
    return None


def releve_du_quota(
    quota: QuotaEpuise | None, releves: tuple[RelevePublie, ...]
) -> tuple[RelevePublie, ...]:
    """Une limite annoncée atteinte, avec son heure, vaut un relevé à 100 % de sa fenêtre."""
    if quota is None or quota.fenetre is None or quota.reprise is None:
        return releves
    portee = (quota.fenetre, quota.nb, quota.famille)
    if any((r.fenetre, r.nb, r.famille) == portee and r.taux >= 100 for r in releves):
        return releves
    autres = tuple(r for r in releves if (r.fenetre, r.nb, r.famille) != portee)
    atteint = RelevePublie(quota.fenetre, quota.nb, Decimal(100), quota.reprise, quota.famille)
    return (*autres, atteint)


def _objets(sortie: bytes | None) -> list[Mapping[str, Any]]:
    """Objets JSON de la sortie : un par ligne, ou un seul (image antérieure)."""
    objets: list[Mapping[str, Any]] = []
    for ligne in (sortie or b"").splitlines():
        try:
            objet = json.loads(ligne)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(objet, Mapping):
            objets.append(objet)
    return objets


def lire_claude(marqueurs: Marqueurs, instant: datetime | None = None) -> SortieCli:
    """Lit les évènements gardés de `claude -p --output-format stream-json` (code pur)."""
    objets = _objets(marqueurs.sortie)
    releves = releves_claude(o for o in objets if o.get("type") == "rate_limit_event")
    resultat = next((o for o in reversed(objets) if o.get("type") == "result"), None)
    if resultat is None:
        return SortieCli(echec="sortie JSON de Claude Code absente ou illisible", releves=releves)
    texte = str(resultat.get("result") or "")
    bilan = (
        f"{resultat.get('subtype')}, {resultat.get('num_turns')} tours, "
        f"fin {resultat.get('terminal_reason')}"
    )
    echec: str | None = None
    if resultat.get("is_error") or resultat.get("subtype") != "success":
        erreurs = resultat.get("errors")
        detail = texte or (" ; ".join(map(str, erreurs)) if isinstance(erreurs, list) else "")
        echec = f"{resultat.get('subtype')}" + (
            f" : {couper(detail, LONGUEUR_MESSAGE_MAX)}" if detail else ""
        )
    cout = decimal_ou_none(resultat.get("total_cost_usd"))
    quota = quota_claude(resultat, releves, instant)
    return SortieCli(
        textes=(texte,) if texte and echec is None else (),
        bilan=bilan,
        echec=echec,
        quota=quota,
        quantite=cout,
        unite=UNITE_COUT_CLI if cout is not None else None,
        releves=releve_du_quota(quota, releves),
        cle_refusee=resultat.get("api_error_status") in (401, 403),
    )


def modeles_claude(octets: bytes) -> tuple[ModeleDecouvert, ...]:
    """Modèles de `supportedModels()` (`ModelInfo` : `value`, `resolvedModel`, `displayName`).

    Plusieurs choix (`default`, `sonnet`) peuvent désigner le même modèle : une seule entrée, au
    nom complet, les noms courts en alias."""
    try:
        choix = json.loads(octets)
    except ValueError as erreur:
        raise ListeInvalide("annonce de Claude Code illisible") from erreur
    if not isinstance(choix, list):
        raise ListeInvalide("annonce de Claude Code sans liste")
    noms: dict[str, str | None] = {}
    alias: dict[str, set[str]] = {}
    for c in choix:
        if not isinstance(c, dict) or not isinstance(c.get("value"), str):
            raise ListeInvalide("modèle de Claude Code sans nom")
        valeur = c["value"]
        modele = c.get("resolvedModel") or valeur
        if not isinstance(modele, str) or modele == "default":
            continue
        courts = alias.setdefault(modele, set())
        if valeur == "default":
            noms.setdefault(modele, None)
            continue
        noms[modele] = noms.get(modele) or c.get("displayName")
        courts.update({valeur} - {modele})
    return tuple(
        ModeleDecouvert("anthropic", m, None, True, nom=noms[m], alias=tuple(sorted(alias[m])))
        for m in sorted(noms)
    )


class AdaptateurClaudeCode(AdaptateurCliAbonnement):
    """Claude Code CLI avec le jeton `claude setup-token` du porteur (forfait Claude)."""

    nom = NOM
    profil = PROFIL
    capacites = Capacites(
        roles=frozenset(TypePasse),
        langages=frozenset({"python", "javascript", "typescript"}),
        execution_locale=True,
        mesure_cout=False,
    )

    def variables_cli(self, ordre: OrdreDePasse | None) -> Mapping[str, str]:
        # Documentées (« Environment variables ») : aucune mise à jour, télémétrie ni
        # rapport d'erreur depuis le conteneur.
        return {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"}

    def lire(self, marqueurs: Marqueurs, execution: ResultatExecution) -> SortieCli:
        return lire_claude(marqueurs, execution.fin or datetime.now(UTC))

    def lire_annonce(self, octets: bytes) -> tuple[ModeleDecouvert, ...]:
        return modeles_claude(octets)
