"""Explicit offline demonstration adapters, never selected as a fallback."""
import hashlib
import json

class DemoEncoder:
    model_name='diagnostic-demo-encoder'
    dimensions=384
    def encode_many(self,texts,*,batch_size):
        vectors=[]
        for text in texts:
            raw=hashlib.shake_256(text.encode()).digest(384)
            vectors.append([(v-127.5)/127.5 for v in raw])
        return vectors

class DemoClient:
    def create(self,messages,**kwargs):
        payload=json.loads(messages[-1]['content']);fact=payload['fact']
        return dict(content=json.dumps(dict(text='[DEMO] '+fact['content'],used_fact_ids=[fact['fact_id']])),_finish_reason='stop')

def knowledge_fixture(lat,lon,country,region,city):
    areas={'country':dict(area_id='country',kind='country',name=country,parent_id=None),
           'region':dict(area_id='region',kind='region',name=region,parent_id='country'),
           'city':dict(area_id='city',kind='city',name=city,parent_id='region')}
    places={f'place:overture:demo-{i}':dict(place_id=f'place:overture:demo-{i}',overture_id=f'demo-{i}',name=f'Demo POI {i}',area_id='city',lat=lat+i*.0008,lon=lon,category='museum',aliases=[]) for i in range(2)}
    facts={}
    for subject in ('city',*places):
        for i in range(4):
            fid=f'{subject}-fact-{i}'
            facts[fid]=dict(fact_id=fid,subject_id=subject,kind='atomic_fact',content=f'Diagnostic claim {i} for {subject}.',topic='history',tags=['history'],source_ids=['source'],workers=['demo'],contexts=[dict(text='Supporting demo context.',observation_id=fid)])
    return dict(schema_version=1,areas=areas,places=places,facts=facts,sources={'source':dict(source_id='source',url='https://example.org/demo',title='Synthetic demo source',providers=['demo'],evidence_text='Synthetic content for explicit offline diagnostics.',evidence_kind='page')})
