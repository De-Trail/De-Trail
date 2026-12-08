CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE areas (
 area_id text PRIMARY KEY, parent_id text REFERENCES areas, kind text NOT NULL,
 name text NOT NULL, data jsonb NOT NULL,
 CHECK (kind IN ('country','region','city','district','neighbourhood'))
);
CREATE INDEX ON areas(parent_id);
CREATE TABLE places (
 place_id text PRIMARY KEY, overture_id text NOT NULL UNIQUE,
 area_id text NOT NULL REFERENCES areas, lat double precision NOT NULL CHECK(lat BETWEEN -90 AND 90),
 lon double precision NOT NULL CHECK(lon BETWEEN -180 AND 180), data jsonb NOT NULL
);
CREATE INDEX ON places(area_id);
CREATE TABLE sources (source_id text PRIMARY KEY, url text NOT NULL UNIQUE, data jsonb NOT NULL);
CREATE TABLE source_versions (
 version_id text PRIMARY KEY, source_id text NOT NULL REFERENCES sources,
 content_hash text NOT NULL, evidence_text text NOT NULL, evidence_kind text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(source_id,content_hash,evidence_kind)
);
CREATE TABLE facts (
 fact_id text PRIMARY KEY, area_id text REFERENCES areas, place_id text REFERENCES places,
 kind text NOT NULL CHECK(kind IN ('atomic_fact','source_excerpt')),
 content text NOT NULL, embedding vector(384), embedding_model text,
 data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 CHECK ((area_id IS NULL) <> (place_id IS NULL)),
 CHECK (kind <> 'source_excerpt' OR embedding IS NULL)
);
CREATE INDEX ON facts(area_id,kind);
CREATE INDEX ON facts(place_id,kind);
CREATE TABLE fact_sources (
 fact_id text REFERENCES facts ON DELETE CASCADE,
 version_id text REFERENCES source_versions, PRIMARY KEY(fact_id,version_id)
);
CREATE TABLE fact_tags (
 fact_id text REFERENCES facts ON DELETE CASCADE, tag text NOT NULL, PRIMARY KEY(fact_id,tag)
);
CREATE INDEX ON fact_tags(tag);
CREATE TABLE fact_observations (
 observation_id text PRIMARY KEY, fact_id text NOT NULL REFERENCES facts,
 content text NOT NULL, similarity double precision, data jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE observation_sources (
 observation_id text REFERENCES fact_observations, version_id text REFERENCES source_versions,
 PRIMARY KEY(observation_id,version_id)
);
