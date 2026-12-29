-- Compte de la passerelle LLM, limité à sa base (ADR 0032, décision 19). Rejoué à chaque démarrage,
-- donc aussi après une restauration, où tout appartient au compte de Cadence.
SET log_min_error_statement = panic; -- le mot de passe ne va pas dans le journal
\getenv mot BASE_MOT_DE_PASSE
SELECT 'CREATE DATABASE litellm' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'litellm') \gexec
SELECT 'CREATE ROLE litellm' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'litellm') \gexec
ALTER ROLE litellm LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'mot';
ALTER DATABASE litellm OWNER TO litellm;
SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', datname)
  FROM pg_database WHERE NOT datistemplate AND datname <> 'litellm' \gexec

\connect litellm
SELECT format('ALTER TABLE %s OWNER TO litellm', oid::regclass) FROM pg_class o
  WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p', 'v', 'm', 'S')
    AND relowner <> 'litellm'::regrole
    -- Une séquence suit la table de sa colonne.
    AND NOT EXISTS (SELECT FROM pg_depend WHERE classid = 'pg_class'::regclass
      AND objid = o.oid AND refclassid = 'pg_class'::regclass AND deptype IN ('a', 'i'))
  ORDER BY relkind = 'S' \gexec
SELECT format('ALTER TYPE %s OWNER TO litellm', oid::regtype) FROM pg_type
  WHERE typnamespace = 'public'::regnamespace AND typtype IN ('e', 'd')
    AND typowner <> 'litellm'::regrole \gexec
SELECT format('ALTER ROUTINE %s OWNER TO litellm', oid::regprocedure) FROM pg_proc
  WHERE pronamespace = 'public'::regnamespace AND proowner <> 'litellm'::regrole \gexec
