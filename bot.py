import asyncio
import os
import logging
import asyncpg
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton, LabeledPrice, PreCheckoutQuery

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://majestic-begonia-e39006.netlify.app")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
db_pool = None

async def init_db():
    global db_pool
    db_pool = await asyncpg.create_pool(DATABASE_URL, statement_cache_size=0)
    async with db_pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                full_name TEXT,
                username TEXT,
                iq_score INT DEFAULT 100,
                tests_completed INT DEFAULT 0,
                is_pro BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT NOW()
            );
        """)

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    user = message.from_user
    if db_pool:
        async with db_pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO users (user_id, full_name, username)
                VALUES ($1, $2, $3)
                ON CONFLICT (user_id) DO UPDATE SET full_name = $2, username = $3
            """, user.id, user.full_name, user.username)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🧠 IQ Testni Boshlash",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )],
        [InlineKeyboardButton(text="⭐️ PRO versiyani olish (50 Stars)", callback_data="buy_pro")]
    ])

    await message.answer(
        f"Salom, <b>{user.full_name}</b>! 👋\n\n"
        "<b>IQ Arena</b> — aql va mantiq darajangizni oshiruvchi intellektual platformaga xush kelibsiz!\n\n"
        "• 🧩 Mantiqiy va matematik testlar\n"
        "• ⚡️ Tezkor blits-sinovlar\n"
        "• 🏆 Umumiy reyting va do‘stlar bilan bellashuv\n\n"
        "Boshlash uchun quyidagi tugmani bosing 👇",
        parse_mode="HTML",
        reply_markup=kb
    )

@dp.callback_query(F.data == "buy_pro")
async def send_invoice(callback: types.CallbackQuery):
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title="IQ Arena PRO (1 Oylik)",
        description="Cheksiz testlar, barcha xato javoblarning batafsil tahlili va maxsus PRO nishoni.",
        payload="pro_1_month",
        currency="XTR",
        prices=[LabeledPrice(label="PRO Obuna", amount=50)]
    )
    await callback.answer()

@dp.pre_checkout_query()
async def process_pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(message: types.Message):
    if db_pool:
        async with db_pool.acquire() as conn:
            await conn.execute("UPDATE users SET is_pro = TRUE WHERE user_id = $1", message.from_user.id)
    await message.answer("🎉 Tabriklaymiz! Sizga <b>IQ Arena PRO</b> maqomi muvaffaqiyatli faollashtirildi!", parse_mode="HTML")

# Bulutli server (Render) botni 24/7 tirik saqlashi uchun kichik HTTP server
async def health_check(request):
    return web.Response(text="IQ Arena Bot is running 24/7!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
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