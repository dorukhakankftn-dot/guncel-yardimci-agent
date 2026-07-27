import json
import logging
import time
import pickle
import os
from collections import deque
from openai import OpenAI

import config
from tools import (
    web_search, execute_code,
    github_create_repo, github_push_file,
    memory_save, memory_search,
    create_project,
)

logger = logging.getLogger(__name__)

# Checkpoint directory
CHECKPOINT_DIR = os.path.join(os.path.dirname(__file__), ".checkpoints")
os.makedirs(CHECKPOINT_DIR, exist_ok=True)

# ============ TOOL TANIMLARI ============

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "İnternette arama yapar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Arama sorgusu"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "execute_code",
            "description": "Python veya Bash kodu çalıştırır ve çıktıyı döndürür.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Çalıştırılacak kod"},
                    "language": {"type": "string", "enum": ["python", "bash"], "description": "Kod dili"},
                },
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github_create_repo",
            "description": "GitHub'da yeni bir repo oluşturur.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Repo adı"},
                    "description": {"type": "string", "description": "Repo açıklaması"},
                    "private": {"type": "boolean", "description": "Gizli repo mu"},
                    "token": {"type": "string", "description": "GitHub token (opsiyonel, kullanıcı verirse)"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github_push_file",
            "description": "GitHub repo'ya dosya yükler/push eder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {"type": "string", "description": "Repo (owner/repo formatında)"},
                    "path": {"type": "string", "description": "Dosya yolu (örn: src/main.py)"},
                    "content": {"type": "string", "description": "Dosya içeriği"},
                    "message": {"type": "string", "description": "Commit mesajı"},
                    "token": {"type": "string", "description": "GitHub token (opsiyonel)"},
                },
                "required": ["repo", "path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_save",
            "description": "Hafızaya bilgi kaydeder (Supabase). Sonra hatırlanabilir.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "Anahtar/başlık (örn: kullanıcı_adı, proje_notu)"},
                    "value": {"type": "string", "description": "Kaydedilecek değer/bilgi"},
                },
                "required": ["key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_search",
            "description": "Hafızada arama yapar. Daha önce kaydedilen bilgileri bulur.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Aranacak kelime/konu"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_project",
            "description": "Çoklu dosyadan oluşan bir proje oluşturur ve GitHub'a push eder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Proje/repo adı"},
                    "files": {
                        "type": "object",
                        "description": "Dosya adı -> içerik sözlüğü. Örn: {'main.py': 'print(1)', 'README.md': '# Proje'}",
                    },
                    "token": {"type": "string", "description": "GitHub token (opsiyonel)"},
                },
                "required": ["name", "files"],
            },
        },
    },
]


# ============ TOOL ÇAĞRI FONKSİYONLARI ============

def _call_tool(name: str, args: dict, chat_id: int) -> str:
    """Tool'u çağır ve sonuç döndür."""
    if name == "web_search":
        return web_search(args.get("query", ""))
    elif name == "execute_code":
        return execute_code(args.get("code", ""), args.get("language", "python"))
    elif name == "github_create_repo":
        return github_create_repo(
            args.get("name", ""),
            args.get("description", ""),
            args.get("private", False),
            args.get("token"),
        )
    elif name == "github_push_file":
        return github_push_file(
            args.get("repo", ""),
            args.get("path", ""),
            args.get("content", ""),
            args.get("message", "Add file"),
            args.get("token"),
        )
    elif name == "memory_save":
        return memory_save(chat_id, args.get("key", ""), args.get("value", ""))
    elif name == "memory_search":
        return memory_search(chat_id, args.get("query", ""))
    elif name == "create_project":
        return create_project(
            args.get("name", ""),
            args.get("files", {}),
            args.get("token"),
        )
    return f"Bilinmeyen araç: {name}"


# ============ AGENT SINIFI ============

