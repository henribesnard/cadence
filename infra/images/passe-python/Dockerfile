# Image de passe de base « Python » de Cadence (session 15, docs/adr/0009-bac-a-sable-et-proxy-de-sortie.md).
#
# Contenu : Python 3.12, git, curl, uv ; utilisateur non privilégié `agent` (uid 1000).
# Le runner lance le conteneur avec un système de fichiers racine en lecture seule :
# seuls /espace (dépôt de travail), /tmp et /home/agent sont inscriptibles (tmpfs limités).
# Les CLI d'agents s'installent dans le dossier personnel, sans droits root :
#   uv tool install <outil>            (ex. mistral-vibe, openhands)
#   npm install -g <paquet>            (image passe-node)
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ARG UV_VERSION=0.13.13

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir "uv==${UV_VERSION}" \
    && useradd --create-home --home-dir /home/agent --uid 1000 --user-group --shell /bin/bash agent \
    && mkdir -p /espace && chown agent:agent /espace

ENV HOME=/home/agent \
    PATH=/home/agent/.local/bin:$PATH \
    UV_TOOL_DIR=/home/agent/.local/share/uv/tools \
    UV_TOOL_BIN_DIR=/home/agent/.local/bin \
    UV_CACHE_DIR=/home/agent/.cache/uv \
    PIP_USER=1 \
    PYTHONDONTWRITEBYTECODE=1

USER 1000:1000
WORKDIR /espace
CMD ["bash"]
