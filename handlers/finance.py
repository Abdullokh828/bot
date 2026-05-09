from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select, func, delete

from database import get_session, Expense, Category, User
from keyboards import (
    categories_keyboard, report_period_keyboard,
    manage_categories_keyboard, finance_menu_keyboard
)
from states import FinanceStates

router = Router()

DEFAULT_CATEGORIES = ["🍔 Еда", "🚌 Транспорт", "🏠 ЖКХ", "🎮 Развлечения", "💊 Здоровье", "📦 Другое"]


async def get_user_categories(user_id: int) -> list[str]:
    async with get_session() as session:
        result = await session.execute(
            select(Category.name).where(Category.user_id == user_id)
        )
        custom = [r[0] for r in result.all()]
    return DEFAULT_CATEGORIES + custom if custom else DEFAULT_CATEGORIES


async def check_limit_notification(bot, user_id: int):
    """Проверяет достижение месячного лимита и отправляет уведомление."""
    async with get_session() as session:
        user = await session.get(User, user_id)
        if not user or not user.monthly_limit:
            return

        now = datetime.utcnow()
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        result = await session.execute(
            select(func.sum(Expense.amount)).where(
                Expense.user_id == user_id,
                Expense.timestamp >= start
            )
        )
        total = result.scalar() or 0.0
        pct = total / user.monthly_limit * 100

        if pct >= 100:
            await bot.send_message(user_id,
                f"🚨 <b>Лимит исчерпан!</b>\n"
                f"Потрачено <b>{total:.0f}</b> из <b>{user.monthly_limit:.0f}</b> ₸\n"
                f"Вы превысили месячный бюджет!", parse_mode="HTML")
        elif pct >= 80:
            await bot.send_message(user_id,
                f"⚠️ <b>80% лимита использовано</b>\n"
                f"Потрачено <b>{total:.0f}</b> из <b>{user.monthly_limit:.0f}</b> ₸\n"
                f"Осталось: <b>{user.monthly_limit - total:.0f}</b> ₸", parse_mode="HTML")


# ─── Быстрый ввод: "500 Обед" ───────────────────────────────────────────────

@router.message(F.text.regexp(r"^\d+(\.\d+)?\s+\S+"))
async def quick_add_expense(message: Message):
    parts = message.text.split(maxsplit=1)
    try:
        amount = float(parts[0])
        category = parts[1].strip()
    except (IndexError, ValueError):
        return

    async with get_session() as session:
        session.add(Expense(user_id=message.from_user.id, amount=amount, category=category))
        await session.commit()

    await message.answer(
        f"✅ Расход записан!\n💸 <b>{amount:.0f}</b> — {category}",
        parse_mode="HTML"
    )
    await check_limit_notification(message.bot, message.from_user.id)


# ─── Добавление расхода через FSM ───────────────────────────────────────────

@router.message(F.text == "➕ Добавить расход")
async def add_expense_start(message: Message, state: FSMContext):
    await state.set_state(FinanceStates.waiting_for_amount)
    await message.answer("💸 Введите сумму расхода:")


@router.message(FinanceStates.waiting_for_amount)
async def add_expense_amount(message: Message, state: FSMContext):
    try:
        amount = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("❗ Введите число, например: <code>500</code>", parse_mode="HTML")
        return

    await state.update_data(amount=amount)
    cats = await get_user_categories(message.from_user.id)
    await state.set_state(FinanceStates.waiting_for_category)
    await message.answer("📂 Выберите категорию:", reply_markup=categories_keyboard(cats))


@router.callback_query(FinanceStates.waiting_for_category, F.data.startswith("cat:"))
async def add_expense_category(callback: CallbackQuery, state: FSMContext):
    category = callback.data.split(":", 1)[1]
    data = await state.get_data()
    amount = data["amount"]

    async with get_session() as session:
        session.add(Expense(user_id=callback.from_user.id, amount=amount, category=category))
        await session.commit()

    await state.clear()
    await callback.message.edit_text(
        f"✅ Расход записан!\n💸 <b>{amount:.0f}</b> — {category}",
        parse_mode="HTML"
    )
    await check_limit_notification(callback.bot, callback.from_user.id)


