"""Active package boundaries and frozen migration integrity, without provider calls."""
import ast
import hashlib
import importlib
import inspect
from pathlib import Path

import pytest

from narration.config import NarrationConfig
from narration.domain import Lane, Position

AI_ROOT = Path(__file__).resolve().parents[2]


def test_active_code_does_not_import_prototype_or_old_packages():
    for folder in ('narration', 'workers', 'photos', 'integrations'):
        for path in (AI_ROOT / folder).rglob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                modules = ([node.module or ''] if isinstance(node, ast.ImportFrom)
                           else [alias.name for alias in node.names] if isinstance(node, ast.Import) else [])
                assert all('_reference' not in module for module in modules), path
                assert all(not module.startswith(('narration.ingestion', 'narration.playback',
                                                 'narration.schemas', 'narration.knowledge'))
                           for module in modules), path


def test_stage_contracts_import_without_provider_initialization():
    interfaces = {
        '': 'NarrationManager', 'discovery': 'DiscoveryManager', 'geocoding': 'GeocodingManager', 'research': 'ResearchManager',
        'research.wikipedia': 'WikipediaResearchManager', 'research.area': 'AreaResearchManager',
        'research.poi': 'PoiResearchManager', 'research.web': 'WebResearchManager',
        'storage': 'StorageManager', 'retrieval': 'RetrievalManager',
        'generation': 'GenerationManager', 'queueing': 'QueueManager', 'models': 'ModelManager',
        'welcome': 'WelcomeManager',
    }
    for package, name in interfaces.items():
        prefix = 'narration' + ('.' + package if package else '')
        manager = getattr(importlib.import_module(prefix + '.manager'), name)
        assert getattr(importlib.import_module(prefix), name) is manager
        assert not inspect.isabstract(manager)
        for module in ('domain', 'config', 'steps'):
            importlib.import_module(prefix + '.' + module)
        contracts = importlib.import_module(prefix + '.steps')
        assert not hasattr(contracts, 'STEPS')
        protocol_name = {
            '': 'NarrationStep', 'queueing': 'QueueStep', 'models': 'ModelsStep',
        }.get(package, name.replace('Manager', 'Step'))
        protocol = getattr(contracts, protocol_name)
        assert protocol._is_protocol
        for method, value in vars(protocol).items():
            if method.startswith('_') or not inspect.isfunction(value):
                continue
            concrete = getattr(manager, method)
            assert inspect.iscoroutinefunction(concrete) == inspect.iscoroutinefunction(value)
            assert set(inspect.signature(value).parameters) <= set(inspect.signature(concrete).parameters)


def test_migration_history_uses_frozen_original_sql():
    versions = AI_ROOT / 'narration/storage/migrations/versions'
    # Verified against the original SQL before archive removal; normalize checkout line endings.
    expected = {'0001_knowledge.sql': 'bd1499561d6a9b5235b542d84ac6eee11c6258ace12d4deac8e313ce1a422dbe', '0002_fact_contexts.sql': 'f05a392b738ece1da6ae9710dce8c808dba9fa9503ff9f129d8366508c28ea16'}
    for name, digest in expected.items():
        assert hashlib.sha256((versions / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest() == digest
    assert 'narration/storage/migrations' in (AI_ROOT / 'alembic.ini').read_text()


def test_shared_types_and_configuration_preserve_agreed_defaults():
    config = NarrationConfig()
    assert config.retrieval.poi_radius_m == 200
    assert config.storage.similarity_threshold == 0.8
    assert config.queueing.lane_priority == (Lane.POI, Lane.AREA)
    with pytest.raises(ValueError):
        Position(float('nan'), 17)
