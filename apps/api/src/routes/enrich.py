"""Enrichment route — processes unenriched articles through the NLP pipeline."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.events.bus import get_event_bus
from src.middleware.auth import require_api_key
from src.repositories.article_repo import ArticleRepository
from src.repositories.database import DatabaseSession
from src.services.enrichment import EnrichmentPipeline, get_model_manager
from src.services.enrichment.stages import (
    EmbeddingStageV2,
    EntityStageV2,
    SentimentStageV2,
    SummarizationStageV2,
    TopicStageV2,
)

router = APIRouter(tags=["enrichment"])


@router.post("/enrich", dependencies=[Depends(require_api_key)])
def enrich(
    session: Session = Depends(DatabaseSession),
    limit: int = Query(default=5, ge=1, le=25),
) -> dict:
    repo = ArticleRepository(session)
    manager = get_model_manager()
    stages = [
        SummarizationStageV2(manager),
        TopicStageV2(manager),
        SentimentStageV2(manager),
        EntityStageV2(manager),
        EmbeddingStageV2(manager),
    ]
    pipeline = EnrichmentPipeline(repo=repo, stages=stages)
    stats = pipeline.enrich_pending(batch_size=limit)

    if stats.processed:
        get_event_bus().publish("enrichment.complete", {"processed": stats.processed})

    return {
        "processed": stats.processed,
        "succeeded": stats.succeeded,
        "partial": stats.partial,
        "failed": stats.failed,
        "total_enriched": repo.enriched_count(),
        "has_more": bool(repo.get_unenriched_ids(limit=1)),
    }
