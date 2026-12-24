"""Planificateur simulé scripté (session 22) : critique et plan tirés d'une spécification.

L'agent simulé ne sait pas lire une spécification libre : il lit une spécification
d'exemple écrite selon une convention simple, déposée sur `main` du faux dépôt sous
`spec/` :

    ## E1 — Titre de l'exigence
    Dépend de : E2, E3            (facultatif)
    Critère : texte vérifiable     (une ligne par critère ; aucune → « manque » signalé)

Il en tire, de façon déterministe, le rapport de critique (`sessions/critique.yaml`) puis le
plan (`sessions/plan.yaml`, une session et une recette par exigence), au format de la
session 05. Les comportements du scénario injectent les cas d'essai : question bloquante,
plan avec un cycle, critère non testable. L'étape (critique ou plan) est lue dans le prompt
rendu, comme le ferait un agent réel.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass

import yaml

from cadence.domaine.planification import critere_testable

ENTETE_EXIGENCE = re.compile(r"^##\s+(?P<code>E\d+)\s+[—-]\s+(?P<titre>.+?)\s*$")
DEPEND_DE = re.compile(r"^Dépend de\s*:\s*(?P<liste>.+)$")
CRITERE = re.compile(r"^Critère\s*:\s*(?P<texte>.+)$")
REPONSE = re.compile(r"^- (?P<code>Q\d+) — .+? : (?P<reponse>.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Exigence:
    code: str
    titre: str
    depend_de: tuple[str, ...]
    criteres: tuple[str, ...]


RETOUR = re.compile(r"^##\s+Retour\s+\d+\s+[—-]\s+(?P<titre>.+?)\s*$")
ATTENDU = re.compile(r"^- Attendu\s*:\s*(?P<texte>.+)$")


def lire_retours(specification: Mapping[str, str], suivante: int) -> tuple[Exigence, ...]:
    """Retours du porteur (`retours-NN.md`, session 29) : une exigence de plus par retour,
    numérotée après celles du plan ; les retours plus anciens gardent leur numéro."""
    exigences: list[Exigence] = []
    for chemin, texte in sorted(specification.items()):
        if re.search(r"(^|/)retours-\d+\.md$", chemin) is None:
            continue
        for bloc in re.split(r"(?m)^(?=## Retour )", texte)[1:]:
            entete = RETOUR.match(bloc.splitlines()[0])
            assert entete is not None  # noqa: S101 (bloc découpé sur ce titre)
            attendus = [a["texte"] for ligne in bloc.splitlines() if (a := ATTENDU.match(ligne))]
            exigences.append(
                Exigence(
                    f"E{suivante + len(exigences)}",
                    entete["titre"],
                    (),
                    tuple(a for a in attendus if critere_testable(a) is None),
                )
            )
    return tuple(exigences)


def lire_exigences(specification: Mapping[str, str]) -> tuple[Exigence, ...]:
    """Exigences des fichiers `spec/*.md`, dans l'ordre des fichiers puis du texte."""
    exigences: list[Exigence] = []
    for _, texte in sorted(specification.items()):
        courante: dict[str, object] | None = None
        for ligne in texte.splitlines():
            if entete := ENTETE_EXIGENCE.match(ligne):
                if courante is not None:
                    exigences.append(_exigence(courante))
                courante = {"code": entete["code"], "titre": entete["titre"], "dep": [], "cr": []}
            elif courante is not None and (dep := DEPEND_DE.match(ligne)):
                courante["dep"] = [d.strip() for d in dep["liste"].split(",") if d.strip()]
            elif courante is not None and (critere := CRITERE.match(ligne)):
                courante["cr"].append(critere["texte"].strip())  # type: ignore[attr-defined]
        if courante is not None:
            exigences.append(_exigence(courante))
    suivante = max((int(e.code[1:]) for e in exigences), default=0) + 1
    return (*exigences, *lire_retours(specification, suivante))


def _exigence(brut: dict[str, object]) -> Exigence:
    return Exigence(
        str(brut["code"]),
        str(brut["titre"]),
        tuple(brut["dep"]),  # type: ignore[arg-type]
        tuple(brut["cr"]),  # type: ignore[arg-type]
    )


def _slug(texte: str) -> str:
    ascii_ = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return "-".join(re.findall(r"[a-z0-9]+", ascii_)[:4]) or "session"


def etape_du_prompt(prompt: str) -> str:
    """`critique` ou `plan`, d'après le titre du prompt rendu (`planification.md.j2`)."""
    premiere = prompt.splitlines()[0] if prompt else ""
    return "critique" if "critique" in premiere else "plan"


def reponses_du_prompt(prompt: str) -> dict[str, str]:
    """Réponses du porteur transmises dans le prompt (section « Réponses du porteur »)."""
    if "## Réponses du porteur" not in prompt:
        return {}
    section = prompt.split("## Réponses du porteur", 1)[1].split("\n## ", 1)[0]
    return {m["code"]: m["reponse"].strip() for m in REPONSE.finditer(section)}


RENVOI = re.compile(r"^- Renvoi \d+.*?:\n\n  (?P<motif>.+)$", re.MULTILINE)


