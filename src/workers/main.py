"""Arq background worker (plan §5, §15.1).

Jobs: memory distillation, notifications, session auto-titling, analytics
aggregation, OCR, and enrichment promotion. Run with:

    arq src.workers.main.WorkerSettings

Requires Redis (``REDIS_URL``). Tasks are thin wrappers over the service layer so
they can also be called inline when no worker is running.
"""

from __future__ import annotations

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


async def distill_memory(ctx, user_id: str, session_id: str) -> int:
    from src.memory.memory_ops import distill
    from src.memory.stores import recent_turns

    turns = await recent_turns(session_id)
    return await distill(user_id, turns)


async def send_notification(ctx, user_id: str, title: str, body: str,
                            channel: str = "in_app", email: str | None = None) -> str:
    from src.services.notification_service.notifier import notify

    row = await notify(user_id, title, body, channel, email)
    return row["id"]


async def autotitle_session(ctx, session_id: str, turn_count: int) -> None:
    from src.services.chat_service.titler import maybe_autotitle

    await maybe_autotitle(session_id, turn_count)


async def aggregate_analytics(ctx) -> dict:
    from src.services.analytics_service.aggregator import recompute

    return await recompute()


async def promote_enrichment(ctx, report_id: str) -> None:
    from src.services.checklist_service.enrichment import promote

    await promote(report_id, by="worker")


async def process_reminders(ctx) -> int:
    from src.services.citizen_service.service_tracker import process_due_reminders

    return await process_due_reminders()


async def process_notification_outbox(ctx) -> dict:
    from src.services.notification_service.notifier import process_outbox

    return await process_outbox()


async def process_task_reminders(ctx) -> dict:
    """Due tasks, visit prep, prerequisite lead times, and stalled tracks."""
    from src.services.notification_service.rules import process_task_reminders as run

    return await run()


async def send_weekly_digest(ctx) -> dict:
    from src.services.notification_service.rules import process_task_reminders as run

    return await run(include_digest=True)


async def run_ocr(ctx, document_id: str) -> None:
    log.info(f"OCR job queued for document {document_id}")


def _redis_settings():
    from arq.connections import RedisSettings

    return RedisSettings.from_dsn(settings.redis_url)


def _cron_jobs():
    # arq requires CronJob instances (from arq.cron.cron), not dicts. cron()
    # takes time-field args (not a crontab string); second=0 fires once at the
    # top of every minute.
    from arq.cron import cron

    return [
        cron(process_reminders, second=0, name="process_reminders"),
        cron(process_notification_outbox, second=30, name="process_notification_outbox"),
        # Task/prerequisite reminders are date-driven, so hourly is ample and
        # keeps the per-minute cron cheap. Idempotency keys make repeats safe.
        cron(process_task_reminders, minute=5, name="process_task_reminders"),
        # Monday morning summary, Asia/Colombo working hours.
        cron(send_weekly_digest, weekday=0, hour=3, minute=0, name="send_weekly_digest"),
    ]


class WorkerSettings:
    functions = [
        distill_memory,
        send_notification,
        autotitle_session,
        aggregate_analytics,
        promote_enrichment,
        process_reminders,
        process_notification_outbox,
        process_task_reminders,
        send_weekly_digest,
        run_ocr,
    ]
    # Fire due service reminders every minute when the worker is running.
    cron_jobs = _cron_jobs()
    redis_settings = _redis_settings()
    max_jobs = 10
    job_timeout = 120
