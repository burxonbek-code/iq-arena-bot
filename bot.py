import asyncio
import os
import logging
import html
import asyncpg
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    WebAppInfo,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://majestic-begonia-e39006.netlify.app")

CHANNEL_USERNAME = "@iq_arena_uz"
CHANNEL_URL = "https://t.me/iq_arena_uz"

ADMIN_ID = 5877584214
CARD_NUMBER = "9860160129378982"
CARD_HOLDER = "Q.Burxonbek"
PRO_PRICE = "9 900 so‘m"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
db_pool = None


class PaymentState(StatesGroup):
    waiting_receipt = State()


async def init_db():
    global db_pool
    db_pool = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=1,
        max_size=5,
        statement_cache_size=0,
    )
    async with db_pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                full_name TEXT,
                username TEXT,
                iq_score INT DEFAULT 100,
                eq_score INT DEFAULT 0,
                proc_score INT DEFAULT 0,
                tests_completed INT DEFAULT 0,
                is_pro BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT NOW()
            );
        """)
        # Eski jadval bo'lsa, yangi ustunlarni xavfsiz qo'shish
        await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS eq_score INT DEFAULT 0;")
        await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS proc_score INT DEFAULT 0;")


async def is_subscribed(user_id: int) -> bool:
    if user_id == ADMIN_ID:
        return True
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_USERNAME, user_id=user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception as e:
        logging.warning(f"Obuna tekshirishda xatolik: {e}")
        return True


def sub_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 Kanalga a’zo bo‘lish", url=CHANNEL_URL)],
            [InlineKeyboardButton(text="✅ A’zo bo‘ldim (Tekshirish)", callback_data="check_sub")],
        ]
    )


def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🧠 IQ Testni Boshlash",
                    web_app=WebAppInfo(url=WEBAPP_URL),
                )
            ],
            [
                InlineKeyboardButton(text="🏆 Top Reyting", callback_data="top_players"),
                InlineKeyboardButton(text="👤 Mening Profilim", callback_data="my_profile"),
            ],
            [
                InlineKeyboardButton(
                    text=f"💎 PRO versiyani olish ({PRO_PRICE})",
                    callback_data="buy_pro",
                )
            ],
            [
                InlineKeyboardButton(text="ℹ️ Qoidalar va yordam", callback_data="help_info")
            ],
        ]
    )


def back_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🧠 IQ Testni Boshlash",
                    web_app=WebAppInfo(url=WEBAPP_URL),
                )
            ],
            [InlineKeyboardButton(text="🔙 Asosiy menyu", callback_data="back_home")],
        ]
    )


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    if db_pool:
        async with db_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO users (user_id, full_name, username)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id) DO UPDATE SET full_name = $2, username = $3
                """,
                user.id,
                user.full_name,
                user.username,
            )

    safe_name = html.escape(user.full_name)

    if not await is_subscribed(user.id):
        await message.answer(
            f"Salom, <b>{safe_name}</b>! 👋\n\n"
            "<b>IQ Arena</b> platformasidan foydalanish uchun avval rasmiy kanalimizga a’zo bo‘ling.\n\n"
            "A’zo bo‘lgach, pastdagi <b>«✅ A’zo bo‘ldim»</b> tugmasini bosing 👇",
            parse_mode="HTML",
            reply_markup=sub_kb(),
        )
        return

    # Agar foydalanuvchi ?start=buy_pro orqali Mini App'dan kelgan bo'lsa
    args = message.text.split(maxsplit=1)
    if len(args) > 1 and args[1] == "buy_pro":
        await send_payment_instructions(message.chat.id, state)
        return

    await message.answer(
        f"Salom, <b>{safe_name}</b>! 👋\n\n"
        "<b>IQ Arena</b> — aql, emotsional intellekt va shaxsiyat tahlili maydoniga xush kelibsiz!\n\n"
        "• 🧩 300+ savolli IQ test (10 daqiqalik imtihon va Battle)\n"
        "• 🎭 EQ — His-tuyg‘ularni boshqarish testi\n"
        "• ⏳ Prokrastinatsiya va «Siz qanday insonsiz?» tahlili\n\n"
        "Boshlash uchun quyidagi tugmani bosing 👇",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )


