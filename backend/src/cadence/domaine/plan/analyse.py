"""Analyse et validation du plan (`docs/FORMAT-PLAN.md`).

Le domaine reçoit des données déjà décodées (le YAML est lu par `cadence.persistance`) et
renvoie un `Plan` valide, ou lève `PlanInvalide` avec **toutes** les erreurs trouvées :
clés inconnues ou manquantes, types, numéros en double, dépendances et jalons
inexistants, critères absents ou mal numérotés, fichier de recette manquant, cycles.
"""

from collections.abc import Collection, Iterable, Mapping
from typing import Any

from cadence.domaine.plan.modele import (
    MOTIF_FICHIER_SESSION,
    MOTIF_JALON,
    MOTIF_NUMERO,
    MOTIF_PHASE,
    Critere,
    Environnement,
    ErreurPlan,
    JalonPlan,
    Phase,
    Plan,
    PlanInvalide,
    SessionPlan,
    cle_numero,
)

DELIMITEUR = "---"
CHEMIN_PLAN = "sessions/plan.yaml"

CLES_SESSION_OBLIGATOIRES = frozenset(
    {
        "numero",
        "titre",
        "phase",
        "environnement",
        "complexite",
        "fichiers_declares",
        "criteres",
    }
)
CLES_SESSION_FACULTATIVES = frozenset(
    {"depend_de", "jalons", "precision_environnement", "secrets", "recette"}
)
CLES_PLAN_OBLIGATOIRES = frozenset({"projet", "phases"})
CLES_PLAN_FACULTATIVES = frozenset({"jalons", "suites"})


def separer_entete(texte: str) -> tuple[str, str] | None:
    """Sépare l'en-tête YAML (entre deux lignes `---` en tête de fichier) du corps.

    Renvoie `None` si le fichier ne commence pas par un en-tête fermé.
    """
    lignes = texte.removeprefix("﻿").replace("\r\n", "\n").split("\n")
    if not lignes or lignes[0].rstrip() != DELIMITEUR:
        return None
    for indice in range(1, len(lignes)):
        if lignes[indice].rstrip() == DELIMITEUR:
            return "\n".join(lignes[1:indice]), "\n".join(lignes[indice + 1 :])
    return None


class _Lecteur:
    """Lit les champs d'un objet décodé en accumulant les erreurs d'un fichier."""

    def __init__(self, fichier: str, erreurs: list[ErreurPlan]) -> None:
        self.fichier = fichier
        self.erreurs = erreurs

    def erreur(self, message: str) -> None:
        self.erreurs.append(ErreurPlan(self.fichier, message))

    def objet(
        self, donnees: object, obligatoires: frozenset[str], facultatives: frozenset[str]
    ) -> dict[str, Any] | None:
        if not isinstance(donnees, dict):
            self.erreur("l'en-tête doit être un dictionnaire de clés YAML")
            return None
        cles = {str(cle) for cle in donnees}
        for cle in sorted(obligatoires - cles):
            self.erreur(f"clé obligatoire absente : `{cle}`")
        for cle in sorted(cles - obligatoires - facultatives):
            self.erreur(f"clé inconnue : `{cle}`")
        return {str(cle): valeur for cle, valeur in donnees.items()}

    def texte(self, donnees: Mapping[str, Any], cle: str, facultatif: bool = False) -> str | None:
        valeur = donnees.get(cle)
        if valeur is None:
            if not facultatif and cle in donnees:
                self.erreur(f"`{cle}` est vide")
            return None
        if not isinstance(valeur, str) or not valeur.strip():
            self.erreur(f"`{cle}` doit être un texte non vide")
            return None
        return valeur.strip()

    def numero(self, valeur: object, contexte: str) -> str | None:
        if not isinstance(valeur, str):
            self.erreur(
                f"{contexte} `{valeur}` doit être un texte entre guillemets "
                f'(ex. "05"), sinon YAML le lit comme un nombre'
            )
            return None
        if MOTIF_NUMERO.match(valeur) is None:
            self.erreur(f"{contexte} `{valeur}` invalide : deux chiffres et une lettre facultative")
            return None
        return valeur

    def liste_textes(self, donnees: Mapping[str, Any], cle: str) -> tuple[str, ...]:
        valeur = donnees.get(cle)
        if valeur is None:
            return ()
        if not isinstance(valeur, list) or not all(
            isinstance(element, str) and element.strip() for element in valeur
        ):
            self.erreur(f"`{cle}` doit être une liste de textes non vides")
            return ()
        elements = tuple(element.strip() for element in valeur)
        for doublon in sorted({e for e in elements if elements.count(e) > 1}):
            self.erreur(f"`{cle}` contient `{doublon}` en double")
        return elements


