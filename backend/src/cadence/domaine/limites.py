"""Relever une limite en répondant à son escalade Budget (RP-23, ADR 0026).

Code pur : ce que le porteur peut relever, à partir de quelle valeur la limite cesse d'arrêter les
lancements, la valeur proposée et les refus. La valeur est toujours saisie dans son propre champ :
un commentaire libre n'est jamais lu comme un montant.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from cadence.domaine.budgets import (
    CENT,
    POURCENT,
    Enveloppe,
    Perimetre,
    PlafondsProjet,
    montant_fr,
)
from cadence.domaine.escalades import LETTRES
from cadence.domaine.fenetres import Fenetre

OPTION_RELEVER = "Relever la limite"
OPTION_RELEVER_SEUIL = "Relever le seuil d'arrêt"
"""Débuts des options qui demandent une nouvelle valeur. Celles des escalades ouvertes avant le
lot 2 disaient « … dans Réglages » : elles commencent pareil et se répondent de la même façon."""

FACTEUR_PROPOSE = Decimal("1.5")
FACTEUR_MAX = 100
"""Au-delà, c'est sans doute une faute de frappe : à confirmer dans Réglages."""

MESSAGE_SANS_MONTANT = (
    "Cette option demande la nouvelle limite : saisissez-la à l'écran de cette escalade, dans "
    "Cadence. Un commentaire n'est jamais lu comme un montant."
)
MESSAGE_MONTANT_AILLEURS = (
    "Une nouvelle limite n'accompagne que l'option « Relever… » : choisissez-la, ou retirez le "
    "montant."
)
MESSAGE_LIMITE_RETIREE = (
    "Cette limite n'existe plus dans Réglages : il n'y a rien à relever. Choisissez une autre "
    "option."
)


class RelevementRefuse(ValueError):
    """La nouvelle limite ne convient pas ; le message, en français, dit pourquoi."""


@dataclass(frozen=True)
class Relevement:
    """Nouvelle valeur d'une limite, choisie et confirmée par le porteur."""

    perimetre: Perimetre
    avant: Decimal
    apres: Decimal
    unite: str
    acces_id: str | None = None
    """Identifiant opaque pour le domaine."""
    acces: str | None = None
    seuil: bool = False
    """Vrai : c'est le seuil d'arrêt d'un forfait qui change, en pourcentage."""
    fenetre: Fenetre | None = None
    nb: int = 1
    modele: str | None = None

    @property
    def phrase(self) -> str:
        """Ce que consigne la décision, à la suite de l'option choisie."""
        quoi = "nouveau seuil d'arrêt" if self.seuil else "nouvelle limite"
        return (
            f"{quoi} : {montant_fr(self.apres, self.unite)} "
            f"(au lieu de {montant_fr(self.avant, self.unite)})"
        )


@dataclass(frozen=True)
class LimiteARelever:
    """La limite d'une escalade Budget, telle qu'elle est en base au moment de répondre."""

    option: str
    """Lettre de l'option « Relever… »."""
    libelle: str
    actuelle: Decimal
    consomme: Decimal
    minimum: Decimal
    """La nouvelle valeur doit le dépasser pour que les lancements reprennent."""
    proposee: Decimal | None
    """`None` : rien à proposer, `empechement` dit pourquoi."""
    unite: str
    seuil: bool
    empechement: str | None = None

    @property
    def maximum(self) -> Decimal:
        """Plus haute valeur acceptée ici ; l'écran l'annonce pendant la saisie (RL-18)."""
        return CENT if self.seuil else max(self.minimum, Decimal(1)) * FACTEUR_MAX


def lettre_relever(options: Sequence[str]) -> str | None:
    """Lettre de l'option qui demande une nouvelle valeur, s'il y en a une."""
    for lettre, option in zip(LETTRES, options, strict=False):
        if option.startswith((OPTION_RELEVER, OPTION_RELEVER_SEUIL)):
            return lettre
    return None


