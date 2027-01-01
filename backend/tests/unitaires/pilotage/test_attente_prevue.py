"""La raison d'une attente nomme aussi les modèles écartés par une règle (RP-24)."""

from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.selection import MEME_MODELE, MotifEcart
from cadence.pilotage.activites_budget import _autres_ecarts
from cadence.pilotage.types import AttenteAcces, AttentePrevue, ChoixModele, EcartModele

ATTENTE = AttenteAcces("claude", "quota", "Limite atteinte : quota.")


def _ecart(modele: str, motif: MotifEcart) -> EcartModele:
    return EcartModele(modele, motif.value, "")


def test_modele_different_et_modele_exclu() -> None:
    choix = ChoixModele(
        "claude-opus",
        ecartes=(
            _ecart("devstral", MotifEcart.A_DEVELOPPE),
            _ecart("mistral-large", MotifEcart.EXCLU),
            _ecart("autre", MotifEcart.PLUS_CHER),
        ),
        attente=ATTENTE,
    )
    raison = AttentePrevue(TypePasse.RECETTE, ATTENTE, _autres_ecarts(choix)).raison
    assert raison == (
        "Un modèle ne peut pas vérifier son propre travail : devstral a développé cette session. "
        "Exclu par vous dans Réglages : mistral-large. Limite atteinte : quota."
    )


def test_limite_seule() -> None:
    sans = _autres_ecarts(ChoixModele("claude-opus", attente=ATTENTE))
    assert AttentePrevue(TypePasse.DEVELOPPEMENT, ATTENTE, sans).raison == ATTENTE.texte


def test_autre_nom_du_meme_modele() -> None:
    autre = EcartModele("fort-1", MotifEcart.A_DEVELOPPE.value, f"{MEME_MODELE} « fort »")
    choix = ChoixModele(
        "claude-opus", ecartes=(_ecart("fort", MotifEcart.A_DEVELOPPE), autre), attente=ATTENTE
    )
    assert _autres_ecarts(choix) == (
        "Un modèle ne peut pas vérifier son propre travail : fort, fort-1 ont développé cette "
        "session, sous ce nom ou un autre nom du même modèle."
    )
