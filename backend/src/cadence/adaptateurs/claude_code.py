"""Adaptateur `claude_code` : Claude Code CLI officielle, accès par abonnement (§ 3.5, S-20).

Une passe est un conteneur du bac à sable qui exécute l'image `infra/images/passe-claude-code`
(paquet npm `@anthropic-ai/claude-code` 2.1.346, non modifié). Le point d'entrée lance :

    claude -p --output-format json --permission-mode bypassPermissions
           [--max-turns <n>] [--model <modèle>] < <ordre>

(options vérifiées dans la documentation officielle, « Run Claude Code programmatically »
et « CLI reference », et par `claude --help` de la version épinglée :
`docs/adr/0017-cli-abonnement.md`).

- **Authentification** : jeton d'un an créé par `claude setup-token` (abonnement du porteur),
  lu dans `CLAUDE_CODE_OAUTH_TOKEN`, qui reçoit une valeur factice ; le proxy pose
  `Authorization: Bearer <jeton>` vers `api.anthropic.com` seulement (en-tête constaté par
  essai avec la version épinglée). `ANTHROPIC_API_KEY` n'est jamais posée : elle passerait
  avant le jeton en mode `-p` (documentation, « Authentication precedence »).
- **Sortie** : un objet JSON `type: "result"` (`is_error`, `result`, `num_turns`,
  `total_cost_usd`, `api_error_status`, `terminal_reason`), recopié en base64.
- **Quota** : consommation rapportée `total_cost_usd` (indicatif, unité `usd_cli`) ; épuisement
  d'après le message de limite de l'abonnement (voir `quota_claude`).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from cadence.adaptateurs.cli_abonnement import (
    UNITE_COUT_CLI,
    AdaptateurCliAbonnement,
    Marqueurs,
    ProfilCli,
    SortieCli,
    decimal_ou_none,
)
from cadence.adaptateurs.interface import Capacites, OrdreDePasse, QuotaEpuise
from cadence.bac_a_sable.runner import ResultatExecution
from cadence.domaine.etats.modele import TypePasse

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


def quota_claude(resultat: Mapping[str, Any]) -> QuotaEpuise | None:
    """Quota de l'abonnement épuisé d'après l'objet `result`, ou `None`."""
    if not resultat.get("is_error"):
        return None
    texte = str(resultat.get("result") or "").strip()
    if any(texte.startswith(p) for p in PREFIXES_LIMITE):
        return QuotaEpuise(texte[:LONGUEUR_MESSAGE_MAX])
    if resultat.get("api_error_status") == 429 and PAS_LE_QUOTA not in texte:
        return QuotaEpuise(texte[:LONGUEUR_MESSAGE_MAX] or "erreur 429 de l'API")
    return None


def lire_claude(marqueurs: Marqueurs) -> SortieCli:
    """Lit l'objet `result` de `claude -p --output-format json` (code pur)."""
    try:
        resultat = json.loads(marqueurs.sortie) if marqueurs.sortie is not None else None
    except (json.JSONDecodeError, UnicodeDecodeError):
        resultat = None
    if not isinstance(resultat, Mapping) or resultat.get("type") != "result":
        return SortieCli(echec="sortie JSON de Claude Code absente ou illisible")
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
            f" : {detail[:LONGUEUR_MESSAGE_MAX]}" if detail else ""
        )
    cout = decimal_ou_none(resultat.get("total_cost_usd"))
    return SortieCli(
        textes=(texte,) if texte and echec is None else (),
        bilan=bilan,
        echec=echec,
        quota=quota_claude(resultat),
        quantite=cout,
        unite=UNITE_COUT_CLI if cout is not None else None,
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

    def variables_cli(self, ordre: OrdreDePasse) -> Mapping[str, str]:
        # Documentées (« Environment variables ») : aucune mise à jour, télémétrie ni
        # rapport d'erreur depuis le conteneur.
        return {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"}

    def lire(self, marqueurs: Marqueurs, execution: ResultatExecution) -> SortieCli:
        return lire_claude(marqueurs)
