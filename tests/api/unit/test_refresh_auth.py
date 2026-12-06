from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from src.middleware import auth


@pytest.mark.parametrize('runtime', ['ENVIRONMENT', 'VERCEL_ENV', 'VERCEL'])
@pytest.mark.parametrize('configured,presented,status', [
    ('secure-test-key', 'dev-api-key', 401),
    ('secure-test-key', '', 401),
    ('secure-test-key', 'secure-test-key', 200),
    ('dev-api-key', 'dev-api-key', 503),
    ('', 'dev-api-key', 503),
    (None, 'dev-api-key', 503),
])
def test_production_auth_fails_closed(monkeypatch, runtime, configured, presented, status):
    for key in ('VERCEL', 'VERCEL_ENV', 'ENVIRONMENT', 'API_KEY'):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(runtime, '1' if runtime == 'VERCEL' else 'production')
    if configured is not None:
        monkeypatch.setenv('API_KEY', configured)
    # Even a local dotenv default cannot open production.
    monkeypatch.setattr(auth, 'get_settings', lambda: SimpleNamespace(api=SimpleNamespace(api_key='dev-api-key')))
    app = FastAPI()
    called = Mock()
    @app.post('/mutate', dependencies=[Depends(auth.require_api_key)])
    def mutate():
        called()
        return {}
    response = TestClient(app).post('/mutate', headers={'x-api-key': presented})
    assert response.status_code == status
    assert called.call_count == (status == 200)
