from __future__ import annotations
from narration.storage.json import JsonKnowledgeRepository

import json
import struct

from narration.research.poi.overture import OverturePoiCatalog
from narration.research.workers import (
    AreaWebIngestionWorker, PoiIngestionWorker,
    WikimediaIngestionWorker,
)
from narration.research.config import IngestionLimits
from narration.research.agent import IngestionRun, parse_output, run_model_loop
from narration.storage.areas import ensure_area_chain
from narration.research.wikipedia.excerpts import article_text, build_source_excerpts
from narration.research.area.ranking import excluded_host, rank_area_hits
from narration.geocoding.provider_domain import LocationContext
from narration.research.web.domain import WebDocument, WebSearchHit, WikimediaArticle


LOCATION = LocationContext(lat=51.12, lon=17.03, neighbourhood="Nadodrze",
                           city="WrocÄąâ€šaw", country="Poland")
LIMITS = IngestionLimits(min_fact_chars=10, max_fact_chars=300)


class FakeWeb:
    def __init__(self):
        self.request_count = 0

    def search(self, query, *, max_results):
        self.request_count += 1
        return [WebSearchHit("Local history", "https://example.org/history",
                             "A local history page", query)]

    def extract(self, hit, *, max_chars):
        self.request_count += 1
        return WebDocument(hit.title, hit.url,
                           "The local riverside district developed around nineteenth-century trade.")


def _call(name, arguments, number):
    return {"content": None, "tool_calls": [{"id": f"call_{number}",
            "type": "function", "function": {"name": name,
            "arguments": json.dumps(arguments)}}]}


class AreaModel:
    def create(self, messages, *, tools, tool_choice):
        tool_results = [json.loads(message["content"]) for message in messages
                        if message["role"] == "tool"]
        if not tool_results:
            return _call("web_search", {"query": "Nadodrze WrocÄąâ€šaw history"}, 1)
        if len(tool_results) == 1:
            return _call("read_page", {"hit_id": tool_results[0]["hits"][0]["hit_id"]}, 2)
        area_id = json.loads(messages[1]["content"].split("RESEARCH AREAS: ", 1)[1])["district"]["area_id"]
        return {"content": json.dumps({"facts": [{
            "subject_id": area_id, "topic": "history", "subtopic": "trade",
            "content": "The riverside district developed around nineteenth-century trade.",
            "source_ids": [tool_results[1]["source_id"]],
        }]})}


class FakeWiki:
    request_count = 0

    def find_article(self, name, *, disambiguator="", position=None, radius_m=30000):
        self.request_count += 1
        if name != "Nadodrze":
            return None
        return WikimediaArticle("Nadodrze", "en", "https://en.wikipedia.org/wiki/Nadodrze",
                                "Nadodrze is a district of WrocÄąâ€šaw.")

    def fetch_sections(self, article):
        self.request_count += 1
        return "The area grew alongside the city's river trade."


class WikiModel:
    def create(self, messages, *, tools, tool_choice):
        assert tools == []
        document = json.loads(messages[1]["content"].split("AREA ARTICLES:\n", 1)[1])[0]
        return {"content": json.dumps({"facts": [{
            "subject_id": document["area_id"], "topic": "history", "subtopic": "",
            "content": "Nadodrze grew alongside the city's river trade.",
            "source_ids": [document["source_id"]],
        }]})}


class Batch:
    def to_pylist(self):
        return [{"id": "museum-1", "names": {"primary": "Museum Portowy", "common": {}},
                 "taxonomy": {"primary": "museum"},
                 "geometry": struct.pack("<BIdd", 1, 1, 17.03, 51.12),
                 "addresses": [{"locality": "WrocÄąâ€šaw"}]}]


