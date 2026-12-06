"""Ingestion route — triggers a source fetch + dedupe + persist cycle."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from src.config import get_settings
from src.events.bus import get_event_bus
from src.middleware.auth import require_api_key
from src.repositories.article_repo import ArticleRepository
from src.repositories.database import DatabaseSession
from src.services.ingestion import IngestionService, build_source_adapters

router = APIRouter(tags=["ingestion"])


@router.post("/ingest", dependencies=[Depends(require_api_key)])
def ingest(
    session: Session = Depends(DatabaseSession),
    limit: int = Query(default=25, ge=1, le=50),
    source_index: int = Query(default=0, ge=0),
) -> dict:
    repo = ArticleRepository(session)
    sources = build_source_adapters(get_settings(), bounded=True)
    if not sources:
        raise HTTPException(status_code=503, detail="No real sources configured")
    if source_index >= len(sources):
        raise HTTPException(status_code=422, detail="source_index is out of range")
    service = IngestionService(repo=repo, sources=[sources[source_index]])
    result = service.run(limit=limit)
    if result.source_failures or result.failed:
        raise HTTPException(status_code=502, detail="Ingestion failed; see source/persistence logs")

    if result.accepted > 0:
        get_event_bus().publish("ingestion.complete", {
            "accepted": result.accepted,
            "deduplicated": result.deduplicated,
            "total_articles": repo.count(),
        })

    return {
        "has_more": result.has_more,
        "next_source": source_index + 1 if source_index + 1 < len(sources) else None,
        "fetched": result.fetched,
        "accepted": result.accepted,
        "deduplicated": result.deduplicated,
        "failed": result.failed,
        "total_articles": repo.count(),
    }
