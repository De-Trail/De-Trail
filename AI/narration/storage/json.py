"""Storage contract and a durable JSON adapter with database-shaped records."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path
from threading import RLock
from typing import Any, Protocol
from urllib.parse import urlsplit, urlunsplit

from narration.geocoding.provider_domain import LocationContext
from narration.research.config import TOPICS
from narration.storage.context import append_context
from narration.models.encoder import (
    EmbeddingDedupConfig, FactEncoder, cosine_similarity, normalized_vector,
)


def _key(value: str) -> str:
    return " ".join(value.casefold().split())


def _id(kind: str, value: str) -> str:
    return f"{kind}:{hashlib.sha256(value.encode('utf-8')).hexdigest()[:24]}"


def _url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Source URL must be absolute HTTP(S)")
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/",
                       parsed.query, ""))


class KnowledgeRepository(Protocol):
    def upsert_area(self, *, kind: str, name: str, parent_id: str | None) -> str: ...
    def upsert_place(self, *, overture_id: str, name: str, area_id: str,
                     lat: float, lon: float, category: str, aliases: list[str]) -> str: ...
    def upsert_source(self, *, url: str, title: str, provider: str,
                      evidence_text: str, evidence_kind: str = "page",
                      metadata: dict[str, Any] | None = None,
                      replace_content: bool = False) -> str: ...
    def replace_source_excerpts(self, *, subject_id: str, source_id: str,
                                excerpts: list[dict[str, Any]], worker: str) -> list[str]: ...
    def has_active_source_excerpts(self, *, subject_id: str, source_id: str) -> bool: ...
    def add_fact(self, *, subject_id: str, content: str, topic: str, subtopic: str,
                 source_ids: list[str], worker: str,
                 tags: list[str] | None = None, context: str = "") -> tuple[str, bool]: ...
    def save_area_image(self, source_id: str, area_id: str, image: dict[str, Any]) -> None: ...
    def get_area_image(self, area_id: str) -> dict[str, Any] | None: ...
    def snapshot(self) -> dict[str, Any]: ...


class JsonKnowledgeRepository:
    """Atomic-file prototype. Its public operations map to future database upserts."""

    VERSION = 1

    def __init__(self, path: str | Path, *, fact_encoder: FactEncoder | None = None,
                 dedup_config: EmbeddingDedupConfig | None = None):
        self.path = Path(path)
        self._lock = RLock()
        self.fact_encoder = fact_encoder
        self.dedup_config = dedup_config or EmbeddingDedupConfig()
        self.dedup_events: list[dict[str, Any]] = []
        self._dedup_initialized = False
        if self.path.exists():
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
            if self._data.get("schema_version") != self.VERSION:
                raise ValueError("Unsupported knowledge JSON schema version")
        else:
            self._data = {"schema_version": self.VERSION, "areas": {}, "places": {},
                          "sources": {}, "facts": {}}

    def _flush(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temporary.write_text(json.dumps(self._data, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
            for attempt in range(5):
                try:
                    os.replace(temporary, self.path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.05 * (attempt + 1))
        finally:
            temporary.unlink(missing_ok=True)

    def upsert_area(self, *, kind: str, name: str, parent_id: str | None) -> str:
        if kind not in {"country", "region", "city", "district", "neighbourhood"} or not name.strip():
            raise ValueError("Invalid area")
        with self._lock:
            if parent_id is not None and parent_id not in self._data["areas"]:
                raise ValueError("Unknown parent area")
            identifier = _id("area", f"{kind}|{parent_id or ''}|{_key(name)}")
            self._data["areas"].setdefault(identifier, {
                "area_id": identifier, "kind": kind, "name": name.strip(),
                "parent_id": parent_id,
            })
            self._flush()
            return identifier

    def upsert_place(self, *, overture_id: str, name: str, area_id: str,
                     lat: float, lon: float, category: str, aliases: list[str]) -> str:
        if not overture_id.strip() or not name.strip() or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise ValueError("Invalid Overture place")
        with self._lock:
            if area_id not in self._data["areas"]:
                raise ValueError("Unknown area")
            identifier = f"place:overture:{overture_id}"
            existing = self._data["places"].get(identifier)
            if existing and (existing["lat"], existing["lon"]) != (lat, lon):
                raise ValueError("Conflicting coordinates for Overture ID")
            self._data["places"].setdefault(identifier, {
                "place_id": identifier, "overture_id": overture_id, "name": name.strip(),
                "area_id": area_id, "lat": lat, "lon": lon, "category": category,
                "aliases": sorted(set(aliases)),
            })
            self._flush()
            return identifier

    def upsert_source(self, *, url: str, title: str, provider: str,
                      evidence_text: str, evidence_kind: str = "page",
                      metadata: dict[str, Any] | None = None,
                      replace_content: bool = False) -> str:
        if evidence_kind not in {"page", "snippet"} or not evidence_text.strip():
            raise ValueError("Source requires page or snippet evidence text")
        canonical = _url(url)
        identifier = _id("source", canonical)
        with self._lock:
            record = self._data["sources"].setdefault(identifier, {
                "source_id": identifier, "url": canonical, "title": title,
                "providers": [], "evidence_text": evidence_text,
                "evidence_kind": evidence_kind,
                "metadata": {},
            })
            record["providers"] = sorted(set(record["providers"]) | {provider})
            record.setdefault("metadata", {}).update(metadata or {})
            previous_kind = record.setdefault("evidence_kind", "page")
            if evidence_kind == "page" and (previous_kind == "snippet" or replace_content):
                record["evidence_kind"] = "page"
                record["evidence_text"] = evidence_text
            elif evidence_kind == previous_kind and len(evidence_text) > len(record["evidence_text"]):
                record["evidence_text"] = evidence_text
            self._flush()
            return identifier

    def save_area_image(self, source_id: str, area_id: str, image: dict[str, Any]) -> None:
        if not image.get('image_url'):
            raise ValueError('Area image requires a public URL')
        with self._lock:
            if area_id not in self._data['areas']:
                raise ValueError('Unknown image area')
            source = self._data['sources'][source_id]
            source.setdefault('metadata', {})['area_image:' + area_id] = dict(image)
            self._flush()

    def get_area_image(self, area_id: str) -> dict[str, Any] | None:
        with self._lock:
            visited = set()
            while area_id and area_id not in visited:
                visited.add(area_id)
                for source_id in sorted(self._data['sources']):
                    metadata = self._data['sources'][source_id].get('metadata', {})
                    image = metadata.get('area_image:' + area_id)
                    if image and image.get('image_url'):
                        return dict(image)
                area_id = self._data['areas'].get(area_id, {}).get('parent_id')
        return None

    def replace_source_excerpts(self, *, subject_id: str, source_id: str,
                                excerpts: list[dict[str, Any]], worker: str) -> list[str]:
        """Replace current excerpts and deactivate slots absent from the latest text."""
        with self._lock:
            if subject_id not in self._data["areas"] and subject_id not in self._data["places"]:
                raise ValueError("Unknown excerpt subject")
            if source_id not in self._data["sources"] or not worker.strip():
                raise ValueError("Unknown excerpt source or worker")
            identifiers: list[str] = []
            records: dict[str, dict[str, Any]] = {}
            for expected_order, excerpt in enumerate(excerpts):
                content = str(excerpt.get("content") or "").strip()
                topic = str(excerpt.get("topic") or "")
                tags = list(excerpt.get("tags") or [])
                if (excerpt.get("order") != expected_order or not content or topic not in TOPICS
                        or any(tag not in TOPICS for tag in tags)):
                    raise ValueError("Invalid source excerpt")
                identifier = _id("excerpt", f"{subject_id}|{source_id}|{expected_order}")
                identifiers.append(identifier)
                records[identifier] = {
                    "fact_id": identifier, "kind": "source_excerpt",
                    "subject_id": subject_id, "content": content,
                    "topic": topic, "tags": sorted(set(tags) | {topic}),
                    "subtopic": str(excerpt.get("section_heading") or "").strip(),
                    "section_heading": str(excerpt.get("section_heading") or "").strip(),
                    "section_order": expected_order, "source_ids": [source_id],
                    "workers": [worker], "embedding": None, "active": True,
                }
            self._data["facts"].update(records)
            current = set(identifiers)
            for identifier, row in self._data["facts"].items():
                if (row.get("kind") == "source_excerpt" and row.get("subject_id") == subject_id
                        and source_id in row.get("source_ids", []) and identifier not in current):
                    row["active"] = False
            self._flush()
            return identifiers

    def has_active_source_excerpts(self, *, subject_id: str, source_id: str) -> bool:
        with self._lock:
            return any(row.get("kind") == "source_excerpt" and row.get("active", True)
                       and row.get("subject_id") == subject_id
                       and source_id in row.get("source_ids", [])
                       for row in self._data["facts"].values())

    def _nearest_facts(self, subject_id: str, vector: list[float],
                       *, eligible: set[str] | None = None) -> list[tuple[float, str]]:
        assert self.fact_encoder is not None
        matches = []
        for identifier, row in self._data["facts"].items():
            if (row.get("kind", "atomic_fact") != "atomic_fact"
                    or row.get("subject_id") != subject_id
                    or row.get("embedding_model") != self.fact_encoder.model_name
                    or not isinstance(row.get("embedding"), list)
                    or (eligible is not None and identifier not in eligible)):
                continue
            matches.append((cosine_similarity(vector, row["embedding"]), identifier))
        return sorted(matches, key=lambda item: (-item[0], item[1]))

    def backfill_fact_embeddings(self, *, reclassify: bool = False) -> dict[str, int]:
        """Embed existing atomic facts and recompute reversible duplicate links."""
        if self.fact_encoder is None:
            raise ValueError("No fact encoder configured")
        with self._lock:
            if self._dedup_initialized and not reclassify:
                return {"embedded": 0, "duplicates": sum(
                    bool(row.get("duplicate_of")) for row in self._data["facts"].values())}
            pending = [(identifier, row["content"])
                       for identifier, row in self._data["facts"].items()
                       if row.get("kind", "atomic_fact") == "atomic_fact"
                       and (row.get("embedding_model") != self.fact_encoder.model_name
                            or not isinstance(row.get("embedding"), list))]
            for start in range(0, len(pending), self.dedup_config.batch_size):
                batch = pending[start:start + self.dedup_config.batch_size]
                vectors = self.fact_encoder.encode_many(
                    [content for _, content in batch],
                    batch_size=self.dedup_config.batch_size)
                if len(vectors) != len(batch):
                    raise ValueError("Encoder returned the wrong number of embeddings")
                for (identifier, _), values in zip(batch, vectors):
                    row = self._data["facts"][identifier]
                    row["embedding"] = normalized_vector(
                        values, self.fact_encoder.dimensions)
                    row["embedding_model"] = self.fact_encoder.model_name
            self.dedup_events.clear()
            canonical: set[str] = set()
            for identifier, row in self._data["facts"].items():
                if row.get("kind", "atomic_fact") != "atomic_fact":
                    continue
                matches = self._nearest_facts(
                    row["subject_id"], row["embedding"], eligible=canonical)
                best_score, best_id = matches[0] if matches else (None, None)
                duplicate = (best_id if best_score is not None
                             and best_score >= self.dedup_config.similarity_threshold else None)
                row["duplicate_of"] = duplicate
                row["duplicate_similarity"] = round(best_score, 6) if duplicate else None
                if duplicate:
                    target = self._data['facts'][duplicate]
                    for item in row.get('contexts', []):
                        target['contexts'] = append_context(target.get('contexts'), item['text'], item['observation_id'])
                if duplicate is None:
                    canonical.add(identifier)
                self.dedup_events.append({
                    "fact_id": identifier, "subject_id": row["subject_id"],
                    "content": row["content"], "duplicate_of": duplicate,
                    "best_similarity": round(best_score, 6) if best_score is not None else None,
                    "candidates": [{"fact_id": other_id, "similarity": round(score, 6)}
                                   for score, other_id in matches[:self.dedup_config.diagnostic_candidates]],
                    "phase": "backfill",
                })
            self._flush()
            self._dedup_initialized = True
            return {"embedded": len(pending), "duplicates": sum(
                bool(row.get("duplicate_of")) for row in self._data["facts"].values())}

    def add_fact(self, *, subject_id: str, content: str, topic: str, subtopic: str,
                 source_ids: list[str], worker: str,
                 tags: list[str] | None = None, context: str = "") -> tuple[str, bool]:
        if not source_ids or not content.strip() or not topic.strip() or not worker.strip():
            raise ValueError("Fact requires content, topic, worker and sources")
        normalized = re.sub(r"\s+", " ", content.casefold()).strip()
        identifier = _id("fact", f"{subject_id}|{_key(topic)}|{normalized}")
        with self._lock:
            exact_existing = identifier in self._data["facts"]
        vector = None
        if self.fact_encoder is not None and not exact_existing:
            self.backfill_fact_embeddings()
            vectors = self.fact_encoder.encode_many(
                [content.strip()], batch_size=self.dedup_config.batch_size)
            if len(vectors) != 1:
                raise ValueError("Encoder returned the wrong number of embeddings")
            vector = normalized_vector(vectors[0], self.fact_encoder.dimensions)
        with self._lock:
            if subject_id not in self._data["areas"] and subject_id not in self._data["places"]:
                raise ValueError("Unknown fact subject")
            if set(source_ids) - self._data["sources"].keys():
                raise ValueError("Unknown fact source")
            existing = self._data["facts"].get(identifier)
            if existing:
                existing.setdefault("kind", "atomic_fact")
                existing["source_ids"] = sorted(set(existing["source_ids"]) | set(source_ids))
                existing["workers"] = sorted(set(existing["workers"]) | {worker})
                existing["tags"] = sorted(set(existing.get("tags", [])) | set(tags or []) | {topic})
            else:
                record = {
                    "fact_id": identifier, "subject_id": subject_id,
                    "kind": "atomic_fact",
                    "content": content.strip(), "topic": topic,
                    "tags": sorted(set(tags or []) | {topic}),
                    "subtopic": subtopic.strip(),
                    "source_ids": sorted(set(source_ids)), "workers": [worker],
                    "embedding": vector,
                }
                if vector is not None:
                    matches = self._nearest_facts(subject_id, vector)
                    matches = [(score, other_id) for score, other_id in matches
                               if not self._data["facts"][other_id].get("duplicate_of")]
                    best_score, best_id = matches[0] if matches else (None, None)
                    duplicate = (best_id if best_score is not None
                                 and best_score >= self.dedup_config.similarity_threshold else None)
                    record.update({
                        "embedding_model": self.fact_encoder.model_name,
                        "duplicate_of": duplicate,
                        "duplicate_similarity": round(best_score, 6) if duplicate else None,
                    })
                    self.dedup_events.append({
                        "fact_id": identifier, "subject_id": subject_id,
                        "content": record["content"], "duplicate_of": duplicate,
                        "best_similarity": round(best_score, 6) if best_score is not None else None,
                        "candidates": [{"fact_id": other_id, "similarity": round(score, 6)}
                                       for score, other_id in matches[:self.dedup_config.diagnostic_candidates]],
                        "phase": "write",
                    })
                self._data["facts"][identifier] = record
            row = self._data['facts'][identifier]
            row['contexts'] = append_context(row.get('contexts'), context, identifier)
            canonical_id = row.get('duplicate_of') or identifier
            if canonical_id != identifier:
                canonical = self._data['facts'][canonical_id]
                canonical['contexts'] = append_context(canonical.get('contexts'), context, identifier)
            if context.strip():
                observations = self._data.setdefault('fact_observations', {})
                observation = observations.setdefault(identifier, dict(observation_id=identifier,
                    fact_id=canonical_id, content=content.strip(), context=context.strip(), contexts=[]))
                observation['contexts'] = append_context(observation['contexts'], context, identifier)
            self._flush()
            return identifier, existing is None

    def get_place(self, place_id: str):
        with self._lock:
            row = self._data['places'].get(place_id)
            return json.loads(json.dumps(row)) if row else None

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._data, ensure_ascii=False))


def ensure_area_chain(repository: KnowledgeRepository, location: LocationContext) -> dict[str, str]:
    """Create available administrative levels; district is scoped by its city."""
    names = (("country", location.country), ("region", location.region),
             ("city", location.city), ("district", location.district),
             ("neighbourhood", location.neighbourhood))
    result: dict[str, str] = {}
    parent: str | None = None
    for kind, name in names:
        if not name or (kind in {"district", "neighbourhood"} and "city" not in result):
            continue
        parent = repository.upsert_area(kind=kind, name=name, parent_id=parent)
        result[kind] = parent
    return result
