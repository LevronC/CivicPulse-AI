from types import SimpleNamespace
from unittest.mock import Mock

from src.services.enrichment.models import manager


def test_default_backends_work_without_optional_sdks(monkeypatch):
    monkeypatch.delenv('NLP_BACKEND', raising=False)
    from src import config
    monkeypatch.setattr(config, 'get_settings', lambda: SimpleNamespace(nlp=SimpleNamespace(embedding_model='heuristic')))
    m = manager.ModelManager()
    manager._register_defaults(m)
    for stage in ['summarization', 'topic_classification', 'sentiment', 'entity_extraction', 'embedding']:
        assert m.get(stage)('Parliament approves a new election policy.')


def test_missing_transformer_dependency_falls_back(monkeypatch):
    import importlib.util
    from src import config
    monkeypatch.delenv('NLP_BACKEND', raising=False)
    monkeypatch.setattr(config, 'get_settings', lambda: SimpleNamespace(nlp=SimpleNamespace(embedding_model='all-MiniLM-L6-v2')))
    monkeypatch.setattr(importlib.util, 'find_spec', lambda _: None)
    m = manager.ModelManager()
    manager._register_defaults(m)
    assert m.get('embedding')('News')['embedding']


def test_openai_is_explicit_opt_in(monkeypatch):
    monkeypatch.setenv('NLP_BACKEND', 'openai')
    register = Mock()
    monkeypatch.setattr(manager, '_register_openai', register)
    m = manager.ModelManager()
    manager._register_defaults(m)
    register.assert_called_once_with(m)


def test_celery_is_explicit_opt_in(monkeypatch):
    from src.workers import executor
    monkeypatch.setenv('WORKER_BACKEND', 'celery')
    monkeypatch.setattr(executor, '_executor', None)
    assert isinstance(executor.get_executor(), executor.CeleryTaskExecutor)
