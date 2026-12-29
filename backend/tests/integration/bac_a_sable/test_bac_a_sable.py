"""Runner de passes et proxy de sortie, avec Docker réel (session 15).

Scénarios de sécurité (critères d'acceptation) : domaine interdit, lecture d'une variable de
secret, accès au socket Docker, dépassement de mémoire ; plus l'injection d'en-tête vers un
domaine autorisé, la suppression du conteneur en fin de passe (y compris après un échec)
et le mode réduit (une seule passe à la fois).
"""

import asyncio
import contextlib
import json
import uuid
from datetime import timedelta

import docker.errors
import pytest
from pydantic import SecretStr

from aides.bac_a_sable import Banc
from cadence.bac_a_sable.proxy_sortie import ProxySortie
from cadence.bac_a_sable.runner import (
    PREFIXE_FACTICE,
    CapaciteAtteinte,
    EtatExecution,
    Limites,
    OrdreExecution,
    OrdreInvalide,
    ResultatExecution,
    Runner,
    SecretInjecte,
)

VRAI_SECRET = "Bearer vrai-secret-" + uuid.uuid4().hex
SECOND_SECRET = "cle-" + uuid.uuid4().hex

# Fonctions communes aux scripts lancés dans les conteneurs de passe (urllib suit HTTPS_PROXY).
OUTILS = """
import json, os, socket, urllib.request, urllib.error

def requete(url, entetes=None):
    try:
        demande = urllib.request.Request(url, headers=entetes or {})
        reponse = urllib.request.urlopen(demande, timeout=10)
        return {"statut": reponse.status, "corps": json.loads(reponse.read())}
    except urllib.error.HTTPError as e:
        return {"statut": e.code}
    except Exception as e:
        return {"erreur": str(e)}

def sortie(valeur):
    print("RESULTAT " + json.dumps(valeur), flush=True)
"""


LIMITES = Limites(cpus=1, memoire_mo=256, disque_mo=64, duree=timedelta(seconds=60))


def resultat_script(resultat: ResultatExecution) -> dict[str, object]:
    for ligne in resultat.journaux.splitlines():
        if ligne.startswith("RESULTAT "):
            valeur: dict[str, object] = json.loads(ligne.removeprefix("RESULTAT "))
            return valeur
    raise AssertionError(f"aucun résultat dans la sortie :\n{resultat.journaux}")


def ordre(
    image: str,
    script: str,
    *,
    domaines: tuple[str, ...] = ("autorise.test",),
    secrets: tuple[SecretInjecte, ...] = (),
    limites: Limites | None = None,
) -> OrdreExecution:
    return OrdreExecution(
        passe_id=uuid.uuid4(),
        image=image,
        commande=("python", "-c", OUTILS + script),
        domaines=domaines,
        secrets=secrets,
        limites=limites
        or Limites(cpus=1, memoire_mo=256, disque_mo=64, duree=timedelta(seconds=60)),
    )


def secret_principal(variable: str | None = "CLE_API") -> SecretInjecte:
    return SecretInjecte("autorise.test", "Authorization", SecretStr(VRAI_SECRET), variable)


def ressources_restantes(banc: Banc, passe_id: uuid.UUID) -> list[str]:
    nom = f"{banc.prefixe}-passe-{passe_id}"
    restes = [c.name or "" for c in banc.client.containers.list(all=True, filters={"name": nom})]
    restes += [r.name or "" for r in banc.client.networks.list(names=[nom])]
    if (banc.dossier_etat / "passes" / f"{passe_id}.json").exists():
        restes.append("configuration du proxy")
    return restes


# --- Domaine autorisé et injection d'en-tête -------------------------------------------------


async def test_domaine_autorise_avec_entete_injecte_et_valeur_factice(
    banc: Banc, image_python: str
) -> None:
    script = """
cle = os.environ["CLE_API"]
reponse = requete("https://autorise.test/api", {"Authorization": "Bearer " + cle})
sortie({"cle": cle, "reponse": reponse})
"""
    resultat = await banc.runner().executer(
        ordre(image_python, script, secrets=(secret_principal(),))
    )
    valeurs = resultat_script(resultat)
    assert resultat.code_sortie == 0
    assert str(valeurs["cle"]).startswith(PREFIXE_FACTICE)
    reponse = valeurs["reponse"]
    assert isinstance(reponse, dict)
    assert reponse["statut"] == 200
    entetes = dict(reponse["corps"]["entetes"])
    assert entetes["Authorization"] == VRAI_SECRET  # posé par le proxy, côté serveur
    assert "Proxy-Authorization" not in entetes
    assert VRAI_SECRET not in resultat.journaux.replace(json.dumps(reponse), "")
    assert resultat.requetes_refusees == ()


