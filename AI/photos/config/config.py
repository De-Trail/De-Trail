"""Fallback image settings shared by startup and delivery configuration."""
from pathlib import Path

MOCK_IMAGE_PATH = Path(__file__).resolve().parents[1] / 'assets/mock_images/viewpoint_mock.jpg'
MOCK_IMAGE_OBJECT = 'viewpoint_mock.jpg'
DEFAULT_MOCK_IMAGE_URL = 'http://localhost:9000/poi-images/viewpoint_mock.jpg'
