"""Alertes Sécurité d'une session et réponses du porteur (`spec` § 2.6, 3.7, ADR 0013 § 8).

Code pur, sans entrée-sortie. `RegistreAlertes` répond à trois questions :

- quelles alertes les contrôles suivants doivent-ils **écarter** (« Faux positif vérifié ») ;
- quelles alertes écartées ne le sont **plus**, parce que le porteur a répondu autrement ;
- quelles alertes attendent encore une **réponse**, ce qui interdit la fusion.

Une session peut avoir plusieurs escalades Sécurité ouvertes, répondues dans n'importe quel
ordre. Règles, de la plus forte à la plus faible :

1. une alerte confirmée (« Secret réel », « Dépendance vulnérable ») le reste pour la session,
   quel que soit l'ordre des réponses ;
2. sinon, la dernière réponse qui la nomme compte : « Faux positif vérifié » l'écarte, toute
   autre réponse annule cet écart ;
3. une réponse ne vaut que pour les alertes nommées par son escalade.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from dataclasses import dataclass, field

from cadence.domaine.escalades import option_retenue

OPTION_SECRET_REEL = "Secret réel"  # noqa: S105 (libellé d'option, pas un secret)
OPTION_DEPENDANCE = "Dépendance vulnérable"
OPTION_FAUX_POSITIF = "Faux positif vérifié"
"""Débuts des options de l'escalade Sécurité d'un contrôle après passe."""

SEPARATEUR = ":"
"""Une empreinte est « ce qui est signalé » puis, après ce séparateur, « où »."""

SUFFIXE_NON_NOMMEES = "autre(s) alerte(s) non nommée(s)"
"""Fin du libellé qui tient lieu des alertes en trop : la liste montrée est limitée."""

ALERTE_NON_DETAILLEE = "alerte de sécurité d'un contrôle après passe"


@dataclass(frozen=True)
class Alerte:
    """Un secret ou une vulnérabilité, tel que le porteur le lit ; jamais de valeur."""

    empreinte: str
    """Identité de l'alerte ; vide : elle ne peut pas être écartée."""
    libelle: str
    secret: bool = True
    """Secret (sinon dépendance vulnérable)."""

    @property
    def objet(self) -> str:
        """Ce qui est signalé (la valeur d'un secret), où que ce soit et quelle que soit la
        ligne : confirmer un secret vaut pour toutes ses copies."""
        return self.empreinte.partition(SEPARATEUR)[0]


@dataclass
class RegistreAlertes[Cle: Hashable]:
    """Alertes soumises au porteur pendant une session, et ce qu'il en a dit.

    `Cle` : identifiant d'escalade, opaque pour le domaine.
    """

    _soumises: dict[Cle, tuple[Alerte, ...]] = field(default_factory=dict)
    _sans_reponse: list[Cle] = field(default_factory=list)
    _repondues: set[str] = field(default_factory=set)
    _ecartees: dict[str, Alerte] = field(default_factory=dict)
    _confirmees: set[str] = field(default_factory=set)
    secret_reel_inconnu: bool = False
    """« Secret réel » répondu à une alerte sans empreinte : on ne sait pas lequel. Dans le
    doute, plus aucun secret ne s'écarte dans cette session."""
    parmi_les_non_nommees: bool = False
    """Ce doute vient d'une escalade aux alertes trop nombreuses pour être toutes nommées, et
    non d'une alerte antérieure aux empreintes."""

    def soumettre(self, escalade_id: Cle, alertes: Iterable[Alerte]) -> None:
        """Une escalade Sécurité s'ouvre et nomme ces alertes."""
        nommees = tuple(alertes) or (Alerte("", ALERTE_NON_DETAILLEE),)
        self._soumises[escalade_id] = nommees
        self._sans_reponse.append(escalade_id)

    def repondre(self, escalade_id: Cle, decision: str) -> bool:
        """Applique la réponse ; faux si l'escalade n'est pas une alerte en attente."""
        if escalade_id not in self._sans_reponse:
            return False
        self._sans_reponse.remove(escalade_id)
        reel = option_retenue(decision, OPTION_SECRET_REEL)
        dependance = option_retenue(decision, OPTION_DEPENDANCE)
        faux_positif = option_retenue(decision, OPTION_FAUX_POSITIF)
        for alerte in self._soumises[escalade_id]:
            if not alerte.empreinte:
                self.secret_reel_inconnu |= reel
                if reel and alerte.libelle.endswith(SUFFIXE_NON_NOMMEES):
                    self.parmi_les_non_nommees = True
                continue
            self._repondues.add(alerte.empreinte)
            if (reel and alerte.secret) or (dependance and not alerte.secret):
                self._confirmees.add(alerte.objet)
            if faux_positif:
                self._ecartees.setdefault(alerte.empreinte, alerte)
            else:
                self._ecartees = {
                    e: a for e, a in self._ecartees.items() if a.objet != alerte.objet
                }
        return True

    def est_confirmee(self, alerte: Alerte) -> bool:
        """Déclarée réelle, ou peut-être : elle ne s'écarte pas."""
        if alerte.secret and self.secret_reel_inconnu:
            return True
        return bool(alerte.empreinte) and alerte.objet in self._confirmees

    @property
    def ecartees(self) -> tuple[str, ...]:
        """Empreintes que les contrôles suivants ne soulèvent plus."""
        return tuple(e for e, a in self._ecartees.items() if not self.est_confirmee(a))

    def retablies(self, ecartees_par_le_controle: Iterable[Alerte]) -> tuple[Alerte, ...]:
        """Alertes tues par le dernier contrôle, que le porteur n'écarte plus depuis."""
        actuelles = self.ecartees
        return tuple(a for a in ecartees_par_le_controle if a.empreinte not in actuelles)

    def _attend(self, alerte: Alerte) -> bool:
        """Une réponse donnée ailleurs à la même alerte vaut réponse."""
        return not alerte.empreinte or alerte.empreinte not in self._repondues

    @property
    def sans_reponse(self) -> tuple[str, ...]:
        """Libellés des alertes auxquelles le porteur n'a jamais répondu, sans doublon."""
        return tuple(
            dict.fromkeys(
                a.libelle for i in self._sans_reponse for a in self._soumises[i] if self._attend(a)
            )
        )

    @property
    def escalades_en_attente(self) -> tuple[tuple[Cle, bool], ...]:
        """(escalade ouverte, elle porte au moins une alerte jamais répondue)."""
        return tuple(
            (i, any(self._attend(a) for a in self._soumises[i])) for i in self._sans_reponse
        )