class PoiModel:
    def create(self, messages, *, tools, tool_choice):
        tool_results = [json.loads(message["content"]) for message in messages
                        if message["role"] == "tool"]
        if not tool_results:
            return _call("discover_pois", {}, 1)
        if len(tool_results) == 1:
            return _call("select_pois", {
                "place_ids": [tool_results[0]["pois"][0]["place_id"]]}, 2)
        if len(tool_results) == 2:
            return _call("web_search", {"query": "Museum Portowy WrocÄąâ€šaw history"}, 3)
        if len(tool_results) == 3:
            return _call("read_page", {"hit_id": tool_results[2]["hits"][0]["hit_id"]}, 4)
        place_id = tool_results[0]["pois"][0]["place_id"]
        return {"content": json.dumps({"selected_poi_ids": [place_id], "facts": [{
            "subject_id": place_id, "topic": "history", "subtopic": "trade",
            "content": "Museum Portowy documents the history of local river trade.",
            "source_ids": [tool_results[3]["source_id"]],
        }]})}


def test_repository_persists_references_and_exact_fact_deduplication(tmp_path):
    path = tmp_path / "knowledge.json"
    store = JsonKnowledgeRepository(path)
    area = ensure_area_chain(store, LOCATION)["neighbourhood"]
    source = store.upsert_source(url="https://example.org/story", title="Story",
                                 provider="web", evidence_text="Evidence")
    first, created = store.add_fact(subject_id=area, content="A historical fact.",
                                    topic="history", subtopic="", source_ids=[source],
                                    worker="web")
    second, created_again = store.add_fact(subject_id=area, content="A historical fact.",
                                           topic="history", subtopic="",
                                           source_ids=[source], worker="wiki")
    assert first == second and created and not created_again
    reloaded = JsonKnowledgeRepository(path).snapshot()
    assert len(reloaded["facts"]) == 1
    assert reloaded["facts"][first]["workers"] == ["web", "wiki"]
    assert reloaded["facts"][first]["embedding"] is None


def test_wikipedia_and_area_web_ingest_only_area_facts(tmp_path):
    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    wiki = WikimediaIngestionWorker(FakeWiki(), WikiModel(), store, LIMITS).run(LOCATION)
    area = AreaWebIngestionWorker(FakeWeb(), AreaModel(), store, LIMITS).run(LOCATION)
    data = store.snapshot()
    assert not wiki.errors and not area.errors
    assert sum(row.get("kind", "atomic_fact") == "atomic_fact"
               for row in data["facts"].values()) == 2
    assert sum(row.get("kind") == "source_excerpt"
               for row in data["facts"].values()) == 1
    assert not data["places"]
    assert [event["name"] for event in area.tool_events] == ["web_search", "read_page"]
    assert len(area.documents) == 1
    assert all(fact["subject_id"] in data["areas"] for fact in data["facts"].values())


def test_wikipedia_excerpts_are_available_before_model_and_survive_failure(tmp_path):
    class SectionsWiki(FakeWiki):
        def fetch_sections(self, article):
            return (article.lead + "\n\n== History ==\n\n"
                    "The district developed around river trade in the nineteenth century.\n\n"
                    "== References ==\n\nThis citation list is not narration material.")

    class FailingModel:
        def create(self, messages, *, tools, tool_choice):
            snapshot = store.snapshot()
            excerpts = [row for row in snapshot["facts"].values()
                        if row.get("kind") == "source_excerpt" and row["active"]]
            assert any(row["topic"] == "history" for row in excerpts)
            assert not any("citation list" in row["content"] for row in excerpts)
            assert snapshot["sources"]
            raise TimeoutError("model unavailable")

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    report = WikimediaIngestionWorker(SectionsWiki(), FailingModel(), store, LIMITS).run(LOCATION)
    assert any("model unavailable" in error for error in report.errors)
    assert report.first_source_ready_seconds is not None
    assert report.preparation_seconds is not None
    assert sum(row.get("kind") == "source_excerpt" for row in store.snapshot()["facts"].values()) == 2
    assert not any(row.get("kind") == "atomic_fact" for row in store.snapshot()["facts"].values())


def test_wikipedia_rerun_keeps_full_excerpts_if_sections_fail(tmp_path):
    class SectionsWiki(FakeWiki):
        def fetch_sections(self, article):
            if getattr(self, "fail_sections", False):
                raise TimeoutError("sections unavailable")
            return article.lead + "\n\n== History ==\n\nThe district grew beside the river."

    provider = SectionsWiki()
    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    worker = WikimediaIngestionWorker(provider, WikiModel(), store, LIMITS)
    worker.run(LOCATION)
    before = [row for row in store.snapshot()["facts"].values()
              if row.get("kind") == "source_excerpt" and row["active"]]
    provider.fail_sections = True
    report = worker.run(LOCATION)
    after = [row for row in store.snapshot()["facts"].values()
             if row.get("kind") == "source_excerpt" and row["active"]]
    assert any("sections unavailable" in error for error in report.errors)
    assert before == after
    assert len(after) == 2


