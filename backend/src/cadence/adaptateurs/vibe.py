"""Adaptateur `vibe` : Mistral Vibe CLI officielle, accès par abonnement (§ 3.5, session 20).

Une passe est un conteneur du bac à sable qui exécute l'image `infra/images/passe-vibe`
(Vibe 3.2.3, paquet `mistral-vibe` non modifié). Le point d'entrée lance :

    vibe --prompt-file <ordre> --auto-approve --trust --max-turns <n> --time-limit <s>
         --output json --output-dir <dossier> [--model <alias>]

(options vérifiées dans la documentation officielle, `docs/programmatic-mode.md` du dépôt
`mistralai/mistral-vibe`, et le code du paquet 3.2.3 : `docs/adr/0017-cli-abonnement.md`).

- **Authentification** : `MISTRAL_API_KEY` (clé de type Vibe) reçoit une valeur factice ; le
  proxy pose `Authorization: Bearer <clé>` vers `api.mistral.ai` seulement (hôte par défaut
  de Vibe, `DEFAULT_MISTRAL_API_BASE`, lu dans le code ; en-tête constaté par essai).
- **Sortie** : `export.json` (`RunExport`, schéma 1 : `outcome`, `error`, `usage`,
  `cost_usd`, `steps`, `exit_code`) et la sortie `--output json` (liste des messages, dont
  le point d'entrée ne garde que les textes de l'assistant), recopiés en base64.
- **Quota** : la consommation rapportée est `cost_usd` (indicatif, unité `usd_cli`) s'il est
  connu, sinon les jetons (`usage.total_tokens`, unité `jetons`) : voir `consommation_vibe`.
  Épuisement : voir `quota_vibe`.
- **Forfait** : la version épinglée publie le pourcentage consommé dans `/usage`, mais en
  interrogeant `console.mistral.ai` avec la clé. Cadence ne pose le jeton que vers
  `api.mistral.ai` : aucun relevé pour Vibe (ADR 0011 § 10).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from cadence.adaptateurs.cli_abonnement import (
    UNITE_COUT_CLI,
    UNITE_JETONS,
    AdaptateurCliAbonnement,
    Marqueurs,
    ProfilCli,
    SortieCli,
    decimal_ou_none,
)
from cadence.adaptateurs.interface import Capacites, OrdreDePasse, QuotaEpuise
from cadence.adaptateurs.reprise import reprise_annoncee
from cadence.bac_a_sable.runner import ResultatExecution
from cadence.catalogue.sources import ListeInvalide, ModeleDecouvert
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.masquage import couper

NOM = "vibe"

PROFIL = ProfilCli(
    nom=NOM,
    domaine="api.mistral.ai",
    variable="MISTRAL_API_KEY",
    commande=("cadence-passe-vibe",),
)

ISSUE_FINIE = "finished"
ISSUES_LIMITE = frozenset(
    {"turn_limit", "token_limit", "price_limit", "deadline", "terminated", "length", "refusal"}
)
"""Issues de code 3 : l'agent s'est arrêté sans finir (`RunOutcome`, Vibe 3.2.3)."""
ISSUE_INFRASTRUCTURE = "infrastructure_failure"
"""Code 2 : l'API du modèle (après les relances de Vibe) ou l'exécution a échoué."""

MOTIF_QUOTA = re.compile(
    r"\b429\b|rate.?limit|quota|usage limit|limit (?:exceeded|reached)|capacity exceeded"
    r"|insufficient|billing|payment",
    re.IGNORECASE,
)
"""Messages d'erreur d'API qui désignent un quota ou une limite de débit. Le texte exact de
l'erreur de Mistral quand l'allocation Vibe est épuisée n'est pas documenté : `non vérifié`
(jalon H03)."""

CODE_FORFAIT = "model_billing_denied"
"""Code d'erreur de l'export quand l'API refuse par 402 : allocation Vibe épuisée (code 2304,
« Vibe budget exhausted. », documentation « Error glossary ») ou limite de dépense atteinte
(2309 à 2313). Forme de l'export constatée avec Vibe 3.2.3 face à ces réponses."""

