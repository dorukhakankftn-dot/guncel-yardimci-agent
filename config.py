import os

# === GitHub Models (GPT-4o) ===
GPT4O_ENDPOINT = "https://models.inference.ai.azure.com"
GPT4O_API_KEYS = [k for k in [
    os.environ.get("GITHUB_KEY_1", ""),
    os.environ.get("GITHUB_KEY_2", ""),
] if k]
MODEL_NAME = "gpt-4o"
MAX_TOKENS = 800  # Hızlı yanıt için azaltıldı

# === Telegram Bot ===
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")

# === Supabase (Hafıza) ===
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# === GitHub (Repo işlemleri) ===
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

# === Agent Ayarları ===
CONVERSATION_HISTORY_LIMIT = 10
ADMIN_CHAT_IDS = [int(x) for x in os.environ.get("ADMIN_CHAT_IDS", "").split(",") if x]

SYSTEM_PROMPT = """Sen kısa ve öz yanıt veren bir AI asistansın.
Kısa ve net yanıtlar ver. Gereksiz açıklamalar yapma.
Türkçe konuş."""
