"""One short completion per fact, with full request/response diagnostics."""
import json
import time
from dataclasses import asdict, is_dataclass

from narration.domain import FactKind
from narration.generation.config import SYSTEM_PROMPT, SOURCE_EXCERPT_INSTRUCTIONS


class NarrationGenerator:
    def __init__(self,model_factory,config):
        self.model_factory=model_factory
        self.config=config
        self.calls=[]

    def generate(self,fact,*,subject_name,preferences,contexts,previous,used_fact_ids,currently_playing=None):
        model_fact={key:fact[key] for key in ('fact_id','subject_id','content','topic','tags','subtopic','kind') if key in fact}
        payload=dict(fact=model_fact,subject_name=subject_name,preferences=preferences,contexts=contexts,
                     previous_played_text=previous[-self.config.previous_chars:],
                     already_played_fact_ids=sorted(used_fact_ids),language=self.config.language,
                     target_words=self.config.target_words)
        payload['currently_playing']=(dict(narration_id=currently_playing['narration_id'],
            fact_id=currently_playing['fact_id'],subject_id=currently_playing['subject_id'],
            text=currently_playing['text'][-self.config.previous_chars:],
            status='playing_not_confirmed_completed') if currently_playing else None)
        system_prompt = SYSTEM_PROMPT
        if fact.get('kind') == FactKind.SOURCE_EXCERPT.value:
            system_prompt += '\n\n' + SOURCE_EXCERPT_INSTRUCTIONS
        messages=[dict(role='system',content=system_prompt),dict(role='user',content=json.dumps(payload,ensure_ascii=False))]
        trace=dict(messages=messages,started=time.time(),fact_id=fact['fact_id'])
        self.calls.append(trace)
        started=time.perf_counter()
        model=None
        try:
            model=self.model_factory()
            if is_dataclass(getattr(model,'config',None)):
                trace['model_config']=asdict(model.config)
            response=model.create(messages,tools=[],tool_choice='none')
            trace['response']=response
            if response.get('_finish_reason')=='length': raise ValueError('Narration response truncated')
            raw=response.get('content','').strip()
            if raw.startswith('```'):
                raw=raw.split('\n',1)[1].rsplit('```',1)[0]
            output=json.loads(raw)
            if output.get('used_fact_ids')!=[fact['fact_id']]: raise ValueError('Invalid used_fact_ids')
            text=output.get('text')
            if not isinstance(text,str) or not text.strip() or len(text)>self.config.max_output_chars:
                raise ValueError('Invalid narration length')
            trace['parsed']=output
            return text.strip()
        except Exception as exc:
            trace['error']=f'{type(exc).__name__}: {exc}'
            raise
        finally:
            trace['seconds']=time.perf_counter()-started
            session=getattr(model,'session',None)
            if session is not None: session.close()