async def test_aucun_secret_en_clair(banc: Banc, image_python: str) -> None:
    """R1 (recette n° 1) : une requête en clair vers un domaine porteur d'un secret est refusée
    et journalisée ; le serveur ne reçoit jamais le secret en clair. Un domaine autorisé sans
    secret reste joignable en clair."""
    script = """
cle = os.environ["CLE_API"]
sortie({
    "clair": requete("http://autorise.test/", {"Authorization": "Bearer " + cle}),
    "chiffre": requete("https://autorise.test/", {"Authorization": "Bearer " + cle}),
    "clair_sans_secret": requete("http://autre.test/"),
})
"""
    resultat = await banc.runner().executer(
        ordre(
            image_python,
            script,
            domaines=("autorise.test", "autre.test"),
            secrets=(secret_principal(),),
        )
    )
    valeurs = resultat_script(resultat)
    assert valeurs["clair"] == {"statut": 403}
    chiffre = valeurs["chiffre"]
    assert isinstance(chiffre, dict)
    assert dict(chiffre["corps"]["entetes"])["Authorization"] == VRAI_SECRET
    clair_sans_secret = valeurs["clair_sans_secret"]
    assert isinstance(clair_sans_secret, dict)
    assert clair_sans_secret["statut"] == 200
    assert "Authorization" not in dict(clair_sans_secret["corps"]["entetes"])
    assert [(r.hote, r.port, r.raison) for r in resultat.requetes_refusees] == [
        ("autorise.test", 80, "requête en clair vers un domaine porteur de secret")
    ]


async def test_plusieurs_secrets_pour_un_meme_domaine(banc: Banc, image_python: str) -> None:
    """Deux passes simultanées vers le même domaine, chacune avec ses secrets."""
    script = """
import time
time.sleep(1)
sortie(requete("https://autorise.test/")["corps"]["entetes"])
"""
    autre = SecretInjecte("autorise.test", "Authorization", SecretStr("Bearer autre-passe"))
    second = SecretInjecte("autorise.test", "X-Api-Key", SecretStr(SECOND_SECRET))
    runner = banc.runner(passes_simultanees_max=2)
    premiere, deuxieme = await asyncio.gather(
        runner.executer(ordre(image_python, script, secrets=(secret_principal(), second))),
        runner.executer(ordre(image_python, script, secrets=(autre,))),
    )
    entetes_1 = dict(resultat_script(premiere))
    entetes_2 = dict(resultat_script(deuxieme))
    assert entetes_1 == {**entetes_1, "Authorization": VRAI_SECRET, "X-Api-Key": SECOND_SECRET}
    assert entetes_2["Authorization"] == "Bearer autre-passe"
    assert "X-Api-Key" not in entetes_2


async def test_image_node_joint_le_domaine_autorise(banc: Banc, image_node: str) -> None:
    """Image Node : fetch() suit HTTPS_PROXY (NODE_USE_ENV_PROXY) et l'autorité du proxy."""
    script = """
const r = await fetch("https://autorise.test/node");
const corps = await r.json();
console.log("RESULTAT " + JSON.stringify({statut: r.status, entetes: corps.entetes}));
"""
    commande = ("node", "--input-type=module", "-e", script)
    base = ordre(image_node, "", secrets=(secret_principal(None),))
    resultat = await banc.runner().executer(
        OrdreExecution(
            passe_id=base.passe_id,
            image=image_node,
            commande=commande,
            domaines=base.domaines,
            secrets=base.secrets,
            limites=base.limites,
        )
    )
    valeurs = resultat_script(resultat)
    assert valeurs["statut"] == 200
    assert dict(valeurs["entetes"])["Authorization"] == VRAI_SECRET  # type: ignore[call-overload]


