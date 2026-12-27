import asyncio
import psycopg2
from psycopg2.extras import DictCursor
import datetime
import os
import random
import json
import logging
from typing import Callable, Dict, Any, Awaitable
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types, BaseMiddleware
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)

# ========== НАСТРОЙКИ ==========
BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", 0))

# --- Реквизиты UAH (Монобанк и Приват) ---
CARD_MONO = os.environ.get("CARD_MONO", "4441111067937569")
NAME_MONO = os.environ.get("NAME_MONO", "Діана С.")

CARD_PRIVAT = os.environ.get("CARD_PRIVAT", "5168752178235969")
NAME_PRIVAT = os.environ.get("NAME_PRIVAT", "Діана С.")

# --- Premium Эмодзи ID для банков ---
EMOJI_ID_MONO = os.environ.get("EMOJI_ID_MONO", "")
EMOJI_ID_PRIVAT = os.environ.get("EMOJI_ID_PRIVAT", "")

# --- Реквизиты RUB ---
RUB_PHONE = os.environ.get("RUB_PHONE", "+7 900 087 3812")
RUB_NAME = os.environ.get("RUB_NAME", "Алексей М.")
RUB_BANK = os.environ.get("RUB_BANK", "Альфа Банк")

DEAL_TIMEOUT_MINUTES = 15
DATABASE_URL = os.environ.get("DATABASE_URL")

MY_USERNAME = "@frosyyy"
REVIEWS_CHANNEL = "https://t.me/otzfrosy"

# ========== ПРЕМИУМ ЭМОДЗИ ==========
E_STAR = '<tg-emoji emoji-id="5362002777675433441">⭐</tg-emoji>'
E_PHOTO = '<tg-emoji emoji-id="6048896442058150625">📷</tg-emoji>'
E_BACK = '<tg-emoji emoji-id="6039539366177541657">⬅️</tg-emoji>'
E_CHECK = '<tg-emoji emoji-id="5319248624511631572">✅</tg-emoji>'
E_CROSS = '<tg-emoji emoji-id="5985346521103604145">❌</tg-emoji>'
E_GIFT = '<tg-emoji emoji-id="6037175527846975726">🎁</tg-emoji>'
E_PROFILE = '<tg-emoji emoji-id="5276489300207217985">✅</tg-emoji>'
E_MONEY = '<tg-emoji emoji-id="5897958754267174109">💰</tg-emoji>'
E_LIKE = '<tg-emoji emoji-id="6041720006973067267">👍</tg-emoji>'
E_EDIT = '<tg-emoji emoji-id="5879841310902324730">✏️</tg-emoji>'
E_BAN = '<tg-emoji emoji-id="5872829476143894491">🚫</tg-emoji>'
E_COIN = '<tg-emoji emoji-id="5904462880941545555">🪙</tg-emoji>'
E_ALFA = '<tg-emoji emoji-id="5469731002819581892">💳</tg-emoji>'
E_HOME = '<tg-emoji emoji-id="6042137469204303531">🏠</tg-emoji>'
E_REPORT = '<tg-emoji emoji-id="5323679617716863034">🚨</tg-emoji>'
E_CHART = '<tg-emoji emoji-id="5994378914636500516">📈</tg-emoji>'
E_USER = '<tg-emoji emoji-id="5316887736823591263">👤</tg-emoji>'
E_PHONE = '<tg-emoji emoji-id="5967591100532134862">☎️</tg-emoji>'
E_WARNING = '<tg-emoji emoji-id="5364244918107650825">⚠️</tg-emoji>'
E_HEART = '<tg-emoji emoji-id="5408865518029414781">❤️</tg-emoji>'
E_PREM = '<tg-emoji emoji-id="5364270795285610511">🌟</tg-emoji>'

E_CAT_BUYER = '<tg-emoji emoji-id="5426982145350456085">🐱</tg-emoji>'
E_CAT_ADMIN = '<tg-emoji emoji-id="5211202447233550636">🐱</tg-emoji>'
# ===================================

# Список подарков
GIFTS = {
    "heart": {"name": "❤️ Сердце", "stars": 15},
    "bear": {"name": "🧸 Мишка", "stars": 15},
    "rose": {"name": "🌹 Роза", "stars": 25},
    "gift": {"name": "🎁 Подарок", "stars": 25},
    "cake": {"name": "🎂 Торт", "stars": 50},
    "bouquet": {"name": "💐 Букет", "stars": 50},
    "rocket": {"name": "🚀 Ракета", "stars": 50},
    "champagne": {"name": "🍾 Шампанское", "stars": 50},
    "cup": {"name": "🏆 Кубок", "stars": 100},
    "ring": {"name": "💍 Кольцо", "stars": 100},
    "diamond": {"name": "💎 Бриллиант", "stars": 100},
    # Мишка 50⭐ с премиум-эмодзи
    "bear50": {
        "name": "Мишка",
        "stars": 50,
        "emoji": "🧸",
        "emoji_id": "5289831405658878873",
    },
}
# ===============================

# Тарифы Telegram Premium
PREMIUM_PLANS = {
    3: {"name": "3 месяца", "UAH": 600, "RUB": 1140},
    6: {"name": "6 месяцев", "UAH": 750, "RUB": 1430},
    12: {"name": "12 месяцев", "UAH": 1300, "RUB": 2450},
}

def gift_html_name(key: str) -> str:
    g = GIFTS[key]
    if g.get("emoji_id") and g.get("emoji"):
        return f'<tg-emoji emoji-id="{g["emoji_id"]}">{g["emoji"]}</tg-emoji> {g["name"]}'
    return g["name"]

def get_premium_months(deal) -> int:
    try:
        if deal['gift_items']:
            data = json.loads(deal['gift_items'])
            if isinstance(data, dict):
                return int(data.get('months', 0))
    except Exception:
        pass
    return 0

def build_receipt_caption(deal) -> str:
    """Собирает подпись чека для админа с сохранением всех премиум-эмодзи."""
    currency = deal.get('currency', 'UAH')
    curr_symbol = "грн" if currency == 'UAH' else "руб"
    admin_instruction = ""
    gift_text = ""

    if deal['deal_type'] == 'premium':
        months = get_premium_months(deal)
        deal_type_text = f"{E_PREM} Telegram Premium ({months} мес)"
    elif deal['deal_type'] == 'gift':
        deal_type_text = f"{E_GIFT} Подарком"
        if deal['gift_items']:
            selected = json.loads(deal['gift_items'])
            gift_names = [gift_html_name(k) for k in selected]
            anon_text = " (Анонимно 🕵️‍♂️)" if deal['is_anonymous'] else ""
            gift_text = f"\nПодарки: {', '.join(gift_names)}{anon_text}"
        if deal['is_anonymous']:
            admin_instruction = "\n❗️ При отправке ВКЛЮЧИТЬ 'Скрыть имя'"
        else:
            admin_instruction = f"\n❗️ Отправить БЕЗ скрытия имени (от @{deal['buyer_username']})"
    else:
        deal_type_text = f"{E_STAR} На баланс"

    price_display = int(deal['price_uah'])

    if deal['deal_type'] == 'premium':
        return (
            f"{E_COIN} Чек по сделке #{deal['id']} ({currency})\n"
            f"Тип: {deal_type_text}\n"
            f"Получатель: @{deal['recipient_username']}\n"
            f"Сумма: {price_display} {curr_symbol}\n\n"
            f"Проверь оплату и отправь Telegram Premium подарком."
        )
    else:
        return (
            f"{E_COIN} Чек по сделке #{deal['id']} ({currency})\n"
            f"Тип: {deal_type_text}{gift_text}{admin_instruction}\n"
            f"Звёзд: {deal['stars_amount']} {E_STAR}\n"
            f"Получатель: @{deal['recipient_username']}\n"
            f"Сумма: {price_display} {curr_symbol}\n\n"
            f"Проверь оплату и отправь звёзды через Fragment."
        )

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class SafeCursor:
    """Курсор PostgreSQL с автоматическим переподключением при обрыве."""
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.conn = None
        self.cur = None
        self._connect()

    def _connect(self):
        self.conn = psycopg2.connect(self.dsn)
        self.conn.autocommit = True
        self.cur = self.conn.cursor(cursor_factory=DictCursor)

    def execute(self, query, params=None):
        for attempt in range(2):
            try:
                if self.conn.closed:
                    self._connect()
                self.cur.execute(query, params)
                return self.cur
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                try:
                    self.conn.close()
                except Exception:
                    pass
                self._connect()
                if attempt == 1:
                    raise
            except Exception:
                raise

    def fetchone(self):
        return self.cur.fetchone()

    def fetchall(self):
        return self.cur.fetchall()


