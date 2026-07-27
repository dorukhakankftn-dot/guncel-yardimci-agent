import logging
import os
import json
from flask import Flask, request, jsonify
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackContext
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

import config
from agent import AIAgent

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

agent = AIAgent()
app = Flask(__name__)

# Telegram application (global)
telegram_app = None
loop = None

# Thread pool for blocking operations
executor = ThreadPoolExecutor(max_workers=5)


# ============ TELEGRAM HANDLERS ============

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "🤖 Merhaba! Ben Güncel Yardımcı Agent.\n\n"
        "Yapabileceklerim:\n"
        "• Sorularını yanıtlama (GPT-4o)\n"
        "• Web araması\n"
        "• Kod çalıştırma (Python/Bash)\n"
        "• GitHub repo oluşturma ve kod push etme\n\n"
        "Komutlar: /help /reset /status"
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📋 Komutlar:\n"
        "/start - Başlat\n"
        "/help - Yardım\n"
        "/reset - Konuşma geçmişini sıfırla\n"
        "/status - Bot durumu\n\n"
        "🔧 Kurtarma:\n"
        "/continue - Devam et\n"
        "/abort - İptal et\n"
        "/checkpoint - Kaydet\n"
        "/resume - Geri yükle"
    )


async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    if chat_id in agent.conversations:
        agent.conversations[chat_id].clear()
    await update.message.reply_text("✅ Sıfırlandı.")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    history_len = len(agent.conversations.get(chat_id, []))
    await update.message.reply_text(
        f"📊 Durum:\n"
        f"• Geçmiş: {history_len} mesaj\n"
        f"• Model: {config.MODEL_NAME}"
    )


async def cmd_checkpoint(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    result = agent.save_checkpoint(chat_id)
    await update.message.reply_text(result)


async def cmd_resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    result = agent.load_checkpoint(chat_id)
    await update.message.reply_text(result)


async def cmd_abort(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    result = agent.set_abort(chat_id)
    await update.message.reply_text(result)


async def cmd_continue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    await update.message.reply_text("⏳ İşleniyor...")
    loop.run_in_executor(executor, _process_message_sync, chat_id, "/continue devam et", context, update.message.message_id)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_message = update.message.text
    chat_id = update.message.chat_id
    logger.info(f"[{chat_id}] {user_message[:50]}")
    
    # Hemen "yazıyor" göster
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    
    # Blocking işlemi thread pool'da çalıştır
    loop.run_in_executor(executor, _process_message_sync, chat_id, user_message, context, update.message.message_id)


def _process_message_sync(chat_id: int, user_message: str, context: CallbackContext, reply_to: int):
    """Senkron mesaj işleme - thread pool'dan çağrılır."""
    try:
        reply = agent.process_message(chat_id, user_message)
        # Yanıtı async olarak gönder
        asyncio.run_coroutine_threadsafe(
            _send_reply(context, chat_id, reply, reply_to),
            loop
        )
    except Exception as e:
        logger.error(f"İşleme hatası: {e}")
        asyncio.run_coroutine_threadsafe(
            _send_reply(context, chat_id, f"⚠️ Hata: {e}", reply_to),
            loop
        )


async def _send_reply(context: CallbackContext, chat_id: int, reply: str, reply_to: int):
    """Yanıtı gönder."""
    try:
        if len(reply) > 4000:
            for i in range(0, len(reply), 4000):
                await context.bot.send_message(chat_id=chat_id, text=reply[i:i+4000], reply_to_message_id=reply_to)
                reply_to = None  # Sadece ilk mesaj reply olsun
        else:
            await context.bot.send_message(chat_id=chat_id, text=reply, reply_to_message_id=reply_to)
    except Exception as e:
        logger.error(f"Yanıt gönderme hatası: {e}")


# ============ FLASK ROUTES ============

@app.route("/")
def health():
    global telegram_app
    return f"OK - {'Bot çalışıyor' if telegram_app else 'Bot hazırlanıyor'}", 200


@app.route("/webhook", methods=["POST"])
def webhook():
    """Telegram webhook."""
    global telegram_app, loop
    if telegram_app is None:
        return "Bot hazırlanıyor...", 503

    try:
        update_data = request.get_json(force=True)
        if not update_data:
            return "OK", 200
            
        update = Update.de_json(update_data, telegram_app.bot)
        if update:
            asyncio.run_coroutine_threadsafe(
                telegram_app.process_update(update),
                loop
            )
        return "OK", 200
    except Exception as e:
        logger.error(f"Webhook hatası: {e}")
        return "Error", 500


@app.route("/debug")
def debug():
    """Debug endpoint."""
    global telegram_app
    info = {"bot_initialized": telegram_app is not None}
    if telegram_app:
        try:
            wh = telegram_app.bot.get_webhook_info()
            info["webhook_url"] = wh.url
            info["pending_updates"] = wh.pending_updates
        except:
            pass
    return jsonify(info)


# ============ SETUP ============

async def setup():
    """Bot başlat."""
    global telegram_app

    telegram_app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    telegram_app.add_handler(CommandHandler("start", cmd_start))
    telegram_app.add_handler(CommandHandler("help", cmd_help))
    telegram_app.add_handler(CommandHandler("reset", cmd_reset))
    telegram_app.add_handler(CommandHandler("status", cmd_status))
    telegram_app.add_handler(CommandHandler("checkpoint", cmd_checkpoint))
    telegram_app.add_handler(CommandHandler("resume", cmd_resume))
    telegram_app.add_handler(CommandHandler("abort", cmd_abort))
    telegram_app.add_handler(CommandHandler("continue", cmd_continue))
    telegram_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    await telegram_app.initialize()
    await telegram_app.start()

    # Webhook ayarla
    webhook_url = os.environ.get("RENDER_EXTERNAL_URL", "")
    if webhook_url:
        webhook_url = webhook_url.rstrip("/") + "/webhook"
        await telegram_app.bot.set_webhook(url=webhook_url)
        logger.info(f"✅ Webhook: {webhook_url}")
    else:
        logger.warning("Webhook URL yok! Polling...")
        asyncio.create_task(_polling())


async def _polling():
    """Polling modu."""
    global telegram_app
    try:
        await telegram_app.updater.start_polling(drop_pending_updates=True)
    except Exception as e:
        logger.error(f"Polling hatası: {e}")


def run_loop():
    """Event loop."""
    global loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(setup())
    loop.run_forever()


# ============ MAIN ============

if __name__ == "__main__":
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN yok!")
        exit(1)
    if not config.GPT4O_API_KEYS:
        logger.error("GPT4O_API_KEY yok!")
        exit(1)

    # Event loop ayrı thread'de
    threading.Thread(target=run_loop, daemon=True).start()
    
    import time
    time.sleep(2)

    port = int(os.environ.get("PORT", 10000))
    logger.info(f"🌐 Port {port}'de çalışıyor")
    app.run(host="0.0.0.0", port=port)
