from src.workers.celery_app import celery_app
from src.workers.tasks import EnrichmentTask, RebuildTask, FullPipelineTask
from src.repositories.database import get_session_factory
from src.repositories.article_repo import ArticleRepository
from src.repositories.event_repo import EventRepository

@celery_app.task(bind=True, max_retries=3)
def run_enrichment_task(self):
    factory = get_session_factory()
    with factory() as session:
        repo = ArticleRepository(session)
        task = EnrichmentTask(repo)
        return task.run().data

@celery_app.task(bind=True, max_retries=3)
def run_rebuild_task(self):
    factory = get_session_factory()
    with factory() as session:
        article_repo = ArticleRepository(session)
        event_repo = EventRepository(session)
        task = RebuildTask(article_repo, event_repo)
        return task.run().data

@celery_app.task(bind=True, max_retries=3)
def run_full_pipeline_task(self):
    factory = get_session_factory()
    with factory() as session:
        article_repo = ArticleRepository(session)
        event_repo = EventRepository(session)
        task = FullPipelineTask(article_repo, event_repo)
        return task.run().data
