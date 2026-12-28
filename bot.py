import asyncio
import logging
import os
import sqlite3
from decimal import Decimal
from html import escape

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    LabeledPrice, PreCheckoutQuery
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = 1749483152
CHANNEL_USERNAME = "@VipRent888"
CONTACT_USERNAME = "KissyJoy"
DB_PATH = "viprent888.sqlite3"

# Demo catalog. Replace these with your real available numbers.
# Prices are USD for each rental period.
DURATIONS = {
    "week": ("1 неделя", Decimal("5.00")),
    "month": ("1 месяц", Decimal("15.00")),
    "6months": ("6 месяцев", Decimal("50.00")),
    "year": ("1 год", Decimal("100.00")),
}
DEMO_NUMBERS = [
    "+888 0407 5934",
    "+888 0524 9679",
    "+888 0707 9542",
]

# Manual payment methods are completed with the operator in private messages.
MANUAL_METHODS = {
    "rub": "💳 Рубли",
    "usd": "💵 Доллары",
    "crypto": "💎 Криптовалюта",
}

logging.basicConfig(level=logging.INFO)
bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS numbers (
            phone TEXT PRIMARY KEY,
            active INTEGER NOT NULL DEFAULT 1
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            phone TEXT NOT NULL,
            duration TEXT NOT NULL,
            usd_price TEXT NOT NULL,
            method TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
        )""")
        count = conn.execute("SELECT COUNT(*) FROM numbers").fetchone()[0]
        if count == 0:
            conn.executemany("INSERT OR IGNORE INTO numbers(phone) VALUES (?)",
                             [(n,) for n in DEMO_NUMBERS])


def save_user(user):
    with db() as conn:
        conn.execute(
            "INSERT INTO users(user_id, username, first_name) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name",
            (user.id, user.username or "", user.first_name or "")
        )


async def subscribed(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(CHANNEL_USERNAME, user_id)
        return member.status not in ("left", "kicked")
    except Exception:
        # Bot must be an administrator in the channel for reliable membership checks.
        logging.exception("Could not check channel membership")
        return False


def subscription_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Подписаться на канал", url="https://t.me/VipRent888")],
        [InlineKeyboardButton(text="✅ Проверить подписку", callback_data="check_sub")]
    ])


def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📱 Каталог номеров", callback_data="catalog")],
        [InlineKeyboardButton(text="ℹ️ Как оформить аренду", callback_data="help")]
    ])


def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад в каталог", callback_data="catalog")]
    ])


async def show_catalog(target):
    with db() as conn:
        rows = conn.execute("SELECT phone FROM numbers WHERE active=1 ORDER BY phone").fetchall()
    if not rows:
        text = "📭 Сейчас свободных номеров нет. Попробуйте позже."
        kb = main_kb()
    else:
        text = "📱 <b>Каталог номеров +888</b>\n\nВыберите номер:"
        buttons = [[InlineKeyboardButton(text=f"{r['phone']} · от 5 USD",
                                         callback_data=f"num:{r['phone']}")] for r in rows]
        buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="home")])
        kb = InlineKeyboardMarkup(inline_keyboard=buttons)
    if isinstance(target, Message):
        await target.answer(text, reply_markup=kb)
    else:
        await target.message.edit_text(text, reply_markup=kb)


@dp.message(CommandStart())
async def start(message: Message):
    save_user(message.from_user)
    if not await subscribed(message.from_user.id):
        await message.answer(
            "👋 Добро пожаловать в <b>VipRent888</b>!\n\n"
            "Для доступа к каталогу сначала подпишитесь на наш канал.",
            reply_markup=subscription_kb()
        )
        return
    await message.answer(
        "👋 Добро пожаловать в <b>VipRent888</b>!\nВыберите нужный раздел:",
        reply_markup=main_kb()
    )


@dp.callback_query(F.data == "check_sub")
async def check_sub(call: CallbackQuery):
    if await subscribed(call.from_user.id):
        await call.message.edit_text("✅ Подписка подтверждена!\n\nВыберите раздел:", reply_markup=main_kb())
    else:
        await call.answer("Сначала подпишитесь на канал @VipRent888.", show_alert=True)


@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text("Главное меню VipRent888:", reply_markup=main_kb())


@dp.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    if not await subscribed(call.from_user.id):
        await call.message.edit_text("Для доступа подпишитесь на канал @VipRent888.",
                                     reply_markup=subscription_kb())
        return
    await show_catalog(call)


@dp.callback_query(F.data == "help")
async def help_page(call: CallbackQuery):
    await call.message.edit_text(
        "📌 <b>Как оформить аренду</b>\n\n"
        "1. Выберите номер.\n2. Выберите срок аренды.\n"
        "3. Выберите способ оплаты.\n4. Для завершения оформления напишите оператору @KissyJoy.\n\n"
        "Оплата и доступность номера подтверждаются оператором.",
        reply_markup=back_kb()
    )


@dp.callback_query(F.data.startswith("num:"))
async def choose_number(call: CallbackQuery):
    if not await subscribed(call.from_user.id):
        await call.message.edit_text("Для доступа подпишитесь на канал @VipRent888.",
                                     reply_markup=subscription_kb())
        return
    phone = call.data[4:]
    with db() as conn:
        exists = conn.execute("SELECT 1 FROM numbers WHERE phone=? AND active=1", (phone,)).fetchone()
    if not exists:
        await call.answer("Этот номер уже недоступен.", show_alert=True)
        return
    buttons = [
        [InlineKeyboardButton(text=f"⏱ {label} · ${price:.2f}",
                              callback_data=f"dur:{phone}|{key}")]
        for key, (label, price) in DURATIONS.items()
    ]
    buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="catalog")])
    await call.message.edit_text(
        f"📱 <b>{escape(phone)}</b>\n\nВыберите срок аренды:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )


def order_id(user_id, phone, duration, price, method):
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO orders(user_id, phone, duration, usd_price, method) VALUES (?, ?, ?, ?, ?)",
            (user_id, phone, duration, str(price), method)
        )
        return cur.lastrowid


def contact_text(phone, duration_label, price, method):
    return (
        "✅ <b>Заявка сформирована</b>\n\n"
        f"📱 Номер: <b>{escape(phone)}</b>\n"
        f"⏱ Срок: <b>{escape(duration_label)}</b>\n"
        f"💰 Цена: <b>${price:.2f}</b>\n"
        f"💳 Способ оплаты: <b>{escape(method)}</b>\n\n"
        f"Для завершения оформления напишите <a href='https://t.me/{CONTACT_USERNAME}'>@{CONTACT_USERNAME}</a>.\n"
        "Оператор подтвердит наличие номера и сообщит дальнейшие шаги."
    )


@dp.callback_query(F.data.startswith("dur:"))
async def choose_duration(call: CallbackQuery):
    payload = call.data[4:]
    phone, key = payload.rsplit("|", 1)
    if key not in DURATIONS:
        await call.answer("Неизвестный срок.", show_alert=True)
        return
    label, price = DURATIONS[key]
    buttons = [
        [InlineKeyboardButton(text="⭐ Telegram Stars", callback_data=f"pay:{phone}|{key}|stars")],
        [InlineKeyboardButton(text="💎 Криптовалюта", callback_data=f"pay:{phone}|{key}|crypto")],
        [InlineKeyboardButton(text="💵 Доллары", callback_data=f"pay:{phone}|{key}|usd")],
        [InlineKeyboardButton(text="💳 Рубли", callback_data=f"pay:{phone}|{key}|rub")],
        [InlineKeyboardButton(text="⬅️ Сроки", callback_data=f"num:{phone}")]
    ]
    await call.message.edit_text(
        f"📱 <b>{escape(phone)}</b>\n⏱ Срок аренды: <b>{label}</b>\n"
        f"💰 Базовая цена: <b>${price:.2f}</b>\n\nВыберите способ оплаты:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@dp.callback_query(F.data.startswith("pay:"))
async def choose_payment(call: CallbackQuery):
    payload = call.data[4:]
    phone, key, method = payload.rsplit("|", 2)
    if key not in DURATIONS:
        await call.answer("Неизвестный срок.", show_alert=True)
        return
    label, price = DURATIONS[key]

    if method == "stars":
        # Example conversion: 1 USD = 50 Stars. Adjust this rate in your settings.
        stars_amount = int(price * 50)
        await bot.send_invoice(
            chat_id=call.from_user.id,
            title=f"Аренда {phone}",
            description=f"Срок аренды: {label}. После оплаты свяжитесь с @{CONTACT_USERNAME}.",
            payload=f"rent|{phone}|{key}",
            currency="XTR",
            prices=[LabeledPrice(label=f"Аренда {label}", amount=stars_amount)],
            provider_token=""
        )
        await call.answer()
        return

    method_name = MANUAL_METHODS.get(method)
    if not method_name:
        await call.answer("Неизвестный способ оплаты.", show_alert=True)
        return
    oid = order_id(call.from_user.id, phone, label, price, method_name)
    await call.message.edit_text(
        contact_text(phone, label, price, method_name) + f"\n\n🧾 Номер заявки: <code>#{oid}</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"✉️ Написать @{CONTACT_USERNAME}",
                                  url=f"https://t.me/{CONTACT_USERNAME}")],
            [InlineKeyboardButton(text="📱 В каталог", callback_data="catalog")]
        ])
    )
    await call.answer()


@dp.pre_checkout_query()
async def pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def successful_payment(message: Message):
    payment = message.successful_payment
    payload = payment.invoice_payload
    try:
        _, phone, key = payload.split("|", 2)
        label, price = DURATIONS[key]
    except Exception:
        await message.answer("Оплата получена. Напишите оператору для уточнения заказа.")
        return
    oid = order_id(message.from_user.id, phone, label, price, "⭐ Telegram Stars (оплачено)")
    await message.answer(
        contact_text(phone, label, price, "⭐ Telegram Stars (оплачено)") +
        f"\n\n🧾 Номер заявки: <code>#{oid}</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=f"✉️ Написать @{CONTACT_USERNAME}",
                                  url=f"https://t.me/{CONTACT_USERNAME}")]
        ])
    )
    try:
        await bot.send_message(
            ADMIN_ID,
            f"⭐ Оплата Stars получена\nЗаявка #{oid}\nПользователь: {message.from_user.id}\n"
            f"Номер: {phone}\nСрок: {label}\nСумма: {payment.total_amount} Stars"
        )
    except Exception:
        logging.exception("Could not notify admin")


@dp.message(Command("stats"))
async def stats(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    with db() as conn:
        users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active = conn.execute("SELECT COUNT(*) FROM numbers WHERE active=1").fetchone()[0]
        orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    await message.answer(f"📊 <b>Статистика</b>\nПользователей: {users}\nАктивных номеров: {active}\nЗаявок: {orders}")


@dp.message(Command("send"))
async def broadcast(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    text_to_send = message.text.partition(" ")[2].strip()
    if not text_to_send:
        await message.answer("Использование: <code>/send Текст рассылки</code>")
        return
    with db() as conn:
        users = [r["user_id"] for r in conn.execute("SELECT user_id FROM users").fetchall()]
    sent = 0
    failed = 0
    for user_id in users:
        try:
            await bot.send_message(user_id, text_to_send)
            sent += 1
            await asyncio.sleep(0.04)
        except Exception:
            failed += 1
    await message.answer(f"✅ Рассылка завершена.\nОтправлено: {sent}\nНе доставлено: {failed}")


@dp.message(Command("addnumber"))
async def add_number(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    phone = message.text.partition(" ")[2].strip()
    if not phone.startswith("+888") or len(phone) < 8:
        await message.answer("Формат: <code>/addnumber +888 0407 5934</code>")
        return
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO numbers(phone, active) VALUES (?, 1)", (phone,))
    await message.answer(f"✅ Номер {escape(phone)} добавлен в каталог.")


@dp.message(Command("delnumber"))
async def del_number(message: Message):
    if message.from_user.id != ADMIN_ID:
        return
    phone = message.text.partition(" ")[2].strip()
    with db() as conn:
        cur = conn.execute("UPDATE numbers SET active=0 WHERE phone=?", (phone,))
    await message.answer("✅ Номер скрыт из каталога." if cur.rowcount else "Номер не найден.")


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Set BOT_TOKEN environment variable first.")
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