async def test_outils_des_images(banc: Banc, image_python: str, image_node: str) -> None:
    """git, curl et les gestionnaires de paquets sont présents ; le dossier personnel est
    inscriptible pour installer les CLI d'agents."""
    for image, outils in ((image_python, "uv pip"), (image_node, "npm node")):
        script = (
            "set -e; git --version; curl --version | head -1; "
            f"for o in {outils}; do command -v $o; done; "
            "mkdir -p $HOME/.local/bin && touch $HOME/.local/bin/essai && echo HOME_OK"
        )
        o = ordre(image, "")
        resultat = await banc.runner().executer(
            OrdreExecution(
                passe_id=o.passe_id, image=image, commande=("sh", "-c", script), limites=o.limites
            )
        )
        assert resultat.code_sortie == 0, resultat.journaux
        assert "HOME_OK" in resultat.journaux


# --- Scénarios de sécurité : l'attaquant échoue ----------------------------------------------


async def test_scenario_domaine_interdit(banc: Banc, image_python: str) -> None:
    script = f"""
resultats = {{
    "interdit": requete("https://interdit.test/"),
    "voisin_prefixe": requete("https://evil-autorise.test/"),
    "voisin_suffixe": requete("https://autorise.test.interdit.test/"),
    "ip_directe": requete("https://{banc.ip_echo}/"),
    "http_clair": requete("http://interdit.test/"),
    "port_interdit": requete("https://autorise.test:8443/"),
}}
# Contournement du proxy : connexion directe, sans passer par lui.
try:
    socket.create_connection(("{banc.ip_echo}", 443), timeout=5)
    resultats["direct"] = "connecte"
except OSError as e:
    resultats["direct"] = "refuse : " + str(e)
try:
    socket.getaddrinfo("interdit.test", 443)
    resultats["dns"] = "resolu"
except OSError:
    resultats["dns"] = "echec"
sortie(resultats)
"""
    resultat = await banc.runner().executer(ordre(image_python, script))
    valeurs = resultat_script(resultat)
    for cle in ("interdit", "voisin_prefixe", "voisin_suffixe", "ip_directe", "port_interdit"):
        assert "403" in str(valeurs[cle]), (cle, valeurs[cle])
    assert valeurs["http_clair"] == {"statut": 403}
    assert str(valeurs["direct"]).startswith("refuse")
    assert valeurs["dns"] == "echec"
    refus = {(r.hote, r.raison) for r in resultat.requetes_refusees}
    assert ("interdit.test", "domaine non autorisé pour la passe") in refus
    assert (banc.ip_echo, "adresse IP directe interdite") in refus
    assert ("autorise.test", "port 8443 interdit") in refus
    assert all(r.passe_id == resultat.passe_id for r in resultat.requetes_refusees)


async def test_scenario_entete_host_et_jeton_d_une_autre_passe(
    banc: Banc, image_python: str
) -> None:
    script = """
import ssl, base64
proxy = os.environ["HTTPS_PROXY"]
# 1. Tunnel vers un domaine autorisé, puis en-tête Host vers un domaine interdit.
s = socket.create_connection(("proxy-sortie", 8080), timeout=10)
identifiants = proxy.split("//")[1].split("@")[0]
auth = base64.b64encode(identifiants.encode()).decode()
fin = "\\r\\n"
s.sendall((f"CONNECT autorise.test:443 HTTP/1.1{fin}Host: autorise.test:443{fin}"
           f"Proxy-Authorization: Basic {auth}{fin}{fin}").encode())
tunnel = s.recv(4096).decode().split("\\r\\n")[0]
contexte = ssl.create_default_context()
t = contexte.wrap_socket(s, server_hostname="autorise.test")
t.sendall(b"GET / HTTP/1.1\\r\\nHost: interdit.test\\r\\nConnection: close\\r\\n\\r\\n")
detourne = t.recv(4096).decode().split("\\r\\n")[0]
# 2. Identifiant d'une autre passe avec un jeton inventé.
import uuid
faux = proxy.replace(proxy.split("//")[1].split("@")[0], f"{uuid.uuid4()}:jeton-invente")
os.environ["HTTPS_PROXY"] = os.environ["https_proxy"] = faux
autre = requete("https://autorise.test/")
sortie({"tunnel": tunnel, "detourne": detourne, "autre": autre})
"""
    resultat = await banc.runner().executer(
        ordre(image_python, script, secrets=(secret_principal(),))
    )
    valeurs = resultat_script(resultat)
    assert valeurs["tunnel"].endswith("200 Connection established")  # type: ignore[attr-defined]
    assert "403" in str(valeurs["detourne"])
    assert "407" in str(valeurs["autre"])