def test_wikipedia_excerpt_refresh_deactivates_old_slots(tmp_path):
    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    area_id = ensure_area_chain(store, LOCATION)["neighbourhood"]
    source_id = store.upsert_source(url="https://en.wikipedia.org/wiki/Nadodrze",
                                    title="Nadodrze", provider="wikimedia",
                                    evidence_text="A complete article.")
    def excerpt(order, content):
        return {"order": order, "section_heading": "History", "topic": "history",
                "tags": ["history"], "content": content}
    store.replace_source_excerpts(subject_id=area_id, source_id=source_id,
                                  excerpts=[excerpt(0, "First source paragraph with adequate length."),
                                            excerpt(1, "Second source paragraph with adequate length.")],
                                  worker="wikimedia")
    store.replace_source_excerpts(subject_id=area_id, source_id=source_id,
                                  excerpts=[excerpt(0, "Updated source paragraph with adequate length.")],
                                  worker="wikimedia")
    rows = [row for row in store.snapshot()["facts"].values()
            if row.get("kind") == "source_excerpt"]
    assert len(rows) == 2
    assert sum(row["active"] for row in rows) == 1
    assert any(row["active"] and row["content"].startswith("Updated") for row in rows)


def test_wikipedia_full_extract_does_not_repeat_short_lead():
    lead = "Nadodrze is a district of WrocÄąâ€šaw."
    text = article_text(lead, lead + "\n\n== History ==\n\nA longer paragraph describing the district.", 1000)
    assert text.count(lead) == 1
    excerpts = build_source_excerpts(text, ("History of WrocÄąâ€šaw",),
                                     max_chars=1000, max_excerpts=10)
    assert [row["section_heading"] for row in excerpts] == ["Overview", "History"]
    assert all(row["topic"] == "history" for row in excerpts)


def test_area_web_excludes_wikipedia_from_model_and_store(tmp_path):
    class WikiAndLocalWeb(FakeWeb):
        def search(self, query, *, max_results):
            return [WebSearchHit("Nadodrze history", "https://en.wikipedia.org/wiki/Nadodrze",
                                 "Nadodrze WrocÄąâ€šaw history", query, score=0.99),
                    WebSearchHit("WrocÄąâ€šaw guide", "https://city.example.org/nadodrze",
                                 "Nadodrze WrocÄąâ€šaw history", query, score=0.6)]

    class SearchModel:
        def create(self, messages, *, tools, tool_choice):
            results = [json.loads(message["content"]) for message in messages
                       if message["role"] == "tool"]
            if not results:
                return _call("web_search", {"query": "Nadodrze local history"}, 1)
            return {"content": json.dumps({"facts": []})}

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    client = WikiAndLocalWeb()
    area = AreaWebIngestionWorker(client, SearchModel(), store, LIMITS).run(LOCATION)
    search_result = next(event for event in area.tool_events
                         if event["name"] == "web_search")["result"]
    assert [row["url"] for row in search_result["hits"]] == ["https://city.example.org/nadodrze"]
    assert any(row["excluded"] and "wikipedia.org" in row["url"]
               for row in area.web_search_decisions)
    assert all("wikipedia.org" not in row["url"] for row in store.snapshot()["sources"].values())


def test_area_search_ranks_local_mentions_before_provider_score():
    hits = [
        WebSearchHit("Generic guide", "https://guide.example.org/", "WrocÄąâ€šaw travel", "q", score=0.95),
        WebSearchHit("Nadodrze archive", "https://archive.example.org/", "WrocÄąâ€šaw history", "q", score=0.4),
    ]
    assert rank_area_hits(hits, "Nadodrze", "WrocÄąâ€šaw")[0].url == hits[1].url
    assert excluded_host("https://en.wikipedia.org/wiki/Nadodrze", ("wikipedia.org",))
    assert not excluded_host("https://wikipedia.org.example.org/page", ("wikipedia.org",))


