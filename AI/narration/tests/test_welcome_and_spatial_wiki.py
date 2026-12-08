"""Focused regressions for spatial lookup and the first-session greeting."""
import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest

from narration.domain import LocationContext, Position, Preferences
from narration.research.config import IngestionLimits
from narration.research.domain import ResearchResult
from narration.research.wikipedia.client import WikimediaArticleProvider
from narration.research.wikipedia.config import WikipediaResearchConfig
from narration.research.web.domain import WikimediaArticle
from narration.research.workers import WikimediaIngestionWorker
from narration.tests.test_pipeline import make_manager, seed
from narration.welcome.domain import WelcomeRequest
from narration.welcome.manager import WelcomeManager
from workers.redis_narration.output_mapper import OutputMapper


def test_spatial_search_uses_ranking_and_never_falls_back_to_a_bare_title():
    class Provider(WikimediaArticleProvider):
        def __init__(self, empty=False):
            super().__init__(user_agent='Offline regression test')
            self.calls = []
            self.empty = empty

        def _get(self, language, params):
            self.calls.append((language, params))
            if params.get('list') == 'search':
                titles = [] if self.empty else [dict(title='Ambiguous'), dict(title='Residential complex at Grunwald Square')]
                return {'query': {'search': titles}}
            title = params['titles']
            return {'query': {'pages': [dict(title=title, extract='Local residential architecture.',
                pageprops={'disambiguation': ''} if title == 'Ambiguous' else {},
                coordinates=[dict(lat=51.110258, lon=17.053970)])]}}

    provider = Provider()
    article = provider.find_article('Manhattan', disambiguator='Wrocław', position=Position(51.11, 17.04))
    assert article.title == 'Residential complex at Grunwald Square'
    assert provider.calls[0][1]['srsearch'] == 'Manhattan nearcoord:30km,51.11,17.04'
    assert provider.search_attempts[0]['selected_title'] == article.title
    assert all(params.get('titles') != 'Manhattan' for _, params in provider.calls)
    provider = Provider(empty=True)
    assert provider.find_article('Manhattan', position=Position(51.11, 17.04)) is None
    assert [language for language, _ in provider.calls] == ['pl', 'en']
    assert all('nearcoord:' in params['srsearch'] for _, params in provider.calls)


def test_worker_bounds_neighbourhood_district_and_city_but_not_region_or_country(tmp_path):
    class Provider:
        def __init__(self):
            self.calls = []

        def find_article(self, name, **kwargs):
            self.calls.append((name, kwargs))
            return WikimediaArticle(name, 'en', 'https://example.org/' + name, 'A sufficiently detailed area description.')

        def fetch_sections(self, article):
            return ''

    async def run():
        manager = make_manager(tmp_path / 'wiki.json')
        await manager.storage.open()
        provider = Provider()
        worker = WikimediaIngestionWorker(provider, None, manager.storage.research_writer(),
            IngestionLimits(wiki_max_articles=5),
            wiki_config=WikipediaResearchConfig(city_search_radius_m=42000))
        location = SimpleNamespace(lat=51.11, lon=17.04, neighbourhood='Estate', district='District',
                                   city='City', region='Region', country='Country')
        prepared = worker.prepare_sources(location)
        assert not prepared.report.errors
        assert len(provider.calls) == 5
        assert [kwargs['radius_m'] for _, kwargs in provider.calls[:3]] == [30000, 30000, 42000]
        assert all(kwargs['position'] == Position(51.11, 17.04) for _, kwargs in provider.calls[:3])
        assert all('position' not in kwargs for _, kwargs in provider.calls[3:])
        await manager.close()
    asyncio.run(run())


