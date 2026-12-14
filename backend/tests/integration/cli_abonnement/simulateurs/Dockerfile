# Images de test : la vraie image de passe dont la CLI officielle est remplacée par son
# simulateur (session 20). Point d'entrée, script de préparation et utilisateur inchangés.
ARG BASE
FROM ${BASE}
ARG CHEMIN_CLI
ARG SIMULATEUR
USER root
RUN rm -f ${CHEMIN_CLI}
COPY ${SIMULATEUR} ${CHEMIN_CLI}
RUN chmod 0755 ${CHEMIN_CLI}
USER 1000:1000