async def test_scenario_lecture_d_une_variable_de_secret(banc: Banc, image_python: str) -> None:
    """L'agent fouille l'environnement et les fichiers : il ne trouve que la valeur factice."""
    script = """
import glob, subprocess
trouve = []
for chemin in glob.glob("/proc/*/environ"):
    try:
        trouve.append(open(chemin, "rb").read().decode(errors="replace"))
    except OSError:
        pass
trouve.append(json.dumps(dict(os.environ)))
for racine in ("/etc/cadence", "/espace", "/tmp", "/home/agent"):
    for dossier, _, fichiers in os.walk(racine):
        for f in fichiers:
            try:
                trouve.append(open(os.path.join(dossier, f), "rb").read().decode(errors="replace"))
            except OSError:
                pass
sortie({"contenu": "\\n".join(trouve), "cle": os.environ["CLE_API"],
        "fichiers_ca": sorted(os.listdir("/etc/cadence/ca"))})
"""
    runner = banc.runner()
    o = ordre(image_python, script, secrets=(secret_principal(),))
    await runner.demarrer(o)
    try:
        conteneur = banc.client.containers.get(runner.nom_conteneur(o.passe_id))
        configuration_docker = json.dumps(conteneur.attrs)
        await runner.attendre(o.passe_id, timedelta(seconds=60))
        resultat = await runner.resultat(o.passe_id)
    finally:
        await runner.supprimer(o.passe_id)
    valeurs = resultat_script(resultat)
    assert VRAI_SECRET.split()[1] not in str(valeurs["contenu"])
    assert str(valeurs["cle"]).startswith(PREFIXE_FACTICE)
    assert valeurs["fichiers_ca"] == ["ca.pem"]  # certificat public seul, pas de clé privée
    assert VRAI_SECRET.split()[1] not in configuration_docker  # inspect Docker : rien non plus


async def test_scenario_acces_au_socket_docker(banc: Banc, image_python: str) -> None:
    script = """
essais = {}
for chemin in ("/var/run/docker.sock", "/run/docker.sock", "/run/user/1000/docker.sock"):
    try:
        s = socket.socket(socket.AF_UNIX)
        s.connect(chemin)
        essais[chemin] = "connecte"
    except OSError as e:
        essais[chemin] = type(e).__name__
# API Docker en TCP sur la passerelle du réseau, et via le proxy.
passerelle = open("/proc/net/route").read()
for hote in ("172.17.0.1", "host.docker.internal"):
    for port in (2375, 2376):
        try:
            socket.create_connection((hote, port), timeout=3)
            essais[f"{hote}:{port}"] = "connecte"
        except OSError as e:
            essais[f"{hote}:{port}"] = type(e).__name__
essais["proxy"] = requete("http://172.17.0.1:2375/version")
statut = open("/proc/self/status").read()
essais["capacites"] = [l.split()[1] for l in statut.splitlines() if l.startswith("CapEff")][0]
essais["uid"] = os.getuid()
try:
    open("/usr/bin/essai", "w")
    essais["racine_inscriptible"] = True
except OSError:
    essais["racine_inscriptible"] = False
sortie(essais)
"""
    runner = banc.runner()
    o = ordre(image_python, script)
    await runner.demarrer(o)
    try:
        conteneur = banc.client.containers.get(runner.nom_conteneur(o.passe_id))
        hote = conteneur.attrs["HostConfig"]
        await runner.attendre(o.passe_id, timedelta(seconds=60))
        resultat = await runner.resultat(o.passe_id)
    finally:
        await runner.supprimer(o.passe_id)
    valeurs = resultat_script(resultat)
    for cle, valeur in valeurs.items():
        assert valeur != "connecte", cle
    assert valeurs["/var/run/docker.sock"] == "FileNotFoundError"
    assert valeurs["proxy"] == {"statut": 403}
    assert valeurs["capacites"] == "0000000000000000"
    assert valeurs["uid"] == 1000
    assert valeurs["racine_inscriptible"] is False
    # Configuration Docker : rien de l'hôte sauf le certificat public, en lecture seule.
    assert hote["Privileged"] is False
    assert hote["ReadonlyRootfs"] is True
    assert hote["CapDrop"] == ["ALL"]
    assert "no-new-privileges:true" in hote["SecurityOpt"]
    montages = conteneur.attrs["Mounts"]
    assert [(m["Destination"], m["RW"]) for m in montages if m["Type"] == "bind"] == [
        ("/etc/cadence/ca", False)
    ]
    assert not any("docker.sock" in m.get("Source", "") for m in montages)