def _analyser_criteres(lecteur: _Lecteur, valeur: object) -> tuple[Critere, ...]:
    if not isinstance(valeur, dict) or not valeur:
        lecteur.erreur(
            "`criteres` doit lister au moins un critère, numéroté à partir de 1 (`1: texte`)"
        )
        return ()
    criteres: list[Critere] = []
    for numero, texte in valeur.items():
        if not isinstance(numero, int) or isinstance(numero, bool) or numero < 1:
            lecteur.erreur(f"critère `{numero}` : le numéro doit être un entier ≥ 1")
            continue
        if not isinstance(texte, str) or not texte.strip():
            lecteur.erreur(f"critère {numero} : texte vide")
            continue
        criteres.append(Critere(numero, texte.strip()))
    criteres.sort(key=lambda critere: critere.numero)
    numeros = [critere.numero for critere in criteres]
    if numeros and numeros != list(range(1, len(numeros) + 1)):
        lecteur.erreur(
            f"critères numérotés {numeros} : la numérotation doit être 1, 2, 3… sans trou"
        )
    return tuple(criteres)


def _analyser_fichiers(lecteur: _Lecteur, donnees: Mapping[str, Any]) -> tuple[str, ...]:
    fichiers = lecteur.liste_textes(donnees, "fichiers_declares")
    if "fichiers_declares" in donnees and not fichiers:
        lecteur.erreur("`fichiers_declares` doit lister au moins un fichier ou dossier")
    for fichier in fichiers:
        if fichier.startswith("/") or ".." in fichier.split("/"):
            lecteur.erreur(f"fichier déclaré `{fichier}` : chemin relatif au dépôt attendu")
    return fichiers


def _analyser_session(
    chemin: str, donnees_brutes: object, erreurs: list[ErreurPlan]
) -> SessionPlan | None:
    lecteur = _Lecteur(chemin, erreurs)
    nb_erreurs = len(erreurs)
    fichier = MOTIF_FICHIER_SESSION.match(chemin)
    if fichier is None:
        lecteur.erreur("nom de fichier attendu : `sessions/NN-nom.md` (minuscules et tirets)")
    donnees = lecteur.objet(donnees_brutes, CLES_SESSION_OBLIGATOIRES, CLES_SESSION_FACULTATIVES)
    if donnees is None:
        return None

    numero = lecteur.numero(donnees.get("numero"), "numéro") if "numero" in donnees else None
    if numero is not None and fichier is not None and fichier.group(1) != numero:
        lecteur.erreur(f"le numéro `{numero}` ne correspond pas au nom du fichier")
    titre = lecteur.texte(donnees, "titre")
    phase = donnees.get("phase")
    if "phase" in donnees and (not isinstance(phase, str) or not MOTIF_PHASE.match(phase)):
        lecteur.erreur(f'phase `{phase}` invalide : code court entre guillemets (ex. "A")')
        phase = None

    environnement: Environnement | None = None
    if "environnement" in donnees:
        try:
            environnement = Environnement(donnees["environnement"])
        except ValueError:
            valeurs = ", ".join(e.value for e in Environnement)
            lecteur.erreur(
                f"environnement `{donnees['environnement']}` inconnu (valeurs : {valeurs})"
            )
    precision = lecteur.texte(donnees, "precision_environnement", facultatif=True)

    complexite = donnees.get("complexite")
    if "complexite" in donnees and (
        not isinstance(complexite, int) or isinstance(complexite, bool) or not 1 <= complexite <= 3
    ):
        lecteur.erreur(f"complexité `{complexite}` invalide : entier de 1 à 3")
        complexite = None

    depend_de: list[str] = []
    brutes = donnees.get("depend_de")
    if brutes is not None and not isinstance(brutes, list):
        lecteur.erreur("`depend_de` doit être une liste de numéros")
    for element in brutes if isinstance(brutes, list) else []:
        dependance = lecteur.numero(element, "dépendance")
        if dependance is None:
            continue
        if dependance in depend_de:
            lecteur.erreur(f"dépendance `{dependance}` en double")
        elif dependance == numero:
            lecteur.erreur("une session ne peut pas dépendre d'elle-même")
        else:
            depend_de.append(dependance)

    jalons = lecteur.liste_textes(donnees, "jalons")
    for jalon in jalons:
        if MOTIF_JALON.match(jalon) is None:
            lecteur.erreur(f"jalon `{jalon}` invalide : code de la forme `H01`")
    secrets = lecteur.liste_textes(donnees, "secrets")
    fichiers_declares = _analyser_fichiers(lecteur, donnees)
    criteres = _analyser_criteres(lecteur, donnees.get("criteres")) if "criteres" in donnees else ()

    recette = lecteur.texte(donnees, "recette", facultatif=True)
    if recette is None and fichier is not None:
        recette = chemin.removesuffix(".md") + ".recette.md"

    if (
        len(erreurs) > nb_erreurs
        or numero is None
        or titre is None
        or not isinstance(phase, str)
        or environnement is None
        or not isinstance(complexite, int)
        or fichier is None
        or recette is None
    ):
        return None
    return SessionPlan(
        numero=numero,
        nom=fichier.group(2),
        titre=titre,
        phase=phase,
        chemin=chemin,
        recette=recette,
        environnement=environnement,
        precision_environnement=precision,
        complexite=complexite,
        fichiers_declares=fichiers_declares,
        criteres=criteres,
        depend_de=tuple(depend_de),
        jalons=jalons,
        secrets=secrets,
    )


