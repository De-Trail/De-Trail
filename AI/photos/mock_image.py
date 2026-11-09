"""Publish one existing mock photograph at service startup, never per narration."""
from pathlib import Path

MOCK_IMAGE_PATH = Path(__file__).parent / 'assets' / 'mock_images' / 'viewpoint_mock.jpg'
MOCK_IMAGE_OBJECT = 'viewpoint_mock.jpg'
DEFAULT_MOCK_IMAGE_URL = 'http://localhost:9000/poi-images/viewpoint_mock.jpg'


def prepare_mock_image_url(configured_url=DEFAULT_MOCK_IMAGE_URL, *, storage_factory=None):
    # An explicitly configured external image URL remains supported.
    if configured_url != DEFAULT_MOCK_IMAGE_URL:
        return configured_url
    if storage_factory is None:
        from integrations.storage.minio.minio_image_storage import MinioImageStorage
        storage_factory = MinioImageStorage
    storage = storage_factory()
    result = storage.upload_bytes(MOCK_IMAGE_OBJECT, MOCK_IMAGE_PATH.read_bytes(),
                                  content_type='image/jpeg', overwrite=False)
    return result['image_url']
