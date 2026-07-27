import logging
import asyncio
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram import Update

import config
from agent import AIAgent

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

agent = AIAgent()


async def start_bot():
    """Polling ile çalışan bot."""
    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    
    # Handlers
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("checkpoint", cmd_checkpoint))
    app.add_handler(CommandHandler("resume", cmd_resume))
    app.add_handler(CommandHandler("abort", cmd_abort))
    app.add_handler(CommandHandler("continue", cmd_continue))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Initialize
    await app.initialize()
    await app.start()
    
    # Start polling - DON'T AWAIT, run in background
    app.updater.start_polling(drop_pending_updates=True)
    print("Bot baslatildi!")
    
    # Keep running
    stop = asyncio.Event()
    await stop.wait()


# Handlers
async def cmd_start(update, context): await update.message.reply_text("Calisiyorum!")
async def cmd_help(update, context): await update.message.reply_text("/start /help /reset /status /checkpoint /resume /abort /continue")
async def cmd_reset(update, context):
    if update.message.chat_id in agent.conversations:
        agent.conversations[update.message.chat_id].clear()
    await update.message.reply_text("Sifirlandi")

async def cmd_status(update, context):
    await update.message.reply_text(f"Model: {config.MODEL_NAME}")

async def cmd_checkpoint(update, context):
    await update.message.reply_text(agent.save_checkpoint(update.message.chat_id))

async def cmd_resume(update, context):
    await update.message.reply_text(agent.load_checkpoint(update.message.chat_id))

async def cmd_abort(update, context):
    await update.message.reply_text(agent.set_abort(update.message.chat_id))

async def cmd_continue(update, context):
    reply = agent.process_message(update.message.chat_id, "devam")
    await update.message.reply_text(reply[:4000])

async def handle_message(update, context):
    try:
        reply = agent.process_message(update.message.chat_id, update.message.text)
        await update.message.reply_text(reply[:4000])
    except Exception as e:
        logger.error(f"Hata: {e}")
        await update.message.reply_text(f"Hata: {str(e)[:200]}")


if __name__ == "__main__":
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN yok!")
        exit(1)
    if not config.GPT4O_API_KEYS:
        logger.error("GPT4O_API_KEY yok!")
        exit(1)
    
    logger.info("Basliyor...")
    asyncio.run(start_bot())
