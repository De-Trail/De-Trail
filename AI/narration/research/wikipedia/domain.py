from dataclasses import dataclass

@dataclass(frozen=True)
class WikipediaArticle:
    title: str
    url: str
    language: str
    lead: str
    categories: tuple[str, ...] = ()
    page_id: str | None = None
