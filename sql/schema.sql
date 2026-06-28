-- =============================================================
-- PHASE 4 + UPGRADE: POSTGRESQL SCHEMA FOR THE NETFLIX-RAG PROJECT
-- =============================================================
-- Database name: rag_project
--
-- Run with:
--   psql -U postgres -c "CREATE DATABASE rag_project;"
--   psql -U postgres -d rag_project -f sql/schema.sql
--
-- The application layer (database/db_manager.py) also creates the
-- tables programmatically via SQLAlchemy, so this script is mainly
-- for manual provisioning / DBA workflows.
-- =============================================================

-- Drop tables if they exist (idempotent re-runs)
DROP TABLE IF EXISTS analytics;
DROP TABLE IF EXISTS saved_recommendations;
DROP TABLE IF EXISTS chat_history;
DROP TABLE IF EXISTS clean_data;
DROP TABLE IF EXISTS raw_data;

-- -------------------------------------------------------------
-- raw_data : original Netflix catalogue (one row per title)
-- -------------------------------------------------------------
CREATE TABLE raw_data (
    show_id        TEXT PRIMARY KEY,
    type           TEXT,
    title          TEXT,
    director       TEXT,
    cast           TEXT,
    country        TEXT,
    date_added     TEXT,           -- ISO date string (raw)
    release_year   INTEGER,
    rating         TEXT,
    duration       TEXT,
    listed_in      TEXT,
    description    TEXT
);

-- -------------------------------------------------------------
-- clean_data : cleaned, deduplicated dataset
-- -------------------------------------------------------------
CREATE TABLE clean_data (
    show_id        TEXT PRIMARY KEY,
    type           TEXT,
    title          TEXT NOT NULL,
    director       TEXT,
    cast           TEXT,
    country        TEXT,
    date_added     DATE,           -- proper DATE column
    release_year   INTEGER,
    rating         TEXT,
    duration       TEXT,
    listed_in      TEXT,
    description    TEXT NOT NULL
);

CREATE INDEX idx_clean_type          ON clean_data(type);
CREATE INDEX idx_clean_country       ON clean_data(country);
CREATE INDEX idx_clean_release_year  ON clean_data(release_year);
CREATE INDEX idx_clean_rating        ON clean_data(rating);

-- =============================================================
-- UPGRADE: USER-FACING TABLES (Priority 8)
-- =============================================================

-- -------------------------------------------------------------
-- chat_history : every question / answer pair
-- -------------------------------------------------------------
CREATE TABLE chat_history (
    id           BIGSERIAL PRIMARY KEY,
    session_id   TEXT        NOT NULL,         -- per browser session
    role         TEXT        NOT NULL,         -- 'user' | 'bot'
    content      TEXT        NOT NULL,
    sources_json TEXT,                          -- JSON blob of citations
    feedback     TEXT,                          -- 'like' | 'dislike' | NULL
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_chat_session     ON chat_history(session_id, created_at DESC);
CREATE INDEX idx_chat_created_at  ON chat_history(created_at DESC);

-- -------------------------------------------------------------
-- saved_recommendations : titles the user has saved
-- -------------------------------------------------------------
CREATE TABLE saved_recommendations (
    id           BIGSERIAL PRIMARY KEY,
    session_id   TEXT NOT NULL,
    show_id      TEXT NOT NULL,
    title        TEXT NOT NULL,
    type         TEXT,
    year         INTEGER,
    rating       TEXT,
    country      TEXT,
    genre        TEXT,
    description  TEXT,
    score        REAL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (session_id, show_id)
);

CREATE INDEX idx_saved_session ON saved_recommendations(session_id, created_at DESC);

-- -------------------------------------------------------------
-- analytics : per-event activity (asked, viewed, saved, etc.)
-- -------------------------------------------------------------
CREATE TABLE analytics (
    id          BIGSERIAL PRIMARY KEY,
    session_id  TEXT,
    event       TEXT NOT NULL,        -- 'chat' | 'search' | 'save' | 'feedback' | 'dashboard_view'
    query       TEXT,
    metadata    TEXT,                 -- JSON
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_analytics_event   ON analytics(event, created_at DESC);
CREATE INDEX idx_analytics_session ON analytics(session_id, created_at DESC);
