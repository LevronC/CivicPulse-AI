from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from src.config import get_settings
from src.config.settings import GraphSettings
from src.contracts.enums import EventLifecycle
from src.repositories.graph_repo import GraphRepository
from src.services.graph.lifecycle import EventLifecycleEngine, LifecycleConfig


@pytest.fixture(autouse=True)
def isolated_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_lifecycle_default_thresholds(monkeypatch):
    monkeypatch.delenv('GRAPH_STALE_HOURS', raising=False)
    monkeypatch.delenv('GRAPH_ARCHIVE_HOURS', raising=False)
    settings = GraphSettings(_env_file=None)
    assert (settings.stale_hours, settings.archive_hours) == (72, 168)
    assert (LifecycleConfig().stale_hours, LifecycleConfig().archive_hours) == (72, 168)


@pytest.mark.parametrize('stale,archive,expected', [(12, 24, ['active', 'stale', 'archived']), (72, 168, ['active', 'active', 'active'])])
def test_environment_controls_incremental_decay(monkeypatch, stale, archive, expected):
    monkeypatch.setenv('GRAPH_STALE_HOURS', str(stale))
    monkeypatch.setenv('GRAPH_ARCHIVE_HOURS', str(archive))
    now = datetime.now(timezone.utc)
    events = [SimpleNamespace(id=str(i), last_article_at=now-timedelta(hours=hours), lifecycle=EventLifecycle.ACTIVE) for i, hours in enumerate([6, 13, 25])]
    repo = MagicMock()
    repo.list_all_active.return_value = events
    EventLifecycleEngine(MagicMock(), repo, MagicMock()).apply_decay()
    assert [event.lifecycle.value for event in events] == expected
    assert repo.upsert_event.call_count == expected.count('stale') + expected.count('archived')


def test_bulk_decay_uses_same_environment_thresholds(monkeypatch):
    monkeypatch.setenv('GRAPH_STALE_HOURS', '12')
    monkeypatch.setenv('GRAPH_ARCHIVE_HOURS', '24')
    from src.repositories import graph_repo
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    class Clock:
        @staticmethod
        def now(tz): return now
    monkeypatch.setattr(graph_repo, 'datetime', Clock)
    session = MagicMock()
    GraphRepository(session).decay_events()
    parameters = session.execute.call_args.args[0].compile().params.values()
    cutoffs = {v for v in parameters if isinstance(v, datetime)}
    assert cutoffs == {now-timedelta(hours=12), now-timedelta(hours=24)}


def test_explicit_lifecycle_config_still_overrides_settings(monkeypatch):
    monkeypatch.setenv('GRAPH_STALE_HOURS', '12')
    monkeypatch.setenv('GRAPH_ARCHIVE_HOURS', '24')
    config = LifecycleConfig(stale_hours=72, archive_hours=168)
    engine = EventLifecycleEngine(MagicMock(), MagicMock(), MagicMock(), config=config)
    assert engine._config is config


@pytest.mark.parametrize('stale,archive', [(0, 168), (-1, 168), (72, 0), (72, -1), (72, 72), (168, 72)])
def test_invalid_lifecycle_thresholds_are_rejected(stale, archive):
    with pytest.raises(ValidationError):
        GraphSettings(_env_file=None, stale_hours=stale, archive_hours=archive)
