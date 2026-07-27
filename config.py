import os

# === GitHub Models (GPT-4o) ===
GPT4O_ENDPOINT = "https://models.inference.ai.azure.com"
GPT4O_API_KEYS = [k for k in [
    os.environ.get("GITHUB_KEY_1", ""),
    os.environ.get("GITHUB_KEY_2", ""),
] if k]
MODEL_NAME = "gpt-4o"
MAX_TOKENS = 1500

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

SYSTEM_PROMPT = """Sen güçlü bir AI asistansın. Görevlerin:
1. Sorulara akıllıca yanıt ver
2. Web araması yap (web_search)
3. Python/Bash kodu çalıştır (execute_code)
4. GitHub'da repo oluştur ve kod push et (github_create_repo, github_push_file)
5. Hafızana not kaydet ve hatırla (memory_save, memory_search)
6. Proje dosyaları oluştur (create_project)

Kısa ve öz yanıt ver. Türkçe konuş. Kullanıcı sana secret/token verirse güvenli şekilde kullan, başkasıyla paylaşma."""
