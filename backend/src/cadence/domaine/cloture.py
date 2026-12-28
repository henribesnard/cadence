"""Clôture d'un projet : tag, guide de test, retours et itérations (`spec` § 2.3, étapes 6 et 7).

Code pur (session 29, ADR 0022) : conditions d'ouverture, noms de version, couverture du guide
de test, retours du porteur, règles de validation. `ClotureWorkflow` applique ces règles ; rien
n'est décidé par un modèle de langage, et le silence du porteur ne décide jamais rien.
"""

import json
import re
import tomllib
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from cadence.domaine.escalades import option_retenue, options_lettrees
from cadence.domaine.etats.modele import Etat
from cadence.domaine.masquage import couper, masquer
from cadence.domaine.selection import OPTION_ESSAI, OPTION_REMEDE

DOSSIER_LIVRAISONS = "livraisons"
"""Rapport et guide de chaque livraison : `livraisons/NN/` dans le dépôt du projet."""


class EtatCloture(StrEnum):
    """Où en est une livraison ; ce que l'écran « Livraison » montre."""

    RECETTE_FINALE = "RECETTE_FINALE"
    TAG_A_CHOISIR = "TAG_A_CHOISIR"
    EN_ESSAI = "EN_ESSAI"
    EN_ITERATION = "EN_ITERATION"
    CLOTUREE = "CLOTUREE"
    ITEREE = "ITEREE"
    """Ses retours ont donné un plan approuvé : une nouvelle livraison suivra."""
    REMPLACEE = "REMPLACEE"
    """Le porteur est reparti du code actuel de `main` avant de poser le tag."""


ETATS_OUVERTS = frozenset(
    {
        EtatCloture.RECETTE_FINALE,
        EtatCloture.TAG_A_CHOISIR,
        EtatCloture.EN_ESSAI,
        EtatCloture.EN_ITERATION,
    }
)


class NatureRetour(StrEnum):
    DEFAUT = "DEFAUT"
    AMELIORATION = "AMELIORATION"


class OrigineRetour(StrEnum):
    PORTEUR = "PORTEUR"
    RECETTE_FINALE = "RECETTE_FINALE"


class ResultatEssai(StrEnum):
    CONFORME = "CONFORME"
    DEFAUT = "DEFAUT"
    NON_TESTE = "NON_TESTE"


# --- Ouverture ----------------------------------------------------------------------------

MOTIF_SANS_SESSION = "Le projet n'a pas encore de plan exécuté."
MOTIF_SESSIONS_EN_COURS = "Des sessions du plan ne sont pas terminées."
MOTIF_RIEN_A_LIVRER = "Aucune session n'a été fusionnée : il n'y a rien à livrer."


def plan_execute(etats: Collection[Etat]) -> bool:
    """Toutes les sessions sont fusionnées ou abandonnées : il n'y a plus rien à lancer."""
    return bool(etats) and all(e in (Etat.FUSIONNEE, Etat.ABANDONNEE) for e in etats)


def motif_non_ouvrable(etats: Collection[Etat]) -> str | None:
    """Pourquoi la livraison ne peut pas être préparée ; `None` si elle le peut."""
    if not etats:
        return MOTIF_SANS_SESSION
    if not plan_execute(etats):
        return MOTIF_SESSIONS_EN_COURS
    if Etat.FUSIONNEE not in etats:
        return MOTIF_RIEN_A_LIVRER
    return None


# --- Nom du tag -----------------------------------------------------------------------------

_VERSION = re.compile(r"^(v?)(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})$")


@dataclass(frozen=True, order=True)
class Version:
    majeure: int
    mineure: int
    corrective: int

    def __str__(self) -> str:
        return f"{self.majeure}.{self.mineure}.{self.corrective}"


def lire_version(nom: str) -> Version | None:
    """Version d'un nom de tag (`v1.2.3` ou `1.2.3`), `None` pour tout autre nom."""
    trouve = _VERSION.fullmatch(nom)
    return Version(int(trouve[2]), int(trouve[3]), int(trouve[4])) if trouve else None


@dataclass(frozen=True)
class VersionDeclaree:
    """Version que le produit annonce lui-même, et le fichier qui la porte."""

    version: Version
    fichier: str


def _version_de_toml(contenu: str, chemins: Sequence[tuple[str, ...]]) -> object:
    lu: object = tomllib.loads(contenu)
    for chemin in chemins:
        valeur = lu
        for cle in chemin:
            valeur = valeur.get(cle) if isinstance(valeur, dict) else None
        if valeur is not None:
            return valeur
    return None


