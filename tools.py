import subprocess
import logging
import urllib.request
import urllib.parse
import json
import os
import base64

import config

logger = logging.getLogger(__name__)


# ============ WEB ARAMA ============

def web_search(query: str) -> str:
    """DuckDuckGo Instant Answer API ile web araması."""
    logger.info(f"Web araması: {query}")
    try:
        url = "https://api.duckduckgo.com/?q={}&format=json&no_html=1&skip_disambig=1".format(
            urllib.parse.quote(query)
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        results = []
        if data.get("Abstract"):
            results.append(f"Özet: {data['Abstract']}")
            if data.get("AbstractURL"):
                results.append(f"Kaynak: {data['AbstractURL']}")
        if data.get("Answer"):
            results.append(f"Cevap: {data['Answer']}")
        for i, topic in enumerate(data.get("RelatedTopics", [])[:5]):
            if isinstance(topic, dict) and "Text" in topic:
                results.append(f"{i+1}. {topic['Text'][:200]}")
        if results:
            return "\n".join(results)
        return f"'{query}' için detaylı sonuç bulunamadı."
    except Exception as e:
        return f"Web araması hatası: {e}"


# ============ KOD ÇALIŞTIRMA ============

def execute_code(code: str, language: str = "python") -> str:
    """Python veya Bash kodu çalıştırır."""
    logger.info(f"Kod çalıştırma ({language})")
    try:
        if language == "python":
            cmd = ["python3", "-c", code]
        elif language == "bash":
            cmd = ["bash", "-c", code]
        else:
            return f"Desteklenmeyen dil: {language}"
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        output = result.stdout
        if result.returncode != 0:
            output += "\nHATA:\n" + result.stderr
        if len(output) > 2000:
            output = output[:1997] + "..."
        return output.strip() or "(Çıktı yok)"
    except subprocess.TimeoutExpired:
        return "Zaman aşımı (30s)."
    except Exception as e:
        return f"Hata: {e}"


# ============ GITHUB İŞLEMLERİ ============

def _github_headers(token: str = None) -> dict:
    t = token or config.GITHUB_TOKEN
    return {
        "Authorization": f"token {t}",
        "Content-Type": "application/json",
        "User-Agent": "AgentBot/1.0",
    }


def github_create_repo(name: str, description: str = "", private: bool = False, token: str = None) -> str:
    """GitHub'da yeni repo oluşturur."""
    logger.info(f"GitHub repo oluşturma: {name}")
    try:
        data = json.dumps({
            "name": name,
            "description": description,
            "private": private,
            "auto_init": True,
        }).encode()
        req = urllib.request.Request(
            "https://api.github.com/user/repos",
            data=data,
            headers=_github_headers(token),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode())
        return f"Repo oluşturuldu: {result['html_url']}"
    except Exception as e:
        return f"Repo oluşturma hatası: {e}"


def github_push_file(repo: str, path: str, content: str, message: str = "Add file", token: str = None) -> str:
    """GitHub repo'ya dosya push eder. repo: 'owner/repo' formatında."""
    logger.info(f"GitHub push: {repo}/{path}")
    try:
        encoded = base64.b64encode(content.encode()).decode()
        data = json.dumps({
            "message": message,
            "content": encoded,
        }).encode()
        url = f"https://api.github.com/repos/{repo}/contents/{path}"
        req = urllib.request.Request(
            url, data=data, headers=_github_headers(token), method="PUT"
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode())
        return f"Dosya yüklendi: {result['content']['html_url']}"
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        if "sha" in body:
            return "Dosya zaten mevcut. Güncellemek için SHA gerekli."
        return f"Push hatası: {e.code} - {body[:200]}"
    except Exception as e:
        return f"Push hatası: {e}"


# ============ HAFIZA (SUPABASE) ============

def _supabase_headers() -> dict:
    return {
        "apikey": config.SUPABASE_KEY,
        "Authorization": f"Bearer {config.SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }


def memory_save(chat_id: int, key: str, value: str) -> str:
    """Supabase'e not/hafıza kaydeder."""
    if not config.SUPABASE_URL or not config.SUPABASE_KEY:
        return "Supabase yapılandırılmamış."
    logger.info(f"Hafıza kaydet: {key}")
    try:
        data = json.dumps({
            "chat_id": chat_id,
            "key": key,
            "value": value,
        }).encode()
        url = f"{config.SUPABASE_URL}/rest/v1/memory"
        req = urllib.request.Request(url, data=data, headers=_supabase_headers(), method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
        return f"Hafızaya kaydedildi: {key}"
    except Exception as e:
        return f"Hafıza kaydetme hatası: {e}"


def memory_search(chat_id: int, query: str) -> str:
    """Supabase'den hafıza arar."""
    if not config.SUPABASE_URL or not config.SUPABASE_KEY:
        return "Supabase yapılandırılmamış."
    logger.info(f"Hafıza ara: {query}")
    try:
        params = urllib.parse.urlencode({
            "chat_id": f"eq.{chat_id}",
            "key": f"ilike.*{query}*",
            "select": "key,value",
            "limit": "5",
        })
        url = f"{config.SUPABASE_URL}/rest/v1/memory?{params}"
        req = urllib.request.Request(url, headers=_supabase_headers())
        with urllib.request.urlopen(req, timeout=10) as resp:
            results = json.loads(resp.read().decode())
        if results:
            return "\n".join([f"- {r['key']}: {r['value']}" for r in results])
        return "Hafızada eşleşen kayıt bulunamadı."
    except Exception as e:
        return f"Hafıza arama hatası: {e}"


# ============ PROJE OLUŞTURMA ============

def create_project(name: str, files: dict, token: str = None) -> str:
    """Birden fazla dosyadan oluşan bir proje oluşturur ve GitHub'a push eder.
    files: {"dosya_adi": "içerik", ...}
    """
    logger.info(f"Proje oluşturma: {name}")
    try:
        # Önce repo oluştur
        result = github_create_repo(name, f"AI Agent tarafından oluşturuldu: {name}", token=token)
        if "hatası" in result:
            return result

        # Repo owner'ı bul
        req = urllib.request.Request(
            "https://api.github.com/user",
            headers=_github_headers(token),
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            user = json.loads(resp.read().decode())
        repo_full = f"{user['login']}/{name}"

        # Dosyaları push et
        pushed = []
        for filepath, content in files.items():
            r = github_push_file(repo_full, filepath, content, f"Add {filepath}", token=token)
            pushed.append(f"  {filepath}: OK" if "yüklendi" in r else f"  {filepath}: {r}")

        return f"Proje oluşturuldu: https://github.com/{repo_full}\nDosyalar:\n" + "\n".join(pushed)
    except Exception as e:
        return f"Proje oluşturma hatası: {e}"
