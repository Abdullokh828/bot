from datetime import datetime
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select, delete

from database import get_session, Deadline, TaskStatus
from keyboards import (
    deadline_menu_keyboard, priority_keyboard,
    deadline_list_keyboard, deadline_action_keyboard
)
from states import DeadlineStates

router = Router()


def format_deadline(d: Deadline) -> str:
    now = datetime.utcnow()
    delta = d.deadline_at - now
    priority = "🔴 КРИТИЧЕСКАЯ" if d.is_high_priority else "🟢 Обычная"

    if delta.total_seconds() < 0:
        time_str = "⏰ <b>ПРОСРОЧЕНО</b>"
    else:
        hours = int(delta.total_seconds() // 3600)
        mins = int((delta.total_seconds() % 3600) // 60)
        if hours >= 24:
            days = hours // 24
            time_str = f"⏳ Осталось: <b>{days}д {hours % 24}ч</b>"
        else:
            time_str = f"⏳ Осталось: <b>{hours}ч {mins}м</b>"

    return (
        f"📌 <b>{d.title}</b>\n"
        f"📅 Дедлайн: {d.deadline_at.strftime('%d.%m.%Y %H:%M')}\n"
        f"🏷 Приоритет: {priority}\n"
        f"{time_str}"
    )


# ─── Быстрое добавление через команду ─────────────────────────────────────────

@router.message(Command("add"))
async def quick_add_deadline(message: Message):
    """Формат: /add Название 25.05 18:00"""
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            "❗ Использование: <code>/add Название 25.05 18:00</code>\n"
            "Или: <code>/add Лаба_4 25.05.2025 18:00</code>",
            parse_mode="HTML"
        )
        return

    parts = args[1].rsplit(maxsplit=2)
    if len(parts) < 3:
        await message.answer(
            "❗ Неверный формат. Пример: <code>/add Курсовая 25.05 18:00</code>",
            parse_mode="HTML"
        )
        return

    title = parts[0]
    date_str = parts[1]
    time_str = parts[2]

    # Попытка разобрать дату
    now = datetime.utcnow()
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m %H:%M"):
        try:
            deadline_at = datetime.strptime(f"{date_str} {time_str}", fmt)
            if fmt == "%d.%m %H:%M":
                deadline_at = deadline_at.replace(year=now.year)
            break
        except ValueError:
            continue
    else:
        await message.answer("❗ Неверный формат даты. Используйте <code>25.05</code> или <code>25.05.2025</code>",
                             parse_mode="HTML")
        return

    async with get_session() as session:
        dl = Deadline(user_id=message.from_user.id, title=title, deadline_at=deadline_at)
        session.add(dl)
        await session.commit()

    await message.answer(
        f"✅ Задача добавлена!\n{format_deadline(dl)}\n\n"
        f"⏰ Напомню за 24ч и за 3ч до дедлайна.",
        parse_mode="HTML"
    )


# ─── Добавление через FSM ─────────────────────────────────────────────────────

@router.message(F.text == "➕ Добавить дедлайн")
async def add_deadline_start(message: Message, state: FSMContext):
    await state.set_state(DeadlineStates.waiting_for_task_name)
    await message.answer("📝 Введите название задачи:")


@router.message(DeadlineStates.waiting_for_task_name)
async def add_deadline_name(message: Message, state: FSMContext):
    await state.update_data(title=message.text.strip())
    await state.set_state(DeadlineStates.waiting_for_date)
    await message.answer(
        "📅 Введите дату и время дедлайна:\n"
        "Формат: <code>25.05 18:00</code> или <code>25.05.2025 18:00</code>",
        parse_mode="HTML"
    )


@router.message(DeadlineStates.waiting_for_date)
async def add_deadline_date(message: Message, state: FSMContext):
    text = message.text.strip()
    now = datetime.utcnow()

    for fmt in ("%d.%m.%Y %H:%M", "%d.%m %H:%M", "%d.%m.%Y", "%d.%m"):
        try:
            deadline_at = datetime.strptime(text, fmt)
            if "%Y" not in fmt:
                deadline_at = deadline_at.replace(year=now.year)
            if "%H" not in fmt:
                deadline_at = deadline_at.replace(hour=23, minute=59)
            break
        except ValueError:
            continue
    else:
        await message.answer(
            "❗ Не могу разобрать дату. Попробуйте: <code>25.05 18:00</code>",
            parse_mode="HTML"
        )
        return

    await state.update_data(deadline_at=deadline_at)
    await state.set_state(DeadlineStates.waiting_for_priority)
    await message.answer("🏷 Выберите приоритет задачи:", reply_markup=priority_keyboard())


@router.callback_query(DeadlineStates.waiting_for_priority, F.data.startswith("priority:"))
async def add_deadline_priority(callback: CallbackQuery, state: FSMContext):
    is_high = callback.data.split(":")[1] == "high"
    data = await state.get_data()

    async with get_session() as session:
        dl = Deadline(
            user_id=callback.from_user.id,
            title=data["title"],
            deadline_at=data["deadline_at"],
            is_high_priority=is_high
        )
        session.add(dl)
        await session.commit()
        await session.refresh(dl)

    await state.clear()
    await callback.message.edit_text(
        f"✅ Задача добавлена!\n\n{format_deadline(dl)}\n\n"
        f"⏰ Напомню за 24ч и за 3ч до дедлайна.",
        parse_mode="HTML"
    )


# ─── Список задач ─────────────────────────────────────────────────────────────

@router.message(F.text == "📋 Мои задачи")
async def list_deadlines(message: Message):
    async with get_session() as session:
        result = await session.execute(
            select(Deadline).where(
                Deadline.user_id == message.from_user.id,
                Deadline.status == TaskStatus.pending
            ).order_by(Deadline.deadline_at)
        )
        deadlines = result.scalars().all()

    if not deadlines:
        await message.answer("📋 У вас нет активных задач. Отличная работа! 🎉",
                             reply_markup=deadline_menu_keyboard())
        return

    await message.answer(
        f"📋 <b>Активные задачи ({len(deadlines)})</b>\nНажмите на задачу для управления:",
        parse_mode="HTML",
        reply_markup=deadline_list_keyboard(deadlines)
    )


@router.callback_query(F.data.startswith("dl_view:"))
async def view_deadline(callback: CallbackQuery):
    dl_id = int(callback.data.split(":")[1])
    async with get_session() as session:
        dl = await session.get(Deadline, dl_id)

    if not dl or dl.user_id != callback.from_user.id:
        await callback.answer("Задача не найдена.")
        return

    await callback.message.edit_text(
        format_deadline(dl),
        parse_mode="HTML",
        reply_markup=deadline_action_keyboard(dl_id)
    )


@router.callback_query(F.data.startswith("dl_done:"))
async def mark_deadline_done(callback: CallbackQuery):
    dl_id = int(callback.data.split(":")[1])
    async with get_session() as session:
        dl = await session.get(Deadline, dl_id)
        if dl and dl.user_id == callback.from_user.id:
            dl.status = TaskStatus.completed
            await session.commit()
            title = dl.title
        else:
            await callback.answer("Задача не найдена.")
            return

    await callback.message.edit_text(
        f"✅ Задача <b>{title}</b> выполнена! 🎉",
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("dl_del:"))
async def delete_deadline(callback: CallbackQuery):
    dl_id = int(callback.data.split(":")[1])
    async with get_session() as session:
        dl = await session.get(Deadline, dl_id)
        if dl and dl.user_id == callback.from_user.id:
            title = dl.title
            await session.delete(dl)
            await session.commit()
        else:
            await callback.answer("Задача не найдена.")
            return

    await callback.message.edit_text(f"🗑 Задача <b>{title}</b> удалена.", parse_mode="HTML")


@router.callback_query(F.data == "dl_back")
async def back_to_list(callback: CallbackQuery):
    async with get_session() as session:
        result = await session.execute(
            select(Deadline).where(
                Deadline.user_id == callback.from_user.id,
                Deadline.status == TaskStatus.pending
            ).order_by(Deadline.deadline_at)
        )
        deadlines = result.scalars().all()

    if not deadlines:
        await callback.message.edit_text("📋 У вас нет активных задач.")
        return

    await callback.message.edit_text(
        f"📋 <b>Активные задачи ({len(deadlines)})</b>",
        parse_mode="HTML",
        reply_markup=deadline_list_keyboard(deadlines)
    )
