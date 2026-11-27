CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA public;
ALTER TABLE places ADD COLUMN location geography(Point,4326)
 GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lon,lat),4326)::geography) STORED;
CREATE INDEX places_location_gist ON places USING gist(location);
CREATE INDEX facts_area_embedding_scope ON facts(area_id,embedding_model) WHERE kind='atomic_fact';
CREATE INDEX facts_place_embedding_scope ON facts(place_id,embedding_model) WHERE kind='atomic_fact';
