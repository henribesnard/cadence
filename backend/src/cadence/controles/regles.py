"""Les contrôles après passe, en fonctions pures (`spec` § 3.5, 2.9, 3.7).

Chaque contrôle reçoit des faits (lus sur le dépôt ou rendus par un outil) et rend un
`ResultatControle` : réussi ou en échec, avec son motif. Aucune entrée-sortie, aucun appel
à un modèle : la décision est du code testé (`spec` § 1.4, principe 3).

Un fait indisponible (artefact JUnit absent, outil en erreur) fait **échouer** le contrôle :
Cadence ne laisse pas avancer une PR qu'il n'a pas pu vérifier.
"""

import posixpath
import re
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import replace

from cadence.controles.modele import (
    AnalyseDependances,
    BilanControles,
    ComptageTests,
    DonneesControles,
    FichierModifie,
    Fuite,
    NomControle,
    ResultatControle,
    Vulnerabilite,
)
from cadence.domaine.alertes import SUFFIXE_NON_NOMMEES, Alerte
from cadence.domaine.etats.gardes import est_rapport_de, fichiers_interdits
from cadence.domaine.perimetre import dans_zone

PLAFOND_DIFF_DEFAUT = 5000
"""Lignes ajoutées plus supprimées au-delà desquelles une PR est jugée trop grosse."""

SEUIL_CRITIQUE = 9.0
"""Score CVSS à partir duquel une vulnérabilité est critique (échelle CVSS v3 et v4)."""

DETAILS_MAX = 20
"""Nombre maximal de détails gardés par contrôle (le motif donne le total)."""

NOMS_MANIFESTES: frozenset[str] = frozenset(
    {
        "conan.lock",
        "package_config.json",
        "pubspec.lock",
        "mix.lock",
        "go.mod",
        "cabal.project.freeze",
        "stack.yaml.lock",
        "buildscript-gradle.lockfile",
        "gradle.lockfile",
        "verification-metadata.xml",
        "pom.xml",
        "bun.lock",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "deps.json",
        "packages.config",
        "packages.lock.json",
        "composer.lock",
        "Pipfile.lock",
        "poetry.lock",
        "requirements.txt",
        "pdm.lock",
        "pylock.toml",
        "uv.lock",
        "renv.lock",
        "Gemfile.lock",
        "gems.locked",
        "Cargo.lock",
    }
)
"""Fichiers de dépendances lus par osv-scanner 2.7.1 (sa page « supported languages »)."""

ARTEFACT_JUNIT_DEFAUT = "junit"
"""Nom par défaut de l'artefact de CI qui contient les rapports JUnit (RG-08, ADR 0013) ;
réglable par `CADENCE_CONTROLES_ARTEFACT_JUNIT`. Rappelé aux agents dans `AGENTS.md`."""

TITRES_RAPPORT_DEFAUT: tuple[str, ...] = (
    "État à la fin de la session",
    "Ce qui a été fait",
    "Critères d'acceptation",
    "Écarts par rapport au prompt de session",
    "Non vérifié / hypothèses",
    "Problèmes rencontrés",
    "Prochaine étape",
)
"""Titres de `rapports/MODELE.md` de Cadence, quand le dépôt du projet n'en a pas."""

_TITRE_2 = re.compile(r"^##\s+(.+?)\s*#*\s*$")


def _limiter(details: Sequence[str]) -> tuple[str, ...]:
    if len(details) <= DETAILS_MAX:
        return tuple(details)
    return (*details[:DETAILS_MAX], f"… et {len(details) - DETAILS_MAX} autre(s)")


def _reussi(nom: NomControle, motif: str, details: Sequence[str] = ()) -> ResultatControle:
    return ResultatControle(nom, True, motif, _limiter(details))


def _avec_mention(details: Sequence[str], mention: str) -> tuple[str, ...]:
    """Détails limités, puis ce que le porteur a déjà écarté : jamais mêlé à ce qu'il juge."""
    return (*_limiter(details), *([mention] if mention else []))


def _echec(
    nom: NomControle, motif: str, details: Sequence[str] = (), mention: str = ""
) -> ResultatControle:
    return ResultatControle(nom, False, motif, _avec_mention(details, mention))


