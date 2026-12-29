# Image du service Cadence en production : API et worker (session 36, docs/adr/0032).
#
# Contexte de construction : la racine du dépôt (`infra/serveur/cadence.sh` la construit) :
#   docker build -f infra/images/service/Dockerfile -t cadence-service:<version> .
#
# Dépendances figées par `uv.lock` ; gitleaks et osv-scanner sont ceux de la CI, contrôlés par leur
# somme. L'arborescence du dépôt est gardée : le service y lit `config/` et `prompts/`.
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS construction

ARG UV_VERSION=0.13.13
ARG GITLEAKS_VERSION=8.30.1
ARG GITLEAKS_SHA256=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
ARG OSV_SCANNER_VERSION=2.7.1
ARG OSV_SCANNER_SHA256=fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8

RUN python - <<'FIN'
import hashlib, io, os, pathlib, tarfile, urllib.request

def lire(adresse: str, somme: str) -> bytes:
    contenu = urllib.request.urlopen(adresse, timeout=120).read()
    if hashlib.sha256(contenu).hexdigest() != somme:
        raise SystemExit(f"somme de contrôle inattendue : {adresse}")
    return contenu

e, outils = os.environ, pathlib.Path("/outils")
outils.mkdir()
v = e["GITLEAKS_VERSION"]
archive = lire(
    f"https://github.com/gitleaks/gitleaks/releases/download/v{v}/gitleaks_{v}_linux_x64.tar.gz",
    e["GITLEAKS_SHA256"],
)
tarfile.open(fileobj=io.BytesIO(archive)).extract("gitleaks", outils, filter="data")
v = e["OSV_SCANNER_VERSION"]
(outils / "osv-scanner").write_bytes(lire(
    f"https://github.com/google/osv-scanner/releases/download/v{v}/osv-scanner_linux_amd64",
    e["OSV_SCANNER_SHA256"],
))
for outil in outils.iterdir():
    outil.chmod(0o755)
FIN

RUN pip install --no-cache-dir "uv==${UV_VERSION}"
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/alembic.ini ./
COPY backend/migrations migrations
COPY backend/src src
COPY config /app/config
COPY prompts /app/prompts
RUN uv sync --frozen --no-dev

FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
COPY --from=construction /outils/ /usr/local/bin/
COPY --from=construction /app /app
ENV PATH=/app/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
WORKDIR /app/backend
USER 10001:10001
CMD ["cadence-api", "--hote", "0.0.0.0"]