def _version_de_json(contenu: str) -> object:
    lu = json.loads(contenu)
    return lu.get("version") if isinstance(lu, dict) else None


_LECTEURS_DE_VERSION: tuple[tuple[str, Callable[[str], object]], ...] = (
    (
        "pyproject.toml",
        lambda t: _version_de_toml(t, (("project", "version"), ("tool", "poetry", "version"))),
    ),
    ("package.json", _version_de_json),
    ("Cargo.toml", lambda t: _version_de_toml(t, (("package", "version"),))),
)
FICHIERS_DE_VERSION = tuple(fichier for fichier, _ in _LECTEURS_DE_VERSION)


def version_declaree(fichiers: Mapping[str, str]) -> VersionDeclaree | None:
    """Version écrite dans les fichiers de la racine du dépôt, dans l'ordre ci-dessus.

    `None` si aucun n'en déclare une en trois nombres (absente, calculée à la construction,
    illisible) ; `0.0.0` est la valeur par défaut des outils, pas une version annoncée.
    """
    for fichier, lire in _LECTEURS_DE_VERSION:
        if fichier not in fichiers:
            continue
        try:
            version = lire_version(str(lire(fichiers[fichier])))
        except ValueError:  # TOML ou JSON invalide : le projet ne déclare rien de lisible
            continue
        if version is not None and version != Version(0, 0, 0):
            return VersionDeclaree(version, fichier)
    return None


def ecart_de_version(nom: str, declaree: VersionDeclaree | None) -> str | None:
    """Ce qu'il faut savoir si le tag ne dit pas la version que le produit annonce."""
    if declaree is None or lire_version(nom) == declaree.version:
        return None
    return (
        f"Le produit annonce la version {declaree.version} ({declaree.fichier}), différente de "
        f"{nom}. Le tag ne modifie pas ce fichier : pour les accorder, choisissez un autre nom "
        "ou demandez la mise à jour du fichier dans vos retours."
    )


def proposer_tag(
    existants: Iterable[str],
    natures: Collection[NatureRetour] = (),
    declaree: VersionDeclaree | None = None,
) -> str:
    """Nom proposé pour la prochaine livraison.

    La version déclarée par le produit l'emporte tant qu'elle est nouvelle. Sinon : `v1.0.0`
    sans aucun tag ; depuis le plus haut, version corrective si l'itération n'a traité que des
    défauts, version mineure sinon. Le « v » suit l'usage du dépôt.
    """
    versions = [(v, nom) for nom in existants if (v := lire_version(nom)) is not None]
    if not versions:
        return f"v{declaree.version}" if declaree is not None else "v1.0.0"
    haute, nom = max(versions)
    prefixe = "v" if nom.startswith("v") else ""
    if declaree is not None and declaree.version > haute:
        return f"{prefixe}{declaree.version}"
    if natures and all(n is NatureRetour.DEFAUT for n in natures):
        suivante = Version(haute.majeure, haute.mineure, haute.corrective + 1)
    else:
        suivante = Version(haute.majeure, haute.mineure + 1, 0)
    return f"{prefixe}{suivante}"


def refus_du_nom(nom: str, existants: Mapping[str, str], commit: str) -> str | None:
    """Pourquoi ce nom ne peut pas servir au commit livré ; `None` s'il convient.

    `existants` : tags du dépôt et commit de chacun. Le même nom sur le même commit convient :
    c'est le tag déjà posé (activité rejouée).
    """
    version = lire_version(nom)
    if version is None:
        return (
            f"« {couper(nom, 60)} » n'est pas un nom de version valide : écrivez trois nombres, "
            "par exemple v1.0.0."
        )
    if nom in existants:
        if existants[nom] == commit:
            return None
        return (
            f"Le tag {nom} existe déjà sur un autre commit ({existants[nom][:7]}). Un tag "
            "existant n'est jamais déplacé : choisissez un autre nom."
        )
    jumeau = next((t for t in existants if lire_version(t) == version), None)
    if jumeau is not None:
        return f"La version {version} existe déjà (tag {jumeau}) : choisissez un autre nom."
    return None


def phrase_verification(verdict: str | None) -> str:
    """Ce que la recette finale a donné ; `None` : elle n'a pas abouti."""
    match verdict:
        case "VALIDEE":
            return "Le produit a été vérifié dans son ensemble."
        case "VALIDEE_AVEC_RESERVES":
            return "Le produit a été vérifié dans son ensemble, avec des réserves."
        case "REFUSEE":
            return "La vérification finale a refusé le produit : ses défauts ne sont pas corrigés."
        case _:
            return "Le produit n'a pas été vérifié dans son ensemble."