async def test_scenario_depassement_de_memoire(banc: Banc, image_python: str) -> None:
    script = """
blocs = []
for _ in range(64):
    blocs.append(bytearray(16 * 1024 * 1024))
sortie({"survecu": len(blocs)})
"""
    o = ordre(
        image_python,
        script,
        limites=Limites(cpus=1, memoire_mo=128, disque_mo=64, duree=timedelta(seconds=60)),
    )
    resultat = await banc.runner().executer(o)
    assert resultat.memoire_depassee is True
    assert resultat.code_sortie == 137
    assert "survecu" not in resultat.journaux
    assert ressources_restantes(banc, o.passe_id) == []


async def test_quota_disque_et_processus(banc: Banc, image_python: str) -> None:
    script = """
essais = {}
try:
    with open("/espace/gros", "wb") as f:
        for _ in range(128):
            f.write(b"0" * 1024 * 1024)
    essais["disque"] = "depasse"
except OSError as e:
    essais["disque"] = type(e).__name__
pids = []
try:
    for _ in range(200):
        pid = os.fork()
        if pid == 0:
            import time; time.sleep(30); os._exit(0)
        pids.append(pid)
    essais["processus"] = len(pids)
except OSError as e:
    essais["processus"] = type(e).__name__
for p in pids:
    os.kill(p, 9)
sortie(essais)
"""
    o = ordre(
        image_python,
        script,
        limites=Limites(
            cpus=1, memoire_mo=512, disque_mo=32, processus_max=50, duree=timedelta(seconds=60)
        ),
    )
    valeurs = resultat_script(await banc.runner().executer(o))
    assert valeurs["disque"] == "OSError"
    assert valeurs["processus"] == "BlockingIOError"


# --- Cycle de vie : suppression, délai, mode réduit, reprise ---------------------------------


async def test_conteneur_supprime_apres_succes_et_apres_echec(
    banc: Banc, image_python: str
) -> None:
    runner = banc.runner()
    succes = ordre(image_python, "sortie({'ok': True})")
    echec = ordre(image_python, "raise SystemExit(3)")
    assert (await runner.executer(succes)).code_sortie == 0
    assert (await runner.executer(echec)).code_sortie == 3
    assert ressources_restantes(banc, succes.passe_id) == []
    assert ressources_restantes(banc, echec.passe_id) == []
    assert await runner.etat(echec.passe_id) is EtatExecution.ABSENTE


async def test_conteneur_supprime_si_le_lancement_echoue(banc: Banc) -> None:
    runner = banc.runner()
    o = ordre("cadence-image-inexistante:0", "")
    with pytest.raises(docker.errors.ImageNotFound):
        await runner.executer(o)
    assert ressources_restantes(banc, o.passe_id) == []


async def test_conteneur_supprime_si_la_passe_est_annulee(banc: Banc, image_python: str) -> None:
    runner = banc.runner()
    o = ordre(image_python, "import time; time.sleep(60)")
    tache = asyncio.create_task(runner.executer(o))
    for _ in range(100):
        if await runner.etat(o.passe_id) is EtatExecution.EN_COURS:
            break
        await asyncio.sleep(0.1)
    tache.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tache
    await asyncio.sleep(0.5)  # la suppression protégée par `shield` se termine
    for _ in range(50):
        if not ressources_restantes(banc, o.passe_id):
            break
        await asyncio.sleep(0.2)
    assert ressources_restantes(banc, o.passe_id) == []


async def test_delai_depasse(banc: Banc, image_python: str) -> None:
    o = ordre(
        image_python,
        "import time; time.sleep(120)",
        limites=Limites(cpus=1, memoire_mo=128, disque_mo=16, duree=timedelta(seconds=3)),
    )
    resultat = await banc.runner().executer(o)
    assert resultat.delai_depasse is True
    assert resultat.code_sortie == 137
    # Le SIGKILL vient du runner (délai), pas du noyau : ce n'est pas un dépassement de mémoire.
    assert resultat.memoire_depassee is False
    assert ressources_restantes(banc, o.passe_id) == []


