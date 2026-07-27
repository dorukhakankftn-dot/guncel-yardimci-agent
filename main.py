import logging
import os
import json
from flask import Flask, request, Response
from telegram import Update, Bot
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import asyncio
import threading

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


# ============ TELEGRAM HANDLERS ============

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "🤖 Merhaba! Ben Güncel Yardımcı Agent.\n\n"
        "Yapabileceklerim:\n"
        "• Sorularını yanıtlama (GPT-4o)\n"
        "• Web araması\n"
        "• Kod çalıştırma (Python/Bash)\n"
        "• GitHub repo oluşturma ve kod push etme\n"
        "• Hafızama not kaydetme\n"
        "• Komple proje oluşturma\n\n"
        "Komutlar: /help /reset /secret /status"
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📋 Komutlar:\n"
        "/start - Başlat\n"
        "/help - Yardım\n"
        "/reset - Konuşma geçmişini sıfırla\n"
        "/secret <isim> <değer> - Secret kaydet\n"
        "/secrets - Kayıtlı secret isimlerini göster\n"
        "/status - Bot durumu\n\n"
        "🔧 Kurtarma Komutları:\n"
        "/continue - Agent takıldığında devam et\n"
        "/abort - Takılma durumunda işlemi iptal et\n"
        "/checkpoint - Konuşma durumunu kaydet\n"
        "/resume - Kayıtlı durumdan devam et\n\n"
        "💡 Örnekler:\n"
        "• 'Python ile fibonacci yaz ve çalıştır'\n"
        "• 'my-app adında GitHub repo oluştur'\n"
        "• 'Flask web app projesi oluştur ve push et'\n"
        "• 'Hafızana kaydet: benim adım Hakan'"
    )


async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    if chat_id in agent.conversations:
        agent.conversations[chat_id].clear()
    await update.message.reply_text("✅ Konuşma geçmişi sıfırlandı.")


