"""Soft local relevance ranking for area web research only."""

from __future__ import annotations

from urllib.parse import urlsplit

from narration.geocoding.normalization import normalized_name
from narration.research.web.domain import WebSearchHit


def excluded_host(url: str, domains: tuple[str, ...]) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def area_hit_signals(hit: WebSearchHit, district: str, city: str) -> dict:
    text = f" {normalized_name(hit.title + ' ' + hit.snippet)} "
    district_name = normalized_name(district)
    city_name = normalized_name(city)
    return {
        "district_match": bool(district_name and f" {district_name} " in text),
        "city_match": bool(city_name and f" {city_name} " in text),
        "provider_score": hit.score,
    }


def rank_area_hits(hits: list[WebSearchHit], district: str, city: str) -> list[WebSearchHit]:
    """Prefer local mentions, then provider relevance, preserving stable ties."""
    def key(item: tuple[int, WebSearchHit]) -> tuple:
        index, hit = item
        signals = area_hit_signals(hit, district, city)
        return (signals["district_match"], signals["city_match"],
                hit.score if hit.score is not None else -1.0, -index)

    return [hit for _, hit in sorted(enumerate(hits), key=key, reverse=True)]
