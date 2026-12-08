"""Excerpt guidance changes the prompt without changing generation limits."""
import json

from narration.domain import FactKind
from narration.generation.client import NarrationGenerator
from narration.generation.config import (
    GenerationConfig, SOURCE_EXCERPT_INSTRUCTIONS, SYSTEM_PROMPT,
)


def test_excerpt_guidance_is_conditional_and_preserved_in_diagnostics():
    messages_seen = []

    class Model:
        def create(self, messages, **kwargs):
            messages_seen.append(messages)
            fact = json.loads(messages[-1]['content'])['fact']
            return {'content': json.dumps({'text': 'An introduction to the area.',
                                          'used_fact_ids': [fact['fact_id']]}),
                    '_finish_reason': 'stop'}

    config = GenerationConfig()
    generator = NarrationGenerator(Model, config)
    for kind in (FactKind.SOURCE_EXCERPT, FactKind.ATOMIC):
        generator.generate(
            {'fact_id': 'material', 'subject_id': 'area',
             'content': 'The district includes a residential complex.', 'kind': kind.value},
            subject_name='District', preferences='architecture', contexts=[],
            previous='', used_fact_ids=frozenset(),
        )
    excerpt_prompt, atomic_prompt = (messages[0]['content'] for messages in messages_seen)
    assert excerpt_prompt == SYSTEM_PROMPT + '\n\n' + SOURCE_EXCERPT_INSTRUCTIONS
    assert atomic_prompt == SYSTEM_PROMPT
    assert [call['messages'] for call in generator.calls] == messages_seen
    payloads = [json.loads(messages[-1]['content']) for messages in messages_seen]
    assert payloads[0]['target_words'] == payloads[1]['target_words'] == config.target_words
    payloads[0]['fact']['kind'] = FactKind.ATOMIC.value
    assert payloads[0] == payloads[1]
