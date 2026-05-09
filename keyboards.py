from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton
)
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💰 Финансы"), KeyboardButton(text="📋 Дедлайны")],
        ],
        resize_keyboard=True,
        persistent=True
    )


def finance_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить расход"), KeyboardButton(text="📊 Отчёт")],
            [KeyboardButton(text="🗂 Категории"), KeyboardButton(text="🎯 Лимит")],
            [KeyboardButton(text="🔙 Главное меню")],
        ],
        resize_keyboard=True
    )


def deadline_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить дедлайн"), KeyboardButton(text="📋 Мои задачи")],
            [KeyboardButton(text="🔙 Главное меню")],
        ],
        resize_keyboard=True
    )


def categories_keyboard(categories: list[str], add_cancel: bool = True) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for cat in categories:
        builder.button(text=cat, callback_data=f"cat:{cat}")
    builder.adjust(2)
    if add_cancel:
        builder.row(InlineKeyboardButton(text="❌ Отмена", callback_data="cancel"))
    return builder.as_markup()


def report_period_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 День", callback_data="report:day")
    builder.button(text="📅 Неделя", callback_data="report:week")
    builder.button(text="📅 Месяц", callback_data="report:month")
    builder.adjust(3)
    return builder.as_markup()


def manage_categories_keyboard(categories: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for cat in categories:
        builder.button(text=f"🗑 {cat}", callback_data=f"delcat:{cat}")
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(text="➕ Добавить", callback_data="addcat"),
        InlineKeyboardButton(text="❌ Закрыть", callback_data="cancel")
    )
    return builder.as_markup()


def priority_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔴 Критическая", callback_data="priority:high")
    builder.button(text="🟢 Обычная", callback_data="priority:normal")
    builder.adjust(2)
    return builder.as_markup()


def deadline_list_keyboard(deadlines: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for d in deadlines:
        priority_icon = "🔴" if d.is_high_priority else "🟢"
        builder.button(
            text=f"{priority_icon} {d.title[:25]}",
            callback_data=f"dl_view:{d.id}"
        )
    builder.adjust(1)
    return builder.as_markup()


def deadline_action_keyboard(deadline_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Выполнено", callback_data=f"dl_done:{deadline_id}")
    builder.button(text="🗑 Удалить", callback_data=f"dl_del:{deadline_id}")
    builder.button(text="🔙 Назад", callback_data="dl_back")
    builder.adjust(2)
    return builder.as_markup()
