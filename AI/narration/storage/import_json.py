"""Validate and replay a JSON store through repository operations; no source is deleted."""
from collections import defaultdict
import argparse
import json
from pathlib import Path


def validate_snapshot(data):
    if data.get('schema_version') != 1:
        raise ValueError('Unsupported JSON schema')
    subjects=set(data['areas'])|set(data['places'])
    for row in data['areas'].values():
        if row['parent_id'] is not None and row['parent_id'] not in data['areas']:
            raise ValueError('Orphan area')
        seen=set()
        parent=row['area_id']
        while parent is not None:
            if parent in seen:
                raise ValueError('Cyclic area hierarchy')
            seen.add(parent)
            parent=data['areas'][parent]['parent_id']
    for row in data['places'].values():
        if row['area_id'] not in data['areas']:
            raise ValueError('Orphan place')
    for row in data['facts'].values():
        if row['subject_id'] not in subjects or not row['source_ids'] or set(row['source_ids'])-data['sources'].keys():
            raise ValueError('Orphan fact or missing source')
    return {key:len(data[key]) for key in ('areas','places','sources','facts')}

def import_snapshot(data, repository):
    validate_snapshot(data)
    pending=dict(data['areas'])
    mapping={}
    while pending:
        for old,row in list(pending.items()):
            if row['parent_id'] is None or row['parent_id'] in mapping:
                mapping[old]=repository.upsert_area(kind=row['kind'],name=row['name'],parent_id=mapping.get(row['parent_id']))
                del pending[old]
    for old,row in data['places'].items():
        mapping[old]=repository.upsert_place(**{k:row[k] for k in ('overture_id','name','lat','lon','category','aliases')},area_id=mapping[row['area_id']])
    sources={}
    for old,row in data['sources'].items():
        for provider in row.get('providers') or ['import']:
            sources[old]=repository.upsert_source(url=row['url'],title=row['title'],provider=provider,
                evidence_text=row['evidence_text'],evidence_kind=row.get('evidence_kind','page'),metadata=row.get('metadata',{}))
    excerpts=defaultdict(list)
    for row in data['facts'].values():
        if row.get('kind')=='source_excerpt':
            if row.get('active',True):
                excerpts[(row['subject_id'],row['source_ids'][0])].append(row)
            continue
        for worker in row.get('workers') or ['import']:
            for context in [r['text'] for r in row.get('contexts',[])] or [row.get('context','')]:
                repository.add_fact(subject_id=mapping[row['subject_id']],content=row['content'],topic=row['topic'],
                    subtopic=row.get('subtopic',''),source_ids=[sources[s] for s in row['source_ids']],worker=worker,tags=row.get('tags',[]),context=context)
    for (subject,source),rows in excerpts.items():
        rows.sort(key=lambda r:r['section_order'])
        repository.replace_source_excerpts(subject_id=mapping[subject],source_id=sources[source],worker='wikimedia',
            excerpts=[dict(order=i,content=r['content'],topic=r['topic'],tags=r.get('tags',[]),section_heading=r.get('section_heading','')) for i,r in enumerate(rows)])
    return repository.snapshot()

