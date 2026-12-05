-- DealersFlow.AI database schema, version 1 (week 2).
--
-- Idempotent: running it again on a database that already has it changes nothing, so the
-- app, the tests and the docker container can all apply it on start. A later change gets a
-- new block at the bottom and bumps schema_version (week 3 adds a proper migration step).
--
-- Privacy rule (PLAN.md, STANDARDS.md 6): market_listings never stores an agent's name or
-- phone. There is no column for them, and description_masked refuses Pakistani mobile numbers.

CREATE EXTENSION IF NOT EXISTS vector;

-- Postgres has no CREATE TYPE IF NOT EXISTS, so each enum is guarded.
DO $$ BEGIN
    CREATE TYPE lead_intent AS ENUM ('buy', 'sell');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE property_kind AS ENUM ('house', 'plot', 'flat', 'commercial');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE listing_purpose AS ENUM ('sale', 'rent');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE listing_source AS ENUM ('zameen', 'olx', 'graana', 'kaggle', 'dealer');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE inventory_status AS ENUM ('available', 'under_offer', 'sold', 'withdrawn');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- The guards above skip a type that already exists, even if some other app made it with
-- different labels (this happened: an old prototype in dealersflow_fyp owns a `property_type`
-- enum with PLOT/HOUSE/...). So check every label and stop loudly instead of building on it.
DO $$
DECLARE
    want jsonb := '{
        "lead_intent": ["buy", "sell"],
        "property_kind": ["house", "plot", "flat", "commercial"],
        "listing_purpose": ["sale", "rent"],
        "listing_source": ["zameen", "olx", "graana", "kaggle", "dealer"],
        "inventory_status": ["available", "under_offer", "sold", "withdrawn"]
    }';
    name text;
    got jsonb;
BEGIN
    FOR name IN SELECT jsonb_object_keys(want) LOOP
        SELECT jsonb_agg(e.enumlabel ORDER BY e.enumsortorder) INTO got
        FROM pg_type t
        JOIN pg_enum e ON e.enumtypid = t.oid
        WHERE t.typname = name AND t.typnamespace = current_schema()::regnamespace;
        IF got IS DISTINCT FROM want -> name THEN
            RAISE EXCEPTION 'enum % has labels %, schema.sql expects %', name, got, want -> name
                USING HINT = 'another app created this type: use a fresh database or drop it';
        END IF;
    END LOOP;
END $$;

CREATE TABLE IF NOT EXISTS schema_version (
    version    integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);

-- The dealer's own stock: what they can sell or rent out today.
CREATE TABLE IF NOT EXISTS inventory (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purpose       listing_purpose  NOT NULL DEFAULT 'sale',
    property_type property_kind    NOT NULL,
    city          text             NOT NULL,
    society       text             NOT NULL,
    phase         text,
    block         text,
    -- a marla is 225 sq ft in most Lahore societies but 272.25 in some (DHA, old revenue
    -- records), so the factor is stored per row instead of guessed later
    area_marla    numeric(8, 2)    NOT NULL CHECK (area_marla > 0),
    marla_sqft    numeric(6, 2)    NOT NULL DEFAULT 225 CHECK (marla_sqft IN (225, 272.25)),
    area_sqft     numeric(12, 2)   GENERATED ALWAYS AS (area_marla * marla_sqft) STORED,
    beds          smallint CHECK (beds BETWEEN 0 AND 30),
    baths         smallint CHECK (baths BETWEEN 0 AND 30),
    price_pkr     bigint           NOT NULL CHECK (price_pkr > 0),
    notes         text,
    status        inventory_status NOT NULL DEFAULT 'available',
    -- EmbeddingGemma 768-d vector of the listing text, filled from week 12 for matching
    embedding     vector(768),
    created_at    timestamptz      NOT NULL DEFAULT now(),
    updated_at    timestamptz      NOT NULL DEFAULT now()
);

