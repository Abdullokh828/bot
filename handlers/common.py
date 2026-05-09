from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message
from sqlalchemy import select

from database import get_session, User
from keyboards import main_menu_keyboard, finance_menu_keyboard, deadline_menu_keyboard

router = Router()


async def ensure_user(user_id: int, username: str | None):
    """Создаёт пользователя в БД если не существует."""
    async with get_session() as session:
        result = await session.execute(select(User).where(User.user_id == user_id))
        user = result.scalar_one_or_none()
        if not user:
            session.add(User(user_id=user_id, username=username))
            await session.commit()


@router.message(CommandStart())
async def cmd_start(message: Message):
    await ensure_user(message.from_user.id, message.from_user.username)
    await message.answer(
        f"👋 Привет, <b>{message.from_user.first_name}</b>!\n\n"
        "Я помогу тебе:\n"
        "💰 Вести учёт расходов\n"
        "📋 Следить за дедлайнами\n\n"
        "Выбери раздел:",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard()
    )


@router.message(F.text == "💰 Финансы")
async def finance_menu(message: Message):
    await ensure_user(message.from_user.id, message.from_user.username)
    await message.answer("💰 <b>Учёт финансов</b>\n\nВыбери действие:", parse_mode="HTML",
                         reply_markup=finance_menu_keyboard())


@router.message(F.text == "📋 Дедлайны")
async def deadline_menu(message: Message):
    await ensure_user(message.from_user.id, message.from_user.username)
    await message.answer("📋 <b>Дедлайн-менеджер</b>\n\nВыбери действие:", parse_mode="HTML",
                         reply_markup=deadline_menu_keyboard())


@router.message(F.text == "🔙 Главное меню")
async def back_to_main(message: Message):
    await message.answer("Главное меню:", reply_markup=main_menu_keyboard())


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "<b>📖 Справка</b>\n\n"
        "<b>Финансы:</b>\n"
        "• Добавить расход: нажми кнопку или напиши <code>500 Обед</code>\n"
        "• Просмотр отчётов за день / неделю / месяц\n"
        "• Управление категориями\n"
        "• Установка месячного лимита\n\n"
        "<b>Дедлайны:</b>\n"
        "• <code>/add Название 25.05 18:00</code> — быстрое добавление\n"
        "• Или через меню «Добавить дедлайн»\n"
        "• Уведомления за 24ч и 3ч до дедлайна\n"
        "• Приоритеты и статус выполнения",
        parse_mode="HTML"
    )
