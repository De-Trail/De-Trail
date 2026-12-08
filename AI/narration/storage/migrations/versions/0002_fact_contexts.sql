ALTER TABLE facts ADD COLUMN contexts jsonb NOT NULL DEFAULT '[]'::jsonb
 CHECK (jsonb_typeof(contexts) = 'array');