def arrondi_superieur(valeur: Decimal) -> Decimal:
    """Deux chiffres significatifs, au centième au plus fin : 39,06 → 40 ; 50,3 M → 51 M."""
    if valeur <= 0:
        return Decimal(0)
    pas = Decimal(1).scaleb(max(valeur.adjusted() - 1, -2))
    return (valeur / pas).to_integral_value(rounding=ROUND_CEILING) * pas


def limite_a_relever(
    option: str, enveloppe: Enveloppe, plafonds: PlafondsProjet, besoin: Decimal = Decimal(0)
) -> LimiteARelever:
    """`besoin` : coût estimé de la passe que la marge restante ne couvre pas."""
    seuil = enveloppe.unite == POURCENT
    necessaire = enveloppe.consomme + besoin
    empechement = None
    if seuil:
        actuelle = enveloppe.arret
        minimum = max(actuelle, necessaire)
        proposee: Decimal | None = min(CENT, ((minimum + CENT) / 2).to_integral_value())
        if minimum >= CENT:
            proposee = None
            empechement = (
                "Le forfait lui-même est épuisé : relever le seuil d'arrêt ne libérerait rien. "
                "Attendez sa reprise."
            )
    else:
        actuelle = enveloppe.limite
        minimum = max(actuelle, necessaire * CENT / enveloppe.arret)
        proposee = arrondi_superieur(minimum * FACTEUR_PROPOSE) or Decimal(1)
        plafond = plafonds.total_eur
        if enveloppe.perimetre is Perimetre.PROJET_MENSUEL and plafond is not None:
            proposee = min(proposee, plafond)
            if plafond <= minimum:
                proposee = None
                empechement = (
                    "Le budget mensuel ne peut pas dépasser le budget total du projet "
                    f"({montant_fr(plafond)}) : relevez d'abord le budget total dans Réglages."
                )
    return LimiteARelever(
        option=option,
        libelle=enveloppe.libelle,
        actuelle=actuelle,
        consomme=enveloppe.consomme,
        minimum=minimum,
        proposee=proposee,
        unite=enveloppe.unite,
        seuil=seuil,
        empechement=empechement,
    )


def controler_montant(limite: LimiteARelever, montant: Decimal, vue: Decimal | None) -> None:
    """Refuse ce qui ne ferait pas reprendre les lancements, ou qui n'est plus ce que le porteur
    avait sous les yeux. `vue` : la limite affichée quand il a saisi son montant."""
    unite = limite.unite
    quoi = "Le seuil d'arrêt" if limite.seuil else "La limite"
    if vue is not None and vue != limite.actuelle:
        raise RelevementRefuse(
            f"{quoi} a changé entre-temps : {montant_fr(limite.actuelle, unite)} maintenant, au "
            f"lieu de {montant_fr(vue, unite)}. Vérifiez, puis renvoyez votre réponse."
        )
    if limite.empechement is not None:
        raise RelevementRefuse(limite.empechement)
    if montant <= limite.actuelle:
        raise RelevementRefuse(
            f"{montant_fr(montant, unite)} ne relève rien : {quoi.lower()} est déjà de "
            f"{montant_fr(limite.actuelle, unite)}. Pour l'abaisser, passez par Réglages."
        )
    if montant <= limite.minimum:
        raise RelevementRefuse(
            f"{montant_fr(montant, unite)} ne suffit pas : {montant_fr(limite.consomme, unite)} "
            "sont déjà consommés, les lancements resteraient arrêtés. Il faut plus de "
            f"{montant_fr(limite.minimum, unite)}."
        )
    if limite.seuil and montant > limite.maximum:
        raise RelevementRefuse("Un seuil d'arrêt ne dépasse pas 100 %.")
    if montant > limite.maximum:
        raise RelevementRefuse(
            f"{montant_fr(montant, unite)}, c'est plus de {FACTEUR_MAX} fois la limite actuelle : "
            "vérifiez le montant. Si vous le voulez vraiment, saisissez-le dans Réglages."
        )


__all__ = [
    "LimiteARelever",
    "Relevement",
    "RelevementRefuse",
    "controler_montant",
    "lettre_relever",
    "limite_a_relever",
]
