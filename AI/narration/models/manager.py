"""Process-owned encoder and independent HTTP client per request."""
import asyncio
import threading
from narration.models.domain import ChatResponse, ToolCall, Embedding
from narration.models.config import ModelsConfig

class _LimitedClient:
    def __init__(self, client, slots):
        self._client, self._slots = client, slots

    def __getattr__(self, name):
        return getattr(self._client, name)

    def create(self, *args, **kwargs):
        with self._slots:
            return self._client.create(*args, **kwargs)


class ModelManager:

    def __init__(self, config=None, *, api_key='', encoder=None, client_factory=None):
        from narration.models.encoder import SentenceTransformerFactEncoder
        self.config = config or ModelsConfig()
        self.api_key = api_key
        self.encoder = encoder or SentenceTransformerFactEncoder(self.config.encoder_model,self.config.embedding_dimensions)
        self.client_factory = client_factory
        self._encoder_lock = threading.Lock()
        self.closed = False
        self._call_slots = threading.BoundedSemaphore(self.config.max_concurrent_calls)

    def sync_client(self, *, model=None, max_tokens=3000, timeout_s=600, temperature=0.1, enable_thinking=None):
        if self.closed:
            raise RuntimeError('Models closed')
        if self.client_factory:
            return _LimitedClient(self.client_factory(), self._call_slots)
        from narration.models.chat import ClarinConfig, ClarinToolCallingModel
        return _LimitedClient(ClarinToolCallingModel(ClarinConfig(base_url=self.config.base_url, model_name=model or self.config.research_model, max_tokens=max_tokens, request_timeout_seconds=timeout_s, temperature=temperature, enable_thinking=enable_thinking), api_key=self.api_key), self._call_slots)

    def encode_many(self, texts, *, batch_size):
        if self.closed:
            raise RuntimeError('Models closed')
        with self._encoder_lock:
            return self.encoder.encode_many(texts, batch_size=batch_size)

    @property
    def model_name(self):
        return self.encoder.model_name

    @property
    def dimensions(self):
        return self.encoder.dimensions

    async def encode(self, texts):
        vectors = await asyncio.to_thread(self.encode_many, list(texts), batch_size=self.config.encoder_batch_size)
        return tuple((Embedding(self.model_name, tuple(v)) for v in vectors))

    async def complete(self, request, *, model, max_tokens, timeout_s, temperature):

        def call():
            client = self.sync_client(model=model, max_tokens=max_tokens, timeout_s=timeout_s, temperature=temperature)
            messages = []
            for m in request.messages:
                value = dict(role=m.role, content=m.content)
                if m.tool_call_id:
                    value['tool_call_id'] = m.tool_call_id
                if m.tool_calls:
                    value['tool_calls'] = [dict(id=t.call_id, type='function', function=dict(name=t.name, arguments=t.arguments_json)) for t in m.tool_calls]
                messages.append(value)
            tools = [dict(type='function', function=dict(name=t.name, description=t.description, parameters=t.parameters)) for t in request.tools]
            try:
                return client.create(messages, tools=tools, tool_choice=request.tool_choice)
            finally:
                session = getattr(client, 'session', None)
                if session:
                    session.close()
        r = await asyncio.to_thread(call)
        usage = r.get('_usage') or {}
        return ChatResponse(r.get('content') or '', r.get('_finish_reason') or '', usage.get('prompt_tokens'), usage.get('completion_tokens'), tuple((ToolCall(t['id'], t['function']['name'], t['function']['arguments']) for t in r.get('tool_calls') or [])))

    async def close(self):
        self.closed = True
