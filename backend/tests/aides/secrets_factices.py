"""Clé privée factice : le format que gitleaks reconnaît, sans clé réelle ni valeur au dépôt."""

import base64
import hashlib


def fausse_cle_privee(graine: str = "cadence") -> str:
    """Bloc PEM au contenu dérivé de `graine` ; il ne se décode pas en clé."""
    corps = base64.b64encode(
        b"".join(hashlib.sha256(f"{graine}{n}".encode()).digest() for n in range(8))
    )
    lignes = [corps[i : i + 64].decode() for i in range(0, len(corps), 64)]
    nature = "RSA PRIVATE" + " KEY"
    return "\n".join([f"-----BEGIN {nature}-----", *lignes, f"-----END {nature}-----"]) + "\n"
