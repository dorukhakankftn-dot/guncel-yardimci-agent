# Güncel Yardımcı Agent

Telegram üzerinden çalışan, GPT-4o destekli çok yetenekli AI agent.

## Özellikler

| Yetenek | Açıklama |
|---------|----------|
| GPT-4o Sohbet | GitHub Models ücretsiz tier, 2 key rotasyonlu |
| Web Araması | DuckDuckGo Instant Answer API |
| Kod Çalıştırma | Python ve Bash, 30s timeout |
| GitHub Repo | Repo oluşturma, dosya push etme |
| Proje Oluşturma | Çoklu dosyalı proje oluşturup GitHub'a push |
| Hafıza | Supabase ile kalıcı not/bilgi kaydetme |
| Secret Yönetimi | Güvenli token/key saklama (session bazlı) |

## Kurulum

### Ortam Değişkenleri

`.env.example` dosyasını referans al. Render.com'da Environment Variables olarak ekle.

**Zorunlu:**
- `TELEGRAM_BOT_TOKEN` - @BotFather'dan
- `GITHUB_KEY_1` - GitHub Models PAT (Models: Read-only)

**Opsiyonel:**
- `GITHUB_KEY_2` - İkinci key (rate limit aşma)
- `GITHUB_TOKEN` - Repo işlemleri için PAT
- `SUPABASE_URL` - Hafıza için Supabase URL
- `SUPABASE_KEY` - Supabase service role key
- `ADMIN_CHAT_IDS` - Admin Telegram ID'leri

### Render.com Deploy

1. render.com'a GitHub ile giriş yap
2. New Web Service > Bu repo'yu seç
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python main.py`
5. Environment Variables ekle
6. Free tier seç, deploy et

### Supabase Hafıza Tablosu

Supabase SQL Editor'da çalıştır:

```sql
CREATE TABLE memory (
  id BIGSERIAL PRIMARY KEY,
  chat_id BIGINT NOT NULL,
  key TEXT NOT NULL,
  value TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_memory_chat_id ON memory(chat_id);
CREATE INDEX idx_memory_key ON memory USING gin(key gin_trgm_ops);
```

## Telegram Komutları

| Komut | Açıklama |
|-------|----------|
| /start | Botu başlat |
| /help | Yardım |
| /reset | Konuşma geçmişini sıfırla |
| /secret isim değer | Secret kaydet |
| /secrets | Kayıtlı secret listesi |
| /status | Bot durumu |

## Kullanım Örnekleri

- "Python ile web scraper yaz ve çalıştır"
- "my-project adında repo oluştur ve içine Flask app koy"
- "Hafızana kaydet: API key'im şu"
- "Daha önce ne kaydetmiştim hatırla"
- "Bu GitHub token'ı kullanarak yeni proje oluştur: ghp_xxx"
