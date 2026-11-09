"""Check the intended change for near-paraphrases below the old 0.9 cutoff."""
import math
from narration.storage.canonical_json import CanonicalJsonRepository
from narration.storage.config import StorageConfig
from narration.models.config import EmbeddingDedupConfig

class Encoder:
    model_name = 'threshold-regression'
    dimensions = 384

    def encode_many(self, texts, *, batch_size):
        return [[1.0, 0.0] + [0.0] * 382 if text == 'Original claim'
                else [0.85, math.sqrt(1 - 0.85 ** 2)] + [0.0] * 382 for text in texts]


def test_paraphrase_at_085_merges_contexts_only_within_the_same_subject(tmp_path):
    assert StorageConfig().similarity_threshold == EmbeddingDedupConfig().similarity_threshold == 0.8
    repo = CanonicalJsonRepository(tmp_path/'knowledge.json', fact_encoder=Encoder())
    area = repo.upsert_area(kind='city', name='City', parent_id=None)
    other = repo.upsert_area(kind='city', name='Another city', parent_id=None)
    source = repo.upsert_source(url='https://example.org', title='Source', provider='test', evidence_text='Evidence')
    def write(subject, content, context):
        return repo.add_fact(subject_id=subject, content=content, context=context,
            topic='history', subtopic='', source_ids=[source], worker='test')
    original, created = write(area, 'Original claim', 'First supporting context')
    paraphrase, created_again = write(area, 'Paraphrased claim', 'Additional supporting context')
    assert created and not created_again
    assert original == paraphrase
    assert repo.dedup_events[-1]['status'] == 'merged'
    assert math.isclose(repo.dedup_events[-1]['best_similarity'], 0.85)
    contexts = repo.snapshot()['facts'][original]['contexts']
    assert {row['text'] for row in contexts} == {'First supporting context', 'Additional supporting context'}
    unrelated, created_other = write(other, 'Paraphrased claim', 'Context for another subject')
    assert created_other and unrelated != original