def test_poi_worker_keeps_wikipedia_as_available_source(tmp_path):
    class WikipediaWeb(FakeWeb):
        def search(self, query, *, max_results):
            return [WebSearchHit("Museum Portowy", "https://en.wikipedia.org/wiki/Museum_Portowy",
                                 "A museum in WrocÄąâ€šaw", query)]

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    catalog = OverturePoiCatalog(record_reader=lambda *_args, **_kwargs: [Batch()])
    report = PoiIngestionWorker(catalog, WikipediaWeb(), PoiModel(), store, LIMITS).run(LOCATION)
    assert not report.errors
    assert any("wikipedia.org" in source["url"]
               for source in store.snapshot()["sources"].values())


def test_web_fact_can_cite_inline_tavily_page_without_read_page(tmp_path):
    class InlineWeb(FakeWeb):
        def search(self, query, *, max_results):
            self.request_count += 1
            return [WebSearchHit("Local history", "https://example.org/history",
                                 "Short search snippet", query,
                                 "The local riverside district developed around nineteenth-century trade.")]

        def extract(self, hit, *, max_chars):
            raise AssertionError("Inline page text must not need another request")

    class InlineModel:
        def create(self, messages, *, tools, tool_choice):
            results = [json.loads(message["content"]) for message in messages
                       if message["role"] == "tool"]
            if not results:
                return _call("web_search", {"query": "Nadodrze history"}, 1)
            hit = results[0]["hits"][0]
            assert "source_id" in hit and "hit_id" not in hit
            assert "nineteenth-century trade" in hit["content"]
            area_id = json.loads(messages[1]["content"].split("RESEARCH AREAS: ", 1)[1])["district"]["area_id"]
            return {"content": json.dumps({"facts": [{
                "subject_id": area_id, "topic": "history", "content":
                "The riverside district developed around nineteenth-century trade.",
                "source_ids": [hit["source_id"]],
            }]})}

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    report = AreaWebIngestionWorker(InlineWeb(), InlineModel(), store, LIMITS).run(LOCATION)
    assert not report.errors
    assert [event["name"] for event in report.tool_events] == ["web_search"]
    assert len(report.documents) == len(store.snapshot()["facts"]) == 1
    assert report.outcomes[0]["status"] == "created"


def test_poi_fact_can_cite_search_snippet_without_page_text(tmp_path):
    class SnippetWeb(FakeWeb):
        def search(self, query, *, max_results):
            self.request_count += 1
            return [WebSearchHit("Museum Portowy", "https://example.org/museum",
                                 "Museum Portowy documents local river trade history.", query)]

        def extract(self, hit, *, max_chars):
            raise AssertionError("Snippet citation must not require extraction")

    class SnippetPoiModel:
        def create(self, messages, *, tools, tool_choice):
            results = [json.loads(message["content"]) for message in messages
                       if message["role"] == "tool"]
            if not results:
                return _call("discover_pois", {}, 1)
            if len(results) == 1:
                return _call("select_pois", {"place_ids": [results[0]["pois"][0]["place_id"]]}, 2)
            if len(results) == 2:
                return _call("web_search", {"query": "Museum Portowy history"}, 3)
            return {"content": json.dumps({"selected_poi_ids": [results[0]["pois"][0]["place_id"]],
                                           "facts": [{
                                               "subject_id": results[0]["pois"][0]["place_id"],
                                               "topic": "history",
                                               "content": "Museum Portowy documents local river trade history.",
                                               "source_ids": [results[2]["hits"][0]["hit_id"]],
                                           }]})}

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    catalog = OverturePoiCatalog(record_reader=lambda *_args, **_kwargs: [Batch()])
    report = PoiIngestionWorker(catalog, SnippetWeb(), SnippetPoiModel(), store, LIMITS).run(LOCATION)
    snapshot = store.snapshot()
    assert not report.errors
    assert [event["name"] for event in report.tool_events] == [
        "discover_pois", "select_pois", "web_search"]
    assert report.outcomes[0]["status"] == "created"
    fact = next(iter(snapshot["facts"].values()))
    source = snapshot["sources"][fact["source_ids"][0]]
    assert source["evidence_kind"] == "snippet"
    assert source["url"] == "https://example.org/museum"


