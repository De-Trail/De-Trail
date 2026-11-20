"""Bounded Wikimedia downloads and reusable MinIO objects for area images."""
import hashlib
import html
import re
from urllib.parse import urlsplit

import requests

from narration.research.wikipedia.config import WikipediaResearchConfig


def _plain(value):
    return html.unescape(re.sub(r'<[^>]*>', '', str(value or ''))).strip()


class WikipediaImagePublisher:
    def __init__(self, config: WikipediaResearchConfig, *, user_agent: str,
                 storage_factory=None, session=None):
        self.config = config
        self.user_agent = user_agent
        self.session = session or requests.Session()
        self._owns_session = session is None
        self._storage_factory = storage_factory
        self._storage = None

    def _image_storage(self):
        if self._storage is None:
            if self._storage_factory is None:
                from integrations.storage.minio.minio_image_storage import MinioImageStorage
                self._storage = MinioImageStorage(timeout_s=self.config.image_timeout_s)
            else:
                self._storage = self._storage_factory()
        return self._storage

    def _metadata(self, filename):
        with self.session.get('https://commons.wikimedia.org/w/api.php', params={
            'action': 'query', 'titles': 'File:' + filename, 'prop': 'imageinfo',
            'iiprop': 'url|extmetadata', 'iiextmetadatafilter': 'Artist|LicenseShortName|LicenseUrl|Attribution|Credit',
            'format': 'json', 'formatversion': 2,
        }, headers={'User-Agent': self.user_agent}, timeout=self.config.image_timeout_s) as response:
            response.raise_for_status()
            data = response.json()
        rows = [info for page in data.get('query', {}).get('pages', [])
                for info in page.get('imageinfo', [])]
        if not rows:
            raise ValueError('Wikimedia image metadata unavailable')
        info = rows[0]
        fields = info.get('extmetadata') or {}
        def value(key):
            return _plain((fields.get(key) or {}).get('value'))
        return dict(file_page_url=info.get('descriptionurl', ''),
                    author=value('Artist'), license=value('LicenseShortName'),
                    license_url=value('LicenseUrl'), attribution=value('Attribution'), credit=value('Credit'))

    def publish(self, document):
        url, filename = document['image_url'], document['image_name']
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.hostname not in {'upload.wikimedia.org', 'thumb.wikimedia.org'}:
            raise ValueError('Expected a Wikimedia HTTPS image URL')
        identity = f'{filename}|{self.config.image_width_px}'
        key = 'area-images/' + hashlib.sha256(identity.encode()).hexdigest()
        storage = self._image_storage()
        metadata = self._metadata(filename)
        if storage.object_exists(key):
            return dict(image_url=storage.build_public_url(key), image_key=key,
                        original_url=url, source_page_url=document['url'], **metadata)
        with self.session.get(url, headers={'User-Agent': self.user_agent}, stream=True,
                              allow_redirects=False, timeout=self.config.image_timeout_s) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError('Unexpected image download status')
            mime = response.headers.get('Content-Type', '').split(';')[0].strip().lower()
            if mime not in {'image/jpeg', 'image/png', 'image/webp', 'image/gif'}:
                raise ValueError('Unsupported image content type')
            if int(response.headers.get('Content-Length') or 0) > self.config.image_max_bytes:
                raise ValueError('Image exceeds download limit')
            chunks, size = [], 0
            for chunk in response.iter_content(chunk_size=65536):
                size += len(chunk)
                if size > self.config.image_max_bytes:
                    raise ValueError('Image exceeds download limit')
                chunks.append(chunk)
            content = b''.join(chunks)
        if not content:
            raise ValueError('Empty image response')
        result = storage.upload_bytes(key, content, content_type=mime, overwrite=False)
        return dict(image_url=result['image_url'], image_key=key,
                    original_url=url, source_page_url=document['url'], **metadata)

    def close(self):
        if self._owns_session:
            self.session.close()
        close = getattr(self._storage, 'close', None)
        if close:
            close()
