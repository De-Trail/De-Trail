"""Process settings. Provider secrets are never included in diagnostics."""
from pydantic_settings import BaseSettings, SettingsConfigDict
from photos.config import DEFAULT_MOCK_IMAGE_URL
from typing import Literal
from narration.models.config import ModelsConfig
from narration.retrieval.config import RetrievalConfig
from urllib.parse import quote, urlsplit
import math
import re

class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8',
                                     case_sensitive=False, extra='ignore', hide_input_in_errors=True)
    ai_mock: bool = False
    ai_run_stream_worker: bool = True
    demo_replay: bool = False
    record_demo: bool = False
    demo_cache_radius_m: int = 200
    demo_start_exit_m: int = 150
    demo_start_return_m: int = 50
    ai_api_key: str = ''
    tavily_api_key: str = ''
    ai_base_url: str = ModelsConfig().base_url
    ai_research_model: str = ModelsConfig().research_model
    ai_narration_model: str = ModelsConfig().narration_model
    ai_storage_backend: Literal['json', 'postgres'] = 'postgres'
    ai_knowledge_path: str = 'data/knowledge.json'
    ai_database_url: str = ''
    ai_database_password: str = ''
    ai_mock_image_url: str = DEFAULT_MOCK_IMAGE_URL
    ai_narration_wait_s: float = 60
    ai_request_timeout_s: float = 75
    ai_max_concurrent_requests: int = 8
    ai_max_model_calls: int = 4
    ai_session_idle_s: float = 900
    ai_research_enabled: bool = True
    ai_discovery_radius_m: int = 1200
    ai_discovery_limit: int = 5
    ai_discovery_timeout_s: float = 30
    ai_model_timeout_s: float = 600

    # Read these through BaseSettings as well: dotenv does not modify os.environ.
    redis_url: str = 'redis://redis:6379/0'
    ai_stream_key: str = 'location:events'
    ai_pubsub_prefix: str = 'tour:'
    ai_stream_block_ms: int = 5000
    ai_stream_count: int = 10
    ai_stream_start_id: str = '$'
    redis_pref_cache: str = 'preferences:'
    ai_user_agent: str = 'De-Trail/1.0'
    ai_max_pending_requests: int = 128
    ai_publish_timeout_s: float = 5
    ai_reconnect_grace_s: float = 60
    ai_cleanup_interval_s: float = 15
    ai_shutdown_timeout_s: float = 10
    ai_encoder_model: str = ModelsConfig().encoder_model
    ai_poi_radius_m: float = RetrievalConfig().poi_radius_m
    ai_heartbeat_path: str = 'data/worker-heartbeat.json'
    ai_heartbeat_max_age_s: float = 30
    ai_warm_encoder_on_start: bool = True

    @property
    def uses_live_pipeline(self) -> bool:
        return self.record_demo or not self.ai_mock

    @property
    def resolved_database_url(self) -> str:
        if self.ai_database_url.strip():
            return self.ai_database_url
        if self.ai_database_password:
            password = quote(self.ai_database_password, safe='')
            return f'postgresql://tourguide:{password}@knowledge-db:5432/tourguide_knowledge'
        return ''

    def validate_runtime(self):
        """Fail before consuming requests; report variable names, never secret values."""
        missing = []
        if self.uses_live_pipeline:
            if not self.ai_api_key.strip(): missing.append('AI_API_KEY')
            if self.ai_research_enabled and not self.tavily_api_key.strip():
                missing.append('TAVILY_API_KEY')
            if self.ai_storage_backend == 'postgres' and not self.resolved_database_url:
                missing.append('AI_DATABASE_PASSWORD or AI_DATABASE_URL')
        if missing:
            raise ValueError('Fill required settings: ' + ', '.join(missing))
        redis_address = urlsplit(self.redis_url)
        if redis_address.scheme not in ('redis', 'rediss', 'unix'):
            raise ValueError('REDIS_URL must use redis://, rediss:// or unix://')
        if redis_address.scheme == 'unix':
            if not redis_address.path: raise ValueError('REDIS_URL needs a Unix socket path')
        elif not redis_address.hostname:
            raise ValueError('REDIS_URL needs a hostname')
        if not re.fullmatch(r'\$|[0-9]+-[0-9]+', self.ai_stream_start_id):
            raise ValueError('AI_STREAM_START_ID must be $ or a Redis stream ID such as 0-0')
        if not self.ai_heartbeat_path.strip():
            raise ValueError('AI_HEARTBEAT_PATH must not be empty')
        if self.demo_cache_radius_m <= 0 or not 0 < self.demo_start_return_m < self.demo_start_exit_m:
            raise ValueError('Demo distances must be positive and DEMO_START_RETURN_M below DEMO_START_EXIT_M')
        for name in ('ai_research_model','ai_narration_model','ai_encoder_model','ai_user_agent'):
            if not getattr(self,name).strip():
                raise ValueError(name.upper() + ' must not be empty')
        if self.uses_live_pipeline and (urlsplit(self.ai_base_url).scheme != 'https' or not urlsplit(self.ai_base_url).hostname):
            raise ValueError('AI_BASE_URL must be an absolute HTTPS URL')
        if self.uses_live_pipeline and self.ai_storage_backend == 'postgres':
            if urlsplit(self.resolved_database_url).scheme not in ('postgresql', 'postgres'):
                raise ValueError('AI_DATABASE_URL must be a PostgreSQL DSN, without +asyncpg')
            address = urlsplit(self.resolved_database_url)
            if not address.hostname or not address.path.strip('/'):
                raise ValueError('AI_DATABASE_URL needs a hostname and database name')
        positive = ('ai_stream_block_ms','ai_stream_count','ai_max_model_calls',
                    'ai_model_timeout_s','ai_discovery_timeout_s','ai_heartbeat_max_age_s',
                    'ai_poi_radius_m','ai_discovery_radius_m','ai_discovery_limit')
        for name in positive:
            value = getattr(self,name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(name.upper() + ' must be positive and finite')
        if self.ai_heartbeat_max_age_s <= self.ai_stream_block_ms/1000:
            raise ValueError('AI_HEARTBEAT_MAX_AGE_S must exceed AI_STREAM_BLOCK_MS / 1000')
        # Reuse stage validation without opening models, databases, or networks.
        from narration.discovery.config import DiscoveryConfig
        DiscoveryConfig(radius_m=self.ai_discovery_radius_m,limit=self.ai_discovery_limit,
                        timeout_s=self.ai_discovery_timeout_s)
        from workers.redis_narration.config import IntegrationConfig
        IntegrationConfig(narration_wait_s=self.ai_narration_wait_s,
            request_timeout_s=self.ai_request_timeout_s,
            max_concurrent_requests=self.ai_max_concurrent_requests,
            max_pending_requests=self.ai_max_pending_requests,
            session_idle_s=self.ai_session_idle_s, reconnect_grace_s=self.ai_reconnect_grace_s,
            cleanup_interval_s=self.ai_cleanup_interval_s, shutdown_timeout_s=self.ai_shutdown_timeout_s,
            publish_timeout_s=self.ai_publish_timeout_s, mock_image_url=self.ai_mock_image_url)

    def public_summary(self):
        return dict(mode='live' if self.uses_live_pipeline else 'mock', storage=self.ai_storage_backend,
                    record_demo=self.record_demo, demo_replay=self.demo_replay and not self.record_demo,
                    research_enabled=self.ai_research_enabled,
                    request_timeout_s=self.ai_request_timeout_s,
                    model_timeout_s=self.ai_model_timeout_s,
                    max_model_calls=self.ai_max_model_calls,
                    api_key_configured=bool(self.ai_api_key.strip()),
                    web_key_configured=bool(self.tavily_api_key.strip()))