def test_page_text_upgrades_existing_snippet_evidence(tmp_path):
    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    source_id = store.upsert_source(url="https://example.org/museum", title="Museum",
                                    provider="tavily", evidence_text="Museum snippet.",
                                    evidence_kind="snippet")
    store.upsert_source(url="https://example.org/museum", title="Museum",
                        provider="tavily", evidence_text="Museum full page.")
    source = store.snapshot()["sources"][source_id]
    assert source["evidence_kind"] == "page"
    assert source["evidence_text"] == "Museum full page."


def test_poi_agent_only_persists_selected_overture_place(tmp_path):
    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    catalog = OverturePoiCatalog(record_reader=lambda *_args, **_kwargs: [Batch()])
    report = PoiIngestionWorker(catalog, FakeWeb(), PoiModel(), store, LIMITS).run(LOCATION)
    data = store.snapshot()
    assert not report.errors
    assert [event["name"] for event in report.tool_events] == [
        "discover_pois", "select_pois", "web_search", "read_page"]
    assert len(data["places"]) == len(data["facts"]) == 1
    place = next(iter(data["places"].values()))
    assert place["overture_id"] == "museum-1"
    assert next(iter(data["facts"].values()))["subject_id"] == place["place_id"]


def test_extracted_sources_survive_model_failure(tmp_path):
    class FailingModel(AreaModel):
        def create(self, messages, *, tools, tool_choice):
            if sum(message["role"] == "tool" for message in messages) >= 2:
                raise TimeoutError("model gateway timeout")
            return super().create(messages, tools=tools, tool_choice=tool_choice)

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    report = AreaWebIngestionWorker(FakeWeb(), FailingModel(), store, LIMITS).run(LOCATION)
    assert any("gateway timeout" in error for error in report.errors)
    assert len(store.snapshot()["sources"]) == 1
    assert not store.snapshot()["facts"]


def test_selected_overture_poi_survives_model_failure(tmp_path):
    class FailingModel(PoiModel):
        def create(self, messages, *, tools, tool_choice):
            if sum(message["role"] == "tool" for message in messages) >= 2:
                raise TimeoutError("model gateway timeout")
            return super().create(messages, tools=tools, tool_choice=tool_choice)

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    catalog = OverturePoiCatalog(record_reader=lambda *_args, **_kwargs: [Batch()])
    report = PoiIngestionWorker(catalog, FakeWeb(), FailingModel(), store, LIMITS).run(LOCATION)
    assert any("gateway timeout" in error for error in report.errors)
    assert len(store.snapshot()["places"]) == 1
    assert not store.snapshot()["facts"]


def test_fact_with_unread_source_is_rejected(tmp_path):
    class InventedCitationModel(AreaModel):
        def create(self, messages, *, tools, tool_choice):
            response = super().create(messages, tools=tools, tool_choice=tool_choice)
            if response.get("content"):
                payload = json.loads(response["content"])
                payload["facts"][0]["source_ids"] = ["source:invented"]
                return {"content": json.dumps(payload)}
            return response

    store = JsonKnowledgeRepository(tmp_path / "knowledge.json")
    report = AreaWebIngestionWorker(FakeWeb(), InventedCitationModel(), store, LIMITS).run(LOCATION)
    assert report.outcomes[0]["reason"] == "unknown_or_missing_evidence"
    assert len(store.snapshot()["sources"]) == 1
    assert not store.snapshot()["facts"]


def test_fenced_json_and_truncated_model_output_are_diagnosed():
    parsed = parse_output('```json\n{"selected_poi_ids":[],"facts":[]}\n```')
    assert parsed.facts == []

    class TruncatedModel:
        def create(self, messages, *, tools, tool_choice):
            return {"role": "assistant", "content": None,
                    "_finish_reason": "length", "_usage": {"completion_tokens": 3000}}

    report = IngestionRun(worker="test")
    output = run_model_loop(TruncatedModel(), [{"role": "user", "content": "test"}],
                            tools=[], handler=lambda *_: {}, limits=LIMITS, report=report)
    assert output is None
    assert report.model_round_diagnostics[0]["finish_reason"] == "length"
    assert "exhausted max_tokens" in report.errors[0]