def renvois_du_prompt(prompt: str) -> tuple[str, ...]:
    """Motifs du porteur (section « Plan à revoir »), du plus ancien au plus récent."""
    if "## Plan à revoir" not in prompt:
        return ()
    section = prompt.split("## Plan à revoir", 1)[1].split("\n## ", 1)[0]
    return tuple(m["motif"].strip() for m in RENVOI.finditer(section))


def reviser(plan_yaml: str, motifs: tuple[str, ...]) -> dict[str, str]:
    """Révision scriptée : le plan de la branche, où chaque motif devient une suite."""
    contenu = yaml.safe_load(plan_yaml)
    autres = [s for s in contenu.get("suites") or [] if not str(s).startswith("Renvoi : ")]
    contenu["suites"] = [*autres, *(f"Renvoi : {m}" for m in motifs)]
    return {"sessions/plan.yaml": yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False)}


def critique(exigences: tuple[Exigence, ...], question_bloquante: bool) -> str:
    """`sessions/critique.yaml` : une exigence sans critère est un manque ; une question à
    défaut est toujours posée ; une question bloquante si le scénario le demande."""
    questions: list[dict[str, object]] = [
        {
            "code": "Q2",
            "texte": "Quelle langue pour les messages visibles ?",
            "bloquante": False,
            "hypothese": "Le français, comme la spécification.",
        }
    ]
    if question_bloquante:
        questions.insert(
            0,
            {
                "code": "Q1",
                "texte": "Les données sont-elles conservées après la clôture d'un compte ?",
                "bloquante": True,
                "options": [
                    "Oui, 5 ans : une session d'archivage est ajoutée",
                    "Non : suppression immédiate, aucune archive",
                ],
                "recommandation": "Non : suppression immédiate, aucune archive",
            },
        )
    contenu = {
        "manques": [
            f"{e.code} « {e.titre} » n'a aucun critère vérifiable"
            for e in exigences
            if not e.criteres
        ],
        "contradictions": [],
        "hypotheses": ["Le dépôt produit utilise Python 3.12 et pytest."],
        "questions": questions,
    }
    return yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False)


def plan(
    projet: str,
    exigences: tuple[Exigence, ...],
    reponses: Mapping[str, str],
    cycle: bool = False,
    non_testable: bool = False,
) -> dict[str, str]:
    """Fichiers du plan : `sessions/plan.yaml`, une session et une recette par exigence."""
    # Numéro tiré du code de l'exigence (`E3` → `03`) : stable quand la spécification change
    # (session 23), une exigence retirée ne décale pas les suivantes.
    numeros = {e.code: f"{int(e.code[1:]):02d}" for e in exigences}
    fichiers: dict[str, str] = {
        "sessions/plan.yaml": yaml.safe_dump(
            {
                "projet": projet,
                "phases": [{"code": "A", "titre": "Réalisation"}],
                "jalons": [],
                "suites": [f"Réponse appliquée {c} : {r}" for c, r in sorted(reponses.items())],
            },
            allow_unicode=True,
            sort_keys=False,
        )
    }
    for indice, exigence in enumerate(exigences):
        numero = numeros[exigence.code]
        dependances = [numeros[d] for d in exigence.depend_de if d in numeros]
        if cycle and indice == 0 and len(exigences) > 1:
            # Cas d'essai : la première session dépend de la dernière, qui en dépend déjà.
            dependances.append(numeros[exigences[-1].code])
        criteres = list(exigence.criteres) or [
            f"La fonction « {exigence.titre} » est couverte par un test"
        ]
        if non_testable and indice == 0:
            criteres = ["L'écran est intuitif et rapide"]
        criteres.append(f"CI verte ; rapport `rapports/{numero}-{_slug(exigence.titre)}.md` poussé")
        chemin = f"sessions/{numero}-{_slug(exigence.titre)}"
        entete = {
            "numero": numero,
            "titre": exigence.titre,
            "phase": "A",
            "depend_de": dependances,
            "environnement": "CLOUD",
            "complexite": 1 + min(2, len(dependances)),
            "fichiers_declares": [f"src/{_slug(exigence.titre).replace('-', '_')}/"],
            "criteres": {i: texte for i, texte in enumerate(criteres, start=1)},
        }
        fichiers[f"{chemin}.md"] = (
            "---\n"
            + yaml.safe_dump(entete, allow_unicode=True, sort_keys=False)
            + f"---\n\n# Session {numero} — {exigence.titre}\n\n## Objectif\n\n"
            + f"Réaliser l'exigence {exigence.code} de la spécification.\n"
        )
        fichiers[f"{chemin}.recette.md"] = (
            f"# Recette de la session {numero} — {exigence.titre}\n\n"
            "| # | Vérification | Bloquant |\n| --- | --- | --- |\n"
            + "".join(f"| {i} | {texte} | oui |\n" for i, texte in enumerate(criteres, start=1))
        )
    return fichiers


__all__ = [
    "Exigence",
    "critique",
    "etape_du_prompt",
    "lire_exigences",
    "plan",
    "renvois_du_prompt",
    "reponses_du_prompt",
    "reviser",
]
