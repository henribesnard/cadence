"""Changement de spécification en cours de projet (`spec` § 2.3, dernier alinéa ; session 23).

Code pur, sans entrée-sortie : `PlanificationWorkflow` lit les fichiers et les états, puis
décide d'après ces règles, jamais d'après un modèle de langage (§ 1.4, principe 3).

- **Détection** : une poussée sur la branche par défaut qui touche le dossier de la
  spécification (`spec/` par défaut) déclenche une planification différentielle si le
  projet a déjà un plan (approuvé, proposé ou en préparation).
- **Différentiel** : le plan proposé est comparé au plan en vigueur, session par session
  (en-tête, texte de la session et de sa recette). Il ajoute, modifie ou abandonne des
  sessions **non finales** ; une session fusionnée (ou abandonnée) n'est jamais modifiée ni
  retirée : un tel plan est refusé au contrôle, comme un plan cyclique.
- **Mise en attente** : une session non finale dont le périmètre change (modifiée ou
  abandonnée) passe `BLOQUEE` jusqu'à la validation du plan.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from cadence.domaine.etats.modele import ETATS_FINAUX, Etat
from cadence.domaine.plan.modele import ErreurPlan, Plan, SessionPlan, cle_numero

DOSSIER_SPECIFICATION_DEFAUT = "spec/"
ETATS_PLAN_A_REPLANIFIER = frozenset({"APPROUVE", "PROPOSE", "EN_PREPARATION"})
"""Un projet qui a l'un de ces plans est « en cours de route » : un changement de la
spécification relance la planification (mode différentiel s'il y a un plan approuvé)."""

MOTIF_BLOCAGE = "changement de spécification"
"""Motif du signal `blocage` (événement `BlocageDemande` de la machine à états)."""


class NatureChangement(StrEnum):
    AJOUTEE = "AJOUTEE"
    MODIFIEE = "MODIFIEE"
    ABANDONNEE = "ABANDONNEE"


@dataclass(frozen=True)
class ChangementSession:
    """Une session que le plan proposé ajoute, modifie ou abandonne."""

    numero: str
    titre: str
    nature: NatureChangement
    etat: Etat | None = None
    """État actuel de la session ; `None` pour une session ajoutée."""
    details: tuple[str, ...] = ()
    """Ce qui change (session modifiée), en français."""
    mise_en_attente: bool = False
    """La session passe `BLOQUEE` jusqu'à la validation du plan."""


@dataclass(frozen=True)
class Differentiel:
    """Écart entre le plan en vigueur et le plan proposé."""

    changements: tuple[ChangementSession, ...] = ()
    inchangees: tuple[str, ...] = ()
    """Sessions conservées telles quelles (fusionnées comprises)."""
    fusionnees: tuple[str, ...] = ()
    """Sessions fusionnées, conservées sans changement (le travail fusionné n'est pas perdu)."""
    erreurs: tuple[ErreurPlan, ...] = field(default_factory=tuple)
    """Sessions finales modifiées ou retirées : le plan proposé est refusé."""

    def numeros(self, nature: NatureChangement) -> tuple[str, ...]:
        return tuple(c.numero for c in self.changements if c.nature is nature)

    @property
    def a_mettre_en_attente(self) -> tuple[str, ...]:
        return tuple(c.numero for c in self.changements if c.mise_en_attente)

    @property
    def vide(self) -> bool:
        return not self.changements


def _texte(contenu: str | None) -> str:
    """Contenu comparé : fins de ligne et espaces de fin de ligne ignorés."""
    if contenu is None:
        return ""
    return "\n".join(ligne.rstrip() for ligne in contenu.replace("\r\n", "\n").split("\n")).strip()


def _liste(valeurs: Iterable[str]) -> str:
    return ", ".join(valeurs) or "aucune"


def ecarts_session(
    avant: SessionPlan,
    apres: SessionPlan,
    fichiers_avant: Mapping[str, str],
    fichiers_apres: Mapping[str, str],
) -> tuple[str, ...]:
    """Ce qui change entre deux versions d'une session ; vide si elle est identique."""
    ecarts: list[str] = []
    if avant.titre != apres.titre:
        ecarts.append(f"titre : « {avant.titre} » → « {apres.titre} »")
    if avant.chemin != apres.chemin:
        ecarts.append(f"fichier : `{avant.chemin}` → `{apres.chemin}`")
    if avant.phase != apres.phase:
        ecarts.append(f"phase : {avant.phase} → {apres.phase}")
    if sorted(avant.depend_de) != sorted(apres.depend_de):
        ecarts.append(f"dépendances : {_liste(avant.depend_de)} → {_liste(apres.depend_de)}")
    if sorted(avant.jalons) != sorted(apres.jalons):
        ecarts.append(f"jalons : {_liste(avant.jalons)} → {_liste(apres.jalons)}")
    if avant.libelle_environnement != apres.libelle_environnement:
        ecarts.append(
            f"environnement : {avant.libelle_environnement} → {apres.libelle_environnement}"
        )
    if avant.complexite != apres.complexite:
        ecarts.append(f"complexité : {avant.complexite} → {apres.complexite}")
    if avant.fichiers_declares != apres.fichiers_declares:
        ecarts.append("fichiers déclarés")
    if avant.criteres != apres.criteres:
        ecarts.append("critères d'acceptation")
    if not ecarts and _texte(fichiers_avant.get(avant.chemin)) != _texte(
        fichiers_apres.get(apres.chemin)
    ):
        ecarts.append("objectif ou périmètre (texte de la session)")
    if _texte(fichiers_avant.get(avant.recette)) != _texte(fichiers_apres.get(apres.recette)):
        ecarts.append("checklist de recette")
    return tuple(ecarts)


def calculer_differentiel(
    actuel: Plan | None,
    fichiers_actuels: Mapping[str, str],
    propose: Plan,
    fichiers_proposes: Mapping[str, str],
    etats: Mapping[str, Etat],
) -> Differentiel:
    """Différentiel du plan proposé par rapport au plan en vigueur (`actuel`).

    `etats` : état de chaque session du projet en base. Une session finale (fusionnée ou
    abandonnée) doit rester identique et présente si elle l'était : sinon, erreur. Une
    session en base sans version précédente lisible est comptée modifiée.
    """
    avant = {s.numero: s for s in actuel.sessions} if actuel is not None else {}
    apres = {s.numero: s for s in propose.sessions}
    numeros = sorted({*avant, *apres, *etats}, key=cle_numero)
    changements: list[ChangementSession] = []
    inchangees: list[str] = []
    fusionnees: list[str] = []
    erreurs: list[ErreurPlan] = []
    for numero in numeros:
        etat = etats.get(numero)
        ancienne, nouvelle = avant.get(numero), apres.get(numero)
        finale = etat in ETATS_FINAUX
        if nouvelle is None:
            if ancienne is None or etat is Etat.ABANDONNEE:
                continue  # session absente des deux plans, ou déjà abandonnée
            if etat is Etat.FUSIONNEE:
                erreurs.append(
                    ErreurPlan(
                        ancienne.chemin,
                        f"la session {numero} est fusionnée : elle ne peut pas être retirée "
                        "du plan",
                    )
                )
                continue
            changements.append(
                ChangementSession(
                    numero,
                    ancienne.titre,
                    NatureChangement.ABANDONNEE,
                    etat,
                    mise_en_attente=etat is not None and etat is not Etat.BLOQUEE,
                )
            )
            continue
        if ancienne is None and etat is None:
            changements.append(ChangementSession(numero, nouvelle.titre, NatureChangement.AJOUTEE))
            continue
        if ancienne is not None:
            ecarts = ecarts_session(ancienne, nouvelle, fichiers_actuels, fichiers_proposes)
        elif finale:
            # Aucune version précédente à comparer (plan importé à la main) : la session
            # finale est conservée ; l'import ne modifie jamais une session finale.
            ecarts = ()
        else:
            ecarts = ("version précédente introuvable",)
        if not ecarts:
            inchangees.append(numero)
            if etat is Etat.FUSIONNEE:
                fusionnees.append(numero)
            continue
        if finale:
            etat_libelle = "fusionnée" if etat is Etat.FUSIONNEE else "abandonnée"
            erreurs.append(
                ErreurPlan(
                    nouvelle.chemin,
                    f"la session {numero} est {etat_libelle} : elle ne peut pas être "
                    f"modifiée ({' ; '.join(ecarts)}) ; ajoutez une nouvelle session",
                )
            )
            continue
        changements.append(
            ChangementSession(
                numero,
                nouvelle.titre,
                NatureChangement.MODIFIEE,
                etat,
                ecarts,
                mise_en_attente=etat is not None and etat is not Etat.BLOQUEE,
            )
        )
    return Differentiel(tuple(changements), tuple(inchangees), tuple(fusionnees), tuple(erreurs))


def resumer_differentiel(differentiel: Differentiel) -> str:
    """Résumé en français du différentiel (escalade de validation du plan)."""
    lignes = ["Changement de spécification : différentiel avec le plan en vigueur."]
    if differentiel.vide:
        lignes.append(
            "Attention : ce plan est identique au plan en vigueur. L'approuver n'ajoute aucun "
            "travail : ni le changement de spécification ni vos retours ne seraient traités."
        )
    libelles = {
        NatureChangement.AJOUTEE: "Sessions ajoutées",
        NatureChangement.MODIFIEE: "Sessions modifiées",
        NatureChangement.ABANDONNEE: "Sessions abandonnées",
    }
    for nature, libelle in libelles.items():
        numeros = differentiel.numeros(nature)
        lignes.append(f"- {libelle} : {', '.join(numeros) if numeros else 'aucune'}")
    attente = differentiel.a_mettre_en_attente
    lignes.append(
        "- Sessions en attente jusqu'à votre décision : "
        + (", ".join(attente) if attente else "aucune")
    )
    if differentiel.fusionnees:
        lignes.append(f"- Sessions fusionnées conservées : {', '.join(differentiel.fusionnees)}")
    return "\n".join(lignes)


# --- Détection ------------------------------------------------------------------------


def specification_touchee(chemins: Iterable[str], dossier: str) -> bool:
    """Un des fichiers poussés est sous le dossier de la spécification."""
    prefixe = dossier.strip("/") + "/"
    return any(c.lstrip("/").startswith(prefixe) for c in chemins)


def doit_replanifier(etats_plans: Iterable[str]) -> bool:
    """Le projet a un plan (approuvé, proposé ou en préparation) : la spécification change
    « en cours de route » et la planification est relancée. Sans plan, la nouvelle version
    est seulement enregistrée (le porteur lance la première planification)."""
    return not ETATS_PLAN_A_REPLANIFIER.isdisjoint(etats_plans)


def nouvelle_specification(version_planifiee: int | None, version_recue: int) -> bool:
    """Une version plus récente que celle que la planification en cours a ouverte."""
    return version_planifiee is None or version_recue > version_planifiee


__all__ = [
    "DOSSIER_SPECIFICATION_DEFAUT",
    "ETATS_PLAN_A_REPLANIFIER",
    "MOTIF_BLOCAGE",
    "ChangementSession",
    "Differentiel",
    "NatureChangement",
    "calculer_differentiel",
    "doit_replanifier",
    "ecarts_session",
    "nouvelle_specification",
    "resumer_differentiel",
    "specification_touchee",
]
