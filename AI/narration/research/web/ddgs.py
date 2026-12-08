from __future__ import annotations

import ipaddress
from typing import Any, Callable
from urllib.parse import urlsplit

from narration.research.web.config import DDGSResearchConfig
from narration.research.web.cleanup import clean_extracted_markdown
from narration.research.web.domain import ResearchBudgetExhausted, WebDocument, WebSearchHit


class DDGSResearchClient:
    """Adapt DDGS text search and page extraction to WebResearchClient."""

    def __init__(
        self, *, config: DDGSResearchConfig | None = None,
        client: Any | None = None,
        on_extract_raw_content: Callable[[str, str, int], None] | None = None,
    ):
        self.config = config or DDGSResearchConfig()
        if client is None:
            from ddgs import DDGS

            client = DDGS(timeout=self.config.timeout_seconds)
        self.client = client
        self.on_extract_raw_content = on_extract_raw_content
        # This counts adapter operations, not DDGS's internal HTTP requests.
        self.request_count = 0
        self._seen_urls: set[str] = set()

    def search(self, query: str, *, max_results: int | None = None) -> list[WebSearchHit]:
        query = query.strip()
        max_results = max_results if max_results is not None else self.config.max_results
        if not query:
            raise ValueError("Search query cannot be empty")
        if not 1 <= max_results <= self.config.max_results:
            raise ValueError(f"max_results must be between 1 and {self.config.max_results}")
        self._use_request_budget()
        rows = self.client.text(
            query, region=self.config.region, safesearch=self.config.safesearch,
            max_results=max_results, backend=self.config.backend,
        )
        hits: list[WebSearchHit] = []
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            url = str(row.get("href") or "").strip()
            if not _valid_web_url(url):
                continue
            hits.append(WebSearchHit(
                title=str(row.get("title") or "").strip() or url,
                url=url,
                snippet=str(row.get("body") or "").strip(),
                query=query,
            ))
            self._seen_urls.add(url)
        return hits

    def extract(self, hit: WebSearchHit, *, max_chars: int | None = None) -> WebDocument:
        max_chars = max_chars if max_chars is not None else self.config.max_extract_chars
        if hit.url not in self._seen_urls:
            raise ValueError("Only a URL returned by search may be extracted")
        if not 1 <= max_chars <= self.config.max_extract_chars:
            raise ValueError(f"max_chars must be between 1 and {self.config.max_extract_chars}")
        self._use_request_budget()
        result = self.client.extract(hit.url, fmt=self.config.extract_format)
        if not isinstance(result, dict):
            raise RuntimeError(f"DDGS Extract returned an invalid response for {hit.url}")
        raw_content = result.get("content") or ""
        if not isinstance(raw_content, str):
            raise RuntimeError(f"DDGS Extract returned non-text content for {hit.url}")
        if self.on_extract_raw_content is not None:
            self.on_extract_raw_content(hit.url, raw_content, max_chars)
        content = clean_extracted_markdown(raw_content)
        if not content:
            raise RuntimeError(f"DDGS Extract returned no content for {hit.url}")
        final_url = str(result.get("url") or hit.url).strip()
        if not _valid_web_url(final_url):
            raise RuntimeError(f"DDGS Extract returned an invalid URL for {hit.url}")
        return WebDocument(hit.title, final_url, content[:max_chars])

    def _use_request_budget(self) -> None:
        if self.request_count >= self.config.max_requests:
            raise ResearchBudgetExhausted("DDGS operation budget exhausted")
        self.request_count += 1


def _valid_web_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    hostname = parsed.hostname.casefold()
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return False
    try:
        return ipaddress.ip_address(hostname).is_global
    except ValueError:
        return True