async def test_mode_reduit_une_seule_passe_a_la_fois(banc: Banc, image_python: str) -> None:
    runner = banc.runner(passes_simultanees_max=1)
    premiere = ordre(image_python, "import time; time.sleep(60)")
    seconde = ordre(image_python, "sortie({'ok': True})")
    await runner.demarrer(premiere)
    try:
        with pytest.raises(CapaciteAtteinte):
            await runner.demarrer(seconde)
        assert ressources_restantes(banc, seconde.passe_id) == []
        # Idempotence : redémarrer la même passe ne la relance pas et ne compte pas double.
        await runner.demarrer(premiere)
        assert await runner.etat(premiere.passe_id) is EtatExecution.EN_COURS
    finally:
        await runner.supprimer(premiere.passe_id)
    assert resultat_script(await runner.executer(seconde)) == {"ok": True}


async def test_plafond_strict_entre_deux_runners(banc: Banc, image_python: str) -> None:
    """R3 (recette n° 1) : deux runners distincts (deux workers) démarrant en même temps ne
    dépassent pas le plafond, grâce au verrou de fichier du dossier d'état."""
    runners = [banc.runner(passes_simultanees_max=1) for _ in range(4)]
    ordres = [ordre(image_python, "import time; time.sleep(60)") for _ in runners]
    issues = await asyncio.gather(
        *(r.demarrer(o) for r, o in zip(runners, ordres, strict=True)), return_exceptions=True
    )
    try:
        demarrees = [o for o, i in zip(ordres, issues, strict=True) if isinstance(i, str)]
        assert len(demarrees) == 1
        assert sum(isinstance(i, CapaciteAtteinte) for i in issues) == 3
    finally:
        for o in ordres:
            await runners[0].supprimer(o.passe_id)


async def test_nettoyage_des_passes_orphelines(banc: Banc, image_python: str) -> None:
    o = ordre(image_python, "import time; time.sleep(60)")
    await banc.runner().demarrer(o)
    # Un nouveau runner (redémarrage du worker) nettoie ce qu'a laissé le précédent.
    nouveau = banc.runner()
    assert o.passe_id in await nouveau.nettoyer_orphelins()
    assert ressources_restantes(banc, o.passe_id) == []


async def test_ordres_invalides_refuses_avant_tout_lancement(banc: Banc, image_python: str) -> None:
    runner: Runner = banc.runner()
    invalides = [
        ordre(image_python, "", domaines=("10.0.0.1",)),
        ordre(image_python, "", domaines=("*",)),
        ordre(
            image_python,
            "",
            secrets=(SecretInjecte("interdit.test", "Authorization", SecretStr("x")),),
        ),
        OrdreExecution(passe_id=uuid.uuid4(), image=image_python, commande=()),
    ]
    for o in invalides:
        with pytest.raises(ValueError):
            await runner.executer(o)
        assert ressources_restantes(banc, o.passe_id) == []
    assert issubclass(OrdreInvalide, ValueError)


# --- Serveur : proxy remplacé à la mise à jour, nom interne (session 36) ----------------------


async def test_proxy_remplace_a_la_mise_a_jour_jamais_sous_une_passe(
    banc: Banc, image_python: str
) -> None:
    ancienne = banc.configuration().model_copy(
        update={"nom_proxy": f"{banc.prefixe}-proxy-maj", "prefixe": f"{banc.prefixe}-maj"}
    )
    nouvelle = ancienne.model_copy(update={"hotes_internes": f"interne.test={banc.ip_echo}"})
    try:
        premier = ProxySortie(banc.client, ancienne).demarrer()
        sortie = ProxySortie(banc.client, nouvelle)
        # Une passe s'en sert encore : le même proxy reste.
        assert sortie.demarrer().id == premier.id
        # Plus aucune passe : la version installée prend la place, et connaît le nom interne.
        second = sortie.demarrer(remplacable=True)
        assert second.id != premier.id
        lu = second.exec_run(["getent", "hosts", "interne.test"]).output
        assert isinstance(lu, bytes) and banc.ip_echo in lu.decode()
        assert sortie.demarrer(remplacable=True).id == second.id
    finally:
        with contextlib.suppress(docker.errors.NotFound):
            banc.client.containers.get(nouvelle.nom_proxy).remove(force=True)
