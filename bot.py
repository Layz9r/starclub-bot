import os
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "8685141497"))
PRIVAT_CARD = os.getenv("PRIVAT_CARD", "Додайте реквізити ПриватБанку в налаштуваннях")
PUMB_CARD = os.getenv("PUMB_CARD", "Додайте реквізити ПУМБ в налаштуваннях")

if not TOKEN or not ADMIN_ID:
    raise RuntimeError("Заповніть BOT_TOKEN та ADMIN_ID у змінних середовища.")

bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

PACKAGES = {
    13: 27,
    21: 35,
    50: 55,
    100: 83,
    250: 202,
    500: 388,
    1000: 770,
}

orders = {}
next_order_id = 1
user_states = {}

def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⭐ Купити зірки")],
            [KeyboardButton(text="📦 Мої замовлення"), KeyboardButton(text="💬 Підтримка")]
        ],
        resize_keyboard=True
    )

def package_keyboard():
    kb = InlineKeyboardBuilder()
    for qty, price in PACKAGES.items():
        kb.button(text=f"{qty} ⭐ — {price} грн", callback_data=f"pkg:{qty}")
    kb.adjust(2)
    return kb.as_markup()

def bank_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="ПриватБанк", callback_data="bank:privat")],
        [InlineKeyboardButton(text="ПУМБ", callback_data="bank:pumb")],
    ])

def admin_order_keyboard(order_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Підтвердити оплату", callback_data=f"approve:{order_id}"),
            InlineKeyboardButton(text="❌ Відхилити", callback_data=f"reject:{order_id}")
        ],
        [InlineKeyboardButton(text="📦 Позначити виконаним", callback_data=f"done:{order_id}")]
    ])

@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "⭐ <b>STARCLUB</b>\n"
        "Магазин Telegram Stars.\n\n"
        "Оберіть дію в меню нижче.",
        reply_markup=main_menu()
    )

@dp.message(F.text == "⭐ Купити зірки")
async def buy(message: Message):
    await message.answer("Оберіть кількість зірок:", reply_markup=package_keyboard())

@dp.callback_query(F.data.startswith("pkg:"))
async def choose_package(call: CallbackQuery):
    qty = int(call.data.split(":")[1])
    if qty not in PACKAGES:
        await call.answer("Такого пакета немає.", show_alert=True)
        return
    user_states[call.from_user.id] = {"qty": qty, "price": PACKAGES[qty], "step": "username"}
    await call.message.answer(
        f"Ви обрали <b>{qty} ⭐</b> за <b>{PACKAGES[qty]} грн</b>.\n\n"
        "Надішліть ваш Telegram @username (наприклад, @username)."
    )
    await call.answer()

@dp.message()
async def handle_message(message: Message):
    uid = message.from_user.id
    state = user_states.get(uid)

    if message.text == "📦 Мої замовлення":
        user_orders = [o for o in orders.values() if o["user_id"] == uid]
        if not user_orders:
            await message.answer("У вас поки немає замовлень.")
        else:
            lines = [f"№{o['id']} — {o['qty']} ⭐ — {o['price']} грн — {o['status']}" for o in user_orders]
            await message.answer("\n".join(lines))
        return

    if message.text == "💬 Підтримка":
        await message.answer("Якщо потрібна допомога, напишіть адміністратору магазину.")
        return

    if not state:
        return

    if state["step"] == "username":
        username = (message.text or "").strip()
        if not username.startswith("@") or len(username) < 3:
            await message.answer("Надішліть username у форматі @username.")
            return
        state["username"] = username
        state["step"] = "bank"
        await message.answer("Оберіть банк для оплати:", reply_markup=bank_keyboard())
        return

    if state["step"] == "receipt":
        if not message.photo:
            await message.answer("Будь ласка, надішліть квитанцію саме фотографією або скриншотом.")
            return
        global next_order_id
        order_id = next_order_id
        next_order_id += 1
        order = {
            "id": order_id,
            "user_id": uid,
            "username": state["username"],
            "qty": state["qty"],
            "price": state["price"],
            "bank": state["bank"],
            "status": "Очікує перевірки",
            "receipt_file_id": message.photo[-1].file_id
        }
        orders[order_id] = order
        user_states.pop(uid, None)

        caption = (
            f"🧾 <b>Нове замовлення №{order_id}</b>\n"
            f"Покупець: {message.from_user.full_name} (@{message.from_user.username or 'немає'})\n"
            f"ID покупця: <code>{uid}</code>\n"
            f"Username для отримання: {order['username']}\n"
            f"Кількість: <b>{order['qty']} ⭐</b>\n"
            f"Сума: <b>{order['price']} грн</b>\n"
            f"Банк: {order['bank']}\n"
            "Статус: Очікує перевірки"
        )
        await bot.send_photo(
            ADMIN_ID, order["receipt_file_id"],
            caption=caption,
            reply_markup=admin_order_keyboard(order_id)
        )
        await message.answer(
            f"Дякуємо! Квитанцію отримано. Замовлення №{order_id} передано адміністратору на перевірку.",
            reply_markup=main_menu()
        )
        return

@dp.callback_query(F.data.startswith("bank:"))
async def choose_bank(call: CallbackQuery):
    uid = call.from_user.id
    state = user_states.get(uid)
    if not state or state.get("step") != "bank":
        await call.answer("Спочатку оберіть пакет.", show_alert=True)
        return

    bank = call.data.split(":")[1]
    if bank == "privat":
        card = PRIVAT_CARD
        bank_name = "ПриватБанк"
    else:
        card = PUMB_CARD
        bank_name = "ПУМБ"

    state["bank"] = bank_name
    state["step"] = "receipt"
    await call.message.answer(
        f"💳 <b>Оплата через {bank_name}</b>\n\n"
        f"Картка: <code>{card}</code>\n"
        f"Сума до сплати: <b>{state['price']} грн</b>\n\n"
        "Після оплати надішліть сюди фото або скриншот квитанції.\n"
        "Не надсилайте PIN-код, CVV або паролі."
    )
    await call.answer()

@dp.callback_query(F.data.startswith(("approve:", "reject:", "done:")))
async def admin_action(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Ця кнопка доступна лише адміністратору.", show_alert=True)
        return

    action, raw_id = call.data.split(":")
    order_id = int(raw_id)
    order = orders.get(order_id)
    if not order:
        await call.answer("Замовлення не знайдено.", show_alert=True)
        return

    if action == "approve":
        order["status"] = "Оплату підтверджено — очікує видачі"
        await bot.send_message(
            order["user_id"],
            f"✅ Оплату за замовлення №{order_id} підтверджено!\n"
            f"Ваші {order['qty']} ⭐ будуть надіслані адміністратором вручну."
        )
        await call.answer("Оплату позначено підтвердженою.")
    elif action == "reject":
        order["status"] = "Оплату відхилено"
        await bot.send_message(
            order["user_id"],
            f"❌ Оплату за замовлення №{order_id} не вдалося підтвердити. "
            "Будь ласка, зв'яжіться з підтримкою."
        )
        await call.answer("Замовлення відхилено.")
    else:
        order["status"] = "Виконано"
        await bot.send_message(
            order["user_id"],
            f"🎉 Замовлення №{order_id} позначено виконаним. Дякуємо за покупку в STARCLUB!"
        )
        await call.answer("Замовлення позначено виконаним.")

    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