CODE_CLE_REFUSEE = "invalid_api_key"
"""Code d'erreur de l'export quand l'API refuse la clé par 401 (constaté, Vibe 3.2.3)."""

CODE_LIMITE = "rate_limit"
"""Code d'erreur de l'export quand l'API refuse par 429 (constaté, Vibe 3.2.3)."""

LONGUEUR_MESSAGE_MAX = 300


def _objet(octets: bytes | None) -> Any:
    if octets is None:
        return None
    try:
        return json.loads(octets)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def _dict(valeur: Any) -> Mapping[str, Any]:
    return valeur if isinstance(valeur, Mapping) else {}


def quota_vibe(export: Mapping[str, Any], instant: datetime | None = None) -> QuotaEpuise | None:
    """Quota épuisé d'après `export.json`, ou `None`.

    - refus de facturation (`model_billing_denied`) : allocation épuisée ou limite de dépense
      atteinte ; reprise lue dans le message quand il la donne ;
    - `infrastructure_failure` dont l'erreur parle de quota ou de limite de débit (constaté
      avec Vibe 3.2.3 face à des réponses 429 : après environ 4 min 30 de relances, code
      `rate_limit`, message « API error occurred: Status 429. Body: … ») ;
    - `deadline` sans aucun jeton consommé alors qu'un appel de modèle a été tenté : constaté
      avec Vibe 3.2.3 face à des réponses 429, que Vibe relance jusqu'à sa limite de temps
      sans rien écrire de l'erreur dans l'export.
    """
    issue = export.get("outcome")
    erreur = _dict(export.get("error"))
    texte = " ".join(str(erreur.get(c) or "") for c in ("code", "message")).strip()
    if erreur.get("code") == CODE_FORFAIT:
        lue = reprise_annoncee(texte, instant) if instant is not None else None
        return QuotaEpuise(couper(texte, LONGUEUR_MESSAGE_MAX), lue, forfait=True)
    if issue == ISSUE_INFRASTRUCTURE and (
        erreur.get("code") == CODE_LIMITE or MOTIF_QUOTA.search(texte)
    ):
        return QuotaEpuise(couper(texte, LONGUEUR_MESSAGE_MAX))
    usage = _dict(export.get("usage"))
    if issue == "deadline" and usage.get("total_tokens") == 0 and (export.get("steps") or 0) > 0:
        return QuotaEpuise(
            "aucune réponse du modèle avant la limite de temps (refus répétés de l'API : "
            "quota ou limite de débit)"
        )
    return None


def consommation_vibe(export: Mapping[str, Any]) -> tuple[Decimal | None, str | None]:
    """Consommation publiée par Vibe : coût indicatif, à défaut jetons, à défaut rien.

    `cost_usd` vaut 0,0 quand Vibe ne connaît pas le prix du modèle (défaut des champs
    `input_price` et `output_price`, que le catalogue de l'API ne renseigne pas ; code de la
    3.2.3) : un coût nul n'est donc pas une mesure (défaut D-P5-2 du pilote réel). Les jetons
    comptent l'entrée, cache compris, et la sortie, appels de modèle réels à l'appui.
    """
    cout = decimal_ou_none(export.get("cost_usd"))
    if cout is not None and cout > 0:
        return cout, UNITE_COUT_CLI
    jetons = decimal_ou_none(_dict(export.get("usage")).get("total_tokens"))
    if jetons is not None and (jetons > 0 or export.get("steps") == 0):
        return jetons, UNITE_JETONS
    return None, None


def textes_assistant(sortie: Any) -> tuple[str, ...]:
    """Textes de l'assistant, du plus récent au plus ancien.

    Le point d'entrée réduit la sortie `--output json` à une liste de textes ; on accepte
    aussi la liste complète des messages (`role`, `content` : parties `{type, text}`).
    """
    if not isinstance(sortie, list):
        return ()
    textes: list[str] = []
    for element in sortie:
        if isinstance(element, str):
            textes.append(element)
        elif isinstance(element, Mapping) and element.get("role") == "assistant":
            contenu = element.get("content")
            if isinstance(contenu, str):
                textes.append(contenu)
            elif isinstance(contenu, list):
                textes.append(
                    "".join(
                        str(p.get("text", ""))
                        for p in contenu
                        if isinstance(p, Mapping) and p.get("type") == "text"
                    )
                )
    return tuple(t for t in reversed(textes) if t)


