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
    CREATE TYPE lead_intent AS ENUM ('buy', 'sell', 'rent', 'rent_out');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
-- week 4: renters are leads too ("portion rent pe chahiye"). A database made in week 2-3 has
-- only buy/sell; ADD VALUE IF NOT EXISTS brings it level (values can be added, never removed).
ALTER TYPE lead_intent ADD VALUE IF NOT EXISTS 'rent';
ALTER TYPE lead_intent ADD VALUE IF NOT EXISTS 'rent_out';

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
        "lead_intent": ["buy", "sell", "rent", "rent_out"],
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
        -- contains, not equals: labels are only ever added (week 4 added rent/rent_out), so a
        -- database upgraded by a newer week must still pass an older week's check
        IF got IS NULL OR NOT got @> (want -> name) THEN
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

-- Week 4 (Waleed): the voice pipeline. One row per voice note, its transcript, the lead read
-- from it, and a timeline of every workflow step (what the dashboard draws). Statuses are
-- text + CHECK like `task`, so a new step never needs an enum migration.
CREATE TABLE IF NOT EXISTS voice_note (
    id          text        PRIMARY KEY CHECK (id ~ '^note-[0-9a-f]{12}$'),
    sha256      text        NOT NULL UNIQUE CHECK (sha256 ~ '^[0-9a-f]{64}$'),  -- same file twice = same note
    source      text        NOT NULL DEFAULT 'upload'
                CHECK (source IN ('mic', 'upload', 'whatsapp', 'sample')),
    filename    text        CHECK (length(filename) <= 255),
    codec       text,
    bytes       integer     NOT NULL CHECK (bytes > 0),
    duration_s  real        NOT NULL CHECK (duration_s >= 0),
    audio_path  text        NOT NULL,  -- the original file, sent to cloud ASR as is
    wav_path    text        NOT NULL,  -- 16 kHz mono, for Whisper
    thread_id   text        NOT NULL UNIQUE,  -- the LangGraph thread that processes it
    status      text        NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'transcribing', 'extracting', 'needs_review',
                                  'saved', 'failed')),
    error       text        CHECK (length(error) <= 2000),
    received_at timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS voice_note_received_idx ON voice_note (received_at DESC);
CREATE OR REPLACE TRIGGER voice_note_updated_at
    BEFORE UPDATE ON voice_note
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE IF NOT EXISTS transcript (
    note_id     text        PRIMARY KEY REFERENCES voice_note (id) ON DELETE CASCADE,
    text        text        NOT NULL,  -- what the ASR wrote
    roman_text  text,                  -- Roman Urdu (the extractor transliterates other scripts)
    language    text,
    provider    text        NOT NULL CHECK (provider IN ('whisper', 'gemini')),
    model       text        NOT NULL,
    device      text        NOT NULL CHECK (device IN ('cuda', 'cpu', 'cloud')),
    decode_ms   integer     NOT NULL CHECK (decode_ms >= 0),
    segments    jsonb       NOT NULL DEFAULT '[]'::jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS lead (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    note_id          text        NOT NULL UNIQUE REFERENCES voice_note (id) ON DELETE CASCADE,
    message_type     text        NOT NULL
                     CHECK (message_type IN ('lead', 'price_query', 'negotiation', 'visit', 'other')),
    intent           lead_intent,
    property_type    property_kind,
    city             text,
    society          text,
    phase            text,
    area_marla       numeric(8, 2) CHECK (area_marla > 0),
    price_pkr        bigint      CHECK (price_pkr >= 0),  -- demand, budget or monthly rent
    down_payment_pkr bigint      CHECK (down_payment_pkr >= 0),
    phone            text        CHECK (phone ~ '^\+?[0-9 -]{7,20}$'),  -- the client's, typed by the dealer
    features         text[]      NOT NULL DEFAULT '{}',
    summary          text,
    confidence       jsonb       NOT NULL DEFAULT '{}'::jsonb,  -- field -> 0..1 (our checks)
    checks           jsonb       NOT NULL DEFAULT '{}'::jsonb,  -- field -> why that confidence
    evidence         jsonb       NOT NULL DEFAULT '[]'::jsonb,  -- [{field, quote}] from the note
    extractor        text        NOT NULL,  -- "gemini/gemini-3.5-flash-lite"
    status           text        NOT NULL DEFAULT 'needs_review'
                     CHECK (status IN ('needs_review', 'confirmed', 'filed')),
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    confirmed_at     timestamptz,
    CHECK ((status = 'confirmed') = (confirmed_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS lead_status_idx ON lead (status, created_at DESC);
-- matching (week 13) filters leads by society + type first
CREATE INDEX IF NOT EXISTS lead_society_idx ON lead (lower(society), property_type)
    WHERE message_type = 'lead';
CREATE OR REPLACE TRIGGER lead_updated_at
    BEFORE UPDATE ON lead
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TABLE IF NOT EXISTS run_event (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    note_id  text        NOT NULL REFERENCES voice_note (id) ON DELETE CASCADE,
    node     text        NOT NULL CHECK (node ~ '^[a-z_]{2,40}$'),
    status   text        NOT NULL
             CHECK (status IN ('ok', 'error', 'retry', 'fallback', 'paused', 'skipped')),
    ms       integer     CHECK (ms >= 0),
    detail   jsonb       NOT NULL DEFAULT '{}'::jsonb,
    at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS run_event_note_idx ON run_event (note_id, id);

INSERT INTO schema_version (version) VALUES (1), (2), (3) ON CONFLICT (version) DO NOTHING;
