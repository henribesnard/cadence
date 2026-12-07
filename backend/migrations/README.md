# Migrations Alembic

- Appliquer : `make migrer` (depuis `backend/`, infrastructure démarrée).
- Créer une révision : `uv run alembic revision -m "Ajoute ..."` puis compléter `upgrade()` et `downgrade()`.
- L'URL de la base est lue dans `CADENCE_DATABASE_URL` (voir `.env.example`), jamais dans `alembic.ini`.
