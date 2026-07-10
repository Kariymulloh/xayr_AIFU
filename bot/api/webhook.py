"""
Vercel Serverless Function — Telegram Webhook Handler
Bu fayl Telegram'dan kelgan update'larni qabul qilib bot'ga uzatadi.
"""
import os
import sys
import json
import asyncio
import logging

# Vercel environment uchun path sozlash
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Update

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def process_update(update_data: dict):
    """Bot va Dispatcher yaratib, bitta update'ni qayta ishlaydi."""
    # bot.py dagi barcha handler'larni import qilish
    import bot as bot_module

    # DB ni ishga tushirish
    bot_module.init_db()

    # Bot va Dispatcher yaratish
    storage = MemoryStorage()
    dp = bot_module.dp
    telegram_bot = bot_module.bot

    # Update'ni parse qilish va qayta ishlash
    update = Update.model_validate(update_data)
    await dp.feed_update(bot=telegram_bot, update=update)


def handler(request, context=None):
    """
    Vercel HTTP handler — POST so'rovlarni qabul qiladi.
    Vercel Python runtime uchun WSGI-style handler.
    """
    # Faqat POST so'rovlarni qabul qilish
    if request.method != "POST":
        return {
            "statusCode": 200,
            "body": json.dumps({"status": "Bot is running!"}),
            "headers": {"Content-Type": "application/json"}
        }

    # Secret token tekshirish (xavfsizlik uchun)
    secret_token = os.environ.get("WEBHOOK_SECRET", "")
    if secret_token:
        received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if received != secret_token:
            return {
                "statusCode": 403,
                "body": json.dumps({"error": "Forbidden"}),
                "headers": {"Content-Type": "application/json"}
            }

    try:
        # Request body'ni parse qilish
        body = request.body
        if isinstance(body, bytes):
            body = body.decode("utf-8")
        update_data = json.loads(body)

        # Async event loop yaratish va update'ni qayta ishlash
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(process_update(update_data))
        finally:
            loop.close()

        return {
            "statusCode": 200,
            "body": json.dumps({"ok": True}),
            "headers": {"Content-Type": "application/json"}
        }

    except Exception as e:
        logger.error(f"Error processing update: {e}", exc_info=True)
        return {
            "statusCode": 200,  # Telegram'ga har doim 200 qaytarish kerak
            "body": json.dumps({"ok": False, "error": str(e)}),
            "headers": {"Content-Type": "application/json"}
        }
