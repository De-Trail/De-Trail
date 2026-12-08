"""Area image upload, persistence, inheritance and non-blocking research."""
import asyncio
import threading
from dataclasses import replace

import pytest

from narration.domain import Lane, LocationContext, Narration, NarrationDelivery, Position, Preferences
from narration.research.agent import IngestionRun
from narration.research.domain import ResearchRequest
from narration.research.execution import run_worker
from narration.research.wikipedia.client import WikimediaArticleProvider
from narration.research.wikipedia.config import WikipediaResearchConfig
from narration.research.wikipedia.images import WikipediaImagePublisher
from narration.research.workers import PreparedWikimediaIngestion, WikimediaIngestionWorker
from narration.storage.json import JsonKnowledgeRepository
from narration.tests.test_pipeline import make_manager, seed
from workers.redis_narration.output_mapper import OutputMapper


IMAGE = 'https://thumb.wikimedia.org/wikipedia/commons/test.jpg'


class Response:
    status_code = 200

    def __init__(self, *, data=None, content=b'jpeg', mime='image/jpeg'):
        self.data, self.content = data, content
        self.headers = {'Content-Type': mime}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        pass

    def json(self):
        return self.data

    def iter_content(self, **kwargs):
        yield self.content


class Session:
    def __init__(self, content=b'jpeg'):
        self.content, self.downloads = content, 0

    def get(self, url, **kwargs):
        if url.endswith('api.php'):
            return Response(data={'query': {'pages': [{'imageinfo': [{
                'descriptionurl': 'https://commons.wikimedia.org/wiki/File:Test.jpg',
                'extmetadata': {'Artist': {'value': '<a>Test author</a>'},
                                'LicenseShortName': {'value': 'CC BY-SA 4.0'},
                                'LicenseUrl': {'value': 'https://creativecommons.org/licenses/by-sa/4.0/'}}}]}]}})
        self.downloads += 1
        assert kwargs['allow_redirects'] is False
        return Response(content=self.content)


class ImageStorage:
    def __init__(self):
        self.objects = {}

    def object_exists(self, key):
        return key in self.objects

    def build_public_url(self, key):
        return 'http://localhost:9000/poi-images/' + key

    def upload_bytes(self, key, data, **kwargs):
        self.objects[key] = (data, kwargs)
        return {'image_url': self.build_public_url(key)}


def document(**kwargs):
    return dict(source_id='source', area_id='area', url='https://pl.wikipedia.org/wiki/Area',
                image_url=IMAGE, image_name='Test.jpg', **kwargs)


def test_page_image_is_requested_with_the_article_and_parsed():
    class Provider(WikimediaArticleProvider):
        def _get(self, language, params):
            self.params = params
            return {'query': {'pages': [{'title': 'Area', 'extract': 'An area description.',
                'thumbnail': {'source': IMAGE}, 'pageimage': 'Test.jpg'}]}}
    provider = Provider(user_agent='Offline test')
    page = provider._page('pl', 'Area', intro=True)
    article = provider._article_from_page('pl', page)
    assert 'pageimages' in provider.params['prop']
    assert provider.params['pilicense'] == 'free' and provider.params['pithumbsize'] == 960
    assert article.image_url == IMAGE and article.image_name == 'Test.jpg'
    provider = Provider(user_agent='Offline test', images_enabled=False)
    provider._page('pl', 'Area', intro=True)
    assert 'pageimages' not in provider.params['prop']


def test_upload_retains_attribution_and_reuses_the_existing_minio_object():
    storage, session = ImageStorage(), Session()
    publisher = WikipediaImagePublisher(WikipediaResearchConfig(), user_agent='Offline test',
        storage_factory=lambda: storage, session=session)
    first = publisher.publish(document())
    second = publisher.publish(document())
    assert first == second and session.downloads == 1 and len(storage.objects) == 1
    assert first['author'] == 'Test author' and first['license'] == 'CC BY-SA 4.0'
    assert first['image_url'].startswith('http://localhost:9000/poi-images/area-images/')
    assert next(iter(storage.objects.values()))[1] == dict(content_type='image/jpeg', overwrite=False)


