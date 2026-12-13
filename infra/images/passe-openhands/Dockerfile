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
FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

COPY requirements.txt /opt/openhands-requirements.txt

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python -m venv /opt/openhands \
    && /opt/openhands/bin/pip install --no-cache-dir --require-hashes --no-deps \
        -r /opt/openhands-requirements.txt \
    && /opt/openhands/bin/openhands --version \
    && useradd --create-home --home-dir /home/agent --uid 1000 --user-group --shell /bin/bash agent \
    && mkdir -p /espace && chown agent:agent /espace

COPY --chmod=0755 cadence-passe-openhands /usr/local/bin/cadence-passe-openhands

ENV HOME=/home/agent \
    PATH=/opt/openhands/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    OPENHANDS_WORK_DIR=/espace/depot \
    OPENHANDS_SUPPRESS_BANNER=1 \
    LITELLM_LOCAL_MODEL_COST_MAP=True \
    GIT_PAGER=cat \
    PAGER=cat

USER 1000:1000
WORKDIR /espace
CMD ["cadence-passe-openhands"]