class AIAgent:
    def __init__(self):
        self.keys = list(config.GPT4O_API_KEYS)
        self.key_index = 0
        self.conversations: dict[int, deque] = {}
        self.secrets: dict[int, dict] = {}  # chat_id -> {key_name: value}
        self.checkpoints: dict[int, list] = {}  # chat_id -> saved checkpoint messages
        self.abort_flags: dict[int, bool] = {}  # chat_id -> abort flag
        self.client = self._make_client()

    def _checkpoint_path(self, chat_id: int) -> str:
        """Get checkpoint file path for a chat."""
        return os.path.join(CHECKPOINT_DIR, f"checkpoint_{chat_id}.pkl")

    def save_checkpoint(self, chat_id: int) -> str:
        """Konuşma durumunu kaydet."""
        if chat_id not in self.conversations:
            return "Kaydedilecek konuşma yok."
        
        try:
            checkpoint_data = {
                "conversation": list(self.conversations[chat_id]),
                "secrets": self.secrets.get(chat_id, {}),
                "timestamp": time.time(),
            }
            path = self._checkpoint_path(chat_id)
            with open(path, "wb") as f:
                pickle.dump(checkpoint_data, f)
            self.checkpoints[chat_id] = list(self.conversations[chat_id])
            msg_count = len(checkpoint_data["conversation"])
            return f"✅ Checkpoint kaydedildi! ({msg_count} mesaj)"
        except Exception as e:
            return f"Checkpoint kaydetme hatası: {e}"

    def load_checkpoint(self, chat_id: int) -> str:
        """Kayıtlı durumdan devam et."""
        try:
            path = self._checkpoint_path(chat_id)
            if not os.path.exists(path):
                return "Kayıtlı checkpoint bulunamadı."
            
            with open(path, "rb") as f:
                data = pickle.load(f)
            
            # Mevcut konuşmayı yedekle
            old_messages = list(self.conversations.get(chat_id, []))
            
            # Checkpoint'i yükle
            self.conversations[chat_id] = deque(data["conversation"], maxlen=config.CONVERSATION_HISTORY_LIMIT)
            if chat_id in data.get("secrets", {}):
                if chat_id not in self.secrets:
                    self.secrets[chat_id] = {}
                self.secrets[chat_id].update(data["secrets"])
            
            msg_count = len(self.conversations[chat_id])
            return f"✅ Checkpoint yüklendi! ({msg_count} mesaj geri yüklendi)\n⚠️ Eski konuşma geçmişi korundu."
        except Exception as e:
            return f"Checkpoint yükleme hatası: {e}"

    def set_abort(self, chat_id: int) -> str:
        """Takılma durumunda iptal bayrağı ayarla."""
        self.abort_flags[chat_id] = True
        return "🚫 İşlem iptal edildi. Bir sonraki mesajda agent devam edecek."

    def check_abort(self, chat_id: int) -> bool:
        """Abort bayrağını kontrol et ve resetle."""
        if self.abort_flags.get(chat_id, False):
            self.abort_flags[chat_id] = False
            return True
        return False

    def _make_client(self) -> OpenAI:
        return OpenAI(
            base_url=config.GPT4O_ENDPOINT,
            api_key=self.keys[self.key_index] if self.keys else "dummy",
        )

    def _rotate_key(self):
        if len(self.keys) > 1:
            self.key_index = (self.key_index + 1) % len(self.keys)
            self.client = self._make_client()
            logger.info(f"Key rotasyonu -> key {self.key_index + 1}")

    def _call_llm(self, messages, tools=None, retry=0):
        """LLM çağrısı. Rate limit'te key döndürür."""
        try:
            kwargs = {
                "model": config.MODEL_NAME,
                "messages": messages,
                "max_tokens": config.MAX_TOKENS,
                "temperature": 0.7,
                "timeout": 30,  # 30 saniye timeout
            }
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            return self.client.chat.completions.create(**kwargs)
        except Exception as e:
            err_str = str(e)
            if ("429" in err_str or "rate" in err_str.lower()) and retry < len(self.keys):
                logger.warning(f"Rate limit, key döndürülüyor (deneme {retry+1})")
                self._rotate_key()
                time.sleep(1)
                return self._call_llm(messages, tools, retry + 1)
            logger.error(f"LLM hatası: {e}")
            raise

    def store_secret(self, chat_id: int, key: str, value: str):
        """Kullanıcının verdiği secret'ı bellekte tutar (session boyunca)."""
        if chat_id not in self.secrets:
            self.secrets[chat_id] = {}
        self.secrets[chat_id][key] = value

    def process_message(self, chat_id: int, user_message: str) -> str:
        """Kullanıcı mesajını işle ve yanıt döndür."""
        if chat_id not in self.conversations:
            self.conversations[chat_id] = deque(maxlen=config.CONVERSATION_HISTORY_LIMIT)

        self.conversations[chat_id].append({"role": "user", "content": user_message})

        # Mesajları hazırla
        system_content = config.SYSTEM_PROMPT
        
        # Abort bayrağını kontrol et
        was_aborted = self.check_abort(chat_id)
        if was_aborted:
            system_content += "\n\n[ÖNEMLİ: Önceki işlem iptal edildi! Mevcut durumu özetle ve devam et.]"
        
        # Continue komutu kontrolü
        if user_message.lower().startswith("/continue") or user_message.lower() == "devam":
            system_content += "\n\n[DEVAM ET: Önceki işlemi tamamla veya mevcut durumu özetle.]"
        
        # Kullanıcının kayıtlı secret'larını system prompt'a ekle
        if chat_id in self.secrets and self.secrets[chat_id]:
            secret_info = "\n\nKullanıcının kayıtlı anahtarları (gerektiğinde kullan):\n"
            for k, v in self.secrets[chat_id].items():
                secret_info += f"- {k}: {v}\n"
            system_content += secret_info

        messages = [{"role": "system", "content": system_content}]
        messages.extend(list(self.conversations[chat_id]))

        try:
            # İlk LLM çağrısı
            response = self._call_llm(messages, tools=TOOLS_SCHEMA)
            choice = response.choices[0]
            assistant_msg = choice.message

            # Tool call döngüsü (max 3 iterasyon)
            iterations = 0
            while assistant_msg.tool_calls and iterations < 3:
                # Her iterasyonda abort kontrolü
                if self.check_abort(chat_id):
                    logger.info(f"[{chat_id}] Abort detected in loop, breaking")
                    break
                    
                iterations += 1
                messages.append(assistant_msg.model_dump())

                for tool_call in assistant_msg.tool_calls:
                    fn_name = tool_call.function.name
                    fn_args = json.loads(tool_call.function.arguments)
                    logger.info(f"Tool: {fn_name}({list(fn_args.keys())})")

                    result = _call_tool(fn_name, fn_args, chat_id)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": str(result)[:3000],  # Çıktıyı sınırla
                    })

                # Tekrar LLM çağır
                response = self._call_llm(messages, tools=TOOLS_SCHEMA)
                choice = response.choices[0]
                assistant_msg = choice.message

            reply = assistant_msg.content or "İşlem tamamlandı."
            self.conversations[chat_id].append({"role": "assistant", "content": reply})
            return reply

        except Exception as e:
            logger.error(f"Mesaj işleme hatası: {e}")
            return f"Hata oluştu: {e}"
