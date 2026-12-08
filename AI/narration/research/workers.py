"""Three independent ingestion workers sharing one storage contract."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, replace
from narration.research.wikipedia.config import WORKER_SCOPE as WIKIPEDIA_SCOPE, WikipediaResearchConfig
from narration.domain import Position
from narration.research.area.config import WORKER_SCOPE as AREA_SCOPE, AreaResearchConfig
from narration.research.poi.config import worker_scope as poi_scope
from typing import Any

from narration.research.agent import (
    IngestionRun, ResearchOutput, fact_system_prompt, function_tool, run_model_loop,
)
from narration.research.config import IngestionLimits, TOPICS
from narration.storage.steps import KnowledgeRepository
from narration.storage.identity import _id, _url
from narration.storage.areas import ensure_area_chain
from narration.research.wikipedia.excerpts import article_text, build_source_excerpts
from narration.research.area.ranking import area_hit_signals, excluded_host, rank_area_hits
from narration.geocoding.provider_domain import LocationContext
from narration.research.poi.config import PoiResearchConfig, PoiWebConfig
from narration.research.web.domain import WikimediaArticleClient, WebDocument, WebResearchClient, WebSearchHit
from narration.research.poi.selection import select_poi_observations


def _document_record(document: Any, provider: str) -> dict[str, str]:
    return {"source_id": _id("source", _url(document.url)), "url": _url(document.url),
            "title": document.title, "content": document.content,
            "provider": provider}


def _save_output(repository: KnowledgeRepository, output: ResearchOutput | None,
                 report: IngestionRun, *, allowed_subjects: set[str],
                 documents: list[dict[str, str]], limits: IngestionLimits,
                 search_evidence: dict[str, dict[str, str]] | None = None) -> None:
    available_sources = {row["source_id"] for row in documents}
    for document in documents:
        repository.upsert_source(url=document["url"], title=document["title"],
                                 provider=document["provider"],
                                 evidence_text=document["content"])
    if output is None:
        return
    search_evidence = search_evidence or {}
    for index, fact in enumerate(output.facts):
        reason = ""
        if index >= limits.max_facts_per_worker:
            reason = "fact_limit"
        elif fact.subject_id not in allowed_subjects:
            reason = "unknown_or_disallowed_subject"
        elif fact.topic not in TOPICS:
            reason = "invalid_topic"
        elif any(tag not in TOPICS for tag in fact.tags):
            reason = "invalid_tag"
        elif not limits.min_fact_chars <= len(fact.content) <= limits.max_fact_chars:
            reason = "content_length"
        elif len(fact.context) > limits.max_context_chars:
            reason = "context_length"
        resolved_sources: list[str] = []
        cited_snippets: dict[str, dict[str, str]] = {}
        if not reason:
            for cited_id in fact.source_ids:
                if cited_id in available_sources:
                    resolved_sources.append(cited_id)
                elif cited_id in search_evidence:
                    evidence = search_evidence[cited_id]
                    resolved_sources.append(evidence["source_id"])
                    cited_snippets[evidence["source_id"]] = evidence
                else:
                    reason = "unknown_or_missing_evidence"
                    break
        if reason:
            report.outcomes.append({"index": index, "status": "rejected", "reason": reason,
                                    "fact": fact.model_dump()})
            continue
        for evidence in cited_snippets.values():
            repository.upsert_source(url=evidence["url"], title=evidence["title"],
                                     provider=evidence["provider"],
                                     evidence_text=evidence["content"],
                                     evidence_kind="snippet")
        identifier, created = repository.add_fact(
            subject_id=fact.subject_id, content=fact.content, topic=fact.topic,
            subtopic=fact.subtopic, source_ids=sorted(set(resolved_sources)), worker=report.worker,
            tags=fact.tags, context=fact.context,
        )
        events = getattr(repository, "dedup_events", [])
        decision = events[-1] if events and events[-1].get("fact_id") == identifier else {}
        report.outcomes.append({"index": index, "status": decision.get("status", "created" if created else "existing"),
                                "storage_decision": decision,
                                "fact_id": identifier, "fact": fact.model_dump(),
                                "stored_source_ids": sorted(set(resolved_sources))})


class _WebTools:
    def __init__(self, client: WebResearchClient, provider: str, limits: IngestionLimits,
                 report: IngestionRun, repository: KnowledgeRepository,
                 excluded_domains: tuple[str, ...] = (),
                 rank_context: tuple[str, str] | None = None,
                 poi_config: PoiWebConfig | None = None, poi_subjects: list[str] | None = None):
        self.client, self.provider, self.limits, self.report = client, provider, limits, report
        self.repository = repository
        self.excluded_domains = excluded_domains
        self.rank_context = rank_context
        self.poi_config = poi_config
        self.poi_subjects = poi_subjects if poi_subjects is not None else []
        self.subject_searches: dict[str, int] = {}
        self.subject_extracts: dict[str, int] = {}
        self.subject_documents: dict[str, set[str]] = {}
        self.hit_subjects: dict[str, set[str]] = {}
        self.hits: dict[str, WebSearchHit] = {}
        self.documents: dict[str, dict[str, str]] = {}
        self.search_count = 0
        self.extract_count = 0

    def search_evidence(self) -> dict[str, dict[str, str]]:
        """Resolve a cited search hit to the snippet actually shown to the model."""
        result: dict[str, dict[str, str]] = {}
        for hit_id, hit in self.hits.items():
            snippet = hit.snippet[:self.limits.web_snippet_chars].strip()
            if not snippet:
                continue
            evidence = _document_record(WebDocument(hit.title, hit.url, snippet),
                                        self.provider)
            result[hit_id] = evidence
            result[evidence["source_id"]] = evidence
        return result

    @property
    def definitions(self) -> list[dict]:
        search = {"query": {"type": "string"}}
        page = {"hit_id": {"type": "string"}}
        if self.poi_config:
            search['place_id'] = {"type": "string", "description": "Selected Overture place ID being researched"}
            page['place_id'] = {"type": "string", "description": "Selected place ID when the hit belongs to multiple POIs"}
        return [
            function_tool("web_search", "Search the web. Cite source_id for page text or hit_id for a supported snippet. Include place_id for POI research.",search,["query"]),
            function_tool("read_page", "Read a search result and receive its source ID and text.",page,["hit_id"]),
        ]

    def _subject(self, args, hit_id=None):
        if not self.poi_config:
            return ''
        subjects = self.hit_subjects.get(hit_id,set()) if hit_id else set(self.poi_subjects)
        selected = str(args.get('place_id') or '')
        if not selected and len(subjects) == 1:
            selected = next(iter(subjects))
        if selected not in subjects:
            raise ValueError('Provide a selected place_id associated with this search or result')
        return selected

    def _page_allowed(self, subject, source_id):
        if not self.poi_config:
            return True
        documents = self.subject_documents.get(subject,set())
        return source_id in documents or len(documents) < self.poi_config.max_documents_per_poi

    def _record_page(self, subject, source_id):
        if self.poi_config:
            self.subject_documents.setdefault(subject,set()).add(source_id)

    def call(self, name: str, args: dict) -> dict:
        if name == "web_search":
            subject = self._subject(args)
            if self.poi_config and self.subject_searches.get(subject,0) >= self.poi_config.max_searches_per_poi:
                raise ValueError('POI search budget exhausted')
            if self.search_count >= self.limits.web_max_searches:
                raise ValueError("Web search budget exhausted")
            query = str(args.get("query") or "").strip()
            if not query or len(query) > self.limits.web_max_query_chars:
                raise ValueError("Invalid search query")
            self.search_count += 1
            if self.poi_config:
                self.subject_searches[subject] = self.subject_searches.get(subject,0)+1
            found = self.client.search(query, max_results=self.limits.web_max_results_per_search)
            eligible = []
            for hit in found:
                if excluded_host(hit.url, self.excluded_domains):
                    self.report.web_search_decisions.append({
                        "query": query, "url": hit.url, "excluded": True,
                        "reason": "excluded_domain"})
                else:
                    eligible.append(hit)
            if self.rank_context is not None:
                eligible = rank_area_hits(eligible, *self.rank_context)
            result = []
            inline_pages = 0
            for rank, hit in enumerate(eligible):
                hit_id = _id("hit", _url(hit.url))
                self.hits[hit_id] = hit
                self.hit_subjects.setdefault(hit_id,set()).add(subject)
                row = {"title": hit.title, "url": hit.url,
                       "snippet": hit.snippet[:self.limits.web_snippet_chars]}
                source_id = _id("source", _url(hit.url))
                remaining = self.limits.web_max_total_chars - sum(
                    len(document["content"]) for document in self.documents.values())
                if (hit.raw_content.strip() and source_id not in self.documents
                        and inline_pages < self.limits.web_max_inline_pages_per_search
                        and len(self.documents) < self.limits.web_max_pages
                        and remaining > 0 and self._page_allowed(subject,source_id)):
                    content = hit.raw_content[:min(self.limits.web_max_page_chars, remaining)]
                    document = _document_record(WebDocument(hit.title, hit.url, content), self.provider)
                    self.repository.upsert_source(url=document["url"], title=document["title"],
                                                  provider=document["provider"], evidence_text=content)
                    self.documents[source_id] = document
                    self.report.documents.append(document)
                    inline_pages += 1
                if source_id in self.documents and self._page_allowed(subject,source_id):
                    self._record_page(subject,source_id)
                    row.update({"source_id": source_id,
                                "content": self.documents[source_id]["content"]})
                else:
                    row["hit_id"] = hit_id
                result.append(row)
                self.report.web_search_decisions.append({
                    "query": query, "url": hit.url, "excluded": False,
                    "rank": rank + 1,
                    "inline_full_text": source_id in self.documents,
                    **(area_hit_signals(hit, *self.rank_context)
                       if self.rank_context is not None else {"provider_score": hit.score}),
                })
            return {"query": query, "hits": result}
        if name == "read_page":
            hit_id = str(args.get("hit_id") or "")
            subject = self._subject(args,hit_id)
            hit = self.hits.get(hit_id)
            if hit is None:
                raise ValueError("Unknown search result ID")
            source_id = _id("source", _url(hit.url))
            if not self._page_allowed(subject,source_id):
                raise ValueError('POI page budget exhausted')
            if source_id in self.documents:
                self._record_page(subject,source_id)
                return self.documents[source_id]
            if self.poi_config and self.subject_extracts.get(subject,0) >= self.poi_config.max_extract_attempts_per_poi:
                raise ValueError('POI extraction attempt budget exhausted')
            if self.extract_count >= self.limits.web_max_extract_attempts:
                raise ValueError("Extraction attempt budget exhausted")
            if len(self.documents) >= self.limits.web_max_pages:
                raise ValueError("Page budget exhausted")
            remaining = self.limits.web_max_total_chars - sum(
                len(row["content"]) for row in self.documents.values())
            if remaining <= 0:
                raise ValueError("Combined page text budget exhausted")
            self.extract_count += 1
            if self.poi_config:
                self.subject_extracts[subject] = self.subject_extracts.get(subject,0)+1
            document = self.client.extract(hit, max_chars=min(self.limits.web_max_page_chars,
                                                              remaining))
            if not document.content.strip():
                raise ValueError("Extracted page is empty")
            record = _document_record(document, self.provider)
            self.repository.upsert_source(
                url=record["url"], title=record["title"],
                provider=record["provider"], evidence_text=record["content"])
            self.documents[source_id] = record
            self._record_page(subject,source_id)
            self.report.documents.append(record)
            return record
        raise ValueError(f"Unknown tool: {name}")


@dataclass
class PreparedWikimediaIngestion:
    report: IngestionRun
    documents: list[dict[str, Any]]
    started: float


class WikimediaIngestionWorker:
    """Research administrative areas from the most specific to the broadest."""

    def __init__(self, provider: WikimediaArticleClient, model: Any,
                 repository: KnowledgeRepository, limits: IngestionLimits,
                 wiki_config: WikipediaResearchConfig | None = None, image_publisher=None):
        self.provider, self.model, self.repository, self.limits = provider, model, repository, limits
        self.wiki_config = wiki_config or WikipediaResearchConfig()
        self.image_publisher = image_publisher

    def prepare_sources(self, location: LocationContext) -> PreparedWikimediaIngestion:
        started = time.perf_counter()
        report = IngestionRun(worker="wikimedia")
        areas = ensure_area_chain(self.repository, location)
        plan = [("neighbourhood", location.neighbourhood, location.city),
                ("district", location.district, location.city),
                ("city", location.city, location.country),
                ("region", location.region, location.country),
                ("country", location.country, "")]
        documents: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for kind, name, qualifier in plan[:self.limits.wiki_max_areas]:
            if not name or kind not in areas or (kind, name.casefold()) in seen:
                continue
            if len(documents) >= self.limits.wiki_max_articles:
                break
            seen.add((kind, name.casefold()))
            attempt: dict[str, Any] = {"kind": kind, "name": name,
                                       "area_id": areas[kind]}
            report.attempted_areas.append(attempt)
            try:
                searches = getattr(self.provider, 'search_attempts', [])
                search_start = len(searches)
                try:
                    if kind in {'neighbourhood', 'district', 'city'}:
                        radius = (self.wiki_config.city_search_radius_m if kind == 'city'
                                  else self.wiki_config.search_radius_m)
                        article = self.provider.find_article(
                            name, disambiguator=qualifier,
                            position=Position(location.lat, location.lon), radius_m=radius)
                    else:
                        article = self.provider.find_article(name, disambiguator=qualifier)
                finally:
                    attempt['searches'] = searches[search_start:]
                if article is None:
                    attempt["status"] = "not_found"
                    continue
                lead = article.lead.strip()
                if not lead:
                    attempt["status"] = "empty"
                    continue
                metadata = {"wiki_page_id": article.page_id,
                            "wiki_language": article.language,
                            "wikidata_id": article.wikidata_id,
                            "wiki_categories": list(article.categories)}
                source_id = self.repository.upsert_source(
                    url=article.url, title=article.title, provider="wikimedia",
                    evidence_text=lead, metadata=metadata)
                lead_excerpts = build_source_excerpts(
                    lead, article.categories,
                    max_chars=self.limits.wiki_max_excerpt_chars,
                    max_excerpts=self.limits.wiki_max_excerpts_per_article)
                cached_excerpts = self.repository.has_active_source_excerpts(
                    subject_id=areas[kind], source_id=source_id)
                if not cached_excerpts:
                    self.repository.replace_source_excerpts(
                        subject_id=areas[kind], source_id=source_id,
                        excerpts=lead_excerpts, worker="wikimedia")
                if report.first_source_ready_seconds is None and (lead_excerpts or cached_excerpts):
                    report.first_source_ready_seconds = round(time.perf_counter() - started, 3)
                attempt.update(status="lead_ready", article=article.title, source_id=source_id)
                try:
                    sections = self.provider.fetch_sections(article)
                except Exception as exc:
                    sections = ""
                    report.errors.append(
                        f"Sections unavailable for {article.title}: {type(exc).__name__}: {exc}")
                text = article_text(lead, sections, self.limits.wiki_max_section_chars)
                excerpts = build_source_excerpts(
                    text, article.categories,
                    max_chars=self.limits.wiki_max_excerpt_chars,
                    max_excerpts=self.limits.wiki_max_excerpts_per_article)
                if sections:
                    self.repository.upsert_source(
                        url=article.url, title=article.title, provider="wikimedia",
                        evidence_text=text, metadata=metadata, replace_content=True)
                    self.repository.replace_source_excerpts(
                        subject_id=areas[kind], source_id=source_id,
                        excerpts=excerpts, worker="wikimedia")
                report.source_excerpts.extend({"subject_id": areas[kind],
                                               "source_id": source_id, **excerpt}
                                              for excerpt in excerpts)
                document = {"source_id": source_id, "url": _url(article.url),
                            "title": article.title, "content": text,
                            "provider": "wikimedia", "area_id": areas[kind],
                            "kind": kind,
                            "image_url": article.image_url,
                            "image_name": article.image_name}
                documents.append(document)
                report.documents.append(document)
                attempt.update(status="found", excerpt_count=len(excerpts))
            except Exception as exc:
                attempt.update(status="error", error=f"{type(exc).__name__}: {exc}")
                report.errors.append(attempt["error"])
        report.preparation_seconds = round(time.perf_counter() - started, 3)
        return PreparedWikimediaIngestion(report, documents, started)

    def publish_images(self, prepared: PreparedWikimediaIngestion) -> None:
        from narration.research.wikipedia.images import WikipediaImagePublisher
        if not self.wiki_config.images_enabled:
            return
        candidates = [row for row in prepared.documents if row.get('image_url') and row.get('image_name')]
        if not candidates:
            return
        publisher = self.image_publisher or WikipediaImagePublisher(
            self.wiki_config, user_agent=getattr(self.provider, 'user_agent', 'De-Trail/1.0'))
        try:
            for document in candidates:
                event = dict(area_id=document['area_id'], source_id=document['source_id'],
                             image_name=document['image_name'])
                try:
                    image = publisher.publish(document)
                    self.repository.save_area_image(document['source_id'], document['area_id'], image)
                    event.update(status='ready', **image)
                except Exception as exc:
                    # Image failures never invalidate collected text or atomic facts.
                    event.update(status='error', error=f'{type(exc).__name__}: {exc}')
                prepared.report.image_events.append(event)
        finally:
            if self.image_publisher is None:
                publisher.close()

    def extract_facts(self, prepared: PreparedWikimediaIngestion) -> IngestionRun:
        report, documents = prepared.report, prepared.documents
        try:
            if documents:
                public_docs = [{k: v for k, v in row.items() if k not in {"provider", "image_url", "image_name"}}
                               for row in documents]
                messages = [
                    {"role": "system", "content": fact_system_prompt(
                        self.limits, WIKIPEDIA_SCOPE)},
                    {"role": "user", "content": "AREA ARTICLES:\n" + json.dumps(
                        public_docs, ensure_ascii=False)},
                ]
                output = run_model_loop(self.model, messages, tools=[],
                                        handler=lambda *_: {}, limits=self.limits,
                                        report=report)
                _save_output(self.repository, output, report,
                             allowed_subjects={row["area_id"] for row in documents},
                             documents=documents, limits=self.limits)
        finally:
            report.duration_seconds = round(time.perf_counter() - prepared.started, 3)
        return report

    def run(self, location: LocationContext) -> IngestionRun:
        from concurrent.futures import ThreadPoolExecutor
        prepared = self.prepare_sources(location)
        with ThreadPoolExecutor(max_workers=1) as pool:
            images = pool.submit(self.publish_images, prepared)
            result = self.extract_facts(prepared)
            images.result()
        return result


class AreaWebIngestionWorker:
    """One LLM agent researches district and city with bounded web tools."""

    def __init__(self, client: WebResearchClient, model: Any,
                 repository: KnowledgeRepository, limits: IngestionLimits,
                 provider_name: str = "tavily", *, area_config: AreaResearchConfig | None = None):
        self.client, self.model, self.repository, self.limits = client, model, repository, limits
        self.provider_name = provider_name
        self.area_config = area_config or AreaResearchConfig()

    def run(self, location: LocationContext) -> IngestionRun:
        started = time.perf_counter()
        report = IngestionRun(worker=f"area_web:{self.provider_name}")
        areas = ensure_area_chain(self.repository, location)
        local_id = areas.get("neighbourhood") or areas.get("district")
        targets = {"local": local_id} if local_id else {}
        if "city" in areas:
            targets["city"] = areas["city"]
        if not targets:
            report.errors.append("No city or district in location context")
            return report
        web = _WebTools(self.client, self.provider_name, self.limits,
                        report, self.repository,
                        excluded_domains=self.area_config.excluded_domains,
                        rank_context=(location.neighbourhood or location.district,
                                      location.city))
        messages = [
            {"role": "system", "content": fact_system_prompt(
                self.limits, AREA_SCOPE)},
            {"role": "user", "content": "RESEARCH AREAS: " + json.dumps({
                "district": {"name": location.neighbourhood or location.district,
                             "area_id": targets.get("local")},
                "city": {"name": location.city, "area_id": targets.get("city")},
                "country": location.country,
            }, ensure_ascii=False)},
        ]
        try:
            output = run_model_loop(self.model, messages, tools=web.definitions,
                                    handler=web.call, limits=self.limits, report=report)
            if output and output.selected_poi_ids:
                report.errors.append("Area worker returned POI IDs; ignored")
            _save_output(self.repository, output, report,
                         allowed_subjects=set(targets.values()),
                         documents=list(web.documents.values()), limits=self.limits,
                         search_evidence=web.search_evidence())
        finally:
            report.duration_seconds = round(time.perf_counter() - started, 3)
        return report


class PoiIngestionWorker:
    """Model discovers Overture candidates, chooses POIs, and researches them."""

    def __init__(self, catalog: Any, client: WebResearchClient, model: Any,
                 repository: KnowledgeRepository, limits: IngestionLimits,
                 provider_name: str = "tavily", *, poi_config: PoiResearchConfig | None = None):
        self.catalog, self.client, self.model = catalog, client, model
        self.poi_config = poi_config or PoiResearchConfig()
        self.repository, self.limits, self.provider_name = repository, limits, provider_name

    def _discover(self, location: LocationContext, report: IngestionRun) -> dict:
        if report.catalog_observations:
            return {"pois": report.discovered_pois}
        from narration.research.poi.catalog import collect_candidates
        candidates, observations = collect_candidates(self.catalog, location,
            radius_m=self.limits.poi_radius_m, max_rows=self.limits.poi_max_catalog_rows)
        selection = select_poi_observations(observations, replace(self.poi_config.selection,
            radius_m=self.limits.poi_radius_m,
            max_shortlist_pois=self.limits.poi_shortlist_size,
            max_selected_pois=self.limits.poi_max_selected,
            reserved_medium_slots=min(1, self.limits.poi_max_selected - 1),
        ))
        report.catalog_observations = selection.observations
        report.discovered_pois = [candidates[identifier] for identifier in selection.shortlisted_ids]
        return {"pois": report.discovered_pois,
                "scanned": len(observations), "shortlisted": len(report.discovered_pois)}

    def run(self, location: LocationContext) -> IngestionRun:
        started = time.perf_counter()
        report = IngestionRun(worker=f"poi:{self.provider_name}")
        areas = ensure_area_chain(self.repository, location)
        area_id = areas.get("city") or areas.get("district")
        if area_id is None:
            report.errors.append("POI worker requires a city area")
            return report
        poi_limits = replace(
            self.limits,
            web_max_searches=self.limits.poi_max_web_searches,
            web_max_pages=self.limits.poi_max_web_pages,
            web_max_inline_pages_per_search=self.limits.poi_max_inline_pages_per_search,
            web_max_extract_attempts=self.limits.poi_max_extract_attempts,
            web_max_total_chars=min(self.limits.poi_max_total_chars,self.poi_config.web.max_total_document_chars),
            web_max_page_chars=min(self.limits.web_max_page_chars,self.poi_config.web.max_document_chars),
            web_max_results_per_search=self.poi_config.web.max_results_per_search,
            model_max_rounds=self.limits.poi_model_max_rounds,
            model_max_tool_calls=self.limits.poi_model_max_tool_calls,
        )
        selected_by_model: list[str] = []
        web = _WebTools(self.client,self.provider_name,poi_limits,report,self.repository,
                        poi_config=self.poi_config.web,poi_subjects=selected_by_model)
        catalog_used = False

        def handle(name: str, args: dict) -> dict:
            nonlocal catalog_used
            if name == "discover_pois":
                if catalog_used:
                    return {"pois": report.discovered_pois}
                catalog_used = True
                return self._discover(location, report)
            if not catalog_used:
                raise ValueError("Call discover_pois before other tools")
            if name == "select_pois":
                if selected_by_model:
                    raise ValueError("POIs have already been selected for this run")
                raw_ids = args.get("place_ids")
                if not isinstance(raw_ids, list) or not raw_ids:
                    raise ValueError("Select a non-empty list of place IDs")
                identifiers = list(dict.fromkeys(str(value) for value in raw_ids))
                available = {row["place_id"] for row in report.discovered_pois}
                if len(identifiers) > self.limits.poi_max_selected or set(identifiers) - available:
                    raise ValueError("Selection exceeds limit or includes unknown POIs")
                for poi in report.discovered_pois:
                    if poi["place_id"] in identifiers:
                        self.repository.upsert_place(
                            overture_id=poi["overture_id"], name=poi["name"],
                            area_id=area_id, lat=poi["lat"], lon=poi["lon"],
                            category=poi["category"], aliases=list(poi["aliases"]),
                        )
                selected_by_model[:] = identifiers
                return {"selected_pois": [row for row in report.discovered_pois
                                          if row["place_id"] in identifiers]}
            if not selected_by_model:
                raise ValueError("Call select_pois before web research")
            return web.call(name, args)

        tools = [function_tool("discover_pois", "Discover nearby tourist POIs from Overture Maps.",
                               {}, []),
                 function_tool("select_pois", "Choose Overture POIs to research.",
                               {"place_ids": {"type": "array", "items": {"type": "string"}}},
                               ["place_ids"])] + web.definitions
        messages = [
            {"role": "system", "content": fact_system_prompt(
                self.limits, poi_scope(self.limits.poi_max_selected))},
            {"role": "user", "content": "RESEARCH LOCATION: " + json.dumps({
                "lat": location.lat, "lon": location.lon, "city": location.city,
                "district": location.neighbourhood or location.district,
                "country": location.country,
            }, ensure_ascii=False)},
        ]
        try:
            output = run_model_loop(self.model, messages, tools=tools, handler=handle,
                                    limits=poi_limits, report=report)
            if output:
                selected = list(dict.fromkeys(output.selected_poi_ids))
                if set(selected) != set(selected_by_model):
                    report.errors.append("Final POI selection differs from select_pois tool; "
                                         "only tool-selected IDs are accepted")
                selected = [place_id for place_id in selected if place_id in selected_by_model]
                if len(selected) > self.limits.poi_max_selected:
                    report.errors.append("Model selected too many POIs; extra IDs ignored")
                    selected = selected[:self.limits.poi_max_selected]
                allowed: set[str] = set()
                for place_id in selected:
                    allowed.add(place_id)
                _save_output(self.repository, output, report, allowed_subjects=allowed,
                             documents=list(web.documents.values()), limits=self.limits,
                             search_evidence=web.search_evidence())
        finally:
            report.duration_seconds = round(time.perf_counter() - started, 3)
        return report
