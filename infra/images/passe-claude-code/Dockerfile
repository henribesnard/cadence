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
FROM node:24.23.0-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

COPY passe-claude-code/package.json passe-claude-code/package-lock.json /opt/claude-code/

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && cd /opt/claude-code && npm ci --no-audit --no-fund && npm cache clean --force \
    && /opt/claude-code/node_modules/.bin/claude --version \
    && usermod --home /home/agent --move-home node \
    && mkdir -p /espace && chown node:node /espace

COPY commun/cadence-preparer-depot /usr/local/lib/cadence/
COPY passe-claude-code/cadence-passe-claude-code /usr/local/bin/cadence-passe-claude-code

ENV HOME=/home/agent \
    PATH=/opt/claude-code/node_modules/.bin:$PATH \
    NODE_USE_ENV_PROXY=1 \
    GIT_PAGER=cat \
    PAGER=cat

USER 1000:1000
WORKDIR /espace
CMD ["cadence-passe-claude-code"]