# --- Questions posées au porteur (escalades « Livraison ») --------------------------------------

OPTION_POSER = "Poser le tag"
OPTION_AUTRE_NOM = "Poser un autre nom de tag"
OPTION_RETOURS = "Envoyer mes retours"
OPTION_CORRIGER = "Corriger d'abord"
OPTION_ACTUALISER = "Repartir du code actuel de main"
OPTION_VALIDER = "Valider la livraison"


def options_tag(nom: str, commit: str, refusee: bool = False) -> tuple[str, ...]:
    """`refusee` : la vérification finale a refusé le produit ; le porteur choisit d'essayer
    cette version ou de faire corriger d'abord."""
    return (
        f"{OPTION_POSER} {nom} sur le commit livré {commit[:7]}"
        + (" et essayer : vous enverrez tous les retours ensemble" if refusee else ""),
        f"{OPTION_AUTRE_NOM} (écrivez-le en commentaire, par exemple v1.0.0)",
        f"{OPTION_CORRIGER} : un plan de correction vous est proposé, aucun tag n'est posé"
        if refusee
        else f"{OPTION_RETOURS} sans poser de tag : une itération commence",
        f"{OPTION_ACTUALISER} : la vérification finale recommence",
    )


OPTIONS_VALIDATION_LIVRAISON = (
    f"{OPTION_VALIDER} : le projet est clôturé",
    f"{OPTION_RETOURS} : une itération commence",
)

OPTION_RELANCER_RECETTE = "Relancer la vérification finale"
OPTION_SANS_RECETTE = "Continuer sans vérification finale"
OPTIONS_RECETTE_EN_ECHEC = (
    OPTION_RELANCER_RECETTE,
    f"{OPTION_SANS_RECETTE} (le rapport de livraison le dira)",
)


class Choix(StrEnum):
    TAG = "TAG"
    AUTRE_TAG = "AUTRE_TAG"
    RETOURS = "RETOURS"
    ACTUALISER = "ACTUALISER"
    VALIDER = "VALIDER"
    RELANCER_RECETTE = "RELANCER_RECETTE"
    SANS_RECETTE = "SANS_RECETTE"
    ESSAI = "ESSAI"
    """Relancer avec un modèle pas encore éprouvé, faute d'un autre (session 32)."""


_CHOIX: tuple[tuple[str, Choix], ...] = (
    (OPTION_AUTRE_NOM, Choix.AUTRE_TAG),
    (OPTION_POSER, Choix.TAG),
    (OPTION_RETOURS, Choix.RETOURS),
    (OPTION_CORRIGER, Choix.RETOURS),
    (OPTION_ACTUALISER, Choix.ACTUALISER),
    (OPTION_VALIDER, Choix.VALIDER),
    (OPTION_RELANCER_RECETTE, Choix.RELANCER_RECETTE),
    (OPTION_REMEDE, Choix.RELANCER_RECETTE),
    (OPTION_ESSAI, Choix.ESSAI),
    (OPTION_SANS_RECETTE, Choix.SANS_RECETTE),
)


def choix_retenu(decision: str) -> Choix | None:
    """Option choisie dans une décision consignée ; `None` pour un texte libre seul, qui ne
    vaut jamais accord."""
    return next((c for libelle, c in _CHOIX if option_retenue(decision, libelle)), None)


def lettre_de(options: Sequence[str], choix: Choix) -> str | None:
    """Lettre de l'option qui porte ce choix dans une question ; `None` si elle ne le propose
    pas."""
    for lettre, option in options_lettrees(options):
        if choix_retenu(f"Option {lettre} : {option}") is choix:
            return lettre
    return None


def essai_propose(options: Sequence[str]) -> str | None:
    """Modèles à l'essai qu'une question propose pour la vérification finale (session 32)."""
    entete = f"{OPTION_ESSAI} : "
    return next((o.removeprefix(entete) for o in options if o.startswith(entete)), None)


def commentaire_de(decision: str, options: Sequence[str]) -> str:
    """Commentaire joint à l'option choisie (texte écrit par `texte_decision`)."""
    for option in options:
        for lettre in "ABCD":
            entete = f"Option {lettre} : {option}"
            if decision.startswith(entete):
                return decision[len(entete) :].removeprefix(" — ").strip()
    return decision.strip()


# --- Recette finale et guide de test ------------------------------------------------------------


@dataclass(frozen=True)
class DefautConstate:
    """Défaut relevé par la recette finale, avec de quoi le reproduire."""

    titre: str
    etapes: str
    attendu: str
    obtenu: str
    gravite: str
    critere: str | None = None
    """Critère non atteint dont ce défaut est la raison (`C1`…) : compté une seule fois."""


