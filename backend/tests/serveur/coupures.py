"""Ce que partagent les essais de coupure : où en est l'action, et dans quel état est Cadence."""

from serveur.banc import RACINE, Site, sain

PUBLIC, PRIVE = f"{RACINE}/gestion/public", f"{RACINE}/gestion/prive"
ETAPES = (
    "Construction de la version",
    "Images des agents",
    "Copie des données",
    "Mise à jour des données",
    "Démarrage",
    "Dernier contrôle",
)


def guetter(site: Site, etape: str) -> None:
    """Rend la main à l'instant où l'action en cours en est là."""
    site.serveur.reussir(
        f"for _ in $(seq 6000); do grep -qs '^resultat=en-cours' {PUBLIC}/action && "
        f"grep -qs '^etape={etape}' {PUBLIC}/action && exit 0; sleep 0.05; done; "
        f"cat {PUBLIC}/action; exit 1"
    )


def derniere(site: Site) -> dict[str, str]:
    """Dernière action terminée ; des champs vides tant qu'il n'y en a aucune."""
    noms = ("id", "action", "demandeur", "debut", "fin", "resultat", "message")
    ligne = site.serveur.lancer(f"tail -n 1 {PUBLIC}/historique 2>/dev/null").texte.rstrip("\n")
    if not ligne:
        return dict.fromkeys(noms, "")
    return dict(zip(noms, ligne.split("\t"), strict=True))


def lancer_sans_attendre(site: Site, commande: str) -> None:
    site.serveur.reussir(f"nohup cadence {commande} > /root/lancee.log 2>&1 < /dev/null &")


def tuer(site: Site) -> None:
    site.serveur.reussir("systemctl kill --signal=KILL cadence-action.service")


def au_repos(site: Site) -> bool:
    """Plus rien en cours, aucune opération coupée, tous les services en marche."""
    etat = site.serveur.lancer("cadence etat").texte
    return (
        sain(site)
        and "COUPÉ" not in etat
        and "EN COURS" not in etat
        and site.serveur.lancer("systemctl is-active cadence-action.service").code != 0
    )


def coherente(site: Site) -> bool:
    """Code, réglage et conteneurs sont de la même version."""
    version = site.version()[:12]
    images = site.serveur.reussir(
        "docker inspect --format '{{.Config.Image}}' cadence-api-1 cadence-worker-1 cadence-web-1"
    ).split()
    return {i.rsplit(":", 1)[1] for i in images} == {version} and version in site.serveur.reussir(
        "cadence etat"
    )
