# Image de passe de base « Node » de Cadence (session 15, docs/adr/0009-bac-a-sable-et-proxy-de-sortie.md).
#
# Contenu : Node.js 24 LTS et npm, git, curl ; utilisateur non privilégié uid 1000
# (l'utilisateur `node` de l'image officielle, dossier personnel /home/agent).
# Le runner lance le conteneur avec un système de fichiers racine en lecture seule :
# seuls /espace (dépôt de travail), /tmp et /home/agent sont inscriptibles (tmpfs limités).
# Les CLI d'agents s'installent dans le dossier personnel, sans droits root :
#   npm install -g <paquet>            (ex. @anthropic-ai/claude-code)
FROM node:24.23.0-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && usermod --home /home/agent --move-home node \
    && mkdir -p /espace && chown node:node /espace

ENV HOME=/home/agent \
    NPM_CONFIG_PREFIX=/home/agent/.local \
    NPM_CONFIG_CACHE=/home/agent/.cache/npm \
    PATH=/home/agent/.local/bin:$PATH \
    NODE_USE_ENV_PROXY=1

USER 1000:1000
WORKDIR /espace
CMD ["bash"]
