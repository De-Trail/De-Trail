"""Publish one existing mock photograph at service startup, never per narration."""
from photos.config import MOCK_IMAGE_PATH, MOCK_IMAGE_OBJECT, DEFAULT_MOCK_IMAGE_URL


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