-- Scraped and public-dataset listings: the training data for the price models.
CREATE TABLE IF NOT EXISTS market_listings (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source             listing_source  NOT NULL,
    source_id          text            NOT NULL,  -- the portal's own listing id
    url                text,
    purpose            listing_purpose NOT NULL DEFAULT 'sale',
    property_type      property_kind   NOT NULL,
    city               text            NOT NULL,
    society            text,
    phase              text,
    block              text,
    area_marla         numeric(8, 2)   NOT NULL CHECK (area_marla > 0),
    marla_sqft         numeric(6, 2)   NOT NULL DEFAULT 225 CHECK (marla_sqft IN (225, 272.25)),
    area_sqft          numeric(12, 2)  GENERATED ALWAYS AS (area_marla * marla_sqft) STORED,
    beds               smallint CHECK (beds BETWEEN 0 AND 30),
    baths              smallint CHECK (baths BETWEEN 0 AND 30),
    price_pkr          bigint          NOT NULL CHECK (price_pkr > 0),
    -- price moved to one reference month with the Zameen index (week 6)
    price_adjusted_pkr bigint CHECK (price_adjusted_pkr > 0),
    adjusted_to        date,
    description_masked text CHECK (description_masked !~ '(\+?92|0)3[0-9]{2}[ -]?[0-9]{7}'),
    first_seen         date            NOT NULL,
    last_seen          date            NOT NULL,
    scraped_at         timestamptz     NOT NULL DEFAULT now(),
    CONSTRAINT market_listings_source_uniq UNIQUE (source, source_id),
    CONSTRAINT market_listings_seen_order CHECK (last_seen >= first_seen),
    CONSTRAINT market_listings_adjusted_pair
        CHECK ((price_adjusted_pkr IS NULL) = (adjusted_to IS NULL))
);

-- B-tree indexes for the queries we know we will run.
-- comparable listings for a valuation: same city + society + type, similar size
CREATE INDEX IF NOT EXISTS market_listings_comps_idx
    ON market_listings (city, society, property_type, area_marla);
-- the time split (old -> train, newest month -> test) and the weekly refresh
CREATE INDEX IF NOT EXISTS market_listings_last_seen_idx ON market_listings (last_seen);
-- matching filter: never cross-city, then type and purpose, then budget
CREATE INDEX IF NOT EXISTS inventory_filter_idx
    ON inventory (city, property_type, purpose, status);
CREATE INDEX IF NOT EXISTS inventory_price_idx ON inventory (price_pkr);
-- pgvector HNSW for "find listings like this buyer request" (cosine, week 13)
CREATE INDEX IF NOT EXISTS inventory_embedding_hnsw
    ON inventory USING hnsw (embedding vector_cosine_ops);

CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER inventory_updated_at
    BEFORE UPDATE ON inventory
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Background jobs (week 3, Rehan): transcribe / extract / embed. A worker takes one with
-- FOR UPDATE SKIP LOCKED (backend/workflow/tasks.py). status is text + CHECK, not an enum,
-- because the lifecycle may still grow and enum values can't be removed later.
CREATE TABLE IF NOT EXISTS task (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind         text        NOT NULL CHECK (kind ~ '^[a-z_]{2,40}$'),
    payload      jsonb       NOT NULL DEFAULT '{}'::jsonb,
    status       text        NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    attempts     smallint    NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts smallint    NOT NULL DEFAULT 3 CHECK (max_attempts BETWEEN 1 AND 10),
    run_after    timestamptz NOT NULL DEFAULT now(),
    thread_id    text,
    error        text        CHECK (length(error) <= 2000),
    created_at   timestamptz NOT NULL DEFAULT now(),
    started_at   timestamptz,
    finished_at  timestamptz,
    CHECK (attempts <= max_attempts),
    CHECK (status <> 'running' OR started_at IS NOT NULL),
    CHECK ((status IN ('done', 'failed', 'cancelled')) = (finished_at IS NOT NULL))
);
-- only queued rows are ever searched for work, so the index holds only those
CREATE INDEX IF NOT EXISTS task_queued_idx ON task (run_after, id) WHERE status = 'queued';
CREATE INDEX IF NOT EXISTS task_thread_idx ON task (thread_id) WHERE thread_id IS NOT NULL;

INSERT INTO schema_version (version) VALUES (1), (2) ON CONFLICT (version) DO NOTHING;