def _alerte(
    nom: NomControle,
    motif: str,
    alertes: Sequence[Alerte],
    ecartees: Sequence[Alerte],
    autres_details: Sequence[str] = (),
) -> ResultatControle:
    """Échec avec alerte Sécurité.

    Seules les alertes que les détails nomment sont écartables : le porteur ne peut pas
    déclarer fausse une alerte qu'il n'a pas vue (détails limités à `DETAILS_MAX`).
    """
    nommees = tuple(alertes[:DETAILS_MAX])
    if reste := len(alertes) - len(nommees):
        nommees += (Alerte("", f"{nom.libelle} : {reste} {SUFFIXE_NON_NOMMEES}"),)
    return ResultatControle(
        nom,
        False,
        motif,
        _avec_mention(
            [*(a.libelle for a in alertes), *autres_details], _mention_ecartees(ecartees)
        ),
        alerte_securite=True,
        alertes=nommees,
        ecartees=tuple(ecartees),
    )


def _alerte_secret(fuite: Fuite) -> Alerte:
    return Alerte(fuite.empreinte, f"{fuite.fichier}:{fuite.ligne} ({fuite.regle})")


def _faille(v: Vulnerabilite) -> str:
    severite = v.severite if v.severite is not None else "?"
    return f"{v.paquet} : {v.identifiant} (CVSS {severite})"


def _alerte_faille(v: Vulnerabilite) -> Alerte:
    return Alerte(v.empreinte, _faille(v), secret=False)


def chemins_touches(
    fichiers: Iterable[FichierModifie], numero: str | None = None
) -> tuple[str, ...]:
    """Chemins modifiés par la PR, anciens chemins des renommages compris.

    Avec `numero`, sans le rapport de recette de la session : sur une passe de correction,
    il a été poussé par l'agent de recette, comme le prévoit le processus (`spec` § 2.5) ;
    `regles.evenement_de_fin` l'écarte de même pour RG-09.
    """
    chemins = {f.chemin for f in fichiers}
    chemins |= {f.ancien_chemin for f in fichiers if f.ancien_chemin}
    if numero is not None:
        chemins = {c for c in chemins if not est_rapport_de(c, numero, recette=True)}
    return tuple(sorted(chemins))


def est_manifeste(chemin: str) -> bool:
    """Fichier de dépendances lu par osv-scanner (d'après son nom)."""
    return posixpath.basename(chemin) in NOMS_MANIFESTES


# --- Les contrôles -------------------------------------------------------------------------


def controle_perimetre(
    fichiers: Sequence[FichierModifie], zones: Sequence[str], numero: str
) -> ResultatControle:
    """Diff limité aux zones déclarées de la session, plus son propre rapport."""
    nom = NomControle.PERIMETRE
    if not zones:
        return _echec(nom, "aucune zone de fichiers déclarée pour la session")
    chemins = chemins_touches(fichiers, numero)
    hors = [
        c
        for c in chemins
        if not est_rapport_de(c, numero, recette=False) and not any(dans_zone(c, z) for z in zones)
    ]
    if hors:
        return _echec(nom, f"{len(hors)} fichier(s) hors des zones déclarées", hors)
    return _reussi(nom, f"{len(chemins)} fichier(s), tous dans les zones")


def controle_plan_et_journal(fichiers: Sequence[FichierModifie], numero: str) -> ResultatControle:
    """RG-09 : ni le plan, ni le journal, ni les rapports des autres sessions."""
    nom = NomControle.PLAN_ET_JOURNAL
    interdits = fichiers_interdits(chemins_touches(fichiers, numero), numero)
    if interdits:
        return _echec(nom, f"{len(interdits)} fichier(s) interdit(s) modifié(s)", interdits)
    return _reussi(nom, "aucun fichier de plan ou de journal modifié")


def _sans_parametre(identifiant: str) -> str:
    """`classe::nom[valeur]` → `classe::nom` : adapter la valeur d'un cas n'efface pas le test."""
    return identifiant.split("[", 1)[0]


def _disparus_des_fichiers(
    avant: ComptageTests, apres: ComptageTests, fichiers: Sequence[str]
) -> list[str]:
    """Tests de ces fichiers qui ne s'exécutent plus, ou qui ont perdu des cas (`parametrize`,
    RL-1). L'artefact JUnit nomme le module (`tests.test_export::…`) ou le chemin : le nom du
    fichier suffit à les reconnaître."""
    noms = [posixpath.splitext(posixpath.basename(f))[0] for f in fichiers]
    presents = Counter(_sans_parametre(i) for i in apres.identifiants)
    return [
        nom if not presents[nom] else f"{nom} ({cas} cas avant, {presents[nom]} après)"
        for nom, cas in sorted(Counter(_sans_parametre(i) for i in avant.identifiants).items())
        if presents[nom] < cas and any(n in nom for n in noms)
    ]


