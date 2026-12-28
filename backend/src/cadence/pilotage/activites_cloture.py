"""Activités de la clôture d'un projet (session 29, ADR 0022).

Chacune est idempotente : identifiants fixés par `ClotureWorkflow`, valeurs absolues en base,
écritures du dépôt qui relisent ce qui existe. Le tag n'est créé que s'il n'existe pas ;
aucune opération ne le déplace ni ne le supprime.
"""

import dataclasses
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.exceptions import ApplicationError

from cadence.domaine.cloture import (
    ETATS_OUVERTS,
    FICHIERS_DE_VERSION,
    MOTIF_AUCUN_RETOUR,
    RETOURS_RETIRES,
    EtatCloture,
    NatureRetour,
    OrigineRetour,
    Retour,
    SessionLivree,
    completer_guide,
    ecart_de_version,
    fichier_retours,
    motif_non_ouvrable,
    proposer_tag,
    refus_de_validation,
    refus_du_nom,
    rendre_retours,
    retour_du_defaut,
    titre_court,
    version_declaree,
)
from cadence.domaine.depenses import LigneCout, consommation_fr, depense, texte_depense
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.domaine.plan import PlanInvalide, SessionPlan
from cadence.github.depot import Depot
from cadence.github.faits import EtatCI, TagRefuse
from cadence.github.journal import Verrou
from cadence.github.webhooks import MESSAGE_RETRAIT
from cadence.notifications.masquage import masquer
from cadence.persistance.depenses import LigneLue, lire_lignes
from cadence.persistance.fichiers_plan import lire_plan_fichiers
from cadence.persistance.modeles import (
    Cloture,
    Passe,
    Plan,
    Projet,
    Session,
    Specification,
)
from cadence.persistance.modeles import Retour as LigneRetour
from cadence.pilotage.activites import ActivitesPersistance, DonneeIntrouvable
from cadence.pilotage.commandes import arrete
from cadence.pilotage.regles import en_json
from cadence.pilotage.rendu_livraison import dossier_livraison, rendre_guide, rendre_rapport
from cadence.pilotage.types import (
    ACTEUR_ORCHESTRATEUR,
    ChangementCloture,
    ClotureOuverte,
    CommentaireLivraison,
    ConsigneRecetteFinale,
    DemandeTag,
    EcritureEvenement,
    EntreeCloture,
    EnvoiRetours,
    EtablissementRapport,
    RapportEtabli,
    RefCloture,
    RetoursEnvoyes,
)

ETATS_PROJET_CLOTURE = ("RECETTE_FINALE", "EN_VALIDATION")
"""États d'un projet que la clôture fait avancer une fois ouverte. `EXECUTION` n'en est pas :
un plan d'itération vient d'être approuvé, le projet est reparti."""

ETAT_PROJET = {
    EtatCloture.RECETTE_FINALE: "RECETTE_FINALE",
    EtatCloture.TAG_A_CHOISIR: "EN_VALIDATION",
    EtatCloture.EN_ESSAI: "EN_VALIDATION",
    EtatCloture.EN_ITERATION: "EN_VALIDATION",
    EtatCloture.CLOTUREE: "CLOTURE",
}

TYPES_DEVELOPPEMENT = (
    TypePasse.DEVELOPPEMENT.value,
    TypePasse.CORRECTION.value,
    TypePasse.MISE_A_JOUR.value,
)


def retour_du_domaine(ligne: LigneRetour) -> Retour:
    return Retour(
        NatureRetour(ligne.nature),
        ligne.titre,
        ligne.description,
        ligne.attendu,
        ligne.point,
        OrigineRetour(ligne.origine),
    )


def _marque_retours(numero: int) -> str:
    return f"<!-- cadence:retours-{numero:02d} -->"


def destination_retours(
    chemin_spec: str, numero: int, contenu: str
) -> tuple[str, Callable[[str | None], str]]:
    """Où écrire les retours : un fichier du dossier de la spécification ou, si elle tient en
    un seul fichier, une section à la fin de ce fichier (remplacée si elle y est déjà)."""
    if not chemin_spec.endswith(".md"):
        return f"{chemin_spec.strip('/')}/{fichier_retours(numero)}", lambda _avant: contenu
    marque = _marque_retours(numero)

    def completer(avant: str | None) -> str:
        debut = (avant or "").split(marque, 1)[0].rstrip()
        return f"{debut}\n\n{marque}\n{contenu}"

    return chemin_spec, completer