cursor = SafeCursor(DATABASE_URL)

cursor.execute("""
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY,
    buyer_id BIGINT,
    buyer_username TEXT,
    stars_amount INTEGER,
    recipient_username TEXT,
    price_uah REAL,
    status TEXT DEFAULT 'pending',
    created_at TEXT,
    expires_at TEXT,
    receipt_file_id TEXT,
    awaiting_review INTEGER DEFAULT 0
)
""")
cursor.execute("ALTER TABLE deals ADD COLUMN IF NOT EXISTS deal_type TEXT DEFAULT 'balance'")
cursor.execute("ALTER TABLE deals ADD COLUMN IF NOT EXISTS gift_items TEXT")
cursor.execute("ALTER TABLE deals ADD COLUMN IF NOT EXISTS is_anonymous BOOLEAN DEFAULT FALSE")
cursor.execute("ALTER TABLE deals ADD COLUMN IF NOT EXISTS currency TEXT DEFAULT 'UAH'")

cursor.execute("""
CREATE TABLE IF NOT EXISTS reviews (
    id SERIAL PRIMARY KEY,
    user_id BIGINT UNIQUE,
    rating INTEGER
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS banned_users (
    user_id BIGINT PRIMARY KEY
)
""")


class BanMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[types.TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: types.TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        user = getattr(event, 'from_user', None)
        if user and user.id != ADMIN_ID:
            cursor.execute("SELECT * FROM banned_users WHERE user_id = %s", (user.id,))
            if cursor.fetchone():
                return
        return await handler(event, data)


dp.message.middleware(BanMiddleware())
dp.callback_query.middleware(BanMiddleware())


class DealForm(StatesGroup):
    choosing_currency = State()
    choosing_type = State()
    choosing_gifts = State()
    choosing_anonymity = State()
    prem_currency = State()
    prem_months = State()
    waiting_stars = State()
    waiting_recipient = State()
    waiting_receipt = State()
    waiting_report = State()
    chat_buyer = State()
    chat_admin = State()


def calculate_price(stars: int, deal_type: str = 'balance', currency: str = 'UAH') -> int:
    if currency == 'UAH':
        return int(stars * 0.8 + 0.5)
    elif currency == 'RUB':
        return int(stars * 1.44 + 0.5)
    return 0


def get_deal(deal_id: int):
    cursor.execute("SELECT * FROM deals WHERE id = %s", (deal_id,))
    return cursor.fetchone()


def update_deal_status(deal_id: int, status: str, receipt_file_id: str = None):
    if receipt_file_id:
        cursor.execute("UPDATE deals SET status = %s, receipt_file_id = %s WHERE id = %s", (status, receipt_file_id, deal_id))
    else:
        cursor.execute("UPDATE deals SET status = %s WHERE id = %s", (status, deal_id))


async def close_expired_deal(deal_id: int, buyer_id: int):
    await asyncio.sleep(DEAL_TIMEOUT_MINUTES * 60)
    deal = get_deal(deal_id)
    if deal and deal['status'] in ('pending', 'accepted'):
        update_deal_status(deal_id, 'expired')
        try:
            await bot.send_message(buyer_id, f"{E_CROSS} Сделка #{deal_id} автоматически отменена, так как истекло время ({DEAL_TIMEOUT_MINUTES} мин).", parse_mode="HTML")
        except:
            pass
        try:
            await bot.send_message(ADMIN_ID, f"⏰ Сделка #{deal_id} отменена по таймауту.")
        except:
            pass


def get_nav_kb(back_cb: str):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Назад", callback_data=back_cb, icon_custom_emoji_id="6039539366177541657"),
            InlineKeyboardButton(text="Отменить", callback_data="cancel_deal", icon_custom_emoji_id="5985346521103604145")
        ]
    ])


# ==================== КОМАНДЫ ====================

@dp.message(Command("bans"))
async def cmd_bans(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await show_bans_list(message)


async def show_bans_list(message_or_callback):
    cursor.execute("SELECT user_id FROM banned_users")
    banned = cursor.fetchall()

    if not banned:
        txt = "📭 Забаненных пользователей нет."
        if isinstance(message_or_callback, types.Message):
            await message_or_callback.answer(txt)
        else:
            await message_or_callback.message.edit_text(txt)
        return

    text = f"{E_BAN} <b>Список забаненных пользователей:</b>\n\n"
    kb_buttons = []
    for b in banned:
        uid = b['user_id']
        text += f"ID: <code>{uid}</code>\n"
        kb_buttons.append([InlineKeyboardButton(text=f"Разбанить {uid}", callback_data=f"unban_{uid}", icon_custom_emoji_id="5319248624511631572")])

    kb = InlineKeyboardMarkup(inline_keyboard=kb_buttons)

    if isinstance(message_or_callback, types.Message):
        await message_or_callback.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message_or_callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("unban_"))