def controle_nombre_de_tests(
    avant: ComptageTests | str, apres: ComptageTests | str, autorises: Sequence[str] = ()
) -> ResultatControle:
    """RG-08 : le nombre de tests exécutés ne baisse pas (artefact JUnit de la CI).

    Un test renommé ne compte pas comme une baisse ; un test supprimé ou marqué `skipped`,
    si. Les tests disparus sont nommés dans les détails.

    `autorises` : fichiers que le porteur a autorisés en plus des zones (DP-12). Leurs tests
    s'adaptent sans changer de nom : aucun ne disparaît ni ne perd de cas, même compensé ailleurs.
    """
    nom = NomControle.NOMBRE_DE_TESTS
    if isinstance(apres, str):
        return _echec(nom, f"tests de la PR illisibles : {apres}")
    if isinstance(avant, str):
        return _echec(nom, f"tests de référence illisibles : {avant}")
    disparus = sorted(avant.identifiants - apres.identifiants)
    resume = f"{avant.executes} test(s) exécuté(s) avant, {apres.executes} après"
    if apres.executes < avant.executes:
        details = [f"disparu ou ignoré : {t}" for t in disparus]
        if apres.ignores > avant.ignores:
            details.insert(0, f"tests ignorés : {avant.ignores} avant, {apres.ignores} après")
        return _echec(nom, f"RG-08 : {resume}", details)
    if retires := _disparus_des_fichiers(avant, apres, autorises):
        return _echec(
            nom,
            f"RG-08 : {len(retires)} test(s) disparu(s) d'un fichier autorisé par le porteur ; "
            "un test s'y adapte, sans être supprimé, ignoré ni renommé, et garde tous ses cas",
            [f"disparu ou ignoré : {t}" for t in retires],
        )
    return _reussi(nom, resume)


def _mention_ecartees(ecartees: Sequence[Alerte]) -> str:
    """Trace lisible des alertes écartées : elles ne disparaissent jamais en silence."""
    if not ecartees:
        return ""
    return (
        f"{len(ecartees)} alerte(s) déjà écartée(s) par le porteur (faux positif vérifié) : "
        + ", ".join(_limiter([a.libelle for a in ecartees]))
    )


def _reussi_malgre(
    nom: NomControle, motif: str, ecartees: Sequence[Alerte], details: Sequence[str] = ()
) -> ResultatControle:
    """Réussite où figurent les alertes écartées par le porteur, s'il y en a."""
    if ecartees:
        motif = f"{motif} ; {_mention_ecartees(ecartees)}"
    return replace(_reussi(nom, motif, details), ecartees=tuple(ecartees))


def controle_secrets(
    fuites: Sequence[Fuite] | str, ecartees: Collection[str] = ()
) -> ResultatControle:
    """Recherche de secrets (gitleaks) sur les lignes ajoutées ; un secret → alerte Sécurité.

    `ecartees` : empreintes des alertes déclarées fausses par le porteur pour cette session.
    """
    nom = NomControle.SECRETS
    if isinstance(fuites, str):
        return _echec(nom, f"recherche impossible : {fuites}")
    alertes = [_alerte_secret(f) for f in fuites]
    tues = [a for a in alertes if a.empreinte and a.empreinte in ecartees]
    restantes = [a for a in alertes if a not in tues]
    if restantes:
        return _alerte(nom, f"{len(restantes)} secret(s) détecté(s) dans le diff", restantes, tues)
    return _reussi_malgre(nom, "aucun secret détecté dans les lignes ajoutées", tues)


def controle_dependances(
    manifestes_modifies: bool, analyse: AnalyseDependances | str, ecartees: Collection[str] = ()
) -> ResultatControle:
    """Nouvelles dépendances listées et vérifiées (osv-scanner).

    Échec si une nouvelle dépendance a une vulnérabilité connue ; alerte Sécurité si l'une
    d'elles est critique (CVSS ≥ 9). Les vulnérabilités déjà présentes sur la base ne sont
    pas imputées à la passe, ni celles que le porteur a écartées (`ecartees`).
    """
    nom = NomControle.DEPENDANCES
    if not manifestes_modifies:
        return _reussi(nom, "aucun fichier de dépendances modifié")
    if isinstance(analyse, str):
        return _echec(nom, f"analyse impossible : {analyse}")
    nouvelles = sorted(analyse.paquets_apres - analyse.paquets_avant)
    trouvees = sorted(
        (v for v in analyse.vulnerabilites if v.paquet in set(nouvelles)),
        key=lambda v: (-(v.severite or 0), v.paquet, v.identifiant),
    )
    vulnerables = [v for v in trouvees if v.empreinte not in ecartees]
    tues = [_alerte_faille(v) for v in trouvees if v.empreinte in ecartees]
    critiques = [v for v in vulnerables if v.severite is not None and v.severite >= SEUIL_CRITIQUE]
    liste = [f"nouvelle : {p}" for p in nouvelles]
    if vulnerables:
        motif = f"{len(vulnerables)} vulnérabilité(s) connue(s) dans les nouvelles dépendances"
        if critiques:
            motif += f", dont {len(critiques)} critique(s)"
            # Les autres vulnérabilités se corrigent : elles ne sont pas écartables.
            autres = [_faille(v) for v in vulnerables if v not in critiques]
            return _alerte(
                nom, motif, [_alerte_faille(v) for v in critiques], tues, [*autres, *liste]
            )
        mention = _mention_ecartees(tues)
        return replace(
            _echec(nom, motif, [*map(_faille, vulnerables), *liste], mention), ecartees=tuple(tues)
        )
    motif = f"{len(nouvelles)} nouvelle(s) dépendance(s), sans vulnérabilité"
    return _reussi_malgre(nom, motif, tues, liste)


