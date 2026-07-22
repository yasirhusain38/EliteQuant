-- EliteQuant AI — TimescaleDB bootstrap
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- App role helper (user already created by POSTGRES_*)
-- Hypertables are created via Alembic / SQLAlchemy migrations.