async def unban_user(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    user_id = int(callback.data.split("_")[-1])
    cursor.execute("DELETE FROM banned_users WHERE user_id = %s", (user_id,))
    await callback.answer(f"Пользователь {user_id} разбанен!", show_alert=True)
    try:
        await bot.send_message(user_id, f"{E_CHECK} Вы были разблокированы администратором. Вы снова можете пользоваться ботом.", parse_mode="HTML")
    except:
        pass
    await show_bans_list(callback)


@dp.message(Command("deals"))
async def cmd_deals(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return

    cursor.execute("SELECT * FROM deals ORDER BY created_at DESC LIMIT 20")
    deals = cursor.fetchall()

    if not deals:
        await message.answer("📭 Сделок пока нет.")
        return

    text = "📋 <b>Последние 20 сделок:</b>\n\n"
    for d in deals:
        status_map = {
            'pending': '⏳ Ожидает', 'accepted': '✅ Принята', 'paid': '💰 Оплачена',
            'completed': '🎉 Завершена', 'declined': '❌ Отклонена', 'cancelled': '🚫 Отменена', 'expired': '⌛️ Просрочена'
        }
        status = status_map.get(d['status'], d['status'])
        curr = d.get('currency', 'UAH')
        curr_symbol = "грн" if curr == 'UAH' else "руб"
        if d['deal_type'] == 'premium':
            months = get_premium_months(d)
            text += f"#{d['id']} | {E_PREM} Premium ({months} мес) | {int(d['price_uah'])} {curr_symbol} | {status}\n"
        else:
            text += f"#{d['id']} | {d['stars_amount']} {E_STAR} | {int(d['price_uah'])} {curr_symbol} | {status}\n"
        text += f"Покупатель: @{d['buyer_username']} | Получатель: @{d['recipient_username']}\n\n"

    await message.answer(text, parse_mode="HTML")


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        cursor.execute("SELECT COUNT(*) AS c FROM reviews")
        rev_count = cursor.fetchone()['c']
        cursor.execute("SELECT COUNT(*) AS c FROM deals")
        deal_count = cursor.fetchone()['c']
        await message.answer(f"{E_CHART} <b>Статистика базы данных:</b>\n\nОценок: {rev_count}\nСделок: {deal_count}\n\nБаза данных: Подключена {E_CHECK}", parse_mode="HTML")
    except Exception as e:
        await message.answer(f"❌ <b>Ошибка базы данных:</b>\n<code>{e}</code>", parse_mode="HTML")


@dp.message(Command("review"))
async def cmd_review(message: types.Message):
    cursor.execute("SELECT COUNT(*) AS cnt, AVG(rating) AS avg_rt FROM reviews")
    result = cursor.fetchone()
    count = result['cnt'] if result['cnt'] else 0
    avg_rating = round(result['avg_rt'], 1) if result['avg_rt'] else 0.0

    text = (
        f"{E_LIKE} Пожалуйста, оставьте отзыв о нашей работе в канале!\n\n"
        f"{E_CHART} <b>Средняя оценка:</b> {avg_rating} {E_STAR} (Всего оценок: {count})\n\n"
        f"Выберите оценку ниже:"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="1⭐", callback_data="rate_1"),
            InlineKeyboardButton(text="2⭐", callback_data="rate_2"),
            InlineKeyboardButton(text="3⭐", callback_data="rate_3"),
            InlineKeyboardButton(text="4⭐", callback_data="rate_4"),
            InlineKeyboardButton(text="5⭐", callback_data="rate_5")
        ],
        [InlineKeyboardButton(text="Перейти в канал с отзывами", url=REVIEWS_CHANNEL, icon_custom_emoji_id="6041720006973067267")]
    ])
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@dp.message(CommandStart())
async def start(message: types.Message, state: FSMContext):
    await state.clear()
    if message.from_user.id == ADMIN_ID:
        await message.answer("Вы не можете купить звёзды у самого себя.")
        return

    cursor.execute("SELECT id FROM deals WHERE buyer_id = %s AND status IN ('pending', 'accepted', 'paid')", (message.from_user.id,))
    if cursor.fetchone():
        await message.answer("У вас уже есть активная сделка. Пожалуйста, дождитесь её завершения или отмены, прежде чем создавать новую.")
        return

    text = (
        f"Здравствуйте!\n\n"
        f"Тут вы можете купить моментальные звёзды на баланс либо подарком.\n"
        f"Звёзды приходят моментально, всё абсолютно безопасно.\n"
        f"{E_PREM} Также вы можете купить Telegram Premium (3, 6 или 12 месяцев).\n\n"
        f"{E_MONEY} <b>Курс (UAH):</b>\n"
        f"0.8 грн за звезду\n\n"
        f"{E_MONEY} <b>Курс (RUB):</b>\n"
        f"1.44 руб за звезду\n\n"
        f"{E_PROFILE} Мой профиль: {MY_USERNAME}\n"
        f"{E_PROFILE} Отзывы: @otzfrosy\n\n"
        f"Если есть дополнительные вопросы, обращайтесь."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Купить звёзды", callback_data="choose_currency", icon_custom_emoji_id="5362002777675433441")],
        [InlineKeyboardButton(text="Купить телеграм премиум", callback_data="prem_start", icon_custom_emoji_id="5364270795285610511")],
        [InlineKeyboardButton(text="Связаться с продавцом", callback_data="contact_admin", icon_custom_emoji_id="5879841310902324730")],
        [InlineKeyboardButton(text="Оценить бота", callback_data="show_reviews", icon_custom_emoji_id="6041720006973067267")]
    ])
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@dp.message(Command("buy"))
async def cmd_buy(message: types.Message, state: FSMContext):
    if message.from_user.id == ADMIN_ID:
        await message.answer("Вы не можете купить звёзды у самого себя.")
        return
    cursor.execute("SELECT id FROM deals WHERE buyer_id = %s AND status IN ('pending', 'accepted', 'paid')", (message.from_user.id,))
    if cursor.fetchone():
        await message.answer("У вас уже есть активная сделка. Пожалуйста, дождитесь её завершения.")
        return
    await choose_currency(message, state)


@dp.message(Command("chat"))
async def cmd_chat(message: types.Message, state: FSMContext):
    await message.answer(f"{E_EDIT} Напишите ваше сообщение для продавца. Оно будет доставлено лично в чат.", parse_mode="HTML")
    await state.set_state(DealForm.chat_buyer)


@dp.message(Command("report"))
async def cmd_report(message: types.Message, state: FSMContext):
    await message.answer(f"{E_REPORT} Если что-то сломалось или не пришли звёзды, напишите нам одним сообщением, и мы решим вопрос за 1 час.", reply_markup=get_nav_kb("cancel_deal"), parse_mode="HTML")
    await state.set_state(DealForm.waiting_report)


# ==================== КОЛБЭКИ И СОСТОЯНИЯ ====================

@dp.callback_query(F.data == "cancel_deal")
async def cancel_deal_cb(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await callback.message.edit_text(f"{E_CROSS} Действие отменено. Вы можете начать заново, нажав /start.", parse_mode="HTML")
    except:
        await callback.message.answer(f"{E_CROSS} Действие отменено. Вы можете начать заново, нажав /start.", parse_mode="HTML")
    await callback.answer()


# ==================== ЗВЁЗДЫ ====================

async def choose_currency(message_or_callback, state: FSMContext):
    text = f"{E_MONEY} Выберите валюту для оплаты:"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇺🇦 Оплатить в UAH (Гривна)", callback_data="curr_UAH")],
        [InlineKeyboardButton(text="🇷🇺 Оплатить в RUB (Рубль)", callback_data="curr_RUB")],
        [InlineKeyboardButton(text="Отменить", callback_data="cancel_deal", icon_custom_emoji_id="5985346521103604145")]
    ])
    if isinstance(message_or_callback, types.Message):
        await message_or_callback.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message_or_callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await state.set_state(DealForm.choosing_currency)


@dp.callback_query(F.data == "choose_currency")
async def cb_choose_currency(callback: types.CallbackQuery, state: FSMContext):
    await choose_currency(callback, state)
    await callback.answer()


@dp.callback_query(F.data.startswith("curr_"))
async def handle_currency_choice(callback: types.CallbackQuery, state: FSMContext):
    currency = callback.data.split("_")[1]
    await state.update_data(currency=currency, deal_type='balance')
    await choose_type(callback, state)
    await callback.answer()


@dp.callback_query(F.data == "back_to_currency")
async def back_to_currency(callback: types.CallbackQuery, state: FSMContext):
    await choose_currency(callback, state)
    await callback.answer()


async def choose_type(message_or_callback, state: FSMContext):
    data = await state.get_data()
    curr = data.get('currency', 'UAH')
    curr_symbol = "грн" if curr == 'UAH' else "руб"

    text = (
        f"Валюта: <b>{curr_symbol}</b>\n\n"
        "Выберите способ покупки:\n\n"
        f"{E_STAR} <b>На баланс</b> — звёзды будут зачислены на ваш аккаунт.\n"
        f"{E_GIFT} <b>Подарком</b> — вы сможете выбрать один или несколько подарков."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="На баланс", callback_data="type_balance", icon_custom_emoji_id="5362002777675433441")],
        [InlineKeyboardButton(text="Подарком", callback_data="type_gift", icon_custom_emoji_id="6037175527846975726")],
        [InlineKeyboardButton(text="Назад", callback_data="back_to_currency", icon_custom_emoji_id="6039539366177541657"),
         InlineKeyboardButton(text="Отменить", callback_data="cancel_deal", icon_custom_emoji_id="5985346521103604145")]
    ])
    if isinstance(message_or_callback, types.Message):
        await message_or_callback.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message_or_callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await state.set_state(DealForm.choosing_type)


@dp.callback_query(F.data == "back_to_type")
async def back_to_type(callback: types.CallbackQuery, state: FSMContext):
    await choose_type(callback, state)
    await callback.answer()


