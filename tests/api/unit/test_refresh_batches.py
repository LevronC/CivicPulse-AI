from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from src.contracts.articles import ArticleCreate
from src.contracts.graph import ProcessResult
from src.middleware.auth import require_api_key
from src.repositories.database import DatabaseSession
from src.routes import ingest, enrich, events
from src.services.ingestion.ingest_service import IngestionService
from src.services.ingestion.registry import build_source_adapters
from src.config.settings import Settings, SourceSettings
from src.services.graph.graph_service import EventGraphService
from src.services.graph.lifecycle import EventLifecycleEngine, LifecycleConfig
from src.contracts.enums import EventLifecycle


def test_ingest_batches_progress_past_duplicate_prefix():
    stored = set()
    repo = MagicMock()
    def insert(aid, data):
        if aid in stored: return False
        stored.add(aid)
        return True
    repo.insert_article.side_effect = insert
    repo.exists.side_effect = lambda aid: aid in stored
    source = MagicMock()
    source.fetch.return_value = [ArticleCreate(source='rss', url=f'https://example.com/{i}', title=f'News {i}', body='Article body', published_at=datetime.now(timezone.utc)) for i in range(5)]
    service = IngestionService(repo, [source])
    batches = [service.run(limit=2) for _ in range(3)]
    assert [x.accepted for x in batches] == [2, 2, 1]
    assert [x.has_more for x in batches] == [True, True, False]
    assert len(stored) == 5


def test_newsapi_missing_key_is_skipped_with_log(caplog):
    settings = Settings(sources=SourceSettings(enabled_providers=['rss', 'newsapi', 'gdelt'], rss_feeds=['https://example.com/rss'], newsapi_api_key=None))
    assert [s.source_name for s in build_source_adapters(settings)] == ['rss', 'gdelt']
    assert 'NEWSAPI_API_KEY' in caplog.text


def test_production_does_not_fall_back_to_fake_data(monkeypatch):
    monkeypatch.setenv('VERCEL', '1')
    settings = Settings(sources=SourceSettings(enabled_providers=[], _env_file=None))
    assert build_source_adapters(settings) == []
    settings.sources.enabled_providers = ['mock']
    with pytest.raises(ValueError, match='Mock sources'):
        build_source_adapters(settings)


def client(router):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[require_api_key] = lambda: None
    app.dependency_overrides[DatabaseSession] = lambda: MagicMock()
    return TestClient(app)


@pytest.mark.parametrize('router,path', [(ingest.router, '/ingest'), (enrich.router, '/enrich'), (events.router, '/events/rebuild')])
@pytest.mark.parametrize('limit', [0, -1, 51])
def test_routes_validate_batch_limit(router, path, limit):
    assert client(router).post(f'{path}?limit={limit}').status_code == 422


def test_enrich_passes_limit_and_reports_remaining(monkeypatch):
    repo = MagicMock()
    repo.enriched_count.return_value = 3
    repo.get_unenriched_ids.return_value = ['next']
    monkeypatch.setattr(enrich, 'ArticleRepository', lambda _: repo)
    monkeypatch.setattr(enrich, 'get_model_manager', MagicMock())
    pipeline = MagicMock()
    pipeline.enrich_pending.return_value = SimpleNamespace(processed=2, succeeded=2, partial=0, failed=0)
    monkeypatch.setattr(enrich, 'EnrichmentPipeline', lambda **_: pipeline)
    result = client(enrich.router).post('/enrich?limit=2')
    assert result.status_code == 200
    assert result.json()['has_more'] is True
    pipeline.enrich_pending.assert_called_once_with(batch_size=2)


def test_rebuild_skips_unbounded_maintenance(monkeypatch):
    service = MagicMock()
    service.process_unlinked_articles.return_value = ProcessResult(articles_processed=2)
    monkeypatch.setattr(events, '_graph_service', lambda _: service)
    graph = MagicMock()
    graph.get_unlinked_article_ids.return_value = []
    monkeypatch.setattr(events, 'GraphRepository', lambda _: graph)
    result = client(events.router).post('/events/rebuild?limit=2')
    assert result.status_code == 200
    assert result.json()['has_more'] is False
    service.process_unlinked_articles.assert_called_once_with(limit=2, maintenance=False)
    service.reconcile_projection.assert_not_called()
    graph.decay_events.assert_called_once()


