"""Serveur HTTPS d'écho pour les tests du proxy de sortie (lancé dans l'image de mitmproxy).

Usage : python serveur_echo.py <dossier> <nom> [<nom>…]

Crée une autorité de test et un certificat couvrant les noms donnés, écrit le certificat
de l'autorité dans `<dossier>/ca-amont.pem`, puis répond à toute requête HTTPS sur le
port 443 (et en clair sur le port 80) par un JSON : méthode, chemin, hôte et en-têtes reçus.
"""

import datetime
import http.server
import json
import ssl
import sys
import threading
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def certificats(dossier: Path, noms: list[str]) -> tuple[Path, Path]:
    maintenant = datetime.datetime.now(datetime.UTC)
    cle_ca = ec.generate_private_key(ec.SECP256R1())
    nom_ca = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "AC de test Cadence")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(nom_ca)
        .issuer_name(nom_ca)
        .public_key(cle_ca.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(maintenant - datetime.timedelta(minutes=5))
        .not_valid_after(maintenant + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(False, False, False, False, False, True, True, False, False),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(cle_ca.public_key()), critical=False
        )
        .sign(cle_ca, hashes.SHA256())
    )
    cle = ec.generate_private_key(ec.SECP256R1())
    certificat = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, noms[0])]))
        .issuer_name(nom_ca)
        .public_key(cle.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(maintenant - datetime.timedelta(minutes=5))
        .not_valid_after(maintenant + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in noms]), False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(cle_ca.public_key()), False
        )
        .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(cle_ca, hashes.SHA256())
    )
    pem = dossier / "serveur.pem"
    pem.write_bytes(
        certificat.public_bytes(serialization.Encoding.PEM)
        + cle.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    temporaire = dossier / "ca-amont.tmp"
    temporaire.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    temporaire.replace(dossier / "ca-amont.pem")
    return pem, dossier / "ca-amont.pem"


class Echo(http.server.BaseHTTPRequestHandler):
    def _repondre(self) -> None:
        longueur = int(self.headers.get("Content-Length") or 0)
        if longueur:
            self.rfile.read(longueur)
        corps = json.dumps(
            {
                "methode": self.command,
                "chemin": self.path,
                "hote": self.headers.get("Host"),
                "entetes": [[k, v] for k, v in self.headers.items()],
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    do_GET = do_POST = _repondre


if __name__ == "__main__":
    dossier = Path(sys.argv[1])
    pem, _ = certificats(dossier, sys.argv[2:])
    serveur = http.server.ThreadingHTTPServer(("0.0.0.0", 443), Echo)  # noqa: S104
    contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexte.load_cert_chain(pem)
    serveur.socket = contexte.wrap_socket(serveur.socket, server_side=True)
    clair = http.server.ThreadingHTTPServer(("0.0.0.0", 80), Echo)  # noqa: S104
    threading.Thread(target=clair.serve_forever, daemon=True).start()
    print("pret", flush=True)
    serveur.serve_forever()
