"""Use the checked-in JPEG and retain a device-accessible URL in the wire data."""
from photos.mock_image import (
    prepare_mock_image_url, DEFAULT_MOCK_IMAGE_URL, MOCK_IMAGE_PATH, MOCK_IMAGE_OBJECT,
)
from app_config import AppConfig
from workers.redis_narration.config import IntegrationConfig


def test_default_mock_is_existing_viewpoint_jpeg_and_uploads_idempotently():
    calls=[]
    class Storage:
        def upload_bytes(self,name,data,**kwargs):
            calls.append((name,data,kwargs))
            return {'image_url':DEFAULT_MOCK_IMAGE_URL}
    assert prepare_mock_image_url(storage_factory=Storage)==DEFAULT_MOCK_IMAGE_URL
    name,data,options=calls[0]
    assert name==MOCK_IMAGE_OBJECT=='viewpoint_mock.jpg'
    assert data==MOCK_IMAGE_PATH.read_bytes()
    assert data.startswith(b'\xff\xd8')
    assert options==dict(content_type='image/jpeg',overwrite=False)
    assert AppConfig(_env_file=None).ai_mock_image_url==IntegrationConfig().mock_image_url==DEFAULT_MOCK_IMAGE_URL


def test_explicit_external_image_does_not_contact_minio():
    def forbidden():raise AssertionError('MinIO must not be used for a custom URL')
    url='https://example.org/image.jpg'
    assert prepare_mock_image_url(url,storage_factory=forbidden)==url