def _analyser_entete_plan(
    chemin: str, donnees_brutes: object, erreurs: list[ErreurPlan]
) -> tuple[str, tuple[Phase, ...], tuple[JalonPlan, ...], tuple[str, ...]]:
    lecteur = _Lecteur(chemin, erreurs)
    donnees = lecteur.objet(donnees_brutes, CLES_PLAN_OBLIGATOIRES, CLES_PLAN_FACULTATIVES)
    if donnees is None:
        return "", (), (), ()
    projet = lecteur.texte(donnees, "projet") or ""

    phases: list[Phase] = []
    brutes = donnees.get("phases")
    if "phases" in donnees and (not isinstance(brutes, list) or not brutes):
        lecteur.erreur("`phases` doit lister au moins une phase")
    for indice, brute in enumerate(brutes if isinstance(brutes, list) else [], start=1):
        sous = _Lecteur(f"{chemin} (phase {indice})", erreurs)
        phase = sous.objet(brute, frozenset({"code", "titre"}), frozenset({"objectif"}))
        if phase is None:
            continue
        code = phase.get("code")
        if not isinstance(code, str) or MOTIF_PHASE.match(code) is None:
            sous.erreur(f'code de phase `{code}` invalide : code court entre guillemets ("A")')
            continue
        if any(p.code == code for p in phases):
            sous.erreur(f"phase `{code}` en double")
            continue
        titre = sous.texte(phase, "titre")
        if titre is not None:
            phases.append(Phase(code, titre, sous.texte(phase, "objectif", facultatif=True)))

    jalons: list[JalonPlan] = []
    bruts = donnees.get("jalons")
    if bruts is not None and not isinstance(bruts, list):
        lecteur.erreur("`jalons` doit être une liste")
    for indice, brut in enumerate(bruts if isinstance(bruts, list) else [], start=1):
        sous = _Lecteur(f"{chemin} (jalon {indice})", erreurs)
        jalon = sous.objet(brut, frozenset({"code", "objet"}), frozenset())
        if jalon is None:
            continue
        code = jalon.get("code")
        if not isinstance(code, str) or MOTIF_JALON.match(code) is None:
            sous.erreur(f"code de jalon `{code}` invalide : forme `H01`")
            continue
        if any(j.code == code for j in jalons):
            sous.erreur(f"jalon `{code}` en double")
            continue
        objet = sous.texte(jalon, "objet")
        if objet is not None:
            jalons.append(JalonPlan(code, objet))

    suites = lecteur.liste_textes(donnees, "suites")
    return projet, tuple(phases), tuple(jalons), suites