@dp.callback_query(F.data == "type_balance")
async def type_balance(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(deal_type='balance')
    await callback.message.answer("Введи количество звёзд (минимум 50):", reply_markup=get_nav_kb("back_to_type"))
    await state.set_state(DealForm.waiting_stars)
    await callback.answer()


@dp.callback_query(F.data == "type_gift")
async def type_gift(callback: types.CallbackQuery, state: FSMContext):
    await state.update_data(deal_type='gift', selected_gifts=[])
    await show_gift_menu(callback.message, state)
    await callback.answer()


async def show_gift_menu(message: types.Message, state: FSMContext):
    data = await state.get_data()
    selected = data.get('selected_gifts', [])
    curr = data.get('currency', 'UAH')
    curr_symbol = "грн" if curr == 'UAH' else "руб"

    text = (
        f"{E_GIFT} <b>Покупка подарком</b>\n\n"
        f"Валюта: <b>{curr_symbol}</b>\n\n"
        "Выберите подарки (можно несколько):\n"
    )

    buttons = []
    row = []
    for key, gift in GIFTS.items():
        mark = "✅ " if key in selected else ""
        btn_kwargs = {
            "text": f"{mark}{gift['name']} ({gift['stars']})",
            "callback_data": f"gift_{key}",
        }
        if gift.get("emoji_id"):
            btn_kwargs["icon_custom_emoji_id"] = gift["emoji_id"]
        row.append(InlineKeyboardButton(**btn_kwargs))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    total_stars = sum(GIFTS[k]['stars'] for k in selected)
    total_price = calculate_price(total_stars, 'gift', curr) if total_stars > 0 else 0

    text += f"\nВыбрано: <b>{total_stars}</b> {E_STAR} на сумму <b>{total_price} {curr_symbol}</b>"

    buttons.append([InlineKeyboardButton(text="Очистить выбор", callback_data="gift_clear")])
    buttons.append([InlineKeyboardButton(text="Подтвердить выбор", callback_data="gift_confirm", icon_custom_emoji_id="5319248624511631572")])
    buttons.append([InlineKeyboardButton(text="Назад", callback_data="back_to_type", icon_custom_emoji_id="6039539366177541657"),
                    InlineKeyboardButton(text="Отменить", callback_data="cancel_deal", icon_custom_emoji_id="5985346521103604145")])

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)

    if isinstance(message, types.Message):
        await message.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await state.set_state(DealForm.choosing_gifts)


@dp.callback_query(F.data == "back_to_gifts")
async def back_to_gifts(callback: types.CallbackQuery, state: FSMContext):
    await show_gift_menu(callback.message, state)
    await callback.answer()


@dp.callback_query(F.data.startswith("gift_"))
async def handle_gift_choice(callback: types.CallbackQuery, state: FSMContext):
    action = callback.data.split("_")[1]

    if action == "clear":
        await state.update_data(selected_gifts=[])
    elif action == "confirm":
        data = await state.get_data()
        selected = data.get('selected_gifts', [])
        if not selected:
            await callback.answer("Выберите хотя бы один подарок!", show_alert=True)
            return
        total_stars = sum(GIFTS[k]['stars'] for k in selected)
        await state.update_data(stars=total_stars)

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Нет, показать имя отправителя", callback_data="anon_no")],
            [InlineKeyboardButton(text="Да, скрыть имя отправителя", callback_data="anon_yes")],
            [InlineKeyboardButton(text="Назад", callback_data="back_to_gifts", icon_custom_emoji_id="6039539366177541657"),
             InlineKeyboardButton(text="Отменить", callback_data="cancel_deal", icon_custom_emoji_id="5985346521103604145")]
        ])
        await callback.message.answer("Хотите ли вы скрыть имя отправителя при отправке подарка?", reply_markup=kb)
        await state.set_state(DealForm.choosing_anonymity)
        await callback.answer()
        return
    else:
        gift_key = action
        if gift_key in GIFTS:
            data = await state.get_data()
            selected = data.get('selected_gifts', [])
            if gift_key in selected:
                selected.remove(gift_key)
            else:
                selected.append(gift_key)
            await state.update_data(selected_gifts=selected)

    await show_gift_menu(callback.message, state)
    await callback.answer()


@dp.callback_query(F.data.startswith("anon_"))
async def handle_anonymity(callback: types.CallbackQuery, state: FSMContext):
    is_anon = callback.data == "anon_yes"
    await state.update_data(is_anonymous=is_anon)

    if is_anon:
        text = "🕵️‍♂️ Понял, имя отправителя будет скрыто (анонимно)."
    else:
        text = "👤 Понял, имя отправителя не будет скрыто."

    await callback.message.answer(f"{text}\n\nВведи @username получателя подарков:", reply_markup=get_nav_kb("back_to_gifts"))
    await state.set_state(DealForm.waiting_recipient)
    await callback.answer()


@dp.callback_query(F.data == "back_to_stars")
async def back_to_stars(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.answer("Введи количество звёзд (минимум 50):", reply_markup=get_nav_kb("back_to_type"))
    await state.set_state(DealForm.waiting_stars)
    await callback.answer()


# ==================== TELEGRAM PREMIUM ====================

async def show_prem_currency(message_or_callback, state: FSMContext):
    text = f"{E_PREM} <b>Покупка Telegram Premium</b>\n\nВыберите валюту для оплаты:"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇺🇦 Оплатить в UAH (Гривна)", callback_data="prem_curr_UAH")],
        [InlineKeyboardButton(text="🇷🇺 Оплатить в RUB (Рубль)", callback_data="prem_curr_RUB")],
        [InlineKeyboardButton(text="Отменить", callback_data="cancel_deal", icon_custom_emoji_id="5985346521103604145")]
    ])
    if isinstance(message_or_callback, types.Message):
        await message_or_callback.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message_or_callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await state.set_state(DealForm.prem_currency)


@dp.callback_query(F.data == "prem_start")
async def prem_start(callback: types.CallbackQuery, state: FSMContext):
    cursor.execute("SELECT id FROM deals WHERE buyer_id = %s AND status IN ('pending', 'accepted', 'paid')", (callback.from_user.id,))
    if cursor.fetchone():
        await callback.answer("У вас уже есть активная сделка. Дождитесь её завершения.", show_alert=True)
        return
    await state.update_data(deal_type='premium')
    await show_prem_currency(callback, state)
    await callback.answer()


@dp.callback_query(F.data.startswith("prem_curr_"))
async def prem_currency_choice(callback: types.CallbackQuery, state: FSMContext):
    currency = callback.data.split("_")[-1]
    await state.update_data(currency=currency, deal_type='premium')
    await show_prem_months(callback.message, state)
    await callback.answer()


async def show_prem_months(message: types.Message, state: FSMContext):
    data = await state.get_data()
    curr = data.get('currency', 'UAH')
    curr_symbol = "грн" if curr == 'UAH' else "руб"

    text = (
        f"{E_PREM} <b>Покупка Telegram Premium</b>\n\n"
        f"Валюта: <b>{curr_symbol}</b>\n\n"
        "Выберите срок подписки:"
    )

    buttons = []
    for months, plan in PREMIUM_PLANS.items():
        price = plan[curr]
        buttons.append([
            InlineKeyboardButton(
                text=f"{plan['name']} — {price} {curr_symbol}",
                callback_data=f"prem_months_{months}",
                icon_custom_emoji_id="5364270795285610511"
            )
        ])
    buttons.append([
        InlineKeyboardButton(text="Назад", callback_data="prem_start", icon_custom_emoji_id="6039539366177541657"),
        InlineKeyboardButton(text="Отменить", callback_data="cancel_deal", icon_custom_emoji_id="5985346521103604145")
    ])

    kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    if isinstance(message, types.Message):
        await message.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await state.set_state(DealForm.prem_months)


@dp.callback_query(F.data == "back_to_prem_months")
async def back_to_prem_months(callback: types.CallbackQuery, state: FSMContext):
    await show_prem_months(callback.message, state)
    await callback.answer()


