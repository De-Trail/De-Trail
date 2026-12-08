"""Transactional PostgreSQL knowledge storage. Embeddings are computed before locks."""
from __future__ import annotations

import hashlib
import threading
import time
import uuid
import math
from contextlib import contextmanager

from narration.research.config import TOPICS
from narration.models.config import EmbeddingDedupConfig
from narration.models.encoder import normalized_vector
from narration.storage.config import PostgresStorageConfig
from narration.storage.identity import _id, _key, _url
from narration.storage.context import append_context


def _embedding_list(value):
    """pgvector 0.4 returns an ndarray; 0.5 returns its Vector wrapper."""
    if value is None:
        return None
    return value.to_list() if hasattr(value, 'to_list') else value.tolist()


class PostgresKnowledgeRepository:
    def __init__(self, dsn, *, fact_encoder, dedup_config=None, pool_size=PostgresStorageConfig().pool_size,
                 connect_timeout_s=PostgresStorageConfig().connect_timeout_s,
                 statement_timeout_s=PostgresStorageConfig().statement_timeout_s,
                 lock_timeout_s=PostgresStorageConfig().lock_timeout_s,
                 embedding_dimensions=PostgresStorageConfig().embedding_dimensions,
                 schema_revision=PostgresStorageConfig().schema_revision):
        if any(not math.isfinite(v) or v<=0 for v in (connect_timeout_s,statement_timeout_s,lock_timeout_s)):
            raise ValueError('Database timeouts must be positive and finite')
        self._statement_timeout_ms=max(1,int(statement_timeout_s*1000))
        self._lock_timeout_ms=max(1,int(lock_timeout_s*1000))
        try:
            from psycopg_pool import ConnectionPool
            from psycopg.rows import dict_row
            from pgvector.psycopg import register_vector
            from psycopg.types.json import Jsonb
            from pgvector import Vector
        except ImportError as exc:
            raise RuntimeError('Install psycopg[binary,pool] and pgvector in the kernel environment') from exc
        self._json = Jsonb
        self._vector = Vector
        if fact_encoder.dimensions != embedding_dimensions:
            raise ValueError('Encoder dimensions do not match PostgreSQL configuration')
        self.embedding_dimensions = embedding_dimensions
        self.fact_encoder = fact_encoder
        self.dedup_config = dedup_config or EmbeddingDedupConfig()
        self.dedup_events = []
        self._local = threading.local()
        self._encoder_lock = threading.Lock()
        def configure(conn):
            extensions = {row['extname'] for row in conn.execute(
                "SELECT extname FROM pg_extension WHERE extname IN ('vector','postgis')").fetchall()}
            if extensions != {'vector', 'postgis'}:
                raise RuntimeError('Knowledge database requires vector and postgis extensions')
            revision = conn.execute('SELECT version_num FROM alembic_version').fetchone()
            if not revision or revision['version_num'] != schema_revision:
                raise RuntimeError(f'Knowledge database migrations must be at revision {schema_revision}')
            dimension = conn.execute("SELECT atttypmod FROM pg_attribute WHERE attrelid='facts'::regclass AND attname='embedding'").fetchone()['atttypmod']
            if dimension != self.embedding_dimensions:
                raise ValueError('Database vector dimensions require a compatible model and schema migration')
            register_vector(conn)
            conn.commit()
        self.pool = ConnectionPool(dsn, min_size=1, max_size=pool_size,
                                   open=True, kwargs={'row_factory': dict_row,'connect_timeout':max(1,math.ceil(connect_timeout_s))}, configure=configure)
        try:
            self.pool.wait(timeout=connect_timeout_s)
        except BaseException:
            self.pool.close()
            raise

    def close(self):
        self.pool.close()

    @contextmanager
    def _transaction(self, subject=None):
        with self.pool.connection() as conn:
            with conn.transaction():
                conn.execute(f'SET LOCAL statement_timeout = {self._statement_timeout_ms}')
                conn.execute(f'SET LOCAL lock_timeout = {self._lock_timeout_ms}')
                if subject:
                    key = int.from_bytes(hashlib.sha256(subject.encode()).digest()[:8], 'big', signed=True)
                    conn.execute('SELECT pg_advisory_xact_lock(%s)', (key,))
                yield conn

    def upsert_area(self, *, kind, name, parent_id):
        if kind not in {'country','region','city','district','neighbourhood'} or not name.strip():
            raise ValueError('Invalid area')
        identifier = _id('area', f'{kind}|{parent_id or ""}|{_key(name)}')
        data = dict(area_id=identifier, kind=kind, name=name.strip(), parent_id=parent_id)
        with self._transaction() as conn:
            conn.execute('INSERT INTO areas VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                         (identifier,parent_id,kind,name.strip(),self._json(data)))
        return identifier

    def upsert_place(self, *, overture_id, name, area_id, lat, lon, category, aliases):
        if not overture_id.strip() or not name.strip() or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise ValueError('Invalid place')
        identifier = f'place:overture:{overture_id}'
        data = dict(place_id=identifier,overture_id=overture_id,name=name,area_id=area_id,
                    lat=lat,lon=lon,category=category,aliases=sorted(set(aliases)))
        with self._transaction(identifier) as conn:
            old = conn.execute('SELECT lat,lon FROM places WHERE place_id=%s', (identifier,)).fetchone()
            if old and (old['lat'],old['lon']) != (lat,lon):
                raise ValueError('Conflicting coordinates for Overture ID')
            conn.execute('INSERT INTO places(place_id,overture_id,area_id,lat,lon,data) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                         (identifier,overture_id,area_id,lat,lon,self._json(data)))
        return identifier

    def upsert_source(self, *, url, title, provider, evidence_text, evidence_kind='page',
                      metadata=None, replace_content=False):
        if evidence_kind not in {'page','snippet'} or not evidence_text.strip():
            raise ValueError('Invalid source evidence')
        url = _url(url)
        identifier = _id('source', url)
        digest = hashlib.sha256(evidence_text.encode()).hexdigest()
        version = _id('version', f'{identifier}|{digest}|{evidence_kind}')
        with self._transaction(identifier) as conn:
            old = conn.execute('SELECT data FROM sources WHERE source_id=%s',(identifier,)).fetchone()
            data = old['data'] if old else dict(source_id=identifier,url=url,title=title,
                providers=[],metadata={},evidence_text=evidence_text,evidence_kind=evidence_kind)
            data['providers'] = sorted(set(data['providers']) | {provider})
            data['metadata'].update(metadata or {})
            if (not old or replace_content or (evidence_kind=='page' and data['evidence_kind']=='snippet')
                    or (evidence_kind==data['evidence_kind'] and len(evidence_text)>len(data['evidence_text']))):
                data.update(evidence_text=evidence_text,evidence_kind=evidence_kind,version_id=version)
            conn.execute('INSERT INTO sources VALUES (%s,%s,%s) ON CONFLICT(source_id) DO UPDATE SET data=excluded.data',
                         (identifier,url,self._json(data)))
            conn.execute('INSERT INTO source_versions(version_id,source_id,content_hash,evidence_text,evidence_kind) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                         (version,identifier,digest,evidence_text,evidence_kind))
        # Bind citations to the exact input seen by this synchronous worker, not a later refresh.
        if not hasattr(self._local, 'versions'):
            self._local.versions = {}
        self._local.versions[identifier] = version
        return identifier

    def save_area_image(self, source_id, area_id, image):
        if not image.get('image_url'):
            raise ValueError('Area image requires a public URL')
        with self._transaction(source_id) as conn:
            if not conn.execute('SELECT 1 FROM areas WHERE area_id=%s', (area_id,)).fetchone():
                raise ValueError('Unknown image area')
            row = conn.execute('SELECT data FROM sources WHERE source_id=%s', (source_id,)).fetchone()
            if row is None:
                raise ValueError('Unknown image source')
            data = row['data']
            data.setdefault('metadata', {})['area_image:' + area_id] = dict(image)
            conn.execute('UPDATE sources SET data=%s WHERE source_id=%s', (self._json(data), source_id))

    def get_area_image(self, area_id):
        with self._transaction() as conn:
            row = conn.execute("""
                WITH RECURSIVE hierarchy AS (
                    SELECT area_id, parent_id, 0 AS depth FROM areas WHERE area_id=%s
                    UNION ALL
                    SELECT a.area_id, a.parent_id, h.depth+1
                    FROM areas a JOIN hierarchy h ON a.area_id=h.parent_id WHERE h.depth<8
                )
                SELECT s.data->'metadata'->('area_image:' || h.area_id) AS image
                FROM hierarchy h JOIN sources s
                    ON s.data->'metadata' ? ('area_image:' || h.area_id)
                WHERE s.data->'metadata'->('area_image:' || h.area_id)->>'image_url' <> ''
                ORDER BY h.depth, s.source_id LIMIT 1
                """, (area_id,)).fetchone()
            return row['image'] if row else None

    def _versions(self, conn, source_ids):
        versions = []
        for sid in sorted(set(source_ids)):
            row = conn.execute('SELECT data FROM sources WHERE source_id=%s',(sid,)).fetchone()
            if not row:
                raise ValueError('Unknown source')
            versions.append(getattr(self._local,'versions',{}).get(sid) or row['data']['version_id'])
        return versions

    def _subject(self, conn, subject):
        area = conn.execute('SELECT 1 FROM areas WHERE area_id=%s',(subject,)).fetchone()
        if area:
            return subject, None
        if conn.execute('SELECT 1 FROM places WHERE place_id=%s',(subject,)).fetchone():
            return None, subject
        raise ValueError('Unknown fact subject')

    def add_fact(self, *, subject_id, content, topic, subtopic, source_ids, worker, tags=None, context=''):
        if not content.strip() or not source_ids or topic not in TOPICS or not worker.strip() or any(t not in TOPICS for t in tags or []):
            raise ValueError('Invalid fact')
        started = time.perf_counter()
        observation = _id('fact', f'{subject_id}|{_key(topic)}|{_key(content)}')
        with self._transaction() as conn:
            known = conn.execute('SELECT fact_id FROM fact_observations WHERE observation_id=%s',(observation,)).fetchone()
        vector = None
        if not known:
            with self._encoder_lock:
                vectors = self.fact_encoder.encode_many([content.strip()],batch_size=self.dedup_config.batch_size)
                if len(vectors)!=1:
                    raise ValueError('Encoder returned wrong vector count')
                values = normalized_vector(vectors[0],self.fact_encoder.dimensions)
            if len(values)!=self.embedding_dimensions:
                raise ValueError('Encoder dimensions do not match the configured schema')
            vector = self._vector(values)
        with self._transaction(subject_id) as conn:
            area,place = self._subject(conn,subject_id)
            versions = self._versions(conn,source_ids)
            existing = conn.execute('SELECT fact_id FROM fact_observations WHERE observation_id=%s',(observation,)).fetchone()
            score = None
            candidates = []
            if existing:
                identifier,status = existing['fact_id'],'existing'
            else:
                candidates = conn.execute('''SELECT fact_id, 1-(embedding <=> %s::vector) AS similarity
                    FROM facts WHERE kind='atomic_fact' AND embedding_model=%s
                    AND COALESCE((data->>'active')::boolean,true)
                    AND COALESCE(data->>'duplicate_of','')=''
                    AND (area_id=%s OR place_id=%s) ORDER BY embedding <=> %s::vector, fact_id LIMIT %s''',
                    (vector,self.fact_encoder.model_name,area,place,vector,self.dedup_config.diagnostic_candidates)).fetchall()
                best = candidates[0] if candidates else None
                score = float(best['similarity']) if best else None
                status = 'merged' if score is not None and score>=self.dedup_config.similarity_threshold else 'created'
                identifier = best['fact_id'] if status=='merged' else f'fact:{uuid.uuid4().hex}'
                if status=='created':
                    data = dict(fact_id=identifier,subject_id=subject_id,kind='atomic_fact',content=content.strip(),
                                topic=topic,subtopic=subtopic.strip(),tags=[],source_ids=[],workers=[],active=True)
                    conn.execute('INSERT INTO facts(fact_id,area_id,place_id,kind,content,embedding,embedding_model,data) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                                 (identifier,area,place,'atomic_fact',content.strip(),vector,self.fact_encoder.model_name,self._json(data)))
                conn.execute('INSERT INTO fact_observations(observation_id,fact_id,content,similarity,data) VALUES (%s,%s,%s,%s,%s)',
                    (observation,identifier,content.strip(),score,self._json(dict(topic=topic,subtopic=subtopic,tags=tags or [],worker=worker,
                     model=self.fact_encoder.model_name,threshold=self.dedup_config.similarity_threshold,status=status,context=context.strip()))))
            stored = conn.execute('SELECT data,contexts FROM facts WHERE fact_id=%s FOR UPDATE',(identifier,)).fetchone()
            data = stored['data']
            contexts = append_context(stored['contexts'],context,observation)
            data['source_ids'] = sorted(set(data['source_ids']) | set(source_ids))
            data['workers'] = sorted(set(data['workers']) | {worker})
            data['tags'] = sorted(set(data['tags']) | set(tags or []) | {topic})
            conn.execute('UPDATE facts SET data=%s,contexts=%s WHERE fact_id=%s',(self._json(data),self._json(contexts),identifier))
            observed=conn.execute('SELECT data FROM fact_observations WHERE observation_id=%s',(observation,)).fetchone()['data']
            observed['contexts']=append_context(observed.get('contexts'),context,observation)
            if not observed.get('context'): observed['context']=context.strip()
            conn.execute('UPDATE fact_observations SET data=%s WHERE observation_id=%s',(self._json(observed),observation))
            for version in versions:
                conn.execute('INSERT INTO fact_sources VALUES (%s,%s) ON CONFLICT DO NOTHING',(identifier,version))
                conn.execute('INSERT INTO observation_sources VALUES (%s,%s) ON CONFLICT DO NOTHING',(observation,version))
            for tag in data['tags']:
                conn.execute('INSERT INTO fact_tags VALUES (%s,%s) ON CONFLICT DO NOTHING',(identifier,tag))
        self.dedup_events.append(dict(fact_id=identifier,observation_id=observation,status=status,
            content=content,canonical_content=data['content'],best_similarity=score,candidates=candidates,
            seconds=time.perf_counter()-started))
        return identifier,status=='created'

    def replace_source_excerpts(self, *, subject_id, source_id, excerpts, worker):
        with self._transaction(subject_id) as conn:
            area,place = self._subject(conn,subject_id)
            version = self._versions(conn,[source_id])[0]
            conn.execute('''UPDATE facts SET data=jsonb_set(data,'{active}','false')
                WHERE kind='source_excerpt' AND (area_id=%s OR place_id=%s)
                AND data->'source_ids' ? %s''',(area,place,source_id))
            identifiers=[]
            for order,row in enumerate(excerpts):
                if row.get('order')!=order or not row.get('content','').strip() or row.get('topic') not in TOPICS or any(t not in TOPICS for t in row.get('tags',[])):
                    raise ValueError('Invalid source excerpt')
                identifier=_id('excerpt',f'{subject_id}|{source_id}|{order}')
                data=dict(fact_id=identifier,subject_id=subject_id,kind='source_excerpt',content=row['content'],topic=row['topic'],
                    tags=sorted(set(row.get('tags',[]))|{row['topic']}),subtopic=row.get('section_heading',''),
                    section_heading=row.get('section_heading',''),section_order=order,source_ids=[source_id],workers=[worker],active=True,embedding=None)
                conn.execute('''INSERT INTO facts(fact_id,area_id,place_id,kind,content,data) VALUES (%s,%s,%s,'source_excerpt',%s,%s)
                    ON CONFLICT(fact_id) DO UPDATE SET content=excluded.content,data=excluded.data''',
                    (identifier,area,place,row['content'],self._json(data)))
                conn.execute('DELETE FROM fact_sources WHERE fact_id=%s',(identifier,))
                conn.execute('INSERT INTO fact_sources VALUES (%s,%s)',(identifier,version))
                identifiers.append(identifier)
        return identifiers

    def has_active_source_excerpts(self, *, subject_id, source_id):
        with self._transaction() as conn:
            return bool(conn.execute('''SELECT 1 FROM facts WHERE kind='source_excerpt'
                AND (area_id=%s OR place_id=%s) AND data->'source_ids' ? %s
                AND (data->>'active')::boolean LIMIT 1''',(subject_id,subject_id,source_id)).fetchone())

    def snapshot(self):
        result=dict(schema_version=1)
        with self._transaction() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            for table,key in (('areas','area_id'),('places','place_id'),('sources','source_id'),('facts','fact_id')):
                rows=conn.execute(f'SELECT {key},data FROM {table} ORDER BY {key}').fetchall()
                result[table]={r[key]:r['data'] for r in rows}
            for row in conn.execute('SELECT fact_id,contexts,embedding,embedding_model FROM facts').fetchall():
                result['facts'][row['fact_id']].update(contexts=row['contexts'],
                    embedding=_embedding_list(row['embedding']),
                    embedding_model=row['embedding_model'])
        return result

    def diagnostics(self):
        with self._transaction() as conn:
            result = {table:conn.execute(f'SELECT * FROM {table}').fetchall() for table in
                    ('source_versions','fact_sources','fact_tags','fact_observations','observation_sources')}
            result['fact_embeddings'] = conn.execute('''SELECT fact_id,embedding_model,
                vector_dims(embedding) AS dimensions FROM facts WHERE embedding IS NOT NULL''').fetchall()
            return result

    def narration_snapshot(self):
        """Read consistent material and persisted vectors for a diagnostic session."""
        with self._transaction() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            result=dict(schema_version=1,sources={})
            for table,key in (('areas','area_id'),('places','place_id'),('facts','fact_id')):
                result[table]={r[key]:r['data'] for r in conn.execute(f'SELECT {key},data FROM {table}').fetchall()}
            for row in conn.execute('SELECT fact_id,contexts,embedding,embedding_model FROM facts').fetchall():
                result['facts'][row['fact_id']].update(contexts=row['contexts'],
                    embedding=_embedding_list(row['embedding']),
                    embedding_model=row['embedding_model'])
            return result

    def search_facts(self, *, subject_id, vector=None, tag=None, limit=20, excluded_fact_ids=()):
        if not 1<=limit<=100:
            raise ValueError('limit must be 1..100')
        with self._transaction() as conn:
            params=[subject_id,subject_id,tag,tag,list(excluded_fact_ids)]
            order='f.fact_id'
            model_filter=''
            if vector is not None:
                order='f.embedding <=> %s::vector NULLS LAST, f.fact_id'
                model_filter=' AND embedding_model=%s'
                params.append(self.fact_encoder.model_name)
                params.append(normalized_vector(vector,self.embedding_dimensions))
            params.append(limit)
            return [{**r['data'],'contexts':r['contexts'],'embedding':_embedding_list(r['embedding']),'embedding_model':r['embedding_model']} for r in conn.execute(f'''SELECT f.data,f.contexts,f.embedding,f.embedding_model FROM facts f
                WHERE (area_id=%s OR place_id=%s) AND kind='atomic_fact'
                AND COALESCE((f.data->>'active')::boolean,true)
                AND COALESCE(f.data->>'duplicate_of','')=''
                AND (%s::text IS NULL OR EXISTS(SELECT 1 FROM fact_tags t WHERE t.fact_id=f.fact_id AND tag=%s))
                AND NOT (f.fact_id = ANY(%s::text[]))
                {model_filter} ORDER BY {order} LIMIT %s''',params).fetchall()]

    def area_ancestors(self, area_id):
        with self._transaction() as conn:
            return [r['data'] for r in conn.execute('''WITH RECURSIVE chain AS (
                SELECT * FROM areas WHERE area_id=%s UNION ALL
                SELECT a.* FROM areas a JOIN chain c ON a.area_id=c.parent_id)
                SELECT data FROM chain''',(area_id,)).fetchall()]

    def source_excerpts(self, subject_id):
        with self._transaction() as conn:
            return [r['data'] for r in conn.execute('''SELECT data FROM facts
                WHERE kind='source_excerpt' AND (area_id=%s OR place_id=%s)
                AND (data->>'active')::boolean ORDER BY (data->>'section_order')::integer,fact_id''',
                (subject_id,subject_id)).fetchall()]

    def get_place(self, place_id):
        with self._transaction() as conn:
            row = conn.execute('SELECT data FROM places WHERE place_id=%s', (place_id,)).fetchone()
            return row['data'] if row else None

    def nearby_places(self, *, lat, lon, radius_m=1200, limit=20):
        if not -90<=lat<=90 or not -180<=lon<=180 or not 0<radius_m<=100000 or not 1<=limit<=100:
            raise ValueError('Invalid nearby query')
        with self._transaction() as conn:
            return self._nearby_filtered(conn,lat,lon,radius_m,limit)

    @staticmethod
    def _nearby_filtered(conn, lat, lon, radius_m, limit):
        return conn.execute("""
            SELECT p.data, ST_Distance(p.location,q.point) AS distance_m
            FROM places p
            CROSS JOIN (SELECT ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography AS point) q
            WHERE ST_DWithin(p.location,q.point,%s)
            ORDER BY distance_m,p.place_id LIMIT %s
            """, (lon,lat,radius_m,limit)).fetchall()
