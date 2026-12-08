"""JSON knowledge writes with canonical fact aggregation."""
from narration.storage.json import JsonKnowledgeRepository
from narration.storage.identity import _id, _key
from narration.storage.context import append_context
from narration.models.encoder import normalized_vector

class CanonicalJsonRepository(JsonKnowledgeRepository):

    def add_fact(self, *, subject_id, content, topic, subtopic, source_ids, worker, tags=None, context=''):
        if not source_ids or not content.strip() or (not topic.strip()) or (not worker.strip()):
            raise ValueError('Invalid fact')
        oid = _id('fact', f'{subject_id}|{_key(topic)}|{_key(content)}')
        with self._lock:
            if subject_id not in self._data['areas'] and subject_id not in self._data['places']:
                raise ValueError('Unknown subject')
            if set(source_ids) - self._data['sources'].keys():
                raise ValueError('Unknown source')
            observations = self._data.setdefault('fact_observations', {})
            known = observations.get(oid)
            identifier = known['fact_id'] if known else oid
            row = self._data['facts'].get(identifier)
            score = None
            status = 'existing'
            if row is None:
                self.backfill_fact_embeddings()
                vector = normalized_vector(self.fact_encoder.encode_many([content.strip()], batch_size=self.dedup_config.batch_size)[0], self.fact_encoder.dimensions)
                matches = self._nearest_facts(subject_id, vector)
                matches = [(s, i) for s, i in matches if not self._data['facts'][i].get('duplicate_of')]
                score, target = matches[0] if matches else (None, None)
                if score is not None and score >= self.dedup_config.similarity_threshold:
                    identifier = target
                    row = self._data['facts'][target]
                    status = 'merged'
                else:
                    status = 'created'
                    row = dict(fact_id=identifier, subject_id=subject_id, kind='atomic_fact', content=content.strip(), topic=topic, subtopic=subtopic, tags=[], source_ids=[], workers=[], contexts=[], embedding=vector, embedding_model=self.fact_encoder.model_name, active=True)
                    self._data['facts'][identifier] = row
            row['source_ids'] = sorted(set(row['source_ids']) | set(source_ids))
            row['workers'] = sorted(set(row['workers']) | {worker})
            row['tags'] = sorted(set(row.get('tags', [])) | set(tags or []) | {topic})
            row['contexts'] = append_context(row.get('contexts'), context, oid)
            observed = observations.setdefault(oid, dict(observation_id=oid, fact_id=identifier, content=content.strip(), similarity=score, context=context, contexts=[], source_ids=[], workers=[]))
            observed['contexts'] = append_context(observed['contexts'], context, oid)
            observed['source_ids'] = sorted(set(observed['source_ids']) | set(source_ids))
            observed['workers'] = sorted(set(observed['workers']) | {worker})
            self._flush()
            self.dedup_events.append(dict(fact_id=identifier, observation_id=oid, status=status, content=content, canonical_content=row['content'], best_similarity=score))
            return (identifier, status == 'created')
