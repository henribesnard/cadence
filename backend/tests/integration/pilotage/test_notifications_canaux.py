"""Notifications multi-canaux (session 25, `spec` § 2.8) contre une vraie base.

Les canaux respectent le choix **par catégorie** du porteur : courriel, mobile (ntfy),
Slack ou Teams (webhook), issue GitHub. Les canaux Apprise sont remplacés par des canaux
en mémoire (leur envoi réel est couvert par `unitaires/test_canaux_apprise.py`).
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.pilotage import NotifieurMemoire, SessionJouet, creer_projet
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.github.faux_depot import FauxDepot, depots_simules
from cadence.notifications.canaux import Canal, EnvoiEchoue, Message
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import AbonnementNotif, Evenement
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel
from cadence.pilotage.types import EntreeEscalade, NotificationEscalade

C = CategorieEscalade
SECRET = "ghp_" + "A" * 36


@dataclass
class CanalMemoire:
    actif: bool = True
    echoue: bool = False
    messages: list[Message] = field(default_factory=list)

    async def envoyer(self, message: Message) -> None:
        if self.echoue:
            raise EnvoiEchoue("refus du service")
        self.messages.append(message)


@dataclass
class Banc:
    fabrique: async_sessionmaker[AsyncSession]
    projet_id: uuid.UUID
    organisation: uuid.UUID
    notifieur: NotifieurMemoire = field(default_factory=NotifieurMemoire)
    webhook: CanalMemoire = field(default_factory=CanalMemoire)
    mobile: CanalMemoire = field(default_factory=CanalMemoire)
    depot: FauxDepot = field(default_factory=FauxDepot)

    def activites(self) -> ActivitesEscalade:
        canaux: dict[str, Canal] = {"WEBHOOK": self.webhook, "MOBILE": self.mobile}
        return ActivitesEscalade(
            self.fabrique,
            depots_simules(self.depot),
            self.notifieur,
            ParametresCourriel(
                "http://tableau.exemple.test",
                destinataire_defaut="porteur@exemple.test",
                secrets=(SECRET,),
            ),
            canaux=canaux,
        )

    async def abonner(self, *paires: tuple[str, str, str]) -> None:
        utilisateur = uuid7()
        async with self.fabrique() as bd, bd.begin():
            for categorie, canal, cible in paires:
                bd.add(
                    AbonnementNotif(
                        organisation_id=self.organisation,
                        utilisateur_id=utilisateur,
                        categorie=categorie,
                        canal=canal,
                        cible=cible,
                    )
                )

    def notification(
        self, categorie: CategorieEscalade, rang: int = 0, question: str = "Que faire ?"
    ) -> NotificationEscalade:
        maintenant = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
        return NotificationEscalade(
            evenement_id=uuid7(),
            escalade=EntreeEscalade(
                escalade_id=uuid7(),
                projet_id=self.projet_id,
                organisation_id=self.organisation,
                categorie=categorie,
                question=question,
                contexte="Contexte.",
                bloque="La session 01.",
                session_numero="01",
                session_nom="Socle",
            ),
            cree_le=maintenant,
            maintenant=maintenant,
            rang=rang,
        )

    async def evenements(self) -> list[Evenement]:
        async with self.fabrique() as bd:
            return list(
                await bd.scalars(
                    select(Evenement)
                    .where(
                        Evenement.projet_id == self.projet_id,
                        Evenement.type.like("notification.%"),
                    )
                    .order_by(Evenement.id)
                )
            )


@pytest.fixture
async def banc(fabrique: async_sessionmaker[AsyncSession]) -> Banc:
    projet_id, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    return Banc(fabrique, projet_id, organisation)


async def test_chaque_categorie_part_sur_ses_canaux(banc: Banc) -> None:
    await banc.abonner(
        ("SECURITE", "WEBHOOK", ""),
        ("SECURITE", "MOBILE", ""),
        ("BUDGET", "COURRIEL", "tresorerie@exemple.test"),
        ("DECISION_PRODUIT", "ISSUE_GITHUB", ""),
    )
    activites = banc.activites()

    assert await activites.notifier_escalade(banc.notification(C.SECURITE))
    assert len(banc.webhook.messages) == 1
    assert len(banc.mobile.messages) == 1
    assert banc.webhook.messages[0].urgent
    assert "http://tableau.exemple.test/escalades/" in banc.webhook.messages[0].corps
    assert banc.notifieur.courriels == []  # le porteur n'a pas choisi le courriel
    assert banc.depot.issues == []

    assert await activites.notifier_escalade(banc.notification(C.BUDGET))
    assert [c.destinataires for c in banc.notifieur.courriels] == [("tresorerie@exemple.test",)]
    assert len(banc.webhook.messages) == 1  # Budget n'est pas abonné au webhook

    assert await activites.notifier_escalade(banc.notification(C.DECISION_PRODUIT))
    assert len(banc.depot.issues) == 1
    assert banc.depot.issues[0][1] is not None
    assert len(banc.notifieur.courriels) == 1
    # Une relance n'ouvre pas une seconde issue.
    assert not await activites.notifier_escalade(banc.notification(C.DECISION_PRODUIT, rang=1))
    assert len(banc.depot.issues) == 1

    par_canal = sorted((e.type, e.donnees["canal"]) for e in await banc.evenements())
    assert par_canal == sorted(
        [
            ("notification.envoyee", "MOBILE"),
            ("notification.envoyee", "WEBHOOK"),
            ("notification.envoyee", "COURRIEL"),
            ("notification.envoyee", "ISSUE_GITHUB"),
            ("notification.non_envoyee", "ISSUE_GITHUB"),
        ]
    )


async def test_sans_abonnement_le_courriel_part_au_porteur(banc: Banc) -> None:
    await banc.abonner(("SECURITE", "WEBHOOK", ""))  # une autre catégorie
    assert await banc.activites().notifier_escalade(banc.notification(C.CHOIX_TECHNIQUE))
    assert [c.destinataires for c in banc.notifieur.courriels] == [("porteur@exemple.test",)]
    assert banc.webhook.messages == []


async def test_un_canal_en_echec_est_consigne_sans_bloquer_les_autres(banc: Banc) -> None:
    await banc.abonner(("SECURITE", "WEBHOOK", ""), ("SECURITE", "COURRIEL", "a@exemple.test"))
    banc.webhook.echoue = True
    assert await banc.activites().notifier_escalade(banc.notification(C.SECURITE))
    assert len(banc.notifieur.courriels) == 1
    types = {(e.type, e.donnees["canal"]) for e in await banc.evenements()}
    assert types == {("notification.echouee", "WEBHOOK"), ("notification.envoyee", "COURRIEL")}


async def test_un_canal_non_configure_est_signale(banc: Banc) -> None:
    await banc.abonner(("SECURITE", "MOBILE", ""))
    banc.mobile.actif = False
    assert not await banc.activites().notifier_escalade(banc.notification(C.SECURITE))
    [evenement] = await banc.evenements()
    assert evenement.type == "notification.non_envoyee"
    assert "CADENCE_NOTIF_MOBILE_URL" in evenement.donnees["motif"]


async def test_une_activite_relancee_ne_renvoie_pas_les_canaux_deja_servis(banc: Banc) -> None:
    await banc.abonner(("SECURITE", "WEBHOOK", ""), ("SECURITE", "ISSUE_GITHUB", ""))
    notification = banc.notification(C.SECURITE)
    activites = banc.activites()
    await activites.notifier_escalade(notification)
    await activites.notifier_escalade(notification)  # rejeu par Temporal
    assert len(banc.webhook.messages) == 1
    assert len(banc.depot.issues) == 1
    assert len(await banc.evenements()) == 2


async def test_aucun_canal_ne_recoit_de_secret(banc: Banc) -> None:
    await banc.abonner(
        ("SECURITE", "WEBHOOK", ""), ("SECURITE", "MOBILE", ""), ("SECURITE", "ISSUE_GITHUB", "")
    )
    question = f"Le jeton {SECRET} a fuité, que faire ?"
    await banc.activites().notifier_escalade(banc.notification(C.SECURITE, question=question))
    textes = [m.titre + m.corps for m in banc.webhook.messages + banc.mobile.messages]
    textes += [titre + corps for _, _, titre, corps in banc.depot.issues]
    assert len(textes) == 3
    assert all(SECRET not in t and "[valeur masquée]" in t for t in textes)


async def test_une_issue_deja_ouverte_avant_une_reprise_n_est_pas_dupliquee(banc: Banc) -> None:
    """D2 : le worker est tombé après la création de l'issue, avant l'écriture de son
    événement ; l'activité relancée retrouve l'issue au lieu d'en ouvrir une seconde."""
    await banc.abonner(("SECURITE", "ISSUE_GITHUB", ""))
    notification = banc.notification(C.SECURITE)
    deja = await depots_simules(banc.depot)("exemple/projet-jouet").ouvrir_issue_escalade(
        banc.projet_id, notification.escalade.escalade_id, "Question", "Corps"
    )
    assert await banc.activites().notifier_escalade(notification)
    assert len(banc.depot.issues) == 1
    [evenement] = await banc.evenements()
    assert evenement.donnees["issue"] == deja
