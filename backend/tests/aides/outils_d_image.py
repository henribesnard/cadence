"""Un petit projet Python (uv) et un petit projet web (npm), testés dans une image d'agent avec les
limites d'une passe : racine en lecture seule, utilisateur sans privilège, tmpfs. Sans réseau."""

import docker

SCRIPT = r"""
python --version; uv --version; node --version; npm --version; npx --version
uv venv -q --python python3.12 /espace/.venv
/espace/.venv/bin/python -c 'import ssl, sqlite3; print(ssl.OPENSSL_VERSION)'
mkdir -p /espace/api /espace/web/outil
cd /espace/api
printf '[project]\nname = "api"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n' > pyproject.toml
printf 'import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n' > test_a.py
uv run --offline python -m unittest -v 2>&1
cd ../web
printf '{"name":"outil","version":"1.0.0"}' > outil/package.json
printf 'module.exports = 2;' > outil/index.js
printf '{"name":"web","version":"1.0.0","scripts":{"test":"node --test"}}' > package.json
printf 'require("node:test")("web", () => { if (require("outil") !== 2) throw 1; });' > a.test.js
npm install --offline --no-audit --no-fund ./outil
npm test
id -u
if touch /usr/local/essai 2>/dev/null; then echo RACINE_INSCRIPTIBLE; fi
"""


def essayer_projets(client: docker.DockerClient, image: str) -> None:
    options = "rw,exec,nosuid,nodev,uid=1000,gid=1000"
    sortie = client.containers.run(
        image,
        ["sh", "-ec", SCRIPT],
        remove=True,
        read_only=True,
        network_disabled=True,
        user="1000:1000",
        cap_drop=["ALL"],
        tmpfs={"/espace": options, "/home/agent": options, "/tmp": options},  # noqa: S108
    ).decode()
    for attendu in ("Python 3.12", "uv 0.13.13", "v24.23.0", "11.21.3", "OpenSSL"):
        assert attendu in sortie, sortie
    assert "Ran 1 test" in sortie and "pass 1" in sortie and "fail 0" in sortie, sortie
    assert "\n1000\n" in sortie and "RACINE_INSCRIPTIBLE" not in sortie, sortie
