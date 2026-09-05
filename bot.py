import asyncio
import ssl
import aiohttp
import matplotlib.pyplot as plt
import io
import os
import logging
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.client.session.aiohttp import AiohttpSession
from aiohttp import web
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from parser import get_usd_rub
from db import init_db, get_history, get_rates_for_chart, save_rate, get_last_rate

# ===== Настройка логирования =====
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ===== Переменные окружения =====
load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise ValueError("BOT_TOKEN не найден в .env")

dp = Dispatcher()

# ===== Хендлеры команд =====
@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    await message.answer(
        "Привет! Я бот курса USD.\n"
        "Команды:\n"
        "/today – курс сегодня\n"
        "/history – последние 10 записей\n"
        "/update – обновить курс в БД\n"
        "/chart [дней] – график за N дней (по умолчанию 30)\n"
        "/help – это сообщение"
    )

@dp.message(Command("help"))
async def help_cmd(message: types.Message):
    await start_cmd(message)  # то же, что и start

@dp.message(Command("today"))
async def today_cmd(message: types.Message):
    try:
        rate = get_usd_rub()
        if rate:
            save_rate(rate)
            await message.answer(f"1 USD = {rate:.2f} ₽")
        else:
            await message.answer("❌ Не удалось получить курс.")
    except Exception as e:
        logger.error(f"Ошибка в /today: {e}")
        await message.answer("⛔ Ошибка при получении курса, попробуй позже.")

@dp.message(Command("history"))
async def history_cmd(message: types.Message):
    rows = get_history(10)
    if not rows:
        await message.answer("История пуста.")
    else:
        text = "📋 Последние 10 записей:\n"
        for date, rate in rows:
            text += f"{date}: {rate:.2f} ₽\n"
        await message.answer(text)

@dp.message(Command("update"))
async def update_cmd(message: types.Message):
    try:
        rate = get_usd_rub()
        if rate is None:
            await message.answer("❌ Не удалось получить курс с сайта ЦБ")
            return
        save_rate(rate)
        await message.answer(f"✅ Курс сохранён: 1 USD = {rate:.2f} ₽")
    except Exception as e:
        logger.error(f"Ошибка в /update: {e}")
        await message.answer("⛔ Ошибка обновления курса.")

@dp.message(Command("chart"))
async def chart_cmd(message: types.Message):
    args = message.text.split()
    days = 30
    if len(args) > 1:
        try:
            days = int(args[1])
            if days <= 0 or days > 90:
                days = 30
        except ValueError:
            await message.answer("Укажите число дней цифрой, например /chart 14")
            return

    data = get_rates_for_chart(days)
    if not data:
        await message.answer("📭 Нет данных в БД. Сначала выполните /update.")
        return

    dates = [row[0] for row in data]
    rates = [float(row[1]) for row in data]

    plt.figure(figsize=(10, 5))
    plt.plot(dates, rates, marker='o', linestyle='-', color='blue')
    plt.title(f'Курс USD/RUB (последние {len(dates)} дней)')
    plt.xlabel('Дата')
    plt.ylabel('Курс, ₽')
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.xticks(rotation=45)
    plt.tight_layout()

    img_buf = io.BytesIO()
    plt.savefig(img_buf, format='png', dpi=100)
    img_buf.seek(0)
    plt.close()

    await message.answer_photo(
        photo=types.BufferedInputFile(img_buf.getvalue(), filename="chart.png"),
        caption=f"📈 Курс USD за последние {len(dates)} дней"
    )

# ===== Фоновое обновление курса (планировщик) =====
async def scheduled_update():
    try:
        rate = get_usd_rub()
        if rate is None:
            logger.warning("Автообновление: курс не получен")
            return
        old = get_last_rate()
        save_rate(rate)
        logger.info(f"Автообновление: 1 USD = {rate:.2f} ₽")
        # Если хочешь отправлять уведомление админу – раскомментируй и добавь ADMIN_CHAT_ID в .env
        # if old and abs(rate - old) > 1.5:
        #     await bot.send_message(ADMIN_CHAT_ID, f"⚠️ Курс изменился: {rate:.2f} ₽ (было {old:.2f})")
    except Exception as e:
        logger.error(f"Ошибка автообновления: {e}")

# ===== Веб-сервер для health-check (Render) =====
async def health_check(request):
    return web.Response(text="OK", status=200)

async def start_web_server():
    app = web.Application()
    app.router.add_get('/', health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    logger.info(f"🌐 Health-check сервер запущен на порту {port}")

# ===== Главная функция =====
async def main():
    init_db()
    logger.info("База данных инициализирована")

    # Планировщик
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        scheduled_update,
        CronTrigger(hour=10, minute=0),
        id="daily_rate_update"
    )
    scheduler.start()
    logger.info("⏰ Планировщик запущен, обновление в 10:00 ежедневно")

    # Настройка сессии aiogram
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    connector = aiohttp.TCPConnector(ssl=ssl_context)
    session = AiohttpSession()
    session._connector = connector
    bot = Bot(token=TOKEN, session=session)

    logger.info("Бот запущен и ждёт команды...")

    # Запускаем поллинг и веб-сервер параллельно
    try:
        await asyncio.gather(
            dp.start_polling(bot),
            start_web_server()
        )
    finally:
        await session.close()

if __name__ == "__main__":
    asyncio.run(main())