@dataclass(frozen=True)
class PointGuide:
    """Un point du guide de test : une fonctionnalité livrée et comment la constater."""

    fonctionnalite: str
    attendu: str
    sessions: tuple[str, ...] = ()
    preparation: str | None = None
    actions: tuple[str, ...] = ()
    commandes: tuple[str, ...] = ()
    code: str = ""
    """`T1`, `T2`… attribué par Cadence."""
    des_criteres: bool = False
    """Tiré des critères d'acceptation du plan, faute de point écrit par la recette finale."""


@dataclass(frozen=True)
class SessionLivree:
    numero: str
    nom: str
    criteres: tuple[str, ...] = ()
    fichier: str | None = None


def completer_guide(
    points: Iterable[PointGuide], livrees: Sequence[SessionLivree]
) -> tuple[PointGuide, ...]:
    """Guide où chaque session fusionnée a au moins un point, codé dans l'ordre.

    Une session que l'agent n'a pas couverte reçoit un point tiré mot pour mot de ses critères
    d'acceptation : rien n'est inventé, et l'écran dit d'où vient ce point.
    """
    connues = {s.numero for s in livrees}
    gardes = [
        replace(p, sessions=tuple(n for n in dict.fromkeys(p.sessions) if n in connues))
        for p in points
    ]
    couvertes = {n for p in gardes for n in p.sessions}
    gardes.extend(
        PointGuide(
            fonctionnalite=s.nom,
            attendu="\n".join(s.criteres)
            or "Aucun critère d'acceptation lisible dans le plan pour cette session.",
            sessions=(s.numero,),
            des_criteres=True,
        )
        for s in livrees
        if s.numero not in couvertes
    )
    return tuple(replace(p, code=f"T{rang}") for rang, p in enumerate(gardes, start=1))


# --- Retours et validation -----------------------------------------------------------------------


@dataclass(frozen=True)
class Retour:
    nature: NatureRetour
    titre: str
    description: str = ""
    attendu: str = ""
    point: str | None = None
    """Code du point du guide où le défaut a été constaté."""
    origine: OrigineRetour = OrigineRetour.PORTEUR


def refus_de_validation(essais: Mapping[str, str], retours: Iterable[Retour]) -> str | None:
    """Pourquoi la livraison ne peut pas être validée en l'état ; `None` si elle le peut.

    Les réserves relevées par la recette finale n'empêchent pas de valider : elles figurent au
    rapport.
    """
    du_porteur = sum(1 for r in retours if r.origine is OrigineRetour.PORTEUR)
    if du_porteur:
        return (
            f"Vous avez {du_porteur} retour{'s' if du_porteur > 1 else ''} non "
            f"envoyé{'s' if du_porteur > 1 else ''} : envoyez-les ou supprimez-les avant de "
            "valider la livraison."
        )
    en_defaut = sorted(c for c, r in essais.items() if r == ResultatEssai.DEFAUT)
    if en_defaut:
        return (
            f"Le guide de test signale un défaut ({', '.join(en_defaut)}) : décrivez-le dans vos "
            "retours, ou changez le résultat du point, avant de valider la livraison."
        )
    return None


VALIDATION_SUSPENDUE = "La livraison n'est pas encore validée"


def validation_commentee(commentaire: str) -> str:
    """Un commentaire joint à « Valider » est peut-être une demande de changement : seul le
    porteur peut le dire, et rien n'est clôturé avant."""
    resume = couper(_une_ligne(commentaire), LONGUEUR_TITRE)
    return (
        f"{VALIDATION_SUSPENDUE} : votre commentaire « {resume} » est devenu un retour. S'il "
        "demande un changement, envoyez vos retours. Sinon, supprimez-le dans l'écran "
        "« Livraison », puis validez de nouveau."
    )


MOTIF_AUCUN_RETOUR = "Aucun retour à envoyer : ajoutez au moins un défaut ou une amélioration."

_LIBELLE_NATURE = {NatureRetour.DEFAUT: "Défaut", NatureRetour.AMELIORATION: "Amélioration"}


def fichier_retours(numero: int) -> str:
    return f"retours-{numero:02d}.md"


