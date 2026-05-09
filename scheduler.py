from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from database import get_session, Deadline, TaskStatus


async def check_deadlines(bot):
    """Проверяет дедлайны и отправляет напоминания."""
    now = datetime.utcnow()

    async with get_session() as session:
        result = await session.execute(
            select(Deadline).where(Deadline.status == TaskStatus.pending)
        )
        deadlines = result.scalars().all()

        for dl in deadlines:
            delta = dl.deadline_at - now
            hours_left = delta.total_seconds() / 3600

            # Уведомление за 24 часа
            if 23 <= hours_left <= 25 and not dl.notified_24h:
                try:
                    priority = "🔴 КРИТИЧЕСКАЯ" if dl.is_high_priority else "📌"
                    await bot.send_message(
                        dl.user_id,
                        f"⏰ <b>Напоминание — 24 часа!</b>\n\n"
                        f"{priority} <b>{dl.title}</b>\n"
                        f"📅 Дедлайн: {dl.deadline_at.strftime('%d.%m.%Y %H:%M')}\n"
                        f"⏳ Осталось ~24 часа",
                        parse_mode="HTML"
                    )
                    dl.notified_24h = True
                except Exception:
                    pass

            # Уведомление за 3 часа
            if 2.5 <= hours_left <= 3.5 and not dl.notified_3h:
                try:
                    priority = "🔴 КРИТИЧЕСКАЯ" if dl.is_high_priority else "📌"
                    await bot.send_message(
                        dl.user_id,
                        f"🚨 <b>СРОЧНО — 3 часа до дедлайна!</b>\n\n"
                        f"{priority} <b>{dl.title}</b>\n"
                        f"📅 Дедлайн: {dl.deadline_at.strftime('%d.%m.%Y %H:%M')}\n"
                        f"⏳ Осталось ~3 часа!",
                        parse_mode="HTML"
                    )
                    dl.notified_3h = True
                except Exception:
                    pass

        await session.commit()


async def start_scheduler(bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        check_deadlines,
        trigger="interval",
        minutes=30,
        args=[bot],
        id="deadline_checker",
        replace_existing=True
    )
    scheduler.start()
    return scheduler
