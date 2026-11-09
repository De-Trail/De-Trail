"""Runtime budgets; wire/provider contracts live in messages.py."""
from dataclasses import dataclass
from photos.mock_image import DEFAULT_MOCK_IMAGE_URL
from urllib.parse import urlsplit
import math

@dataclass(frozen=True)
class IntegrationConfig:
    narration_wait_s: float = 25
    request_timeout_s: float = 40
    max_concurrent_requests: int = 8
    max_pending_requests: int = 128
    session_idle_s: float = 900
    reconnect_grace_s: float = 60
    cleanup_interval_s: float = 15
    shutdown_timeout_s: float = 10
    publish_timeout_s: float = 5
    narration_cache: str = 'narration:'
    session_meta_prefix: str = 'session:'
    default_language: str = 'pl'
    default_preferences: str = 'local history, culture and architecture'
    mock_image_url: str = DEFAULT_MOCK_IMAGE_URL
    diagnostic_events: int = 1000
    warm_encoder_on_start: bool = False

    def __post_init__(self):
        for key in ('narration_wait_s','request_timeout_s','max_concurrent_requests',
                    'max_pending_requests','session_idle_s','cleanup_interval_s',
                    'shutdown_timeout_s','publish_timeout_s','diagnostic_events','reconnect_grace_s'):
            if not math.isfinite(getattr(self,key)) or getattr(self,key) <= 0:
                raise ValueError('Integration budgets must be positive and finite')
        if self.session_idle_s <= self.reconnect_grace_s:
            raise ValueError('Session idle timeout must exceed reconnect grace')
        if self.request_timeout_s <= self.narration_wait_s:
            raise ValueError('Request deadline must exceed narration wait budget')
        if urlsplit(self.mock_image_url).scheme not in ('http','https'):
            raise ValueError('Mock image URL must be HTTP(S) and reachable by the phone')