def _une_ligne(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def _bloc(texte: str) -> str:
    """Texte libre du porteur : ses titres Markdown ne deviennent pas ceux du fichier."""
    return re.sub(r"(?m)^(\s{0,3})(#+)", r"\1\\\2", texte.strip())


def rendre_retours(numero: int, version: str | None, commit: str, retours: Sequence[Retour]) -> str:
    """Section de spécification lue par le planificateur : un titre par retour."""
    livraison = f"livraison {numero}" + (f" ({version})" if version else "")
    lignes = [
        f"# Retours sur la {livraison}",
        "",
        f"Constatés sur le commit `{commit[:7]}`, à traiter par de nouvelles sessions.",
        "",
        "- Origine « porteur » : demande du porteur, qui complète la spécification et prime sur "
        "elle en cas d'écart.",
        "- Origine « vérification finale » : constat d'un agent, transmis avec l'accord du "
        "porteur. Il signale un écart à la spécification et ne la modifie pas.",
        "",
    ]
    for rang, r in enumerate(retours, start=1):
        lignes += [f"## Retour {rang} — {_une_ligne(r.titre)}", ""]
        lignes.append(f"- Nature : {_LIBELLE_NATURE[r.nature]}")
        du_porteur = r.origine is OrigineRetour.PORTEUR
        lignes.append(f"- Origine : {'porteur' if du_porteur else 'vérification finale'}")
        if r.point:
            lignes.append(f"- Point du guide de test : {r.point}")
        if r.attendu.strip():
            lignes.append(f"- Attendu : {_une_ligne(r.attendu)}")
        if r.description.strip():
            lignes += ["", _bloc(r.description)]
        lignes.append("")
    return "\n".join(lignes).rstrip() + "\n"


RETOURS_RETIRES = (
    "# Retours retirés\n\n"
    "Le porteur a renoncé à ces retours : le plan qui devait les traiter n'a pas été retenu. "
    "Il n'y a rien à planifier ici. L'historique Git garde leur texte.\n"
)
"""Remplace, dans la spécification, des retours envoyés puis abandonnés : sans cela, une
planification ultérieure lirait des demandes qui déclarent primer sur la spécification."""


LONGUEUR_TITRE = 120


def titre_court(defaut: DefautConstate, valeurs_secretes: Iterable[str] = ()) -> str:
    """Titre à écrire et à montrer, masqué avant d'être coupé (recette du lot 3, D2). Seul un
    constat repris en titre est coupé : son texte complet reste dans `obtenu`."""
    if defaut.titre != _une_ligne(defaut.obtenu):
        return masquer(defaut.titre, valeurs_secretes)
    return couper(defaut.titre, LONGUEUR_TITRE, valeurs_secretes)


def retour_du_defaut(defaut: DefautConstate, valeurs_secretes: Iterable[str] = ()) -> Retour:
    return Retour(
        NatureRetour.DEFAUT,
        titre_court(defaut, valeurs_secretes),
        f"Étapes : {defaut.etapes}\nObtenu : {defaut.obtenu}\nGravité : {defaut.gravite}",
        defaut.attendu,
        origine=OrigineRetour.RECETTE_FINALE,
    )


def defaut_du_critere(
    code: str, preuve: str, texte: str = "", *, finale: bool = True
) -> DefautConstate:
    """Critère bloquant non atteint : la raison d'un refus est un défaut comme un autre, dont
    le titre dit ce qui a été constaté."""
    constat = _une_ligne(preuve)
    return DefautConstate(
        titre=constat,  # coupé une fois masqué, avec les valeurs connues (`titre_court`)
        etapes=f"contrôle du critère{' par la vérification finale' if finale else f' {code}'}",
        attendu=_une_ligne(texte) or f"Le critère {code} est atteint.",
        obtenu=preuve,
        gravite="bloquant",
        critere=code,
    )


__all__ = [
    "DOSSIER_LIVRAISONS",
    "ETATS_OUVERTS",
    "FICHIERS_DE_VERSION",
    "MOTIF_AUCUN_RETOUR",
    "OPTIONS_RECETTE_EN_ECHEC",
    "OPTIONS_VALIDATION_LIVRAISON",
    "RETOURS_RETIRES",
    "VALIDATION_SUSPENDUE",
    "Choix",
    "DefautConstate",
    "EtatCloture",
    "NatureRetour",
    "OrigineRetour",
    "PointGuide",
    "ResultatEssai",
    "Retour",
    "SessionLivree",
    "Version",
    "VersionDeclaree",
    "choix_retenu",
    "commentaire_de",
    "completer_guide",
    "defaut_du_critere",
    "ecart_de_version",
    "fichier_retours",
    "lettre_de",
    "lire_version",
    "motif_non_ouvrable",
    "options_tag",
    "phrase_verification",
    "plan_execute",
    "proposer_tag",
    "refus_de_validation",
    "refus_du_nom",
    "rendre_retours",
    "retour_du_defaut",
    "titre_court",
    "validation_commentee",
    "version_declaree",
]
