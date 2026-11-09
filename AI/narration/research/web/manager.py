"""Web-provider construction shared by the research managers."""
import asyncio
from dataclasses import replace
from narration.research.web.config import WebResearchConfig, TavilyResearchConfig, DDGSResearchConfig

class WebResearchManager:

    def __init__(self, config=None, *, api_key=''):
        self.config = config or WebResearchConfig()
        self.api_key = api_key
        self._client = None
        self._lock = asyncio.Lock()

    def create_client(self, *, exclude_wikipedia=False, max_requests=30):
        if self.config.provider == 'tavily':
            from narration.research.web.tavily import TavilyResearchClient
            return TavilyResearchClient(api_key=self.api_key, config=TavilyResearchConfig(timeout_seconds=self.config.timeout_s, max_requests=max_requests, include_raw_content=self.config.include_raw_content, exclude_domains=('wikipedia.org',) if exclude_wikipedia else ()))
        if self.config.provider == 'ddgs':
            from narration.research.web.ddgs import DDGSResearchClient
            return DDGSResearchClient(config=DDGSResearchConfig(timeout_seconds=self.config.timeout_s, max_requests=max_requests))
        raise ValueError('Unknown web provider')

    async def search(self, query):
        async with self._lock:
            if self._client is None:
                self._client = self.create_client()
            return tuple(await asyncio.to_thread(self._client.search, query, max_results=self.config.max_results))

    async def read_page(self, hit):
        async with self._lock:
            if self._client is None:
                raise RuntimeError('Search before reading a result')
            return await asyncio.to_thread(self._client.extract, hit, max_chars=self.config.max_page_chars)

    async def close(self):
        if getattr(self._client, 'session', None):
            self._client.session.close()
        self._client = None
