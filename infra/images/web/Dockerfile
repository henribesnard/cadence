# Interface de Cadence en production : fichiers statiques servis par Caddy, sans droit root
# (session 36, docs/adr/0032). Contexte de construction : la racine du dépôt.
#   docker build -f infra/images/web/Dockerfile -t cadence-web:<version> .
FROM node:24.23.0-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS construction
WORKDIR /web
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN npm install --global "$(node -p 'require("./package.json").packageManager')" \
    && pnpm install --frozen-lockfile
COPY web/ ./
RUN VITE_API_URL=/api pnpm build

FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0
COPY infra/images/web/Caddyfile /etc/caddy/Caddyfile
COPY --from=construction /web/dist /srv
# Le binaire de l'image officielle porte une capacité (port 80) que le conteneur n'a pas : inutile
# ici, où l'on écoute sur 8080, et refusée par `no-new-privileges`.
RUN cp /usr/bin/caddy /tmp/caddy && mv /tmp/caddy /usr/bin/caddy
USER 10002:10002
