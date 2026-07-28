import logging
import asyncio
import threading
import os
from flask import Flask
from telegram.ext import Application, CommandHandler, MessageHandler, filters
from telegram import Update

import config
from agent import AIAgent

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

agent = AIAgent()

# ============ FLASK (Render health check için) ============

flask_app = Flask(__name__)


@flask_app.route("/")
def health():
    return "OK", 200


@flask_app.route("/health")
def health_check():
    return "OK", 200


def run_flask():
    """Flask'ı ayrı thread'de çalıştır (Render PORT binding için)."""
    port = int(os.environ.get("PORT", 10000))
    flask_app.run(host="0.0.0.0", port=port)


# ============ TELEGRAM BOT ============

async def cmd_start(update, context):
    await update.message.reply_text("Çalışıyorum!")


async def cmd_help(update, context):
    await update.message.reply_text(
        "/start - Botu başlat\n"
        "/help - Yardım\n"
        "/reset - Geçmişi sıfırla\n"
        "/status - Durum\n"
        "/checkpoint - Durumu kaydet\n"
        "/resume - Kayıtlı durumdan devam\n"
        "/abort - İşlemi iptal et\n"
        "/continue - Devam et"
    )


async def cmd_reset(update, context):
    chat_id = update.message.chat_id
    if chat_id in agent.conversations:
        agent.conversations[chat_id].clear()
    await update.message.reply_text("Sıfırlandı.")


async def cmd_status(update, context):
    await update.message.reply_text(f"Model: {config.MODEL_NAME}\nDurum: Aktif ✓")


async def cmd_checkpoint(update, context):
    result = agent.save_checkpoint(update.message.chat_id)
    await update.message.reply_text(result)


async def cmd_resume(update, context):
    result = agent.load_checkpoint(update.message.chat_id)
    await update.message.reply_text(result)


async def cmd_abort(update, context):
    result = agent.set_abort(update.message.chat_id)
    await update.message.reply_text(result)


async def cmd_continue(update, context):
    reply = agent.process_message(update.message.chat_id, "devam")
    await update.message.reply_text(reply[:4000])


async def handle_message(update, context):
    try:
        reply = agent.process_message(update.message.chat_id, update.message.text)
        await update.message.reply_text(reply[:4000])
    except Exception as e:
        logger.error(f"Hata: {e}")
        await update.message.reply_text(f"Hata oluştu: {str(e)[:200]}")


async def start_bot():
    """Telegram bot polling başlat."""
    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("checkpoint", cmd_checkpoint))
    app.add_handler(CommandHandler("resume", cmd_resume))
    app.add_handler(CommandHandler("abort", cmd_abort))
    app.add_handler(CommandHandler("continue", cmd_continue))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)
    logger.info("Telegram bot başlatıldı!")

    # Keep alive
    while True:
        await asyncio.sleep(10)


if __name__ == "__main__":
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN ayarlanmamış!")
        exit(1)
    if not config.GPT4O_API_KEYS:
        logger.error("GITHUB_KEY_1 ayarlanmamış!")
        exit(1)

    # Flask'ı arka planda başlat (Render health check)
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    logger.info("Flask health check başlatıldı.")

    # Telegram bot'u başlat
    logger.info("Bot başlatılıyor...")
    asyncio.run(start_bot())
