from dataclasses import dataclass

@dataclass(frozen=True)
class WebResearchConfig:
    provider: str = 'tavily'
    timeout_s: float = 30
    max_requests: int = 30
    max_query_chars: int = 300
    snippet_chars: int = 500
    max_results: int = 5
    max_page_chars: int = 5000
    include_raw_content: bool = True


@dataclass(frozen=True)
class TavilyResearchConfig:
    search_depth: str = "basic"
    extract_depth: str = "basic"
    extract_format: str = "markdown"
    timeout_seconds: int = 20
    max_requests: int = 7
    max_results: int = 8
    max_extract_chars: int = 12_000
    include_raw_content: bool = False
    exclude_domains: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.search_depth not in {"basic", "advanced", "fast", "ultra-fast"}:
            raise ValueError("Unsupported Tavily search depth")
        if min(self.timeout_seconds, self.max_requests, self.max_results,
               self.max_extract_chars) <= 0:
            raise ValueError("Tavily limits must be positive")
        if self.max_results > 8 or self.max_extract_chars > 12_000:
            raise ValueError("Tavily provider limit exceeded")
        if any(not domain or "://" in domain or "/" in domain
               for domain in self.exclude_domains):
            raise ValueError("exclude_domains must contain hostnames")


@dataclass(frozen=True)
class DDGSResearchConfig:
    """Limits for the DDGS search and page-extraction adapter."""

    timeout_seconds: int = 20
    max_requests: int = 7
    max_results: int = 8
    max_extract_chars: int = 12_000
    region: str = "pl-pl"
    safesearch: str = "moderate"
    backend: str = "duckduckgo"
    extract_format: str = "text_markdown"

    def __post_init__(self) -> None:
        if min(self.timeout_seconds, self.max_requests, self.max_results,
               self.max_extract_chars) <= 0:
            raise ValueError("DDGS limits must be positive")
        if self.max_results > 8 or self.max_extract_chars > 12_000:
            raise ValueError("DDGS adapter limit exceeded")
        if not self.region.strip() or not self.backend.strip():
            raise ValueError("DDGS region and backend are required")
        if self.safesearch not in {"on", "moderate", "off"}:
            raise ValueError("Unsupported DDGS safesearch setting")
        if self.extract_format not in {"text_markdown", "text_plain", "text_rich"}:
            raise ValueError("Unsupported DDGS extraction format")