@router.callback_query(F.data == "cancel")
async def cancel_action(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Действие отменено.")


# ─── Отчёты ─────────────────────────────────────────────────────────────────

@router.message(F.text == "📊 Отчёт")
async def report_menu(message: Message):
    await message.answer("📊 Выберите период:", reply_markup=report_period_keyboard())


@router.callback_query(F.data.startswith("report:"))
async def generate_report(callback: CallbackQuery):
    period = callback.data.split(":")[1]
    now = datetime.utcnow()

    if period == "day":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        label = "сегодня"
    elif period == "week":
        start = now - timedelta(days=now.weekday())
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        label = "эту неделю"
    else:
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        label = "этот месяц"

    async with get_session() as session:
        result = await session.execute(
            select(Expense.category, func.sum(Expense.amount))
            .where(Expense.user_id == callback.from_user.id, Expense.timestamp >= start)
            .group_by(Expense.category)
            .order_by(func.sum(Expense.amount).desc())
        )
        rows = result.all()

        # Лимит
        user = await session.get(User, callback.from_user.id)

    if not rows:
        await callback.message.edit_text(f"📊 Расходов за {label} нет.")
        return

    total = sum(r[1] for r in rows)
    lines = [f"📊 <b>Расходы за {label}</b>\n"]
    for cat, amt in rows:
        pct = amt / total * 100
        bar = "█" * int(pct / 10) + "░" * (10 - int(pct / 10))
        lines.append(f"{cat}\n{bar} <b>{amt:.0f}</b> ₸ ({pct:.1f}%)")

    lines.append(f"\n💰 <b>Итого: {total:.0f} ₸</b>")

    if user and user.monthly_limit and period == "month":
        pct_limit = total / user.monthly_limit * 100
        lines.append(f"🎯 Лимит: {user.monthly_limit:.0f} ₸ ({pct_limit:.1f}% использовано)")

    await callback.message.edit_text("\n".join(lines), parse_mode="HTML")


# ─── Категории ───────────────────────────────────────────────────────────────

@router.message(F.text == "🗂 Категории")
async def manage_categories(message: Message):
    async with get_session() as session:
        result = await session.execute(
            select(Category.name).where(Category.user_id == message.from_user.id)
        )
        custom_cats = [r[0] for r in result.all()]

    await message.answer(
        "🗂 <b>Пользовательские категории</b>\n"
        "Нажмите на категорию чтобы удалить её.\n"
        f"Стандартные: {', '.join(DEFAULT_CATEGORIES)}",
        parse_mode="HTML",
        reply_markup=manage_categories_keyboard(custom_cats)
    )


@router.callback_query(F.data == "addcat")
async def add_category_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(FinanceStates.waiting_for_new_category)
    await callback.message.edit_text("✏️ Введите название новой категории:")


@router.message(FinanceStates.waiting_for_new_category)
async def add_category_save(message: Message, state: FSMContext):
    name = message.text.strip()
    async with get_session() as session:
        session.add(Category(user_id=message.from_user.id, name=name))
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Категория <b>{name}</b> добавлена!", parse_mode="HTML",
                         reply_markup=finance_menu_keyboard())


@router.callback_query(F.data.startswith("delcat:"))
async def delete_category(callback: CallbackQuery):
    cat_name = callback.data.split(":", 1)[1]
    async with get_session() as session:
        await session.execute(
            delete(Category).where(
                Category.user_id == callback.from_user.id,
                Category.name == cat_name
            )
        )
        await session.commit()
    await callback.answer(f"🗑 Категория «{cat_name}» удалена")
    await callback.message.edit_text(f"✅ Категория <b>{cat_name}</b> удалена.", parse_mode="HTML")


# ─── Лимит ───────────────────────────────────────────────────────────────────

@router.message(F.text == "🎯 Лимит")
async def set_limit_start(message: Message, state: FSMContext):
    await state.set_state(FinanceStates.waiting_for_limit)
    await message.answer(
        "🎯 Введите месячный лимит расходов (в ₸).\n"
        "Напишите <code>0</code> чтобы отключить лимит.",
        parse_mode="HTML"
    )


@router.message(FinanceStates.waiting_for_limit)
async def set_limit_save(message: Message, state: FSMContext):
    try:
        limit = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("❗ Введите число!")
        return

    async with get_session() as session:
        user = await session.get(User, message.from_user.id)
        user.monthly_limit = limit if limit > 0 else None
        await session.commit()

    await state.clear()
    if limit > 0:
        await message.answer(f"✅ Лимит установлен: <b>{limit:.0f} ₸/месяц</b>", parse_mode="HTML",
                             reply_markup=finance_menu_keyboard())
    else:
        await message.answer("✅ Лимит отключён.", reply_markup=finance_menu_keyboard())
