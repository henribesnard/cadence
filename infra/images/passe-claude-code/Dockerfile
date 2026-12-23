# Image de passe `claude_code` de Cadence : Claude Code CLI officielle, non modifiée
# (session 20, docs/adr/0017-cli-abonnement.md).
#
# Contexte de construction : infra/images (le script commun est dans infra/images/commun) :
#   docker build -t cadence-passe-claude-code -f infra/images/passe-claude-code/Dockerfile infra/images
#
# Même base que passe-node (Node.js 24, git, curl ; utilisateur uid 1000). Le paquet npm
# `@anthropic-ai/claude-code` 2.1.346 est installé par `npm ci` depuis package-lock.json
# (version et empreinte `integrity` de chaque paquet, binaire linux-x64 compris) dans
# /opt/claude-code, en lecture seule. Le runner monte /home/agent, /tmp et /espace en
# tmpfs : l'état de Claude Code (~/.claude) disparaît avec la passe.
#
# Python 3.12 et uv, repris de l'image de passe-python (mêmes versions, même empreinte) :
# l'agent peut lancer les tests d'un projet Python (défaut D-P4-6 du pilote réel, ADR 0017).
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS python
ARG UV_VERSION=0.13.13
RUN pip install --no-cache-dir "uv==${UV_VERSION}"

FROM node:24.23.0-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

COPY passe-claude-code/package.json passe-claude-code/package-lock.json /opt/claude-code/

COPY --from=python /usr/local/bin/python3.12 /usr/local/bin/uv /usr/local/bin/uvx /usr/local/bin/
COPY --from=python /usr/local/lib/libpython3.12.so.1.0 /usr/local/lib/
COPY --from=python /usr/local/lib/python3.12 /usr/local/lib/python3.12

# Les bibliothèques après ca-certificates sont celles dont dépend l'interpréteur Python.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends git curl ca-certificates \
        libbz2-1.0 libffi8 libgdbm6 liblzma5 libncursesw6 libreadline8 libsqlite3-0 libssl3 \
        libuuid1 zlib1g \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s python3.12 /usr/local/bin/python3 && ln -s python3.12 /usr/local/bin/python \
    && ldconfig \
    && python -c 'import bz2, ctypes, lzma, readline, sqlite3, ssl, uuid, zlib' \
    && uv --version \
    && cd /opt/claude-code && npm ci --no-audit --no-fund && npm cache clean --force \
    && /opt/claude-code/node_modules/.bin/claude --version \
    && usermod --home /home/agent --move-home node \
    && mkdir -p /espace && chown node:node /espace

COPY commun/cadence-preparer-depot passe-claude-code/evenements-utiles.py /usr/local/lib/cadence/
COPY passe-claude-code/cadence-passe-claude-code /usr/local/bin/cadence-passe-claude-code

ENV HOME=/home/agent \
    PATH=/opt/claude-code/node_modules/.bin:$PATH \
    NODE_USE_ENV_PROXY=1 \
    UV_CACHE_DIR=/home/agent/.cache/uv \
    PYTHONDONTWRITEBYTECODE=1 \
    GIT_PAGER=cat \
    PAGER=cat

USER 1000:1000
WORKDIR /espace
CMD ["cadence-passe-claude-code"]