def test_graph_batch_loads_only_selected_articles():
    articles, events_repo, graph, lifecycle = [MagicMock() for _ in range(4)]
    graph.get_unlinked_article_ids.return_value = ['a']
    articles.get_all_enriched.return_value = [SimpleNamespace(id='a')]
    lifecycle.process_article.return_value = []
    service = EventGraphService(articles, events_repo, graph, lifecycle=lifecycle)
    result = service.process_unlinked_articles(limit=1, maintenance=False)
    assert result.articles_processed == 1
    articles.get_all_enriched.assert_called_once_with(article_ids=['a'])
    lifecycle.apply_decay.assert_not_called()


@pytest.mark.parametrize('hours,expected', [(6, 'active'), (71, 'active'), (73, 'stale'), (169, 'archived')])
def test_lifecycle_survives_refresh_interval(hours, expected):
    repo = MagicMock()
    event = SimpleNamespace(id='e', last_article_at=datetime.now(timezone.utc)-timedelta(hours=hours), lifecycle=EventLifecycle.ACTIVE)
    repo.list_all_active.return_value = [event]
    EventLifecycleEngine(MagicMock(), repo, MagicMock()).apply_decay()
    assert event.lifecycle.value == expected


def test_failed_source_returns_visible_error(monkeypatch):
    source = MagicMock()
    source.fetch.side_effect = RuntimeError('source unavailable')
    monkeypatch.setattr(ingest, 'build_source_adapters', lambda *a, **kw: [source])
    assert client(ingest.router).post('/ingest?limit=2').status_code == 502


def test_rss_propagates_total_failure():
    from src.services.ingestion.adapters.rss import RssSourceAdapter
    http = MagicMock()
    http.get_text.side_effect = TimeoutError()
    with pytest.raises(RuntimeError, match='All RSS feeds failed'):
        RssSourceAdapter(feed_urls=['https://example.com/rss'], http_client=http, rate_limiter=MagicMock()).fetch()


def test_rss_feeds_are_independent_batches():
    settings = Settings(sources=SourceSettings(enabled_providers=['rss'], rss_feeds=['https://a.example/rss', 'https://b.example/rss']))
    assert len(build_source_adapters(settings, bounded=True)) == 2


def test_legacy_rebuild_rejected(monkeypatch):
    monkeypatch.setattr(events, 'get_settings', lambda: SimpleNamespace(graph=SimpleNamespace(graph_mode=False)))
    assert client(events.router).post('/events/rebuild').status_code == 409


def test_bulk_decay_matches_lifecycle_thresholds():
    from sqlalchemy.dialects import postgresql
    from src.repositories.graph_repo import GraphRepository
    session = MagicMock()
    GraphRepository(session).decay_events()
    statement = session.execute.call_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect(), compile_kwargs={'literal_binds': True}))
    assert "'active', 'stale'" in sql
    assert "'archived'" in sql and "ELSE 'stale'" in sql
    dates = [v for v in statement.compile().params.values() if isinstance(v, datetime)]
    assert abs((max(dates) - min(dates)).total_seconds() / 3600 - (168 - 72)) < 0.001


def test_vercel_refresh_defaults_are_keyless_and_bounded():
    import json
    from pathlib import Path
    config = json.loads((Path(__file__).resolve().parents[3] / 'apps/api/vercel.json').read_text())
    assert json.loads(config['env']['SOURCE_PROVIDERS']) == ['rss']
    assert json.loads(config['env']['RSS_FEEDS'])
    assert config['env']['EMBEDDING_MODEL'] == 'heuristic'
    assert config['functions']['api/index.py']['maxDuration'] == 60


def test_republished_url_with_changed_title_is_still_idempotent():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from src.repositories.db_models import ArticleRow
    from src.repositories.article_repo import ArticleRepository
    engine = create_engine('sqlite:///:memory:')
    ArticleRow.__table__.create(engine)
    data = dict(source='rss', url='https://example.com/story', title='Original headline', body='News', published_at=datetime.now(timezone.utc))
    with Session(engine) as session:
        repo = ArticleRepository(session)
        assert repo.insert_article('original-id', data)
        assert not repo.insert_article('new-id', dict(data, title='Updated headline'))
        assert repo.count() == 1
    engine.dispose()
