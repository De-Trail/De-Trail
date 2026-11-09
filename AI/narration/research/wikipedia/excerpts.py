"""Deterministic Wikipedia excerpts available before model fact extraction."""

from __future__ import annotations

import re

from narration.research.config import WIKI_HEADING_TOPICS, WIKI_SKIPPED_HEADINGS
from narration.geocoding.normalization import normalized_name


_HEADING = re.compile(r"(?m)^(={2,6})\s*([^=\n]+?)\s*\1\s*$")
_PARAGRAPH = re.compile(r"\n\s*\n+")


def _topic(text: str) -> str | None:
    normalized = f" {normalized_name(text)} "
    for topic, aliases in WIKI_HEADING_TOPICS:
        if any(f" {alias} " in normalized for alias in aliases):
            return topic
    return None


def _split_long_paragraph(text: str, max_chars: int) -> list[str]:
    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_chars:
        prefix = remaining[:max_chars + 1]
        sentence_end = max(prefix.rfind(". "), prefix.rfind("! "), prefix.rfind("? "))
        if sentence_end >= int(max_chars * 0.6):
            cut = sentence_end + 1
        else:
            space = prefix.rfind(" ")
            cut = space if space >= int(max_chars * 0.6) else max_chars
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def _chunks(body: str, max_chars: int) -> list[str]:
    paragraphs = [re.sub(r"\s+", " ", part).strip()
                  for part in _PARAGRAPH.split(body)]
    result: list[str] = []
    current = ""
    for paragraph in filter(None, paragraphs):
        for piece in _split_long_paragraph(paragraph, max_chars):
            joined = f"{current}\n\n{piece}" if current else piece
            if len(joined) <= max_chars:
                current = joined
            else:
                if current:
                    result.append(current)
                current = piece
    if current:
        result.append(current)
    return result


def article_text(lead: str, full_extract: str, max_chars: int) -> str:
    """Use the full extract once; it normally already contains the lead."""
    lead, full_extract = lead.strip(), full_extract.strip()
    if not full_extract:
        return lead[:max_chars]
    lead_normalized = normalized_name(lead)
    if lead_normalized and normalized_name(full_extract[:len(lead) + 80]).startswith(lead_normalized):
        return full_extract[:max_chars]
    return (lead + "\n\n" + full_extract).strip()[:max_chars]


def build_source_excerpts(text: str, categories: tuple[str, ...], *,
                          max_chars: int, max_excerpts: int) -> list[dict]:
    """Split by Wikimedia headings, then paragraphs, without an LLM call."""
    category_topics = sorted({topic for category in categories
                              if (topic := _topic(category)) is not None})
    headings = list(_HEADING.finditer(text))
    sections: list[tuple[str, str]] = []
    if headings:
        sections.append(("Overview", text[:headings[0].start()]))
        for index, match in enumerate(headings):
            end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
            sections.append((match.group(2).strip(), text[match.end():end]))
    else:
        sections.append(("Overview", text))

    excerpts: list[dict] = []
    for heading, body in sections:
        if normalized_name(heading) in WIKI_SKIPPED_HEADINGS:
            continue
        heading_topic = _topic(heading)
        hints = [heading_topic] if heading_topic else category_topics
        topic = heading_topic or (hints[0] if len(hints) == 1 else "other")
        for content in _chunks(body, max_chars):
            if len(excerpts) >= max_excerpts:
                return excerpts
            if len(content) < 30:
                continue
            excerpts.append({"order": len(excerpts), "section_heading": heading,
                             "topic": topic, "tags": hints, "content": content})
    return excerpts
