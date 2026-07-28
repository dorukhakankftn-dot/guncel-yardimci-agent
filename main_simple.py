import logging
import os
import time
import asyncio
import threading
from flask import Flask
import httpx

import config
from agent import AIAgent

logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

agent = AIAgent()

# ============ FLASK APP ============

app = Flask(__name__)


@app.route("/")
def health():
    return "OK", 200


@app.route("/health")
def health_check():
    return "OK", 200


# ============ TELEGRAM BOT (httpx ile manuel polling) ============

BOT_API = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"


def telegram_send(chat_id, text):
    """Mesaj gönder."""
    try:
        httpx.post(
            f"{BOT_API}/sendMessage",
            json={"chat_id": chat_id, "text": text[:4000]},
            timeout=10,
        )
    except Exception as e:
        logger.error(f"Mesaj gönderme hatası: {e}")


def handle_update(update):
    """Gelen update'i işle."""
    try:
        message = update.get("message", {})
        if not message:
            return

        chat_id = message.get("chat", {}).get("id")
        text = message.get("text", "")
        if not chat_id or not text:
            return

        # Komutlar
        if text == "/start":
            telegram_send(chat_id, "Çalışıyorum!")
        elif text == "/help":
            telegram_send(chat_id, "/start /help /reset /status /checkpoint /resume /abort")
        elif text == "/reset":
            if chat_id in agent.conversations:
                agent.conversations[chat_id].clear()
            telegram_send(chat_id, "Sıfırlandı.")
        elif text == "/status":
            telegram_send(chat_id, f"Model: {config.MODEL_NAME}\nDurum: Aktif")
        elif text == "/checkpoint":
            telegram_send(chat_id, agent.save_checkpoint(chat_id))
        elif text == "/resume":
            telegram_send(chat_id, agent.load_checkpoint(chat_id))
        elif text == "/abort":
            telegram_send(chat_id, agent.set_abort(chat_id))
        elif not text.startswith("/"):
            # Normal mesaj - agent'a gönder
            reply = agent.process_message(chat_id, text)
            telegram_send(chat_id, reply)

    except Exception as e:
        logger.error(f"Update işleme hatası: {e}")


def polling_loop():
    """Manuel long polling döngüsü."""
    offset = 0
    logger.info("Telegram polling başlatıldı.")

    # Önce eski update'leri temizle
    try:
        resp = httpx.get(
            f"{BOT_API}/getUpdates",
            params={"offset": -1, "timeout": 0},
            timeout=10,
        )
        data = resp.json()
        if data.get("ok") and data.get("result"):
            offset = data["result"][-1]["update_id"] + 1
            logger.info(f"Eski update'ler temizlendi, offset: {offset}")
    except Exception as e:
        logger.warning(f"İlk getUpdates hatası: {e}")

    while True:
        try:
            resp = httpx.get(
                f"{BOT_API}/getUpdates",
                params={"offset": offset, "timeout": 25},
                timeout=30,
            )
            data = resp.json()

            if data.get("ok"):
                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    handle_update(update)

        except httpx.TimeoutException:
            continue
        except Exception as e:
            logger.error(f"Polling hatası: {e}")
            time.sleep(3)


# ============ BAŞLATMA ============

def start_bot_thread():
    """Bot polling'i arka plan thread'inde başlat."""
    time.sleep(2)  # Flask'ın bind etmesini bekle
    polling_loop()


# Bot thread'ini başlat
if config.TELEGRAM_BOT_TOKEN and config.GPT4O_API_KEYS:
    bot_thread = threading.Thread(target=start_bot_thread, daemon=True)
    bot_thread.start()
    logger.info("Bot thread başlatıldı.")
else:
    logger.warning("Token eksik, bot başlatılmadı.")


# ============ MAIN ============

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    logger.info(f"Flask başlatılıyor port {port}...")
    app.run(host="0.0.0.0", port=port)
