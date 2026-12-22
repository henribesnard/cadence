# Image de passe `vibe` de Cadence : Mistral Vibe CLI officielle, non modifiée (session 20,
# docs/adr/0017-cli-abonnement.md).
#
# Contexte de construction : infra/images (le script commun est dans infra/images/commun) :
#   docker build -t cadence-passe-vibe -f infra/images/passe-vibe/Dockerfile infra/images
#
# Même base que passe-python et passe-openhands (Python 3.12, git, curl ; utilisateur `agent`,
# uid 1000). Vibe (paquet PyPI `mistral-vibe` 3.2.3) est installé dans un environnement
# virtuel en lecture seule (/opt/vibe), depuis requirements.txt : toutes les dépendances
# épinglées par version et par empreinte (`pip --require-hashes`). Le runner monte
# /home/agent, /tmp et /espace en tmpfs : l'état de Vibe (~/.vibe) disparaît avec la passe.
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

# uv, à la version des images passe-python et passe-claude-code : l'agent lance les tests d'un
# projet Python géré par uv (réserve R4 de la recette de #39).
ARG UV_VERSION=0.13.13

COPY passe-vibe/requirements.txt /opt/vibe-requirements.txt

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python -m venv /opt/vibe \
    && /opt/vibe/bin/pip install --no-cache-dir --require-hashes --no-deps \
        -r /opt/vibe-requirements.txt \
    && /opt/vibe/bin/vibe --version \
    && pip install --no-cache-dir "uv==${UV_VERSION}" \
    && uv --version \
    && useradd --create-home --home-dir /home/agent --uid 1000 --user-group --shell /bin/bash agent \
    && mkdir -p /espace && chown agent:agent /espace

COPY commun/cadence-preparer-depot passe-vibe/textes-assistant.py /usr/local/lib/cadence/
COPY passe-vibe/cadence-passe-vibe /usr/local/bin/cadence-passe-vibe

ENV HOME=/home/agent \
    PATH=/opt/vibe/bin:$PATH \
    UV_CACHE_DIR=/home/agent/.cache/uv \
    PYTHONDONTWRITEBYTECODE=1 \
    GIT_PAGER=cat \
    PAGER=cat

USER 1000:1000
WORKDIR /espace
CMD ["cadence-passe-vibe"]
