"""Three independent research lanes with explicitly configured providers."""
import asyncio
from dataclasses import replace
from narration.storage.steps import StorageStep
from narration.models.steps import ModelsStep
from narration.research.domain import ResearchResult
from narration.research.config import ResearchConfig
from narration.research.web.manager import WebResearchManager


class ResearchManager:
    def __init__(self, storage: StorageStep, models: ModelsStep, config=None, *,
                 web_api_key='', user_agent='TourGuide/1.0', workers=None):
        self.storage, self.models = storage, models
        self.config = config or ResearchConfig()
        self.web = WebResearchManager(self.config.web, api_key=web_api_key)
        self.user_agent, self.workers = user_agent, workers

    def _workers(self):
        from narration.research.workers import WikimediaIngestionWorker, AreaWebIngestionWorker, PoiIngestionWorker
        from narration.research.wikipedia.client import WikimediaArticleProvider
        from narration.research.poi.overture import OverturePoiCatalog
        from narration.research.wikipedia.manager import WikipediaResearchManager
        from narration.research.area.manager import AreaResearchManager
        from narration.research.poi.manager import PoiResearchManager
        c = self.config
        limits = replace(c.limits,
            max_facts_per_worker=c.max_facts_per_worker,min_fact_chars=c.min_fact_chars,
            max_fact_chars=c.max_fact_chars,max_context_chars=c.max_context_chars,
            wiki_max_articles=c.wikipedia.max_articles,wiki_max_areas=c.wikipedia.max_areas,
            wiki_max_section_chars=c.wikipedia.max_section_chars,
            wiki_max_excerpt_chars=c.wikipedia.max_excerpt_chars,
            wiki_max_excerpts_per_article=c.wikipedia.max_excerpts_per_article,
            web_max_searches=c.area.max_searches,web_max_pages=c.area.max_pages,
            web_max_total_chars=c.area.max_total_chars,web_max_results_per_search=c.web.max_results,
            web_max_page_chars=c.web.max_page_chars,web_snippet_chars=c.web.snippet_chars,
            web_max_query_chars=c.web.max_query_chars,
            poi_radius_m=c.poi.radius_m,poi_max_catalog_rows=c.poi.max_catalog_rows,
            poi_shortlist_size=c.poi.shortlist_size,poi_max_selected=c.poi.max_selected,
            poi_max_web_searches=c.poi.max_web_searches,poi_max_web_pages=c.poi.max_web_pages,
            poi_max_total_chars=min(c.poi.max_total_chars,c.poi.web.max_total_document_chars))

        def model():
            return self.models.sync_client(max_tokens=limits.model_max_output_tokens,
                                          timeout_s=limits.model_timeout_s)

        def wikipedia():
            provider = WikimediaArticleProvider(user_agent=self.user_agent,
                timeout_seconds=c.wikipedia.timeout_s,max_requests=c.wikipedia.max_requests,
                languages=c.wikipedia.languages,max_full_extract_chars=c.wikipedia.max_full_extract_chars,
                images_enabled=c.wikipedia.images_enabled,image_width_px=c.wikipedia.image_width_px)
            return WikimediaIngestionWorker(provider,model(),self.storage.research_writer(),limits,wiki_config=c.wikipedia)

        def area():
            client = self.web.create_client(excluded_domains=c.area.excluded_domains)
            return AreaWebIngestionWorker(client,model(),self.storage.research_writer(),limits,
                c.web.provider,area_config=c.area)

        def poi():
            return PoiIngestionWorker(OverturePoiCatalog(),self.web.create_client(max_results=c.poi.web.max_results_per_search,
                max_page_chars=min(c.web.max_page_chars,c.poi.web.max_document_chars)),model(),
                self.storage.research_writer(),limits,c.web.provider,poi_config=c.poi)

        return WikipediaResearchManager(wikipedia), AreaResearchManager(area), PoiResearchManager(poi)

    async def collect(self, request, *, on_source_ready=None):
        workers = self.workers if self.workers is not None else self._workers()
        results = await asyncio.gather(*(w.collect(request,on_source_ready=on_source_ready)
                                        for w in workers),return_exceptions=True)
        return ResearchResult('research',
            errors=tuple(str(r) for r in results if isinstance(r,Exception)) +
                   tuple(e for r in results if not isinstance(r,Exception) for e in r.errors),
            reports=tuple(report for r in results if not isinstance(r,Exception) for report in r.reports),
            stored=True)
