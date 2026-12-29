# Commandes de développement de Cadence, à lancer depuis backend/.
#
#   make infra-up && make migrer && uv run pytest
#
# Les variables CADENCE_* ont ici des valeurs par défaut qui pointent vers
# l'infrastructure locale (infra/docker-compose.dev.yml). Une valeur non vide du fichier
# .env à la racine du dépôt l'emporte, puis celle de l'environnement du shell.

COMPOSE := docker compose -f ../infra/docker-compose.dev.yml
# Fichiers montés dans la passerelle. Compose ne voit pas que leur contenu a changé : leur empreinte
# entre dans la définition du conteneur, qui est alors recréé.
EXTENSIONS_PASSERELLE := ../infra/passerelle/cadence.yaml ../infra/passerelle/garde_sortie.py \
	src/cadence/passerelle/sortie_sure.py

-include ../.env

# Valeurs de développement local uniquement (voir le commentaire du compose), appliquées
# quand la variable est absente ou vide.
# Elles suivent les variables CADENCE_DEV_* du compose (utilisateur, mot de passe, base,
# ports) : changer un port de développement ne demande pas de réécrire l'URL (P2-7).
# Utilisateur et mot de passe sont encodés pour l'URL (`%` d'abord, puis les séparateurs) :
# un mot de passe contenant `/`, `@` ou `:` donnait une adresse fausse (R5, recette de #35).
# SQLAlchemy décode ces séquences en lisant l'URL.
diese := \#
encoder_url = $(subst $(diese),%23,$(subst ],%5D,$(subst [,%5B,$(subst ?,%3F,$(subst :,%3A,$(subst /,%2F,$(subst @,%40,$(subst %,%25,$(1)))))))))
ifeq ($(strip $(CADENCE_DATABASE_URL)),)
CADENCE_DATABASE_URL := postgresql+asyncpg://$(call encoder_url,$(or $(CADENCE_DEV_POSTGRES_USER),cadence)):$(call encoder_url,$(or $(CADENCE_DEV_POSTGRES_PASSWORD),cadence))@127.0.0.1:$(or $(CADENCE_DEV_POSTGRES_PORT),5432)/$(or $(CADENCE_DEV_POSTGRES_DB),cadence)
endif
ifeq ($(strip $(CADENCE_TEMPORAL_ADDRESS)),)
CADENCE_TEMPORAL_ADDRESS := 127.0.0.1:$(or $(CADENCE_DEV_TEMPORAL_PORT),7233)
endif

# Courriels de développement : tout part vers Mailpit (aucune distribution réelle).
ifeq ($(strip $(CADENCE_SMTP_HOST)),)
CADENCE_SMTP_HOST := 127.0.0.1
CADENCE_SMTP_PORT := $(or $(CADENCE_DEV_MAILPIT_SMTP_PORT),1025)
CADENCE_SMTP_SECURITY := aucune
endif
ifeq ($(strip $(CADENCE_EMAIL_TO)),)
CADENCE_EMAIL_TO := porteur@exemple.test
endif

# Transmet aux commandes (uv, docker compose) les variables du .env et celles ci-dessus.
export

.PHONY: infra-up infra-down passerelle-up passerelle-down migrer demo worker api \
	interface poste sauvegarder restaurer migrer-vers-serveur revenir-au-poste

## infra-up : démarre PostgreSQL, Temporal et Mailpit, et attend qu'ils soient prêts
infra-up:
	$(COMPOSE) up --detach --wait

## infra-down : arrête l'infrastructure (les volumes sont conservés)
infra-down:
	$(COMPOSE) down

## passerelle-up : démarre la passerelle LiteLLM (profil « passerelle », session 17) ;
## exige CADENCE_PASSERELLE_CLE_MAITRE (voir .env.example)
passerelle-up:
	@CADENCE_PASSERELLE_EMPREINTE="$$(cat $(EXTENSIONS_PASSERELLE) | sha256sum | cut -d ' ' -f 1)" \
		$(COMPOSE) --profile passerelle up --detach --wait passerelle-llm

## passerelle-down : arrête et retire la passerelle (sa base `litellm` est conservée)
passerelle-down:
	$(COMPOSE) --profile passerelle rm --stop --force passerelle-llm passerelle-llm-base

## migrer : applique les migrations Alembic jusqu'à la dernière révision
migrer:
	uv run alembic upgrade head

## demo : charge le jeu de démonstration fictif (idempotent ; base migrée requise)
demo:
	uv run cadence-demo

## worker : lance le worker Temporal du pilotage (Ctrl+C pour l'arrêter)
worker:
	uv run python -m cadence.pilotage.worker

## api : sert l'API sur http://127.0.0.1:8000 (variables CADENCE_API_*, voir .env.example)
api:
	uv run cadence-api

## interface : sert l'interface sur http://localhost:5173
interface:
	cd ../web && pnpm dev

## poste : relance tout après un redémarrage du PC, dans un seul terminal (Ctrl+C arrête tout ;
## l'infrastructure continue, `make infra-down` l'arrête). Ne met jamais la base à jour lui-même,
## et ne démarre rien si Cadence tourne déjà dans un autre terminal. L'interface y lit toujours
## l'API, par le relais de Vite sous `/api` : ces deux réglages l'emportent sur le .env (RL-37).
poste:
	@uv run python -m cadence.poste
	@$(COMPOSE) up --detach --wait || { echo "L'infrastructure ne démarre pas. Port réservé par Windows : docs/DEVELOPPEMENT.md, « Relancer un poste »." >&2; exit 1; }
	@../infra/sauvegarde.sh controler
	@$(if $(strip $(CADENCE_PASSERELLE_CLE_MAITRE)),$(MAKE) --no-print-directory passerelle-up,echo "Passerelle non lancée : CADENCE_PASSERELLE_CLE_MAITRE absente.")
	@uv run alembic current --check-heads >/dev/null || { echo "La base n'est pas à jour : make sauvegarder, puis make migrer, puis make poste." >&2; exit 1; }
	@$(MAKE) --no-print-directory -j3 api worker interface \
		VITE_API_URL=/api CADENCE_API_RACINE=/api

## sauvegarder : copie PostgreSQL et Temporal ensemble, API et worker arrêtés
sauvegarder:
	@../infra/sauvegarde.sh sauvegarder

## restaurer : remet PostgreSQL et Temporal d'une même sauvegarde (SAUVEGARDE=<dossier>)
restaurer:
	@../infra/sauvegarde.sh restaurer "$(SAUVEGARDE)"

## migrer-vers-serveur : prépare le transfert de ce poste (SERVEUR=https://…), qui ne pilote alors
## plus rien (docs/EXPLOITATION.md, « Migrer le poste »)
migrer-vers-serveur:
	@../infra/sauvegarde.sh migrer "$(SERVEUR)"

## revenir-au-poste : annule le transfert, avec le code donné par « sudo cadence abandonner »
revenir-au-poste:
	@../infra/sauvegarde.sh revenir
