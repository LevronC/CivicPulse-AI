from __future__ import annotations

"""
Event routes — list, detail, and rebuild endpoints.

When GRAPH_MODE is enabled (default), the event graph is the source
of truth. POST /events/rebuild delegates to graph sync + projection
instead of the legacy batch EventBuilder.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from src.config import get_settings
from src.contracts.enums import SentimentLabel, Topic
from src.contracts.pagination import PaginationParams
from src.errors import NotFoundError
from src.events.bus import get_event_bus
from src.middleware.auth import require_api_key
from src.middleware.rate_limiter import RateLimiter
from src.repositories.article_repo import ArticleRepository
from src.repositories.database import DatabaseSession
from src.repositories.event_repo import EventRepository
from src.repositories.graph_repo import GraphRepository
from src.services.graph import EventGraphService

router = APIRouter(prefix="/events", tags=["events"])
_rate_limiter = RateLimiter()


def _graph_service(session: Session) -> EventGraphService:
    return EventGraphService(
        article_repo=ArticleRepository(session),
        event_repo=EventRepository(session),
        graph_repo=GraphRepository(session),
    )


@router.post("/rebuild", dependencies=[Depends(require_api_key)])
def rebuild_events(
    session: Session = Depends(DatabaseSession),
    limit: int = Query(default=5, ge=1, le=25),
) -> dict:
    if not get_settings().graph.graph_mode:
        raise HTTPException(status_code=409, detail="Enable GRAPH_MODE for incremental refresh")
    service = _graph_service(session)
    result = service.process_unlinked_articles(limit=limit, maintenance=False)
    graph = GraphRepository(session)
    graph.decay_events()
    for mutation in result.mutations:
        get_event_bus().publish(f"graph.{mutation.mutation_type.value}", mutation.model_dump())
    return {
        "mode": "graph",
        "graph": result.model_dump(),
        "has_more": bool(graph.get_unlinked_article_ids(limit=1)),
    }


@router.get("")
def list_events(
    session: Session = Depends(DatabaseSession),
    topic: str | None = Query(default=None),
    sentiment: str | None = Query(default=None),
    min_impact: float = Query(default=0.0, ge=0),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict:
    _rate_limiter.check("public-events")
    event_repo = EventRepository(session)
    settings = get_settings()

    topic_enum = Topic(topic) if topic else None
    sentiment_enum = SentimentLabel(sentiment) if sentiment else None
    pagination = PaginationParams(offset=offset, limit=limit)

    result = event_repo.list_events(
        pagination,
        topic=topic_enum,
        sentiment=sentiment_enum,
        min_impact=min_impact,
        graph_only=settings.graph.graph_mode,
    )
    return result.model_dump()


@router.get("/{event_id}")
def event_detail(
    event_id: str,
    session: Session = Depends(DatabaseSession),
) -> dict:
    _rate_limiter.check("public-events")
    event_repo = EventRepository(session)
    article_repo = ArticleRepository(session)

    event = event_repo.get_event(event_id)
    if event is None:
        raise NotFoundError("Event", event_id)

    articles = []
    for aid in event.article_ids:
        article = article_repo.get_article(aid)
        if article:
            articles.append(article.model_dump())

    return {"event": event.model_dump(), "articles": articles}