class ActivitesCloture:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        depots: Callable[[str], Depot],
        verrou: Verrou,
        secrets: Sequence[str] = (),
    ) -> None:
        self.fabrique = fabrique
        self.depots = depots
        self.verrou = verrou
        self.secrets = tuple(secrets)

    def _masquer(self, texte: str) -> str:
        return masquer(texte, self.secrets)

    # --- Lectures communes --------------------------------------------------------------

    @staticmethod
    async def _cloture(bd: AsyncSession, ref: RefCloture, verrou: bool = False) -> Cloture:
        requete = select(Cloture).where(
            Cloture.organisation_id == ref.organisation_id, Cloture.id == ref.cloture_id
        )
        cloture = await bd.scalar(requete.with_for_update() if verrou else requete)
        if cloture is None:
            raise DonneeIntrouvable(f"clôture {ref.cloture_id} introuvable")
        return cloture

    @staticmethod
    async def _brouillons(bd: AsyncSession, cloture: Cloture) -> list[LigneRetour]:
        return list(
            await bd.scalars(
                select(LigneRetour)
                .where(
                    LigneRetour.organisation_id == cloture.organisation_id,
                    LigneRetour.cloture_id == cloture.id,
                    LigneRetour.envoye_le.is_(None),
                )
                .order_by(LigneRetour.cree_le, LigneRetour.id)
            )
        )

    @staticmethod
    async def _evenement(
        bd: AsyncSession,
        ref: RefCloture,
        type_evenement: str,
        donnees: dict[str, Any],
        acteur: str = ACTEUR_ORCHESTRATEUR,
    ) -> None:
        await ActivitesPersistance._inserer_evenement(
            bd,
            EcritureEvenement(
                id=ref.evenement_id,
                projet_id=ref.projet_id,
                organisation_id=ref.organisation_id,
                type=type_evenement,
                acteur=acteur,
                horodatage=ref.horodatage,
                donnees=donnees,
            ),
            None,
        )

    async def _sessions_du_plan(self, depot: str, commit: str) -> dict[str, SessionPlan]:
        """Sessions lues au commit de la fusion du plan approuvé (à défaut, au commit livré) ;
        vide si le plan y est illisible : les critères manquent alors au rapport, qui le dit."""
        try:
            lu = lire_plan_fichiers(await self.depots(depot).lire_dossier(commit, "sessions"))
        except PlanInvalide:
            return {}
        return {s.numero: s for s in lu.sessions}

    @staticmethod
    async def _sessions(bd: AsyncSession, organisation_id: Any, projet_id: Any) -> list[Session]:
        return list(
            await bd.scalars(
                select(Session)
                .where(Session.organisation_id == organisation_id, Session.projet_id == projet_id)
                .order_by(Session.numero)
            )
        )

    @staticmethod
    def _livrees(
        sessions: Sequence[Session], plan: dict[str, SessionPlan]
    ) -> tuple[SessionLivree, ...]:
        return tuple(
            SessionLivree(
                s.numero,
                s.nom,
                tuple(c.texte for c in plan[s.numero].criteres) if s.numero in plan else (),
                plan[s.numero].chemin if s.numero in plan else None,
            )
            for s in sessions
            if s.etat == Etat.FUSIONNEE.value
        )

    # --- Ouverture ----------------------------------------------------------------------

    @activity.defn(name="ouvrir_cloture")
    async def ouvrir_cloture(self, ref: RefCloture) -> ClotureOuverte:
        """Ouvre la livraison sur la tête de `main`, fixée une fois pour toutes.

        Refuse (erreur non relançable) si le plan n'est pas entièrement exécuté.
        """
        tete = await self.depots(ref.depot).tete_main()
        org = ref.organisation_id
        async with self.fabrique() as bd, bd.begin():
            projet = await bd.scalar(
                select(Projet)
                .where(Projet.organisation_id == org, Projet.id == ref.projet_id)
                .with_for_update()
            )
            if projet is None:
                raise DonneeIntrouvable(f"projet {ref.projet_id} introuvable")
            sessions = await self._sessions(bd, org, projet.id)
            plan = await bd.scalar(
                select(Plan).where(
                    Plan.organisation_id == org,
                    Plan.projet_id == projet.id,
                    Plan.etat == "APPROUVE",
                )
            )
            motif = motif_non_ouvrable([Etat(s.etat) for s in sessions])
            if motif is not None or plan is None:
                raise ApplicationError(
                    motif or "Aucun plan approuvé pour ce projet.",
                    type="ClotureImpossible",
                    non_retryable=True,
                )
            cloture = await bd.scalar(
                select(Cloture).where(Cloture.organisation_id == org, Cloture.id == ref.cloture_id)
            )
            precedente = await bd.scalar(
                select(Cloture)
                .where(
                    Cloture.organisation_id == org,
                    Cloture.projet_id == projet.id,
                    Cloture.id != ref.cloture_id,
                )
                .order_by(Cloture.numero.desc())
                .limit(1)
            )
            if cloture is None:
                await self._fermer_ouvertes(bd, ref, plan.id)
                cloture = Cloture(
                    id=ref.cloture_id,
                    organisation_id=org,
                    projet_id=projet.id,
                    plan_id=plan.id,
                    numero=(precedente.numero if precedente else 0) + 1,
                    etat=EtatCloture.RECETTE_FINALE.value,
                    commit_sha=tete,
                )
                bd.add(cloture)
                projet.etat = ETAT_PROJET[EtatCloture.RECETTE_FINALE]
                await bd.flush()
                await self._reprendre_brouillons(bd, ref, precedente)
                if ref.demande is not None:  # sans effet si l'API l'a déjà écrite
                    await self._evenement(
                        bd,
                        replace(ref, evenement_id=ref.demande.evenement_id),
                        "humain.livraison.preparee",
                        {},
                        ref.demande.acteur,
                    )
                await self._evenement(
                    bd, ref, "cloture.ouverte", {"livraison": cloture.numero, "commit": tete}
                )
            specification = await bd.get(Specification, plan.specification_id or ref.cloture_id)
            developpeurs = await bd.scalars(
                select(Passe.modele)
                .join(Session, Session.id == Passe.session_id)
                .where(
                    Passe.organisation_id == org,
                    Session.projet_id == projet.id,
                    Passe.type.in_(TYPES_DEVELOPPEMENT),
                    Passe.modele.is_not(None),
                )
                .distinct()
            )
            traites = await self._retours_traites(bd, projet, cloture)
            numero, commit, plan_id = cloture.numero, cloture.commit_sha, plan.id
            sha_plan = plan.sha_fusion or commit
            noms = sorted(m for m in developpeurs if m)
        lues = await self._sessions_du_plan(ref.depot, sha_plan)
        return ClotureOuverte(
            numero=numero,
            plan_id=plan_id,
            commit=commit,
            consigne=ConsigneRecetteFinale(
                projet_nom=projet.nom,
                commit=commit,
                dossier_specification=specification.chemin if specification else "spec/",
                sessions=self._livrees(sessions, lues),
                retours=tuple(self._masquer(r.titre) for r in traites),
            ),
            developpeurs=tuple(noms),
            pause=arrete(projet),
            parallelisme_max=projet.parallelisme_max,
            recettes_max=projet.recettes_max,
            plafond_passe_eur=projet.plafond_passe_eur,
        )

    @staticmethod
    async def _fermer_ouvertes(bd: AsyncSession, ref: RefCloture, plan_id: Any) -> None:
        """Livraisons laissées ouvertes : `ITEREE` si un autre plan a été exécuté depuis,
        `REMPLACEE` si l'on repart du code actuel pour le même plan."""
        for ancienne in await bd.scalars(
            select(Cloture).where(
                Cloture.organisation_id == ref.organisation_id,
                Cloture.projet_id == ref.projet_id,
                Cloture.etat.in_([e.value for e in ETATS_OUVERTS]),
            )
        ):
            nouvel_etat = (
                EtatCloture.REMPLACEE if ancienne.plan_id == plan_id else EtatCloture.ITEREE
            )
            ancienne.etat = nouvel_etat.value
            ancienne.escalade_id = None
            ancienne.terminee_le = ref.horodatage

    @staticmethod
    async def _reprendre_brouillons(
        bd: AsyncSession, ref: RefCloture, precedente: Cloture | None
    ) -> None:
        """Repartir du code actuel n'efface pas ce que le porteur a écrit : ses retours pas
        encore envoyés passent à la nouvelle livraison (R4 de la recette S-29). Ceux de la
        vérification finale non : elle recommence. Le guide change, le point n'a plus de sens."""
        if precedente is None or precedente.etat != EtatCloture.REMPLACEE.value:
            return
        await bd.execute(
            update(LigneRetour)
            .where(
                LigneRetour.cloture_id == precedente.id,
                LigneRetour.origine == OrigineRetour.PORTEUR.value,
                LigneRetour.envoye_le.is_(None),
            )
            .values(cloture_id=ref.cloture_id, point=None)
        )

    @staticmethod
    async def _retours_traites(
        bd: AsyncSession, projet: Projet, cloture: Cloture
    ) -> list[LigneRetour]:
        """Retours que cette livraison devait traiter : ceux de l'itération dont elle sort."""
        precedente = await bd.scalar(
            select(Cloture)
            .where(
                Cloture.organisation_id == cloture.organisation_id,
                Cloture.projet_id == projet.id,
                Cloture.numero < cloture.numero,
                Cloture.etat.in_([EtatCloture.ITEREE.value, EtatCloture.CLOTUREE.value]),
            )
            .order_by(Cloture.numero.desc())
            .limit(1)
        )
        if precedente is None or precedente.etat != EtatCloture.ITEREE.value:
            return []
        return list(
            await bd.scalars(
                select(LigneRetour)
                .where(LigneRetour.cloture_id == precedente.id, LigneRetour.envoye_le.is_not(None))
                .order_by(LigneRetour.cree_le, LigneRetour.id)
            )
        )

    @activity.defn(name="plan_en_vigueur")
    async def plan_en_vigueur(self, entree: EntreeCloture) -> str | None:
        """Identifiant du plan approuvé : la clôture vérifie qu'un nouveau plan a été exécuté."""
        async with self.fabrique() as bd:
            plan_id = await bd.scalar(
                select(Plan.id).where(
                    Plan.organisation_id == entree.organisation_id,
                    Plan.projet_id == entree.projet_id,
                    Plan.etat == "APPROUVE",
                )
            )
        return str(plan_id) if plan_id is not None else None

    # --- Rapport et guide ----------------------------------------------------------------

    @activity.defn(name="etablir_rapport")
    async def etablir_rapport(self, demande: EtablissementRapport) -> RapportEtabli:
        """Rapport, guide complété, retours tirés des défauts et nom de tag proposé."""
        ref, bilan = demande.ref, demande.bilan
        depot = self.depots(ref.depot)
        tags = await depot.tags()
        async with self.fabrique() as bd, bd.begin():
            cloture = await self._cloture(bd, ref, verrou=True)
            projet = await bd.get(Projet, cloture.projet_id)
            assert projet is not None  # noqa: S101 (clé étrangère)
            plan = await bd.get(Plan, cloture.plan_id)
            sha_plan = (plan.sha_fusion if plan is not None else None) or cloture.commit_sha
            lues = await self._sessions_du_plan(ref.depot, sha_plan)
            sessions = await self._sessions(bd, ref.organisation_id, ref.projet_id)
            guide = completer_guide(bilan.guide, self._livrees(sessions, lues))
            cloture.guide = [self._point_json(p) for p in guide]
            declaree = version_declaree(
                await depot.lire_fichiers(FICHIERS_DE_VERSION, cloture.commit_sha)
            )
            traites = await self._retours_traites(bd, projet, cloture)
            cloture.tag_propose = proposer_tag(
                tags, [NatureRetour(r.nature) for r in traites], declaree
            )
            cloture.rapport = await self._rapport(bd, cloture, sessions, lues, demande)
            if declaree is not None:
                cloture.rapport["version_declaree"] = {
                    "version": str(declaree.version),
                    "fichier": declaree.fichier,
                }
            deja = await bd.scalar(
                select(func.count())
                .select_from(LigneRetour)
                .where(
                    LigneRetour.cloture_id == cloture.id,
                    LigneRetour.origine == OrigineRetour.RECETTE_FINALE.value,
                )
            )
            if not deja:
                for defaut in bilan.defauts:
                    r = retour_du_defaut(defaut, self.secrets)
                    bd.add(
                        LigneRetour(
                            organisation_id=ref.organisation_id,
                            projet_id=ref.projet_id,
                            cloture_id=cloture.id,
                            nature=r.nature.value,
                            origine=r.origine.value,
                            titre=self._masquer(r.titre)[:200],
                            description=self._masquer(r.description),
                            attendu=self._masquer(r.attendu),
                        )
                    )
                    await bd.flush()  # garde l'ordre des défauts (identifiants croissants)
            await self._evenement(
                bd,
                ref,
                "cloture.rapport_etabli",
                {
                    "livraison": cloture.numero,
                    "verdict": bilan.verdict,
                    "points_du_guide": len(guide),
                    "defauts": len(bilan.defauts),
                },
            )
            return RapportEtabli(
                cloture.tag_propose,
                tuple(titre_court(d, self.secrets) for d in bilan.defauts),
                ecart_de_version(cloture.tag_propose, declaree),
            )

    def _point_json(self, point: Any) -> dict[str, Any]:
        return {
            champ: self._masquer(v)
            if isinstance(v, str)
            else [self._masquer(e) for e in v]
            if isinstance(v, tuple)
            else v
            for champ, v in dataclasses.asdict(point).items()
        }

    async def _rapport(
        self,
        bd: AsyncSession,
        cloture: Cloture,
        sessions: Sequence[Session],
        lues: dict[str, SessionPlan],
        demande: EtablissementRapport,
    ) -> dict[str, Any]:
        org, bilan = cloture.organisation_id, demande.bilan
        passes = list(
            await bd.scalars(
                select(Passe)
                .where(
                    Passe.organisation_id == org,
                    Passe.session_id.in_([s.id for s in sessions]),
                )
                .order_by(Passe.debut, Passe.numero)
            )
        )
        par_session: dict[Any, list[Passe]] = defaultdict(list)
        for p in passes:
            par_session[p.session_id].append(p)
        couts = await lire_lignes(bd, org, cloture.projet_id)
        depenses: dict[Any, list[LigneCout]] = defaultdict(list)
        for ligne in couts:
            depenses[ligne.session_id].append(ligne.cout)
        plan = await bd.get(Plan, cloture.plan_id)
        specification = (
            await bd.get(Specification, plan.specification_id)
            if plan is not None and plan.specification_id is not None
            else None
        )
        reserves: list[str] = []
        non_verifies: list[str] = []
        lignes = []
        for s in sessions:
            siennes = par_session[s.id]
            cout = depense(depenses[s.id])
            recettes = [p for p in siennes if p.type == TypePasse.RECETTE.value and p.compte_rendu]
            if recettes and s.etat == Etat.FUSIONNEE.value:
                reserves += [
                    f"{s.numero} : {r}"
                    for r in (recettes[-1].compte_rendu or {}).get("reserves", [])
                ]
            non_verifies += [
                f"{s.numero} : {n}"
                for p in siennes
                for n in (p.compte_rendu or {}).get("non_verifie", [])
            ]
            lignes.append(
                {
                    "numero": s.numero,
                    "nom": s.nom,
                    "etat": s.etat,
                    "pr": s.pr_numero,
                    "passes": len(siennes),
                    "recettes_refusees": s.nb_recettes_refusees,
                    "cout_eur": f"{cout.montant_eur:.2f}",
                    "depense": texte_depense(cout),
                    "criteres": [c.texte for c in lues[s.numero].criteres]
                    if s.numero in lues
                    else [],
                }
            )
        reserves += [f"Vérification finale : {r}" for r in bilan.reserves]
        non_verifies += [f"Vérification finale : {n}" for n in bilan.non_verifies]
        total = depense(ligne.cout for ligne in couts)
        rapport = {
            "commit": cloture.commit_sha,
            "plan_version": plan.version if plan is not None else None,
            "specification": (
                f"version {specification.version} ({specification.commit_sha[:7]})"
                if specification is not None
                else "non déclarée"
            ),
            "livrees": sum(1 for s in sessions if s.etat == Etat.FUSIONNEE.value),
            "abandonnees": sum(1 for s in sessions if s.etat == Etat.ABANDONNEE.value),
            "cout_eur": f"{total.montant_eur:.2f}",
            "depense": texte_depense(total),
            "sessions": lignes,
            "couts": self._couts(couts),
            "reserves": list(dict.fromkeys(reserves)),
            "non_verifies": list(dict.fromkeys(non_verifies)),
            "recette": {
                "verdict": bilan.verdict,
                "modele": bilan.modele,
                "independante": bilan.independante,
                "motif_absence": bilan.motif_absence,
            },
        }
        masque: dict[str, Any] = self._masquer_json(en_json(rapport))
        return masque

    def _masquer_json(self, valeur: Any) -> Any:
        if isinstance(valeur, str):
            return self._masquer(valeur)
        if isinstance(valeur, list):
            return [self._masquer_json(v) for v in valeur]
        if isinstance(valeur, dict):
            return {c: self._masquer_json(v) for c, v in valeur.items()}
        return valeur

    @staticmethod
    def _couts(lignes: Sequence[LigneLue]) -> list[dict[str, str]]:
        """Dépense de chaque fournisseur : euros facturés, et forfaits dans leur unité."""
        par_fournisseur: dict[str, list[LigneCout]] = defaultdict(list)
        for ligne in lignes:
            par_fournisseur[ligne.fournisseur].append(ligne.cout)
        totaux = {f: depense(siennes) for f, siennes in sorted(par_fournisseur.items())}
        return [
            {
                "fournisseur": f,
                "cout_eur": f"{d.montant_eur:.2f}",
                "consommation": ", ".join(
                    consommation_fr(c.quantite, c.unite) for c in d.consommations
                )
                or "—",
                "depense": texte_depense(d),
            }
            for f, d in totaux.items()
        ]

    @activity.defn(name="publier_livraison")
    async def publier_livraison(self, ref: RefCloture) -> None:
        """Écrit le rapport et le guide sur `main` ; sans commit s'ils n'ont pas changé."""
        async with self.fabrique() as bd:
            cloture = await self._cloture(bd, ref)
        if cloture.rapport is None:  # pragma: no cover (toujours établi avant)
            raise DonneeIntrouvable("rapport de livraison absent")
        dossier = dossier_livraison(cloture.numero)
        fichiers = {
            f"{dossier}/rapport.md": rendre_rapport(cloture.numero, cloture.tag, cloture.rapport),
            f"{dossier}/guide-de-test.md": rendre_guide(
                cloture.numero, cloture.tag, cloture.commit_sha, cloture.guide
            ),
        }
        depot = self.depots(ref.depot)
        async with self.verrou.tenir(ref.projet_id):
            for chemin, contenu in fichiers.items():
                await depot.modifier_sur_main(
                    chemin,
                    lambda _avant, contenu=contenu: contenu,  # type: ignore[misc]
                    f"[LIVRAISON] {chemin}",
                )

    # --- Tag ------------------------------------------------------------------------------

    async def _refus_du_tag(self, depot: Depot, nom: str, commit: str) -> str | None:
        existants = await depot.tags()
        refus = refus_du_nom(nom, existants, commit)
        if refus is not None or nom in existants:
            return refus
        ci = await depot.ci_commit(commit)
        if ci.etat is EtatCI.VERTE:
            return None
        etat = {
            EtatCI.ROUGE: "est en échec",
            EtatCI.EN_COURS: "n'est pas terminée",
        }.get(ci.etat, "n'a donné aucun résultat")
        return (
            f"L'intégration continue du commit livré {commit[:7]} {etat} : le tag n'est posé que "
            "sur un commit dont tous les contrôles sont verts. Réessayez quand ils le sont."
        )

    @activity.defn(name="verifier_tag")
    async def verifier_tag(self, demande: DemandeTag) -> str | None:
        """Pourquoi ce tag ne peut pas être posé maintenant ; `None` s'il peut l'être."""
        async with self.fabrique() as bd:
            commit = (await self._cloture(bd, demande.ref)).commit_sha
        return await self._refus_du_tag(self.depots(demande.ref.depot), demande.nom, commit)

    @activity.defn(name="poser_tag")
    async def poser_tag(self, demande: DemandeTag) -> str | None:
        """Pose le tag accepté par le porteur sur le commit livré ; rend le motif d'un refus.

        Rejouée, elle retrouve le tag déjà posé sur ce commit et ne crée rien.
        """
        ref, depot = demande.ref, self.depots(demande.ref.depot)
        async with self.fabrique() as bd:
            cloture = await self._cloture(bd, ref)
        if cloture.tag is not None:
            return None if cloture.tag == demande.nom else f"Le tag {cloture.tag} est déjà posé."
        refus = await self._refus_du_tag(depot, demande.nom, cloture.commit_sha)
        if refus is None:
            try:
                pose_sur = await depot.creer_tag(demande.nom, cloture.commit_sha)
            except TagRefuse as erreur:
                refus = str(erreur)
            else:
                if pose_sur != cloture.commit_sha:
                    refus = refus_du_nom(demande.nom, {demande.nom: pose_sur}, cloture.commit_sha)
        async with self.fabrique() as bd, bd.begin():
            cloture = await self._cloture(bd, ref, verrou=True)
            if refus is None:
                cloture.tag = demande.nom
                cloture.tag_pose_le = ref.horodatage
                cloture.tag_pose_par = demande.auteur
            await self._evenement(
                bd,
                ref,
                "tag.pose" if refus is None else "tag.refuse",
                {
                    "tag": demande.nom[:100],
                    "commit": cloture.commit_sha,
                    "livraison": cloture.numero,
                    "motif": refus,
                },
                demande.auteur,
            )
        return refus

    # --- État et validation -----------------------------------------------------------------

    @activity.defn(name="changer_etat_cloture")
    async def changer_etat_cloture(self, changement: ChangementCloture) -> None:
        ref, etat = changement.ref, changement.etat
        retires = (
            await self._retirer_retours(ref)
            if etat in (EtatCloture.CLOTUREE, EtatCloture.REMPLACEE)
            else None
        )
        async with self.fabrique() as bd, bd.begin():
            cloture = await self._cloture(bd, ref, verrou=True)
            if cloture.etat not in ETATS_OUVERTS and cloture.etat != etat.value:
                return  # déjà terminée (livraison suivante ouverte entre-temps)
            cloture.etat = etat.value
            cloture.escalade_id = changement.escalade_id
            cloture.message = changement.message
            if etat not in ETATS_OUVERTS:
                cloture.terminee_le = ref.horodatage
                cloture.valide_par = changement.valide_par
            if changement.rendre_retours:
                await bd.execute(
                    update(LigneRetour)
                    .where(LigneRetour.cloture_id == cloture.id)
                    .values(envoye_le=None)
                )
            if etat in ETAT_PROJET:
                await bd.execute(
                    update(Projet)
                    .where(
                        Projet.organisation_id == ref.organisation_id,
                        Projet.id == ref.projet_id,
                        Projet.etat.in_(ETATS_PROJET_CLOTURE),
                    )
                    .values(etat=ETAT_PROJET[etat])
                )
            await self._evenement(
                bd,
                ref,
                changement.type_evenement,
                {
                    "livraison": cloture.numero,
                    "etat": etat.value,
                    "tag": cloture.tag,
                    "message": changement.message,
                    **(
                        {"reprise": changement.reprise.isoformat()}
                        if changement.reprise is not None
                        else {}
                    ),
                    **({"retours_retires": retires} if retires is not None else {}),
                },
                changement.acteur,
            )

    async def _retirer_retours(self, ref: RefCloture) -> str | None:
        """Retours envoyés, puis rendus parce que leur plan n'a pas été retenu : le fichier de
        la spécification ne doit pas survivre à la livraison (R2 de la recette S-29). Rend le
        fichier retiré.

        Rejouée, elle ne crée pas de second commit. Le webhook reconnaît ce commit et ne lance
        pas de planification (`github.webhooks.MESSAGE_RETRAIT`)."""
        async with self.fabrique() as bd:
            cloture = await self._cloture(bd, ref)
            derniere = await self._derniere_specification(bd, ref)
            if derniere is None or await self._envoyes(bd, cloture):
                return None
        chemin, _ = destination_retours(derniere.chemin, cloture.numero, "")
        depot = self.depots(ref.depot)
        marque = _marque_retours(cloture.numero)
        fichier_unique = chemin == derniere.chemin
        lu = (await depot.lire_fichiers([chemin])).get(chemin)
        if lu is None or (fichier_unique and marque not in lu):
            return None
        contenu = f"{lu.split(marque, 1)[0].rstrip()}\n" if fichier_unique else RETOURS_RETIRES
        async with self.verrou.tenir(ref.projet_id):
            await depot.modifier_sur_main(
                chemin, lambda _avant: contenu, f"{MESSAGE_RETRAIT} {chemin}"
            )
        return chemin

    @activity.defn(name="refus_validation")
    async def refus_validation(self, ref: RefCloture) -> str | None:
        """Pourquoi la livraison ne peut pas être validée en l'état (retours non envoyés,
        point du guide en défaut) ; `None` si elle le peut."""
        async with self.fabrique() as bd:
            cloture = await self._cloture(bd, ref)
            brouillons = await self._brouillons(bd, cloture)
        return refus_de_validation(cloture.essais, [retour_du_domaine(r) for r in brouillons])

    # --- Retours -----------------------------------------------------------------------------

    @activity.defn(name="noter_commentaire")
    async def noter_commentaire(self, demande: CommentaireLivraison) -> None:
        """Commentaire écrit en répondant hors de l'écran « Livraison » : un retour du porteur,
        modifiable tant qu'il n'est pas envoyé. L'identifiant rend l'écriture idempotente."""
        ref, texte = demande.ref, self._masquer(demande.texte.strip())
        async with self.fabrique() as bd, bd.begin():
            cloture = await self._cloture(bd, ref, verrou=True)
            if await bd.get(LigneRetour, ref.evenement_id) is not None:
                return
            if any(
                r.origine == OrigineRetour.PORTEUR.value and r.description == texte
                for r in await self._brouillons(bd, cloture)
            ):
                return  # même réponse répétée : le retour existe déjà
            bd.add(
                LigneRetour(
                    id=ref.evenement_id,
                    organisation_id=ref.organisation_id,
                    projet_id=ref.projet_id,
                    cloture_id=cloture.id,
                    nature=NatureRetour.AMELIORATION.value,
                    titre=texte.splitlines()[0][:120],
                    description=texte,
                    auteur=demande.auteur,
                )
            )

    @activity.defn(name="envoyer_retours")
    async def envoyer_retours(self, envoi: EnvoiRetours) -> RetoursEnvoyes:
        """Écrit les retours dans la spécification et en déclare la nouvelle version.

        Rien à envoyer : `RetoursEnvoyes(0)`. Rejouée, elle réécrit le même fichier (sans
        nouveau commit) et retrouve la même version.
        """
        ref = envoi.ref
        async with self.fabrique() as bd, bd.begin():
            cloture = await self._cloture(bd, ref, verrou=True)
            for ligne in await self._brouillons(bd, cloture):
                ligne.envoye_le = ref.horodatage
            await bd.flush()
            tous = await self._envoyes(bd, cloture)
            if not tous:
                return RetoursEnvoyes(0)
            derniere = await self._derniere_specification(bd, ref)
            chemin_spec = derniere.chemin if derniere is not None else "spec/"
            contenu = rendre_retours(
                cloture.numero,
                cloture.tag,
                cloture.commit_sha,
                [retour_du_domaine(r) for r in tous],
            )
            numero = cloture.numero
        contenu = self._masquer(contenu)
        chemin, transformer = destination_retours(chemin_spec, numero, contenu)
        depot = self.depots(ref.depot)
        async with self.verrou.tenir(ref.projet_id):
            ecrit = ""

            def ecrire(avant: str | None) -> str:
                nonlocal ecrit
                ecrit = transformer(avant)
                return ecrit

            commit = await depot.modifier_sur_main(chemin, ecrire, f"[RETOURS] {chemin}")
            if commit is None:  # déjà écrit : le commit qui porte ce contenu
                commit = await depot.ecrire_sur_main(chemin, ecrit, f"[RETOURS] {chemin}")
        async with self.fabrique() as bd, bd.begin():
            version = await self._declarer_specification(bd, ref, commit, chemin_spec)
            await self._evenement(
                bd,
                ref,
                "retours.envoyes",
                {
                    "livraison": numero,
                    "retours": len(tous),
                    "fichier": chemin,
                    "commit": commit,
                    "specification_version": version,
                },
                envoi.auteur,
            )
        return RetoursEnvoyes(len(tous), version)

    @staticmethod
    async def _envoyes(bd: AsyncSession, cloture: Cloture) -> list[LigneRetour]:
        return list(
            await bd.scalars(
                select(LigneRetour)
                .where(LigneRetour.cloture_id == cloture.id, LigneRetour.envoye_le.is_not(None))
                .order_by(LigneRetour.cree_le, LigneRetour.id)
            )
        )

    @staticmethod
    async def _derniere_specification(bd: AsyncSession, ref: RefCloture) -> Specification | None:
        derniere: Specification | None = await bd.scalar(
            select(Specification)
            .where(
                Specification.organisation_id == ref.organisation_id,
                Specification.projet_id == ref.projet_id,
            )
            .order_by(Specification.version.desc())
            .limit(1)
        )
        return derniere

    async def _declarer_specification(
        self, bd: AsyncSession, ref: RefCloture, commit: str, chemin: str
    ) -> int:
        """Version de la spécification pour ce commit ; le webhook `push` du même commit la
        retrouve, il n'en crée pas une seconde."""
        existante = await bd.scalar(
            select(Specification).where(
                Specification.organisation_id == ref.organisation_id,
                Specification.projet_id == ref.projet_id,
                Specification.commit_sha == commit,
            )
        )
        if existante is not None:
            return existante.version
        derniere = await self._derniere_specification(bd, ref)
        version = derniere.version + 1 if derniere is not None else 1
        bd.add(
            Specification(
                organisation_id=ref.organisation_id,
                projet_id=ref.projet_id,
                version=version,
                commit_sha=commit,
                chemin=chemin,
            )
        )
        await bd.flush()
        return version

    def toutes(self) -> list[Any]:
        return [
            self.ouvrir_cloture,
            self.plan_en_vigueur,
            self.etablir_rapport,
            self.publier_livraison,
            self.verifier_tag,
            self.poser_tag,
            self.changer_etat_cloture,
            self.refus_validation,
            self.noter_commentaire,
            self.envoyer_retours,
        ]


__all__ = ["MOTIF_AUCUN_RETOUR", "ActivitesCloture"]