@dp.callback_query(F.data == "check_sub")
async def cb_check_sub(callback: types.CallbackQuery):
    if not await is_subscribed(callback.from_user.id):
        await callback.answer("❌ Siz hali kanalga a’zo bo‘lmadingiz!", show_alert=True)
        return

    safe_name = html.escape(callback.from_user.full_name)
    await callback.message.edit_text(
        f"Rahmat, <b>{safe_name}</b>! Obuna tasdiqlandi ✅\n\n"
        "<b>IQ Arena</b> — intellektual maydonga xush kelibsiz!\n\n"
        "Boshlash uchun quyidagi tugmani bosing 👇",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@dp.callback_query(F.data == "back_home")
async def cb_back_home(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    safe_name = html.escape(callback.from_user.full_name)
    await callback.message.edit_text(
        f"Salom, <b>{safe_name}</b>! 👋\n\n"
        "<b>IQ Arena</b> — aql, emotsional intellekt va shaxsiyat tahlili maydoniga xush kelibsiz!\n\n"
        "Boshlash uchun quyidagi tugmani bosing 👇",
        parse_mode="HTML",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


async def build_top_text() -> str:
    if not db_pool:
        return "⚠️ Ma'lumotlar bazasi bilan aloqa yo'q."

    async with db_pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT full_name, iq_score, tests_completed, is_pro
            FROM users
            ORDER BY iq_score DESC, tests_completed DESC
            LIMIT 10
            """
        )

    if not rows:
        return "🏆 Hozircha reytingda o‘yinchilar yo‘q. Birinchi bo‘ling!"

    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 <b>IQ ARENA — TOP 10 O‘YINCHILAR</b>\n"]
    for idx, row in enumerate(rows):
        rank = medals[idx] if idx < 3 else f"<b>{idx + 1}.</b>"
        name = html.escape(row["full_name"] or "Noma'lum")
        pro_badge = " 💎" if row["is_pro"] else ""
        lines.append(
            f"{rank} {name}{pro_badge} — <b>{row['iq_score']} IQ</b> ({row['tests_completed']} ta test)"
        )

    return "\n".join(lines)


@dp.message(Command("top"))
async def cmd_top(message: types.Message):
    if not await is_subscribed(message.from_user.id):
        await message.answer("Avval kanalimizga a’zo bo‘ling 👇", reply_markup=sub_kb())
        return
    text = await build_top_text()
    await message.answer(text, parse_mode="HTML", reply_markup=back_menu_kb())


@dp.callback_query(F.data == "top_players")
async def cb_top(callback: types.CallbackQuery):
    text = await build_top_text()
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_menu_kb())
    await callback.answer()


@dp.callback_query(F.data == "my_profile")
async def cb_profile(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if not db_pool:
        await callback.answer("Baza bilan aloqa yo'q", show_alert=True)
        return

    async with db_pool.acquire() as conn:
        user_row = await conn.fetchrow(
            "SELECT full_name, iq_score, eq_score, proc_score, tests_completed, is_pro FROM users WHERE user_id = $1",
            user_id,
        )
        rank = await conn.fetchval(
            "SELECT COUNT(*) + 1 FROM users WHERE iq_score > (SELECT iq_score FROM users WHERE user_id = $1)",
            user_id,
        )

    if not user_row:
        await callback.answer("Profil topilmadi, /start bosing.", show_alert=True)
        return

    name = html.escape(user_row["full_name"] or callback.from_user.full_name)
    status = "💎 PRO Obunachi (Barcha bo‘limlar ochiq)" if user_row["is_pro"] else "🔹 Oddiy (Bepul)"
    eq_txt = f"{user_row['eq_score']}%" if user_row["eq_score"] else "Topshirilmagan"
    proc_txt = f"{user_row['proc_score']}%" if user_row["proc_score"] else "Topshirilmagan"

    text = (
        f"👤 <b>SHAXSIY PROFIL</b>\n\n"
        f"• <b>Ism:</b> {name}\n"
        f"• <b>IQ daraja:</b> {user_row['iq_score']} ball\n"
        f"• <b>EQ daraja:</b> {eq_txt}\n"
        f"• <b>Prokrastinatsiya:</b> {proc_txt}\n"
        f"• <b>Yechilgan testlar:</b> {user_row['tests_completed']} ta\n"
        f"• <b>Umumiy o‘rin:</b> #{rank}\n"
        f"• <b>Maqom:</b> {status}"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_menu_kb())
    await callback.answer()


HELP_TEXT = (
    "ℹ️ <b>IQ ARENA — QOIDALAR VA YORDAM</b>\n\n"
    "1️⃣ <b>IQ Test:</b> 10 ta savolga 10 daqiqa vaqt beriladi. Test davomida javoblar yashirin bo‘ladi, yakunda umumiy IQ ballingiz hisoblanadi.\n"
    "2️⃣ <b>Bosqichlar:</b> IQ → EQ → Prokrastinatsiya → «Siz qanday insonsiz?» to‘liq tahlili.\n"
    "3️⃣ <b>💎 PRO versiya (9 900 so‘m):</b> Barcha qulflangan testlar va shaxsiyat tahlili darhol ochiladi + reytingda maxsus 💎 nishon.\n\n"
    "Rasmiy kanal: @iq_arena_uz"
)


@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(HELP_TEXT, parse_mode="HTML", reply_markup=back_menu_kb())


@dp.callback_query(F.data == "help_info")
async def cb_help(callback: types.CallbackQuery):
    await callback.message.edit_text(HELP_TEXT, parse_mode="HTML", reply_markup=back_menu_kb())
    await callback.answer()


# --- HUMO / PAYNET ORQALI TO'LOV QISMI ---
async def send_payment_instructions(chat_id: int, state: FSMContext):
    await state.set_state(PaymentState.waiting_receipt)
    cancel_kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="back_home")]]
    )
    await bot.send_message(
        chat_id=chat_id,
        text=(
            f"💎 <b>IQ ARENA PRO — TO‘LOV MA’LUMOTLARI</b>\n\n"
            f"• <b>To‘lov summasi:</b> <code>{PRO_PRICE}</code>\n"
            f"• <b>Humo karta raqami:</b> <code>{CARD_NUMBER}</code>\n"
            f"<i>(Karta raqami ustiga bossangiz avtomatik nusxalanadi)</i>\n"
            f"• <b>Karta egasi:</b> {CARD_HOLDER}\n\n"
            f"📌 <b>Qo‘llanma:</b>\n"
            f"1. Paynet, Click, Payme yoki Uzum orqali yuqoridagi kartaga <b>{PRO_PRICE}</b> o‘tkazing.\n"
            f"2. To‘lov cheki (skrinshot yoki PDF)ni <b>shu chatga rasm qilib yuboring</b>.\n\n"
            f"⏳ Admin tasdiqlashi bilan PRO maqomi va barcha yopiq testlar darhol ochiladi!"
        ),
        parse_mode="HTML",
        reply_markup=cancel_kb,
    )


@dp.callback_query(F.data == "buy_pro")
async def cb_buy_pro(callback: types.CallbackQuery, state: FSMContext):
    await send_payment_instructions(callback.from_user.id, state)
    await callback.answer()


@dp.message(PaymentState.waiting_receipt, F.photo | F.document)
async def handle_receipt(message: types.Message, state: FSMContext):
    user = message.from_user
    await state.clear()

    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Tasdiqlash (PRO berish)",
                    callback_data=f"approve_pro:{user.id}",
                ),
                InlineKeyboardButton(
                    text="❌ Rad etish",
                    callback_data=f"reject_pro:{user.id}",
                ),
            ]
        ]
    )

    caption = (
        f"💳 <b>YANGI TO‘LOV CHEKI KELDI!</b>\n\n"
        f"• <b>Foydalanuvchi:</b> {html.escape(user.full_name)}\n"
        f"• <b>Username:</b> @{user.username or 'yo‘q'}\n"
        f"• <b>ID:</b> <code>{user.id}</code>\n"
        f"• <b>Summa:</b> {PRO_PRICE}"
    )

    if message.photo:
        await bot.send_photo(
            chat_id=ADMIN_ID,
            photo=message.photo[-1].file_id,
            caption=caption,
            parse_mode="HTML",
            reply_markup=admin_kb,
        )
    elif message.document:
        await bot.send_document(
            chat_id=ADMIN_ID,
            document=message.document.file_id,
            caption=caption,
            parse_mode="HTML",
            reply_markup=admin_kb,
        )

    await message.answer(
        "✅ <b>Chekingiz adminga yuborildi!</b>\n\n"
        "To‘lov tekshirilgach (odatda 1–5 daqiqa ichida), sizga PRO maqomi faollashtirilgani haqida xabar keladi.",
        parse_mode="HTML",
        reply_markup=back_menu_kb(),
    )


@dp.message(PaymentState.waiting_receipt)
async def handle_wrong_receipt(message: types.Message):
    await message.answer(
        "⚠️ Iltimos, to‘lov chekining <b>rasmini (skrinshot)</b> yoki <b>PDF faylini</b> yuboring.\n"
        "Bekor qilish uchun /start bosing.",
        parse_mode="HTML",
    )


@dp.callback_query(F.data.startswith("approve_pro:"))
async def cb_approve_pro(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    target_id = int(callback.data.split(":")[1])

    if db_pool:
        async with db_pool.acquire() as conn:
            await conn.execute("UPDATE users SET is_pro = TRUE WHERE user_id = $1", target_id)

    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n✅ <b>TASDIQLANDI! PRO yoqildi.</b>",
        parse_mode="HTML",
    )
    await callback.answer("PRO muvaffaqiyatli faollashtirildi!", show_alert=True)

    try:
        await bot.send_message(
            chat_id=target_id,
            text=(
                "🎉 <b>Tabriklaymiz! To‘lovingiz tasdiqlandi!</b>\n\n"
                "Sizga <b>IQ Arena PRO</b> 💎 maqomi faollashtirildi.\n"
                "Endi ilovadagi <b>EQ</b>, <b>Prokrastinatsiya</b> va <b>«Siz qanday insonsiz?»</b> bo‘limlarining barchasi ochiq!"
            ),
            parse_mode="HTML",
            reply_markup=main_menu_kb(),
        )
    except Exception as e:
        logging.error(f"Foydalanuvchiga xabar yuborishda xatolik: {e}")


@dp.callback_query(F.data.startswith("reject_pro:"))
async def cb_reject_pro(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    target_id = int(callback.data.split(":")[1])

    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n❌ <b>RAD ETILDI.</b>",
        parse_mode="HTML",
    )
    await callback.answer("To'lov rad etildi.")

    try:
        await bot.send_message(
            chat_id=target_id,
            text=(
                "❌ <b>To‘lov cheki tasdiqlanmadi.</b>\n\n"
                "Sababi: mablag‘ kartaga kelib tushmagan yoki chek noto‘g‘ri yuborilgan.\n"
                "Qayta urinish uchun «💎 PRO versiyani olish» tugmasini bosing."
            ),
            parse_mode="HTML",
            reply_markup=main_menu_kb(),
        )
    except Exception:
        pass


# --- MINI APP (NETLIFY) UCHUN API ENDPOINTLAR ---
def cors_headers():
    return {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }


async def handle_options(request):
    return web.Response(status=204, headers=cors_headers())


async def health_check(request):
    return web.Response(text="IQ Arena Bot is running 24/7!", headers=cors_headers())


async def api_get_user(request):
    user_id_str = request.query.get("user_id")
    if not user_id_str or not user_id_str.isdigit() or not db_pool:
        return web.json_response(
            {"iq_score": 100, "eq_score": 0, "proc_score": 0, "tests_completed": 0, "is_pro": False},
            headers=cors_headers(),
        )
    user_id = int(user_id_str)
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT iq_score, eq_score, proc_score, tests_completed, is_pro FROM users WHERE user_id = $1",
            user_id,
        )
    if not row:
        return web.json_response(
            {"iq_score": 100, "eq_score": 0, "proc_score": 0, "tests_completed": 0, "is_pro": False},
            headers=cors_headers(),
        )
    return web.json_response(dict(row), headers=cors_headers())


async def api_save_result(request):
    try:
        data = await request.json()
        user_id = int(data.get("user_id", 0))
        test_type = data.get("type")
        score = int(data.get("score", 0))
        full_name = str(data.get("full_name", "O'yinchi"))[:100]

        if user_id and db_pool:
            async with db_pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO users (user_id, full_name)
                    VALUES ($1, $2)
                    ON CONFLICT (user_id) DO NOTHING
                    """,
                    user_id,
                    full_name,
                )
                if test_type == "iq":
                    await conn.execute(
                        """
                        UPDATE users
                        SET iq_score = GREATEST(iq_score, $2),
                            tests_completed = tests_completed + 1
                        WHERE user_id = $1
                        """,
                        user_id,
                        score,
                    )
                elif test_type == "eq":
                    await conn.execute(
                        "UPDATE users SET eq_score = $2, tests_completed = tests_completed + 1 WHERE user_id = $1",
                        user_id,
                        score,
                    )
                elif test_type == "proc":
                    await conn.execute(
                        "UPDATE users SET proc_score = $2, tests_completed = tests_completed + 1 WHERE user_id = $1",
                        user_id,
                        score,
                    )
        return web.json_response({"ok": True}, headers=cors_headers())
    except Exception as e:
        logging.error(f"API save error: {e}")
        return web.json_response({"ok": False}, status=400, headers=cors_headers())


async def start_web_server():
    app = web.Application()
    app.router.add_route("OPTIONS", "/{tail:.*}", handle_options)
    app.router.add_get("/", health_check)
    app.router.add_get("/api/user", api_get_user)
    app.router.add_post("/api/save", api_save_result)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()


async def main():
    await init_db()
    await start_web_server()
    logging.info("Bot bulutli serverda ishga tushdi!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