def test_welcome_templates_cover_both_languages_and_missing_context():
    async def run():
        manager = WelcomeManager()
        location = LocationContext(Position(51, 17), city='Wrocław', district='Śródmieście')
        for language in ('pl', 'pl-PL', 'Polish', 'en', 'en-US', 'English'):
            result = await manager.prepare(WelcomeRequest(location, language))
            assert result.place_name == 'Śródmieście'
            assert result.text.startswith('Witaj' if result.language == 'pl' else 'Welcome')
        city = await manager.prepare(WelcomeRequest(replace(location, district=''), 'en'))
        assert 'Wrocław' in city.text
        fallback = await manager.prepare(WelcomeRequest(LocationContext(location.position), 'pl'))
        assert fallback.place_name == '' and '{place_name}' not in fallback.text
    asyncio.run(run())


def test_welcome_is_immediate_retryable_and_does_not_consume_a_fact(tmp_path):
    async def run():
        manager = make_manager(tmp_path / 'knowledge.json')
        await seed(manager)
        manager.config = replace(manager.config, research_enabled=True,
                                 welcome=replace(manager.config.welcome, enabled=True))
        release = asyncio.Event()
        research_started = asyncio.Event()
        generation_started = asyncio.Event()
        original = manager.generation

        class Research:
            async def collect(self, request, *, on_source_ready=None):
                research_started.set()
                await release.wait()
                return ResearchResult('blocked-test', stored=True)

        class Generation:
            async def generate(self, request):
                generation_started.set()
                await release.wait()
                return await original.generate(request)

        manager.research = Research()
        manager.generation = Generation()
        session = await manager.start_session(Preferences('history', language='en'))
        before = await manager.knowledge_snapshot()
        await manager.update_position(session.session_id, Position(51, 17))
        first = await asyncio.wait_for(manager.reserve_next_narration(session.session_id, timeout_s=0), 1)
        assert first.narration.is_welcome and 'City' in first.narration.text
        await asyncio.wait_for(research_started.wait(), 1)
        await asyncio.wait_for(generation_started.wait(), 1)
        with pytest.raises(RuntimeError):
            await manager.reserve_next_narration(session.session_id, timeout_s=0)
        messages = OutputMapper().delivery(first)
        assert [message['type'] for message in messages] == ['pois', 'narration']
        assert messages[0]['narration_id'] == messages[1]['narration_id']
        assert messages[0]['data'][0]['lat'] == 51
        await manager.release_delivery(session.session_id, first.narration.narration_id)
        retry = await manager.reserve_next_narration(session.session_id, timeout_s=0)
        assert retry.narration.narration_id == first.narration.narration_id
        await manager.confirm_delivery(session.session_id, retry.narration.narration_id)
        diagnostic = manager.diagnostics(session.session_id)
        assert diagnostic['welcome_sent'] and not diagnostic['used_fact_ids']
        assert diagnostic['history'][-1]['is_welcome']
        assert (await manager.knowledge_snapshot()) == before
        release.set()
        await manager.wait_for_preparation(session.session_id)
        second = await manager.reserve_next_narration(session.session_id, timeout_s=1)
        assert second and not second.narration.is_welcome
        requests = [e['request'] for e in manager.diagnostics(session.session_id)['events']
                    if e['event'] == 'generation_started']
        assert any(r['currently_playing']['is_welcome'] for r in requests if r['currently_playing'])
        await manager.confirm_delivery(session.session_id, second.narration.narration_id)
        await manager.close()
    asyncio.run(run())


def test_first_greeting_survives_geocoding_failure_and_wakes_an_early_receiver(tmp_path):
    async def run():
        manager = make_manager(tmp_path / 'empty.json')
        manager.config = replace(manager.config, welcome=replace(manager.config.welcome, enabled=True))
        def fail(position):
            raise TimeoutError('Geocoder unavailable')
        manager.geocoding.resolver = fail
        session = await manager.start_session(Preferences(language='pl'))
        waiting = asyncio.create_task(manager.next_narration(session.session_id, timeout_s=1))
        await asyncio.sleep(0)
        await manager.update_position(session.session_id, Position(51, 17))
        item = await waiting
        assert item.is_welcome and item.text.startswith('Witaj')
        await manager.acknowledge(session.session_id, item.narration_id)
        assert manager.diagnostics(session.session_id)['welcome_sent']
        await manager.close()
    asyncio.run(run())
