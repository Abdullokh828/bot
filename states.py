from aiogram.fsm.state import State, StatesGroup


class FinanceStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_category = State()
    waiting_for_new_category = State()
    waiting_for_limit = State()


class DeadlineStates(StatesGroup):
    waiting_for_task_name = State()
    waiting_for_date = State()
    waiting_for_priority = State()
