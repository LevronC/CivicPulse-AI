# CivicPulse AI

CivicPulse turns news articles into a ranked event feed with heuristic NLP, an incremental event graph, and a Next.js dashboard.

[![CI](https://github.com/LevronC/CivicPulse-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/LevronC/CivicPulse-AI/actions/workflows/ci.yml) · [Live demo](https://web-levroncs-projects.vercel.app) · [API health](https://civicpulse-api.vercel.app/health)

<!-- TODO: docs/screenshots/dashboard.png -->

## How it works

```text
RSS / GDELT / NewsAPI (requires a key)
        │
        ▼
   Ingest + URL/title dedupe ──► PostgreSQL articles
        │
        ▼
   NLP enrichment ────────────► summary · topic · sentiment · entities · embeddings
        │
        ▼
   Incremental event graph ───► create · attach · merge · split · decay
        │                            │
        ▼                            ▼
   SQL event records           entity links + related_to edges
        │                            │
        └────────► /events + /intelligence/* ──► Dashboard
                                                   │
                                            polls events every 60s
```

The refresh workflow calls ingestion, enrichment, and graph rebuilding in sequence. Each ingestion call selects one configured source (one feed for RSS); enrichment and rebuilding process bounded article batches. Already ingested, enriched, or linked articles are skipped on subsequent calls. See [ingestion](apps/api/src/services/ingestion/ingest_service.py), [enrichment](apps/api/src/services/enrichment/pipeline.py), and [graph processing](apps/api/src/services/graph/graph_service.py).

## NLP backends

Topic classification, sentiment, entities, and summarization use keyword/heuristic backends by default behind a pluggable `ModelBackend` interface. Summarization truncates text; these defaults are not trained language-model inference. The registry lazily loads and caches backends. See [manager.py](apps/api/src/services/enrichment/models/manager.py) and [heuristic.py](apps/api/src/services/enrichment/models/heuristic.py).

Embeddings use sentence-transformers `all-MiniLM-L6-v2` when selected and installed, with model files available locally or downloadable. Otherwise, the manager uses heuristic embeddings when the package is absent or `EMBEDDING_MODEL=heuristic`. See [transformers.py](apps/api/src/services/enrichment/models/transformers.py).

The **production configuration in this repository selects heuristic embeddings** in [vercel.json](apps/api/vercel.json); topic, sentiment, entities, and summaries also default to heuristics. Its [requirements-vercel.txt](apps/api/requirements-vercel.txt) excludes sentence-transformers. [requirements-dev.txt](apps/api/requirements-dev.txt) adds sentence-transformers to [requirements.txt](apps/api/requirements.txt) for local development and CI. Optional OpenAI registration requires explicitly setting `NLP_BACKEND=openai`, installing its SDK, and configuring credentials plus a compatible embedding model; it is not the default production path. Repository configuration does not prove which revision or environment overrides are currently deployed.

## Intelligence layer

- **Global pulse:** ranking combines velocity, recency, source diversity, entity centrality, impact, and sentiment. [Ranking](apps/api/src/services/graph/ranking.py), [centrality](apps/api/src/services/graph/centrality.py).
- **Breaking stories:** rules score recent events using velocity, snapshot article growth, recency, centrality, and sentiment. These are heuristic signals, not verified breaking-news alerts. [Ranking](apps/api/src/services/graph/ranking.py).
- **Entity explorer and narrative map:** entity/event relationships and stored `related_to` edges expose connections between events. [Graph service](apps/api/src/services/graph/graph_service.py).
- **Similarity edges:** lifecycle attachments can create related-event edges; a separate authenticated `/intelligence/strengthen-edges` endpoint recalculates pairwise similarity edges. The scheduled bounded rebuild does not run that full-graph computation. [Lifecycle](apps/api/src/services/graph/lifecycle.py), [similarity edges](apps/api/src/services/graph/similarity_edges.py), [routes](apps/api/src/routes/intelligence.py).

## Tech stack

| Layer | Implementation |
|---|---|
| API | FastAPI, Pydantic, SQLAlchemy ([dependencies](apps/api/requirements-vercel.txt)) |
| Data | PostgreSQL; Neon/Vercel connection URL support ([URL normalization](apps/api/src/config/database_url.py), [sessions](apps/api/src/repositories/database.py)) |
| NLP | Heuristic defaults; optional sentence-transformers ([model manager](apps/api/src/services/enrichment/models/manager.py)) |
| Web | Next.js 14, React, TypeScript, Tailwind CSS ([package.json](apps/web/package.json)) |
| Refresh | GitHub Actions calling synchronous batch endpoints ([workflow](.github/workflows/refresh-data.yml)) |
| Deployment | Vercel ASGI API entry point and Next.js proxy ([entry point](apps/api/api/index.py), [proxy](apps/web/app/api/[...path]/route.ts)) |
| Checks | pytest, web regression tests, ESLint, Next.js build ([CI](.github/workflows/ci.yml)) |

Redis and MinIO are not required by the scheduled refresh path. Redis is referenced by the optional Celery backend in [celery_app.py](apps/api/src/workers/celery_app.py); Docker infrastructure is defined separately in [docker-compose.yml](docker-compose.yml).

## Engineering highlights

- Deterministic URL/title IDs and PostgreSQL conflict handling make duplicate ingestion safe to repeat. [Dedupe](apps/api/src/services/ingestion/dedupe.py), [article repository](apps/api/src/repositories/article_repo.py).
- Source adapters isolate RSS, GDELT, and NewsAPI normalization; a missing NewsAPI key logs a skip. [Registry](apps/api/src/services/ingestion/registry.py), [adapters](apps/api/src/services/ingestion/adapters).
- Enrichment isolates stage failures and reports success/partial/failure counts with stage metadata. [Pipeline](apps/api/src/services/enrichment/pipeline.py).
- Lazy backend registration separates inference implementations from enrichment stages. [Model manager](apps/api/src/services/enrichment/models/manager.py).
- Incremental graph mutations maintain event records, entity links, and evolution snapshots. [Lifecycle](apps/api/src/services/graph/lifecycle.py), [graph repository](apps/api/src/repositories/graph_repo.py).
- Production mutations fail closed for absent, blank, or default API keys; the web proxy forwards only caller-supplied keys. [Auth](apps/api/src/middleware/auth.py), [proxy](apps/web/app/api/[...path]/route.ts).
- Scheduled refresh drains bounded batches, checks errors, and prints the final event total. [Refresh script](scripts/refresh-data.sh), [workflow](.github/workflows/refresh-data.yml).
- Dashboard polling handles empty results, request timeouts, and late responses from previous filters; timestamps come from loaded events. [Event hook](apps/web/features/events/hooks/use-events.ts), [client](apps/web/lib/api-client.ts), [feed status](apps/web/features/events/components/feed-status.tsx).

## Local development

The CI configuration uses Python 3.11 and Node.js 20. From the repository root:

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r apps/api/requirements-dev.txt
npm --prefix apps/web install

docker compose up -d postgres
# Run the API with database schema initialization enabled.
cd apps/api
AUTO_INIT_SCHEMA=true uvicorn main:app --reload
```

In another terminal, run `npm --prefix apps/web run dev`. The default local API URL is `http://localhost:8000`; API docs are at `/docs`. Configure sources in `.env` using JSON arrays for `SOURCE_PROVIDERS` and `RSS_FEEDS`. The example file selects RSS. Use `EMBEDDING_MODEL=heuristic` to avoid downloading a local embedding model.

Local pipeline calls (repeat while `has_more` is true; advance ingestion to `next_source` when supplied):

```bash
curl --fail -X POST 'http://localhost:8000/ingest?limit=25&source_index=0' -H 'x-api-key: dev-api-key'
curl --fail -X POST 'http://localhost:8000/enrich?limit=5' -H 'x-api-key: dev-api-key'
curl --fail -X POST 'http://localhost:8000/events/rebuild?limit=5' -H 'x-api-key: dev-api-key'
```

`dev-api-key` is for local development only. Production rejects it.

## Production refresh setup

The repository provides Vercel configuration for the API in `apps/api` and the web app in `apps/web`. The API configuration selects RSS with a BBC World feed, heuristic embeddings, and a 60-second function maximum. Set a fresh, non-default `API_KEY` and a PostgreSQL/Neon `DATABASE_URL` in the API project's environment. Keep `GRAPH_MODE=true`. Set the web project's `API_URL=https://civicpulse-api.vercel.app`; leave `NEXT_PUBLIC_API_URL` unset to use the same-origin proxy. Never put the mutation key in a public browser variable.

To activate [refresh-data.yml](.github/workflows/refresh-data.yml), deploy the matching API changes, then make the workflow available on the repository's default branch and configure these GitHub Actions secrets:

| Secret | Value |
|---|---|
| `CIVICPULSE_API_URL` | `https://civicpulse-api.vercel.app` |
| `CIVICPULSE_API_KEY` | The same non-default key configured on the API |

The schedule is `0 */6 * * *` (every six hours, UTC), with manual `workflow_dispatch`. The script uses `curl --fail`, connection/request timeouts, bounded loops, and fails if the final feed is empty. Local commits alone do not activate this workflow. Run a manual dispatch after deployment and inspect its final `/events` total.

## Known limitations

- The web app remains on Next.js 14.2.35 to keep the upgrade within the 14.2 line. This does **not** resolve all known security advisories: some remaining Next.js fixes are only published on newer major releases. Scoped same-major dependency overrides patch PostCSS and the high-severity Glob CLI issue; run `npm audit` to inspect the remaining findings. [Dependency pins and overrides](apps/web/package.json), [Next.js advisory](https://github.com/vercel/next.js/security/advisories/GHSA-2464-fhr4-w9xw).

- Production defaults use heuristic NLP and heuristic embeddings, so classification and clustering quality are limited. No accuracy or latency benchmark is claimed.
- The configured pipeline cadence is six hours; browser polling every 60 seconds does not ingest new articles. Intelligence panels currently load on mount. Scheduled runs and upstream sources can fail or be delayed.
- SSE is still available in the API, but its event bus is process-local and connections have finite serverless lifetimes. The dashboard uses polling instead. [Event bus](apps/api/src/events/bus.py), [stream route](apps/api/src/routes/stream.py).
- Batch limits reduce work but are not a latency guarantee. Cluster matching/merging still depends on existing graph size; pairwise edge strengthening is a separate potentially expensive operation. Production timings must be measured after deployment.
- Lifecycle defaults mark events stale after 72 hours and archive after 168 hours without new articles; stale events remain readable. This exceeds the six-hour cadence, but a prolonged source outage can eventually empty the feed. Set `GRAPH_STALE_HOURS` and `GRAPH_ARCHIVE_HOURS` to override these defaults in both incremental processing and scheduled bulk decay. Both must be positive, and the archive threshold must exceed the stale threshold; restart the API after changing them. [Lifecycle](apps/api/src/services/graph/lifecycle.py), [event queries](apps/api/src/repositories/event_repo.py).
- The geographic panel is labeled “Demo locations”: coordinates are topic-based placeholders, not extracted event locations. Source diversity counts stored provider labels, not necessarily independent publishers. [Event builder](apps/api/src/services/events/event_builder.py), [graph service](apps/api/src/services/graph/graph_service.py).
- The default background task executor and public rate limiter hold process-local state. The scheduled workflow uses synchronous endpoints instead of relying on background threads surviving a serverless response. [Executor](apps/api/src/workers/executor.py), [rate limiter](apps/api/src/middleware/rate_limiter.py).

## Verification

```bash
.venv/bin/python -m pytest tests/ -q
(cd apps/api && python -m compileall -q src)
npm --prefix apps/web test
npm --prefix apps/web run lint
npm --prefix apps/web run build
```