def lire_vibe(marqueurs: Marqueurs, instant: datetime | None = None) -> SortieCli:
    """Lit `export.json` et la sortie de Vibe (code pur)."""
    export = _objet(marqueurs.export)
    textes = textes_assistant(_objet(marqueurs.sortie))
    if not isinstance(export, Mapping):
        return SortieCli(textes=textes, echec="export.json absent ou illisible")
    issue = str(export.get("outcome"))
    usage = _dict(export.get("usage"))
    bilan = (
        f"issue {issue}, {export.get('steps')} appels de modèle, {usage.get('total_tokens')} jetons"
    )
    echec: str | None = None
    if issue != ISSUE_FINIE:
        erreur = _dict(export.get("error"))
        detail = couper(str(erreur.get("message") or ""), LONGUEUR_MESSAGE_MAX)
        nature = (
            "arrêt sur une limite"
            if issue in ISSUES_LIMITE
            else "échec de l'API ou de l'exécution"
            if issue == ISSUE_INFRASTRUCTURE
            else "lancement refusé"
        )
        echec = f"{nature} ({issue})" + (f" : {detail}" if detail else "")
    quantite, unite = consommation_vibe(export)
    return SortieCli(
        textes=textes,
        bilan=bilan,
        echec=echec,
        quota=quota_vibe(export, instant),
        quantite=quantite,
        unite=unite,
        cle_refusee=_dict(export.get("error")).get("code") == CODE_CLE_REFUSEE,
    )


def modeles_vibe(octets: bytes) -> tuple[ModeleDecouvert, ...]:
    """Choix proposés par `vibe-acp` (`value`, `name`), complétés par le catalogue de
    l'abonnement. Un modèle que le forfait ne donne pas est au catalogue, pas dans les choix."""
    try:
        annonce = json.loads(octets)
        choix = [(o["value"], o.get("name")) for o in annonce["options"]]
        details = {m["id"]: m for m in annonce.get("catalogue") or []}
    except (ValueError, KeyError, TypeError, AttributeError) as erreur:
        raise ListeInvalide("annonce de Vibe illisible") from erreur
    modeles = []
    for valeur, nom in sorted(dict(choix).items()):
        fiche = _dict(details.get(valeur))
        contexte = fiche.get("max_context_length")
        modeles.append(
            ModeleDecouvert(
                "mistral",
                valeur,
                contexte if isinstance(contexte, int) and contexte > 0 else None,
                _dict(fiche.get("capabilities")).get("function_calling") is not False,
                nom=nom if isinstance(nom, str) else None,
                alias=tuple(sorted(set(fiche.get("aliases") or ()) - {valeur})),
            )
        )
    return tuple(modeles)


class AdaptateurVibe(AdaptateurCliAbonnement):
    """Mistral Vibe CLI avec la clé de type Vibe du porteur (allocation Vibe du forfait)."""

    nom = NOM
    profil = PROFIL
    capacites = Capacites(
        roles=frozenset(
            {
                TypePasse.DEVELOPPEMENT,
                TypePasse.CORRECTION,
                TypePasse.RECETTE,
                TypePasse.RECETTE_FINALE,
            }
        ),
        langages=frozenset({"python", "javascript", "typescript"}),
        execution_locale=True,
        mesure_cout=False,
    )

    def variables_cli(self, ordre: OrdreDePasse | None) -> Mapping[str, str]:
        # `VIBE_<CLÉ>` remplace une clé de premier niveau de la configuration (documenté).
        return {"VIBE_ENABLE_TELEMETRY": "false"}

    def lire(self, marqueurs: Marqueurs, execution: ResultatExecution) -> SortieCli:
        return lire_vibe(marqueurs, execution.fin or datetime.now(UTC))

    def lire_annonce(self, octets: bytes) -> tuple[ModeleDecouvert, ...]:
        return modeles_vibe(octets)