@dp.callback_query(F.data.startswith("prem_months_"))
async def prem_months_choice(callback: types.CallbackQuery, state: FSMContext):
    months = int(callback.data.split("_")[-1])
    if months not in PREMIUM_PLANS:
        await callback.answer("Неверный срок", show_alert=True)
        return
    await state.update_data(premium_months=months, stars=0, is_anonymous=False, deal_type='premium')
    await callback.message.answer(
        f"{E_PREM} Выбрано: <b>Telegram Premium на {PREMIUM_PLANS[months]['name']}</b>\n\n"
        "Введи @username получателя Telegram Premium:",
        reply_markup=get_nav_kb("back_to_prem_months"),
        parse_mode="HTML"
    )
    await state.set_state(DealForm.waiting_recipient)
    await callback.answer()


# ==================== ВВОД ЗВЁЗД И ПОЛУЧАТЕЛЯ ====================

@dp.message(DealForm.waiting_stars)
async def process_stars(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправь число.")
        return
    try:
        stars = int(message.text)
        if stars < 50:
            await message.answer("Минимум 50. Попробуй ещё:", reply_markup=get_nav_kb("back_to_type"))
            return
        await state.update_data(stars=stars, is_anonymous=False)
        await message.answer("Введи свой @username, на который зачислить звёзды:", reply_markup=get_nav_kb("back_to_stars"))
        await state.set_state(DealForm.waiting_recipient)
    except ValueError:
        await message.answer("Введи число (только цифры):", reply_markup=get_nav_kb("back_to_type"))


@dp.message(DealForm.waiting_recipient)
async def process_recipient(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправь @username текстом.")
        return

    recipient = message.text.strip().replace("@", "")
    data = await state.get_data()

    deal_type = data.get('deal_type', 'balance')
    currency = data.get('currency', 'UAH')
    curr_symbol = "грн" if currency == 'UAH' else "руб"

    if deal_type == 'premium':
        months = data.get('premium_months')
        if not months or months not in PREMIUM_PLANS:
            await message.answer("Ошибка: не выбран срок Premium. Начните заново /start.")
            await state.clear()
            return
        stars = 0
        price = PREMIUM_PLANS[months][currency]
        gift_items_str = json.dumps({"months": months}, ensure_ascii=False)
        is_anonymous = False
    else:
        stars = data.get('stars')
        selected_gifts = data.get('selected_gifts', [])
        is_anonymous = data.get('is_anonymous', False)
        if not stars:
            await message.answer("Ошибка: данные о сделке утеряны. Пожалуйста, начните заново, нажав /start.")
            await state.clear()
            return
        price = calculate_price(stars, deal_type, currency)
        gift_items_str = json.dumps(selected_gifts, ensure_ascii=False) if deal_type == 'gift' else None

    now = datetime.datetime.now()
    expires = now + datetime.timedelta(minutes=DEAL_TIMEOUT_MINUTES)

    deal_id = random.randint(10000, 99999)
    while get_deal(deal_id):
        deal_id = random.randint(10000, 99999)

    try:
        cursor.execute("""
            INSERT INTO deals (id, buyer_id, buyer_username, deal_type, gift_items, is_anonymous, stars_amount, recipient_username, price_uah, status, created_at, expires_at, awaiting_review, currency)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s, %s, 0, %s)
        """, (deal_id, message.from_user.id, message.from_user.username or "нет", deal_type, gift_items_str, is_anonymous, stars, recipient, price, now.isoformat(), expires.isoformat(), currency))
    except Exception as e:
        logging.exception("DB ERROR in process_recipient")
        await message.answer("❌ Произошла ошибка при создании сделки.")
        try:
            await bot.send_message(ADMIN_ID, f"🚨 <b>Ошибка Базы Данных:</b>\n<code>{str(e)}</code>", parse_mode="HTML")
        except:
            pass
        await state.clear()
        return

    if deal_type == 'premium':
        type_text = f"{E_PREM} Telegram Premium ({months} мес)"
        gift_text = ""
    elif deal_type == 'gift':
        type_text = f"{E_GIFT} Подарком"
        selected_gifts = data.get('selected_gifts', [])
        gift_names = [gift_html_name(k) for k in selected_gifts]
        anon_text = " (Анонимно 🕵️‍♂️)" if is_anonymous else ""
        gift_text = f"\nПодарки: {', '.join(gift_names)}{anon_text}"
    else:
        type_text = f"{E_STAR} На баланс"
        gift_text = ""

    if deal_type == 'premium':
        buyer_text = (
            f"{E_CHECK} Сделка #{deal_id} создана.\n"
            f"Тип: {type_text}\n"
            f"К оплате: {price} {curr_symbol}\n"
            f"Получатель: @{recipient}\n\n"
            f"Жди подтверждения от админа. Время: {DEAL_TIMEOUT_MINUTES} мин."
        )
    else:
        buyer_text = (
            f"{E_CHECK} Сделка #{deal_id} создана.\n"
            f"Тип: {type_text}\n"
            f"Звёзд: {stars} {E_STAR}{gift_text}\n"
            f"К оплате: {price} {curr_symbol}\n"
            f"Получатель: @{recipient}\n\n"
            f"Жди подтверждения от админа. Время: {DEAL_TIMEOUT_MINUTES} мин."
        )

    await message.answer(buyer_text, parse_mode="HTML")

    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Принять", callback_data=f"accept_{deal_id}", icon_custom_emoji_id="5319248624511631572"),
         InlineKeyboardButton(text="Отказаться", callback_data=f"decline_{deal_id}", icon_custom_emoji_id="5872829476143894491")],
        [InlineKeyboardButton(text="Связаться с покупателем", callback_data=f"contact_{message.from_user.id}", icon_custom_emoji_id="5879841310902324730"),
         InlineKeyboardButton(text="Забанить", callback_data=f"ban_{message.from_user.id}", icon_custom_emoji_id="5872829476143894491")],
        [InlineKeyboardButton(text="Отменить сделку", callback_data=f"admin_cancel_{deal_id}", icon_custom_emoji_id="5985346521103604145")]
    ])

    if deal_type == 'premium':
        admin_msg = (
            f"🔔 Новая сделка #{deal_id} ({currency})\n"
            f"Тип: {type_text}\n"
            f"Покупатель: @{message.from_user.username or message.from_user.id}\n"
            f"Цена: {price} {curr_symbol}\n"
            f"Получатель: @{recipient}"
        )
    else:
        anon_info = ""
        if deal_type == 'gift':
            if is_anonymous:
                anon_info = "\n❗️ При отправке ВКЛЮЧИТЬ 'Скрыть имя'"
            else:
                anon_info = f"\n❗️ Отправить БЕЗ скрытия имени (от @{message.from_user.username or message.from_user.id})"

        admin_msg = (
            f"🔔 Новая сделка #{deal_id} ({currency})\n"
            f"Тип: {type_text}{anon_info}\n"
            f"Покупатель: @{message.from_user.username or message.from_user.id}\n"
            f"Звёзд: {stars} {E_STAR}{gift_text}\n"
            f"Цена: {price} {curr_symbol}\n"
            f"Получатель: @{recipient}"
        )

    await bot.send_message(ADMIN_ID, admin_msg, reply_markup=admin_kb, parse_mode="HTML")
    asyncio.create_task(close_expired_deal(deal_id, message.from_user.id))
    await state.clear()


# ==================== ОБРАБОТКА СДЕЛОК АДМИНОМ ====================

