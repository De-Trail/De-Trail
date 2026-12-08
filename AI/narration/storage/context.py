"""Context aggregation shared by storage adapters; no model calls on merge."""
def append_context(contexts, text, observation_id):
    result=list(contexts or [])
    text=text.strip()
    normalized=' '.join(text.casefold().split())
    if normalized and not any(' '.join(r['text'].casefold().split())==normalized for r in result):
        result.append(dict(text=text,observation_id=observation_id))
    return result
