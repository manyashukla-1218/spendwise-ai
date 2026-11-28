from celery import Celery

from .. import config
from ..observability import setup_logging

celery_app = Celery("spendwise", broker=config.REDIS_URL or "memory://", backend=config.REDIS_URL or None)
celery_app.conf.task_acks_late = True
celery_app.conf.worker_hijack_root_logger = False   # keep our JSON logging in the worker
setup_logging()
celery_app.autodiscover_tasks(["backend.app.workers"])
from . import tasks  # noqa: E402,F401
