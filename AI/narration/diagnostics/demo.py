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

async def seed_demo(storage, lat, lon, country, region, city):
    """Write synthetic data directly to the explicitly selected repository."""
    import asyncio
    await storage.open()

    def save():
        repo = storage.research_writer()
        parent = None
        for kind,name in (('country',country),('region',region),('city',city)):
            if name:
                parent = repo.upsert_area(kind=kind,name=name,parent_id=parent)
        if parent is None:
            raise ValueError('Demo requires an area name')
        places = [repo.upsert_place(overture_id=f'demo-{i}',name=f'Demo POI {i}',
            area_id=parent,lat=lat+i*.0008,lon=lon,category='museum',aliases=[]) for i in range(2)]
        source = repo.upsert_source(url='https://example.org/demo',title='Synthetic demo source',
            provider='demo',evidence_text='Synthetic content for explicit offline diagnostics.')
        for subject in (parent,*places):
            for i in range(4):
                repo.add_fact(subject_id=subject,content=f'Diagnostic claim {i} for {subject}.',
                    topic='history',subtopic='',tags=['history'],source_ids=[source],worker='demo',
                    context='Supporting demo context.')
    await asyncio.to_thread(save)
