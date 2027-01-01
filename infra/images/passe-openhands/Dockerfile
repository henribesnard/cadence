# Image de passe « moteur neutre » de Cadence : OpenHands CLI sans interface (session 19,
# docs/adr/0016-moteur-neutre-openhands.md).
#
# Même base que l'image passe-python (session 15) : Python 3.12, git, curl ; utilisateur non
# privilégié `agent` (uid 1000). Le runner monte /home/agent, /tmp et /espace en tmpfs : rien
# de ce qui est installé ici ne vit sous ces dossiers. OpenHands est installé dans un
# environnement virtuel en lecture seule (/opt/openhands), depuis requirements.txt : toutes
# les dépendances épinglées par version et par empreinte (`pip --require-hashes`).
#
# Le point d'entrée `cadence-passe-openhands` prépare le dépôt de travail puis lance
#   openhands --headless --json --override-with-envs -f <tâche>
# (options vérifiées dans la documentation officielle et le code d'OpenHands CLI 1.16.0).
#
# uv, Node.js et npm, aux versions de l'image passe-claude-code (même empreinte) : l'agent lance les
# tests d'un projet Python géré par uv comme d'une interface gérée par npm.
FROM node:24.23.0-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS node

FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ARG UV_VERSION=0.13.13

COPY --from=node /usr/local/bin/node /usr/local/bin/
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules

COPY requirements.txt /opt/openhands-requirements.txt

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python -m venv /opt/openhands \
    && /opt/openhands/bin/pip install --no-cache-dir --require-hashes --no-deps \
        -r /opt/openhands-requirements.txt \
    && /opt/openhands/bin/openhands --version \
    && pip install --no-cache-dir "uv==${UV_VERSION}" \
    && uv --version \
    && ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && ln -s ../lib/node_modules/corepack/dist/corepack.js /usr/local/bin/corepack \
    && node --version && npm --version \
    && useradd --create-home --home-dir /home/agent --uid 1000 --user-group --shell /bin/bash agent \
    && mkdir -p /espace && chown agent:agent /espace

COPY cadence-passe-openhands /usr/local/bin/cadence-passe-openhands

ENV HOME=/home/agent \
    PATH=/opt/openhands/bin:$PATH \
    NODE_USE_ENV_PROXY=1 \
    UV_CACHE_DIR=/home/agent/.cache/uv \
    PYTHONDONTWRITEBYTECODE=1 \
    OPENHANDS_WORK_DIR=/espace/depot \
    OPENHANDS_SUPPRESS_BANNER=1 \
    LITELLM_LOCAL_MODEL_COST_MAP=True \
    GIT_PAGER=cat \
    PAGER=cat

USER 1000:1000
WORKDIR /espace
CMD ["cadence-passe-openhands"]