async def cmd_secret(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    text = update.message.text.strip()
    parts = text.split(maxsplit=2)

    if len(parts) < 3:
        await update.message.reply_text(
            "Kullanım: /secret <isim> <değer>\n"
            "Örnek: /secret github_token ghp_xxxx"
        )
        return

    key_name = parts[1]
    key_value = parts[2]
    agent.store_secret(chat_id, key_name, key_value)

    try:
        await update.message.delete()
    except Exception:
        pass

    await context.bot.send_message(
        chat_id=chat_id,
        text=f"🔐 Secret kaydedildi: {key_name}\n(Mesajın güvenlik için silindi)"
    )


async def cmd_secrets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    if chat_id in agent.secrets and agent.secrets[chat_id]:
        keys = list(agent.secrets[chat_id].keys())
        await update.message.reply_text(
            f"🔑 Kayıtlı secret'lar ({len(keys)}):\n" +
            "\n".join(f"• {k}" for k in keys)
        )
    else:
        await update.message.reply_text("Henüz kayıtlı secret yok. /secret ile ekleyebilirsin.")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.message.chat_id
    history_len = len(agent.conversations.get(chat_id, []))
    secrets_count = len(agent.secrets.get(chat_id, {}))
    keys_active = len(agent.keys)

    await update.message.reply_text(
        f"📊 Bot Durumu:\n"
        f"• API Keys: {keys_active} aktif\n"
        f"• Konuşma geçmişi: {history_len} mesaj\n"
        f"• Kayıtlı secret: {secrets_count}\n"
        f"• Model: {config.MODEL_NAME}\n"
        f"• Supabase: {'Bağlı' if config.SUPABASE_URL else 'Yapılandırılmamış'}"
    )


# ============ KURTARMA KOMUTLARI ============

async def cmd_checkpoint(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Konuşma durumunu kaydet."""
    chat_id = update.message.chat_id
    result = agent.save_checkpoint(chat_id)
    await update.message.reply_text(result)


async def cmd_resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Kayıtlı durumdan devam et."""
    chat_id = update.message.chat_id
    result = agent.load_checkpoint(chat_id)
    await update.message.reply_text(result)


async def cmd_abort(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Takılma durumunda işlemi iptal et."""
    chat_id = update.message.chat_id
    result = agent.set_abort(chat_id)
    await update.message.reply_text(result)


async def cmd_continue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Agent takıldığında devam etmesini söyle."""
    chat_id = update.message.chat_id
    
    # Continue için özel mesaj ekleyip işle
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    
    reply = agent.process_message(chat_id, "/continue devam et")
    
    if len(reply) > 4000:
        for i in range(0, len(reply), 4000):
            await update.message.reply_text(reply[i:i+4000])
    else:
        await update.message.reply_text(f"🔄 {reply}")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_message = update.message.text
    chat_id = update.message.chat_id

    logger.info(f"[{chat_id}] Mesaj: {user_message[:50]}")

    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    reply = agent.process_message(chat_id, user_message)

    if len(reply) > 4000:
        for i in range(0, len(reply), 4000):
            await update.message.reply_text(reply[i:i+4000])
    else:
        await update.message.reply_text(reply)


# ============ FLASK ROUTES ============

@app.route("/")
def health():
    """Health check endpoint."""
    global telegram_app
    status = "OK" if telegram_app else "Bot not initialized"
    return f"Bot is {status}", 200


@app.route("/webhook", methods=["POST"])
def webhook():
    """Telegram webhook endpoint."""
    global telegram_app, loop
    if telegram_app is None:
        logger.error("Bot not initialized!")
        return "Bot not initialized", 500

    update_data = request.get_json(force=True)
    update = Update.de_json(update_data, telegram_app.bot)

    if update:
        logger.info(f"Webhook received: {update}")
        # Process update in the async loop and wait for it
        try:
            future = asyncio.run_coroutine_threadsafe(
                telegram_app.process_update(update), loop
            )
            future.result(timeout=10)  # Wait max 10 seconds
        except Exception as e:
            logger.error(f"Error processing update: {e}")
            return "Error", 500
    
    return "OK", 200


@app.route("/webhook_info", methods=["GET"])
def webhook_info():
    """Debug: Check webhook status."""
    global telegram_app
    if telegram_app is None:
        return {"error": "Bot not initialized"}, 500
    
    try:
        webhook_info = telegram_app.bot.get_webhook_info()
        return {
            "url": webhook_info.url,
            "has_custom_certificate": webhook_info.has_custom_certificate,
            "pending_updates": webhook_info.pending_updates,
        }
    except Exception as e:
        return {"error": str(e)}, 500


@app.route("/set_webhook", methods=["POST"])
def set_webhook():
    """Debug: Manually set webhook URL."""
    global telegram_app, loop
    if telegram_app is None:
        return {"error": "Bot not initialized"}, 500
    
    data = request.get_json or {}
    url = data.get("url")
    
    if not url:
        url = os.environ.get("RENDER_EXTERNAL_URL", "")
        if url:
            url = url.rstrip("/") + "/webhook"
    
    if not url:
        return {"error": "No URL provided"}, 400
    
    try:
        asyncio.run_coroutine_threadsafe(
            telegram_app.bot.set_webhook(url=url), loop
        ).result(timeout=10)
        return {"success": True, "url": url}
    except Exception as e:
        return {"error": str(e)}, 500


# ============ SETUP ============

async def setup_telegram():
    """Telegram uygulamasını başlat ve webhook ayarla."""
    global telegram_app

    telegram_app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    telegram_app.add_handler(CommandHandler("start", cmd_start))
    telegram_app.add_handler(CommandHandler("help", cmd_help))
    telegram_app.add_handler(CommandHandler("reset", cmd_reset))
    telegram_app.add_handler(CommandHandler("secret", cmd_secret))
    telegram_app.add_handler(CommandHandler("secrets", cmd_secrets))
    telegram_app.add_handler(CommandHandler("status", cmd_status))
    # Kurtarma komutları
    telegram_app.add_handler(CommandHandler("checkpoint", cmd_checkpoint))
    telegram_app.add_handler(CommandHandler("resume", cmd_resume))
    telegram_app.add_handler(CommandHandler("abort", cmd_abort))
    telegram_app.add_handler(CommandHandler("continue", cmd_continue))
    telegram_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    await telegram_app.initialize()
    await telegram_app.start()

    # Webhook URL'yi ayarla
    webhook_url = os.environ.get("RENDER_EXTERNAL_URL", "")
    if webhook_url:
        webhook_url = webhook_url.rstrip("/") + "/webhook"
        await telegram_app.bot.set_webhook(url=webhook_url)
        logger.info(f"Webhook ayarlandı: {webhook_url}")
    else:
        logger.warning("RENDER_EXTERNAL_URL ayarlanmamış! Polling moduna geçiliyor...")
        # v20+ polling - use create_task for non-blocking
        asyncio.create_task(_run_polling(telegram_app))


async def _run_polling(app):
    """Polling mode runner."""
    try:
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)
    except Exception as e:
        logger.error(f"Polling error: {e}")


def run_async_loop():
    """Async event loop'u ayrı thread'de çalıştır."""
    global loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(setup_telegram())
    loop.run_forever()


# ============ MAIN ============

if __name__ == "__main__":
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN ayarlanmamış!")
        exit(1)
    if not config.GPT4O_API_KEYS:
        logger.error("GitHub API key'leri ayarlanmamış!")
        exit(1)

    # Start async loop in background thread
    async_thread = threading.Thread(target=run_async_loop, daemon=True)
    async_thread.start()

    # Give it time to initialize
    import time
    time.sleep(3)

    # Start Flask
    port = int(os.environ.get("PORT", 10000))
    logger.info(f"Flask server starting on port {port}")
    app.run(host="0.0.0.0", port=port)