def trouver_cycles(graphe: Mapping[str, Iterable[str]]) -> list[tuple[str, ...]]:
    """Cycles du graphe de dépendances, chacun nommé une fois et fermé sur son départ.

    Parcours en profondeur déterministe (numéros triés) ; chaque arc retour donne un
    cycle, présenté à partir de son plus petit numéro : `("03", "05", "03")`.
    """
    blanc, gris, noir = 0, 1, 2
    couleur = dict.fromkeys(graphe, blanc)
    pile: list[str] = []
    cycles: set[tuple[str, ...]] = set()

    def visiter(noeud: str) -> None:
        couleur[noeud] = gris
        pile.append(noeud)
        for voisin in sorted(graphe.get(noeud, ()), key=cle_numero):
            if voisin not in couleur:
                continue
            if couleur[voisin] == gris:
                cycle = pile[pile.index(voisin) :]
                debut = cycle.index(min(cycle, key=cle_numero))
                tourne = cycle[debut:] + cycle[:debut]
                cycles.add((*tourne, tourne[0]))
            elif couleur[voisin] == blanc:
                visiter(voisin)
        pile.pop()
        couleur[noeud] = noir

    for noeud in sorted(graphe, key=cle_numero):
        if couleur[noeud] == blanc:
            visiter(noeud)
    return sorted(cycles, key=lambda cycle: [cle_numero(n) for n in cycle])


def analyser_plan(
    entete_plan: object,
    entetes_sessions: Mapping[str, object],
    fichiers_presents: Collection[str],
    chemin_plan: str = CHEMIN_PLAN,
) -> Plan:
    """Valide le plan entier et le renvoie, ou lève `PlanInvalide` avec toutes les erreurs.

    `entetes_sessions` associe le chemin de chaque fichier `sessions/NN-nom.md` (relatif
    à la racine du dépôt) à son en-tête décodé ; `fichiers_presents` sert à vérifier les
    fichiers de recette.
    """
    erreurs: list[ErreurPlan] = []
    projet, phases, jalons, suites = _analyser_entete_plan(chemin_plan, entete_plan, erreurs)
    sessions: dict[str, SessionPlan] = {}
    for chemin in sorted(entetes_sessions):
        session = _analyser_session(chemin, entetes_sessions[chemin], erreurs)
        if session is None:
            continue
        if session.numero in sessions:
            autre = sessions[session.numero].chemin
            erreurs.append(ErreurPlan(chemin, f"numéro `{session.numero}` déjà pris par {autre}"))
            continue
        sessions[session.numero] = session

    codes_phases = {phase.code for phase in phases}
    codes_jalons = {jalon.code for jalon in jalons}
    for session in sessions.values():
        if codes_phases and session.phase not in codes_phases:
            erreurs.append(ErreurPlan(session.chemin, f"phase `{session.phase}` non déclarée"))
        for dependance in session.depend_de:
            if dependance not in sessions:
                erreurs.append(
                    ErreurPlan(session.chemin, f"dépend de `{dependance}`, session inexistante")
                )
        for jalon in session.jalons:
            if jalon not in codes_jalons:
                erreurs.append(ErreurPlan(session.chemin, f"jalon `{jalon}` non déclaré"))
        if session.recette not in fichiers_presents:
            erreurs.append(
                ErreurPlan(session.chemin, f"fichier de recette absent : {session.recette}")
            )
    if not entetes_sessions:
        erreurs.append(ErreurPlan("sessions/", "aucun fichier de session"))

    graphe = {numero: session.depend_de for numero, session in sessions.items()}
    for cycle in trouver_cycles(graphe):
        premier = sessions[cycle[0]].chemin
        erreurs.append(ErreurPlan(premier, f"cycle de dépendances : {' → '.join(cycle)}"))

    if erreurs:
        raise PlanInvalide(tuple(erreurs))
    return Plan(
        projet=projet,
        phases=phases,
        jalons=jalons,
        sessions=tuple(sorted(sessions.values(), key=lambda s: cle_numero(s.numero))),
        suites=suites,
    )