@dp.callback_query(F.data.startswith("accept_"))
async def admin_accept(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    deal_id = int(callback.data.split("_")[1])
    deal = get_deal(deal_id)
    if not deal or deal['status'] != 'pending':
        await callback.answer("Сделка неактивна", show_alert=True)
        return

    update_deal_status(deal_id, 'accepted')
    currency = deal.get('currency', 'UAH')

    if deal['deal_type'] == 'premium':
        months = get_premium_months(deal)
        deal_type_text = f"{E_PREM} Telegram Premium ({months} мес)"
        gift_text = ""
    elif deal['deal_type'] == 'gift':
        deal_type_text = f"{E_GIFT} Подарком"
        selected = json.loads(deal['gift_items']) if deal['gift_items'] else []
        gift_names = [gift_html_name(k) for k in selected]
        anon_text = " (Анонимно 🕵️‍♂️)" if deal['is_anonymous'] else ""
        gift_text = f"\nПодарки: {', '.join(gift_names)}{anon_text}"
    else:
        deal_type_text = f"{E_STAR} На баланс"
        gift_text = ""

    price_display = int(deal['price_uah'])

    if currency == 'UAH':
        emoji_mono_tag = f'<tg-emoji emoji-id="{EMOJI_ID_MONO}">🏦</tg-emoji>' if EMOJI_ID_MONO else '🏦'
        emoji_privat_tag = f'<tg-emoji emoji-id="{EMOJI_ID_PRIVAT}">🏦</tg-emoji>' if EMOJI_ID_PRIVAT else '🏦'

        reqs = (
            f"{emoji_mono_tag} <b>Монобанк</b>\n"
            f"<code>{CARD_MONO}</code>\n"
            f"{NAME_MONO}\n\n"
            f"{emoji_privat_tag} <b>ПриватБанк</b>\n"
            f"<code>{CARD_PRIVAT}</code>\n"
            f"{NAME_PRIVAT}"
        )

        buttons = [
            [InlineKeyboardButton(text="Я оплатил, прикрепить чек", callback_data=f"paid_{deal_id}", icon_custom_emoji_id="6048896442058150625")],
            [InlineKeyboardButton(text="Связаться с продавцом", callback_data="contact_admin", icon_custom_emoji_id="5879841310902324730")],
            [InlineKeyboardButton(text="Отменить сделку", callback_data=f"buyer_cancel_{deal_id}", icon_custom_emoji_id="5985346521103604145")]
        ]

        await bot.send_message(
            deal['buyer_id'],
            f"{E_CHECK} Сделка #{deal_id} принята!\n"
            f"Тип: {deal_type_text}{gift_text}\n"
            f"К оплате: <b>{price_display} грн</b> {E_MONEY}\n\n"
            f"Переведи по удобным реквизитам:\n\n{reqs}\n\n"
            f"После оплаты нажми кнопку и прикрепи скриншот.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            parse_mode="HTML"
        )
    else:
        reqs = f"{E_ALFA} Банк: {RUB_BANK}\n{E_PHONE} Номер: <code>{RUB_PHONE}</code>\n{E_USER} Получатель: {RUB_NAME}"
        warning_text = (
            f"\n\n{E_WARNING} <b>Внимание!</b> Если вы отправили средства на реквизиты другого банка, "
            "товар выдан не будет, а средства не возвращаются. Сделка будет отменена."
        )
        buttons = [
            [InlineKeyboardButton(text="Я оплатил, прикрепить чек", callback_data=f"paid_{deal_id}", icon_custom_emoji_id="6048896442058150625")],
            [InlineKeyboardButton(text="Связаться с продавцом", callback_data="contact_admin", icon_custom_emoji_id="5879841310902324730")],
            [InlineKeyboardButton(text="Отменить сделку", callback_data=f"buyer_cancel_{deal_id}", icon_custom_emoji_id="5985346521103604145")],
            [InlineKeyboardButton(text="Отменить (Ошибся банком)", callback_data=f"wrong_bank_cancel_{deal_id}", icon_custom_emoji_id="5985346521103604145")]
        ]

        await bot.send_message(
            deal['buyer_id'],
            f"{E_CHECK} Сделка #{deal_id} принята!\n"
            f"Тип: {deal_type_text}{gift_text}\n"
            f"Переведи {price_display} руб по реквизитам:\n{reqs}\n"
            f"{warning_text}\n"
            f"После оплаты нажми кнопку и прикрепи скриншот.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            parse_mode="HTML"
        )

    base_text = callback.message.html_text or callback.message.text or ""
    await callback.message.edit_text(base_text + f"\n\n{E_CHECK} Ты принял сделку.", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data.startswith("decline_"))
async def admin_decline(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    deal_id = int(callback.data.split("_")[1])
    deal = get_deal(deal_id)
    if not deal or deal['status'] != 'pending':
        await callback.answer("Сделка неактивна", show_alert=True)
        return

    update_deal_status(deal_id, 'declined')
    await bot.send_message(deal['buyer_id'], f"{E_CROSS} Сделка #{deal_id} отклонена. Попробуй позже.", parse_mode="HTML")
    base_text = callback.message.html_text or callback.message.text or ""
    await callback.message.edit_text(base_text + f"\n\n{E_BAN} Ты отклонил сделку.", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data.startswith("paid_"))
async def buyer_paid(callback: types.CallbackQuery, state: FSMContext):
    deal_id = int(callback.data.split("_")[1])
    deal = get_deal(deal_id)
    if not deal or deal['status'] != 'accepted':
        await callback.answer("Сделка не ждёт оплаты", show_alert=True)
        return
    await state.update_data(deal_id=deal_id)

    text = (
        f"{E_PHOTO} <b>Пожалуйста, отправьте подтверждение оплаты.</b>\n\n"
        "Желательно в виде <b>PDF-квитанции</b> из банковского приложения, "
        "либо качественного скриншота/фото чека:"
    )

    await callback.message.answer(text, reply_markup=get_nav_kb("cancel_deal"), parse_mode="HTML")
    await state.set_state(DealForm.waiting_receipt)
    await callback.answer()


@dp.message(DealForm.waiting_receipt, F.photo | F.document)
async def process_receipt(message: types.Message, state: FSMContext):
    data = await state.get_data()
    deal_id = data.get('deal_id')
    if not deal_id:
        await message.answer("Ошибка.")
        await state.clear()
        return

    is_document = False
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document:
        file_id = message.document.file_id
        is_document = True
    else:
        await message.answer("Пожалуйста, отправьте именно фото или PDF-документ с чеком.")
        return

    update_deal_status(deal_id, 'paid', file_id)
    deal = get_deal(deal_id)
    await message.answer(f"{E_CHECK} Чек по сделке #{deal_id} получен. Жди выдачи.", parse_mode="HTML")

    currency = deal.get('currency', 'UAH')

    admin_buttons = [
        [InlineKeyboardButton(text="Выдано, завершить", callback_data=f"complete_{deal_id}", icon_custom_emoji_id="5319248624511631572")],
        [InlineKeyboardButton(text="Отправить скриншот покупателю", callback_data=f"sendscreen_{deal_id}", icon_custom_emoji_id="6048896442058150625")],
        [InlineKeyboardButton(text="Связаться с покупателем", callback_data=f"contact_{deal['buyer_id']}", icon_custom_emoji_id="5879841310902324730")],
        [InlineKeyboardButton(text="Отменить сделку", callback_data=f"admin_cancel_{deal_id}", icon_custom_emoji_id="5985346521103604145")]
    ]

    if currency == 'RUB':
        admin_buttons.append([InlineKeyboardButton(text="Отменить (Ошибся банком)", callback_data=f"admin_wrong_bank_cancel_{deal_id}", icon_custom_emoji_id="5985346521103604145")])

    admin_kb = InlineKeyboardMarkup(inline_keyboard=admin_buttons)
    caption_text = build_receipt_caption(deal)

    if is_document:
        await bot.send_document(ADMIN_ID, document=file_id, caption=caption_text, reply_markup=admin_kb, parse_mode="HTML")
    else:
        await bot.send_photo(ADMIN_ID, photo=file_id, caption=caption_text, reply_markup=admin_kb, parse_mode="HTML")

    await state.clear()


@dp.callback_query(F.data.startswith("sendscreen_"))
async def send_screen_to_buyer(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    deal_id = int(callback.data.split("_")[1])
    deal = get_deal(deal_id)
    if not deal:
        return
    await state.update_data(send_screen_deal_id=deal_id)
    await callback.message.answer("Отправьте скриншот или фото, которое нужно переслать покупателю:")
    await state.set_state("waiting_admin_screenshot")
    await callback.answer()


@dp.message(F.photo, F.from_user.id == ADMIN_ID)
async def admin_send_screenshot(message: types.Message, state: FSMContext):
    data = await state.get_data()
    deal_id = data.get('send_screen_deal_id')
    if deal_id:
        deal = get_deal(deal_id)
        if deal:
            file_id = message.photo[-1].file_id
            try:
                await bot.send_photo(deal['buyer_id'], photo=file_id, caption="📎 Подтверждение от продавца")
                await message.answer("✅ Скриншот отправлен покупателю.")
            except:
                await message.answer("❌ Не удалось отправить скриншот (возможно, пользователь заблокировал бота).")
        await state.clear()
        return


@dp.callback_query(F.data.startswith("complete_"))
async def admin_complete(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа", show_alert=True)
        return
    deal_id = int(callback.data.split("_")[1])
    deal = get_deal(deal_id)
    if not deal:
        await callback.answer("Сделка не найдена", show_alert=True)
        return
    if deal['status'] == 'completed':
        await callback.answer("Сделка уже завершена ✅", show_alert=True)
        return
    if deal['status'] != 'paid':
        await callback.answer("Сделка не в статусе 'оплачено'", show_alert=True)
        return

    cursor.execute("UPDATE deals SET status = 'completed', awaiting_review = 1 WHERE id = %s", (deal_id,))

    if deal['deal_type'] == 'premium':
        months = get_premium_months(deal)
        delivered_text = f"Telegram Premium ({months} мес) успешно отправлен на @{deal['recipient_username']}."
    else:
        delivered_text = f"Звёзды успешно отправлены на @{deal['recipient_username']}."

    await bot.send_message(
        deal['buyer_id'],
        f"{E_CHECK} Сделка #{deal_id} завершена! {delivered_text}\n\n"
        f"<b>Благодарю за доверие!</b> {E_CAT_BUYER}\n"
        f"Оставьте, пожалуйста, отзыв с моим {MY_USERNAME}\n\n"
        f"Пример: <code>{MY_USERNAME} не скам</code>",
        parse_mode="HTML"
    )

    seller_confirm_text = f"{E_CHECK} Сделка #{deal_id} завершена! {delivered_text}"
    try:
        await bot.send_message(
            ADMIN_ID,
            seller_confirm_text,
            reply_to_message_id=callback.message.message_id,
            parse_mode="HTML"
        )
    except Exception:
        await bot.send_message(ADMIN_ID, seller_confirm_text, parse_mode="HTML")

    # Генерируем подпись заново, чтобы не потерять премиум-эмодзи
    final_caption = build_receipt_caption(deal) + f"\n\n{E_CHECK} Завершено."
    try:
        if callback.message.caption is not None:
            await callback.message.edit_caption(
                caption=final_caption,
                reply_markup=None,
                parse_mode="HTML"
            )
        elif callback.message.text is not None:
            await callback.message.edit_text(
                text=final_caption,
                reply_markup=None,
                parse_mode="HTML"
            )
    except Exception:
        logging.exception("Не удалось отредактировать сообщение с чеком")

    await callback.answer(f"Сделка #{deal_id} завершена ✅")


@dp.callback_query(F.data.startswith("buyer_cancel_"))
async def buyer_cancel(callback: types.CallbackQuery, state: FSMContext):
    deal_id = int(callback.data.split("_")[-1])
    deal = get_deal(deal_id)
    if deal and deal['status'] in ('pending', 'accepted', 'paid'):
        update_deal_status(deal_id, 'cancelled')
        base_text = callback.message.html_text or callback.message.text or ""
        try:
            await callback.message.edit_text(
                base_text + f"\n\n{E_CROSS} Вы отменили сделку.",
                reply_markup=None,
                parse_mode="HTML"
            )
        except:
            await callback.message.answer("Вы отменили сделку.")
        await bot.send_message(ADMIN_ID, f"❌ <b>Покупатель отменил сделку #{deal_id}</b>", parse_mode="HTML")
    else:
        await callback.answer("Сделку нельзя отменить на этом этапе.", show_alert=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("wrong_bank_cancel_"))
async def wrong_bank_cancel(callback: types.CallbackQuery, state: FSMContext):
    deal_id = int(callback.data.split("_")[-1])
    deal = get_deal(deal_id)

    if deal and deal['status'] in ('pending', 'accepted', 'paid'):
        update_deal_status(deal_id, 'cancelled')

        base_text = callback.message.html_text or callback.message.text or ""
        cancel_msg = (
            base_text +
            f"\n\n{E_CROSS} <b>Вы отменили сделку из-за выбора неверного банка.</b>\n"
            "Помните: средства, отправленные на реквизиты другого банка, не возвращаются."
        )
        try:
            await callback.message.edit_text(cancel_msg, reply_markup=None, parse_mode="HTML")
        except:
            await callback.message.answer("Вы отменили сделку из-за неверного банка. Средства не возвращаются.")

        await bot.send_message(
            ADMIN_ID,
            f"⛔️ <b>Покупатель отменил сделку #{deal_id} (Ошибся банком)!</b>\n"
            f"Пользователь: @{deal['buyer_username']}",
            parse_mode="HTML"
        )
    else:
        await callback.answer("Сделку нельзя отменить на этом этапе.", show_alert=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("admin_wrong_bank_cancel_"))
async def admin_wrong_bank_cancel(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    deal_id = int(callback.data.split("_")[-1])
    deal = get_deal(deal_id)

    if deal and deal['status'] in ('pending', 'accepted', 'paid'):
        update_deal_status(deal_id, 'cancelled')
        base_text = callback.message.html_text or callback.message.text or ""
        try:
            await callback.message.edit_text(
                base_text + f"\n\n{E_CROSS} Вы отменили сделку (Покупатель ошибся банком).",
                parse_mode="HTML"
            )
        except:
            await callback.message.answer("Вы отменили сделку (Покупатель ошибся банком).")

        try:
            await bot.send_message(
                deal['buyer_id'],
                f"{E_CROSS} <b>Продавец отменил сделку.</b>\n"
                "Причина: вы отправили средства на реквизиты другого банка.\n"
                "⚠️ Помните: средства, отправленные не на тот банк, не возвращаются.",
                parse_mode="HTML"
            )
        except:
            pass
    else:
        await callback.answer("Сделку нельзя отменить на этом этапе.", show_alert=True)
    await callback.answer()


@dp.callback_query(F.data.startswith("admin_cancel_"))
async def admin_cancel(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    deal_id = int(callback.data.split("_")[-1])
    deal = get_deal(deal_id)
    if deal and deal['status'] in ('pending', 'accepted', 'paid'):
        update_deal_status(deal_id, 'cancelled')
        base_text = callback.message.html_text or callback.message.text or ""
        try:
            await callback.message.edit_text(
                base_text + f"\n\n{E_CROSS} Вы отменили сделку.",
                parse_mode="HTML"
            )
        except:
            await callback.message.answer("Вы отменили сделку.")
        try:
            await bot.send_message(deal['buyer_id'], f"{E_CROSS} <b>Продавец отменил сделку #{deal_id}.</b>\nЕсли вы уже оплатили, свяжитесь с продавцом для возврата средств.", parse_mode="HTML")
        except:
            pass
    else:
        await callback.answer("Сделку нельзя отменить на этом этапе.", show_alert=True)
    await callback.answer()


@dp.callback_query(F.data == "contact_admin")
async def contact_admin(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.answer(f"{E_EDIT} Напишите ваше сообщение для продавца. Оно будет доставлено лично в чат.", reply_markup=get_nav_kb("cancel_deal"), parse_mode="HTML")
    await state.set_state(DealForm.chat_buyer)
    await callback.answer()


@dp.callback_query(F.data.startswith("contact_"))
async def contact_buyer(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    buyer_id = int(callback.data.split("_")[-1])
    await state.update_data(target_id=buyer_id)
    await callback.message.answer(f"{E_EDIT} Напишите сообщение для покупателя. Оно будет отправлено ему в чат.", parse_mode="HTML")
    await state.set_state(DealForm.chat_admin)
    await callback.answer()


@dp.message(DealForm.chat_buyer)
async def process_chat_buyer(message: types.Message, state: FSMContext):
    user_info = f"@{message.from_user.username}" if message.from_user.username else f"ID: {message.from_user.id}"
    try:
        await bot.forward_message(chat_id=ADMIN_ID, from_chat_id=message.chat.id, message_id=message.message_id)
        await bot.send_message(ADMIN_ID, f"{E_EDIT} Сообщение от клиента {user_info}", parse_mode="HTML")
    except:
        pass
    await message.answer("Сообщение отправлено продавцу.")
    await state.clear()


@dp.message(DealForm.chat_admin)
async def process_chat_admin(message: types.Message, state: FSMContext):
    data = await state.get_data()
    target_id = data.get('target_id')
    if target_id:
        try:
            await bot.send_message(target_id, f"{E_EDIT} <b>Сообщение от продавца:</b>\n\n{message.text}", parse_mode="HTML")
            await message.answer("Сообщение отправлено покупателю.")
        except:
            await message.answer("Не удалось отправить сообщение (возможно, пользователь заблокировал бота).")
    await state.clear()


@dp.message(DealForm.waiting_report, F.text, ~F.text.startswith('/'))
async def process_report(message: types.Message, state: FSMContext):
    user_info = f"@{message.from_user.username}" if message.from_user.username else f"ID: {message.from_user.id}"
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Связаться", callback_data=f"contact_{message.from_user.id}", icon_custom_emoji_id="5879841310902324730")],
        [InlineKeyboardButton(text="Забанить", callback_data=f"ban_{message.from_user.id}", icon_custom_emoji_id="5872829476143894491")]
    ])

    try:
        forwarded_msg = await bot.forward_message(chat_id=ADMIN_ID, from_chat_id=message.chat.id, message_id=message.message_id)
        await bot.send_message(
            ADMIN_ID,
            f"🚨 <b>Новая жалоба!</b>\nОт: {user_info}",
            reply_to_message_id=forwarded_msg.message_id,
            reply_markup=admin_kb,
            parse_mode="HTML"
        )
    except Exception:
        logging.exception("Error sending report")

    await message.answer("Спасибо за ваше обращение! Мы свяжемся с вами и решим вопрос в течение 1 часа.")
    await state.clear()


@dp.callback_query(F.data.startswith("delrev_"))
async def delete_review(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    review_id = int(callback.data.split("_")[-1])
    cursor.execute("DELETE FROM reviews WHERE id = %s", (review_id,))
    base_text = callback.message.html_text or callback.message.text or ""
    await callback.message.edit_text(base_text + "\n\n🗑 <b>Оценка удалена.</b>", parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data.startswith("ban_"))
async def ban_user(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    user_id = int(callback.data.split("_")[-1])
    cursor.execute("INSERT INTO banned_users (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user_id,))
    base_text = callback.message.html_text or callback.message.text or ""
    await callback.message.edit_text(base_text + f"\n\n{E_BAN} <b>Пользователь забанен.</b>", parse_mode="HTML")
    try:
        await bot.send_message(user_id, f"{E_BAN} Вы были заблокированы администратором за нарушение правил.", parse_mode="HTML")
    except:
        pass
    await callback.answer()


@dp.callback_query(F.data.startswith("rate_"))
async def process_rating(callback: types.CallbackQuery):
    rating = int(callback.data.split("_")[-1])
    user_id = callback.from_user.id

    cursor.execute("SELECT * FROM reviews WHERE user_id = %s", (user_id,))
    if cursor.fetchone():
        await callback.answer("Вы уже оставляли оценку!", show_alert=True)
        return

    cursor.execute("INSERT INTO reviews (user_id, rating) VALUES (%s, %s) RETURNING id", (user_id, rating))
    review_id = cursor.fetchone()['id']

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except:
        pass

    await callback.answer("Спасибо за ваш отзыв! ⭐", show_alert=True)

    user_info = f"@{callback.from_user.username}" if callback.from_user.username else f"ID: {user_id}"
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Удалить оценку", callback_data=f"delrev_{review_id}")],
        [InlineKeyboardButton(text="Забанить", callback_data=f"ban_{user_id}", icon_custom_emoji_id="5872829476143894491")]
    ])
    try:
        await bot.send_message(ADMIN_ID, f"{E_STAR} Новая оценка от {user_info}: {rating} звёзд!", reply_markup=admin_kb, parse_mode="HTML")
    except:
        pass


@dp.callback_query(F.data == "show_reviews")
async def show_reviews(callback: types.CallbackQuery):
    await cmd_review(callback.message)
    await callback.answer()


# ==================== ЛОВИМ ВСЁ ОСТАЛЬНОЕ ====================

@dp.message(F.text)
async def handle_text_review(message: types.Message):
    if message.text.startswith('/'):
        return

    cursor.execute("SELECT id FROM deals WHERE buyer_id = %s AND awaiting_review = 1 ORDER BY id DESC LIMIT 1", (message.from_user.id,))
    deal = cursor.fetchone()

    if deal:
        deal_id = deal['id']
        user_info = f"@{message.from_user.username}" if message.from_user.username else f"ID: {message.from_user.id}"

        admin_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Связаться", callback_data=f"contact_{message.from_user.id}", icon_custom_emoji_id="5879841310902324730")],
            [InlineKeyboardButton(text="Забанить", callback_data=f"ban_{message.from_user.id}", icon_custom_emoji_id="5872829476143894491")]
        ])
        try:
            forwarded_msg = await bot.forward_message(chat_id=ADMIN_ID, from_chat_id=message.chat.id, message_id=message.message_id)
            await bot.send_message(
                ADMIN_ID,
                f"📝 {E_CAT_ADMIN} <b>Отзыв к сделке #{deal_id}</b>\nОт: {user_info}",
                reply_to_message_id=forwarded_msg.message_id,
                reply_markup=admin_kb,
                parse_mode="HTML"
            )
        except Exception:
            logging.exception("Error sending review")

        cursor.execute("UPDATE deals SET awaiting_review = 0 WHERE id = %s", (deal_id,))

        await message.answer(f"Спасибо за ваш отзыв! {E_HEART}", parse_mode="HTML")
        return


@dp.errors()
async def on_error(event, exception):
    logging.exception(f"Ошибка в хендлере: {exception}")
    try:
        await bot.send_message(ADMIN_ID, f"⚠️ Ошибка в боте:\n<code>{exception}</code>", parse_mode="HTML")
    except:
        pass


async def handle(request):
    return web.Response(text="Bot is running!")


async def main():
    app = web.Application()
    app.router.add_get('/', handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', int(os.environ.get("PORT", 8080)))
    await site.start()

    try:
        await bot.set_my_commands([
            types.BotCommand(command="start", description="🏠 Главное меню"),
            types.BotCommand(command="buy", description="⭐ Купить звёзды"),
            types.BotCommand(command="chat", description="✏️ Связаться с продавцом"),
            types.BotCommand(command="review", description="👍 Оценить бота"),
            types.BotCommand(command="report", description="🚨 Жалоба / Поддержка"),
        ])
        print("Меню команд успешно установлено.")
    except Exception as e:
        print(f"Ошибка при установке меню команд: {e}")

    print("Бот запущен...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