def controle_taille_du_diff(
    fichiers: Sequence[FichierModifie], plafond: int = PLAFOND_DIFF_DEFAUT
) -> ResultatControle:
    """Lignes ajoutées plus supprimées sous le plafond ; fichiers de dépendances exclus."""
    nom = NomControle.TAILLE_DU_DIFF
    total = sum(f.ajouts + f.suppressions for f in fichiers if not est_manifeste(f.chemin))
    motif = f"{total} ligne(s) modifiée(s) pour un plafond de {plafond}"
    if total > plafond:
        return _echec(nom, motif)
    return _reussi(nom, motif)


def titres_du_modele(modele: str | None) -> tuple[str, ...]:
    """Titres de niveau 2 (`## …`) du modèle de rapport, ou ceux du modèle de Cadence."""
    if modele is None:
        return TITRES_RAPPORT_DEFAUT
    titres = tuple(m.group(1) for ligne in modele.splitlines() if (m := _TITRE_2.match(ligne)))
    return titres or TITRES_RAPPORT_DEFAUT


def _normaliser(titre: str) -> str:
    return " ".join(titre.split()).casefold()


def controle_rapport(rapport: tuple[str, str] | None, modele: str | None) -> ResultatControle:
    """Rapport `rapports/NN-….md` présent et conforme au modèle : tous ses titres `##`."""
    nom = NomControle.RAPPORT
    if rapport is None:
        return _echec(nom, "rapport de la session absent de la PR (rapports/NN-nom.md)")
    chemin, contenu = rapport
    presents = {
        _normaliser(m.group(1)) for ligne in contenu.splitlines() if (m := _TITRE_2.match(ligne))
    }
    manquants = [t for t in titres_du_modele(modele) if _normaliser(t) not in presents]
    if manquants:
        details = [f"section absente : {t}" for t in manquants]
        return _echec(nom, f"{chemin} : {len(manquants)} section(s) du modèle absente(s)", details)
    return _reussi(nom, f"{chemin} présent et conforme au modèle")


def _controle_des_rapports(donnees: DonneesControles) -> ResultatControle:
    """Un rapport de la session au moins est conforme au modèle."""
    premier = controle_rapport(donnees.rapport, donnees.modele_rapport)
    if premier.reussi:
        return premier
    for autre in donnees.autres_rapports:
        resultat = controle_rapport(autre, donnees.modele_rapport)
        if resultat.reussi:
            return resultat
    return premier


def _nb_tests(comptage: ComptageTests | str) -> int | None:
    return None if isinstance(comptage, str) else comptage.executes


# --- Tous les contrôles ---------------------------------------------------------------------


def evaluer(
    donnees: DonneesControles,
    zones: Sequence[str],
    numero: str,
    fuites: Sequence[Fuite] | str,
    analyse: AnalyseDependances | str,
    plafond_diff: int = PLAFOND_DIFF_DEFAUT,
    alertes_ecartees: Collection[str] = (),
    fichiers_autorises: Sequence[str] = (),
) -> BilanControles:
    """Tous les contrôles après passe, dans l'ordre de `NomControle`."""
    return BilanControles(
        (
            controle_perimetre(donnees.fichiers, zones, numero),
            controle_plan_et_journal(donnees.fichiers, numero),
            controle_nombre_de_tests(donnees.tests_avant, donnees.tests_apres, fichiers_autorises),
            controle_secrets(fuites, alertes_ecartees),
            controle_dependances(bool(donnees.manifestes), analyse, alertes_ecartees),
            controle_taille_du_diff(donnees.fichiers, plafond_diff),
            _controle_des_rapports(donnees),
        ),
        nb_tests_avant=_nb_tests(donnees.tests_avant),
        nb_tests_apres=_nb_tests(donnees.tests_apres),
    )