def test_failed_or_oversized_image_keeps_text_and_reports_a_fallback():
    publisher = WikipediaImagePublisher(WikipediaResearchConfig(image_max_bytes=2),
        user_agent='Offline test', storage_factory=ImageStorage, session=Session(b'too large'))
    with pytest.raises(ValueError, match='download limit'):
        publisher.publish(document())
    prepared = PreparedWikimediaIngestion(IngestionRun('wikimedia'), [document()], 0)
    class BrokenPublisher:
        def publish(self, row):
            raise TimeoutError('Image service unavailable')
    worker = WikimediaIngestionWorker(None, None, None, None, image_publisher=BrokenPublisher())
    worker.publish_images(prepared)
    assert prepared.report.image_events[0]['status'] == 'error'
    assert prepared.documents[0]['source_id'] == 'source'
    item = Narration('id', 'fact', 'area', Lane.AREA, 'Text')
    mapper = OutputMapper()
    # Use a UUID only at the transport boundary.
    import uuid
    item = replace(item, narration_id=uuid.uuid4().hex)
    message = mapper.delivery(NarrationDelivery(item, location=LocationContext(Position(51,17))))[0]
    assert message['data'][0]['photos'] == [mapper.config.mock_image_url]


def test_area_photo_survives_restart_and_is_inherited_by_poi_and_transport(tmp_path):
    async def run():
        manager = make_manager(tmp_path / 'knowledge.json')
        area, place_id = await seed(manager)
        repo = manager.storage.research_writer()
        source = repo.upsert_source(url='https://example.org/image', title='Area', provider='wikimedia', evidence_text='Area text')
        image = dict(image_url='http://localhost:9000/poi-images/area-photo', author='Test author')
        repo.save_area_image(source, area, image)
        district = repo.upsert_area(kind='district', name='District', parent_id=area)
        assert repo.get_area_image(district) == image
        reopened = JsonKnowledgeRepository(tmp_path / 'knowledge.json')
        assert reopened.get_area_image(district) == image
        place = await manager.storage.get_place(place_id)
        assert place.image_url == image['image_url']
        mapper = OutputMapper()
        assert mapper.pois((place,))['data'][0]['photos'] == [image['image_url']]
        import uuid
        poi = Narration(uuid.uuid4().hex, 'fact', place_id, Lane.POI, 'POI text')
        area_item = Narration(uuid.uuid4().hex, 'fact', district, Lane.AREA, 'Area text')
        assert mapper.delivery(NarrationDelivery(poi, place))[0]['data'][0]['photos'] == [image['image_url']]
        delivery = NarrationDelivery(area_item, location=LocationContext(Position(51,17)),
                                     image_url=await manager.storage.get_area_image_url(district))
        assert mapper.delivery(delivery)[0]['data'][0]['photos'] == [image['image_url']]
        session = await manager.start_session(Preferences('history'))
        await manager.update_position(session.session_id, Position(51,17))
        await manager.wait_for_preparation(session.session_id)
        reserved = await manager.reserve_next_narration(session.session_id, timeout_s=1)
        assert reserved.image_url == image['image_url']
        assert mapper.delivery(reserved)[0]['data'][0]['photos'] == [image['image_url']]
        await manager.confirm_delivery(session.session_id, reserved.narration.narration_id)
        await manager.close()
    asyncio.run(run())


def test_early_excerpts_and_fact_extraction_do_not_wait_for_image_upload():
    async def run():
        release = threading.Event()
        image_started, extraction_started = threading.Event(), threading.Event()
        early = []
        report = IngestionRun('wikimedia')
        class Worker:
            def prepare_sources(self, location):
                return PreparedWikimediaIngestion(report, [], 0)
            def publish_images(self, prepared):
                assert early
                image_started.set()
                assert release.wait(2)
            def extract_facts(self, prepared):
                assert early
                extraction_started.set()
                return prepared.report
        async def source_ready(result):
            early.append(result)
        task = asyncio.create_task(run_worker(Worker, ResearchRequest(LocationContext(Position(51,17))),
                                             source_ready, wikipedia=True))
        try:
            for _ in range(100):
                if image_started.is_set() and extraction_started.is_set():
                    break
                await asyncio.sleep(.005)
            assert early and image_started.is_set() and extraction_started.is_set()
            assert not task.done()
        finally:
            release.set()
        result = await task
        assert result.worker == 'wikimedia'
    asyncio.run(run())
