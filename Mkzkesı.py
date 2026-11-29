# ==============================================================================
# TELETHON KİŞİSEL HESAP (USERBOT) - VDS UYUMLU TEK DOSYA
# ==============================================================================

import subprocess
import sys
import importlib

# ==============================================================================
# 0. OTOMATİK PIP KURULUMU
# ==============================================================================

REQUIRED_PACKAGES = {
    "telethon": "telethon",
    "aiohttp": "aiohttp",
    "curl_cffi": "curl_cffi",
    "cloudscraper": "cloudscraper",
}


def ensure_packages() -> None:
    missing = []
    for module_name, pip_name in REQUIRED_PACKAGES.items():
        try:
            importlib.import_module(module_name)
        except ImportError:
            missing.append(pip_name)

    if missing:
        print(f"[KURULUM] Eksik paketler: {', '.join(missing)}")
        print("[KURULUM] pip ile kuruluyor...")
        for pkg in missing:
            try:
                subprocess.check_call(
                    [sys.executable, "-m", "pip", "install", "--upgrade", pkg],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.STDOUT,
                )
                print(f"[KURULUM] ✓ {pkg} kuruldu.")
            except subprocess.CalledProcessError as exc:
                print(f"[KURULUM] ✗ {pkg} kurulamadı: {exc}")
                print(f"[KURULUM] Manuel: pip install {pkg}")
                sys.exit(1)
        importlib.invalidate_caches()
        for module_name in REQUIRED_PACKAGES.keys():
            if module_name in sys.modules:
                del sys.modules[module_name]


ensure_packages()

# ==============================================================================
# 1. IMPORTLAR
# ==============================================================================

import asyncio
from datetime import datetime, timezone
import html
import io
import json
import logging
import os
import random
import re
from html.parser import HTMLParser
from typing import List, Optional, Tuple
from urllib.parse import urlparse

import aiohttp
from telethon import TelegramClient, events
from telethon.errors import (
    ChatWriteForbiddenError,
    FloodWaitError,
    RPCError,
    SessionPasswordNeededError,
)

try:
    from curl_cffi.requests import AsyncSession as CurlAsyncSession
except ImportError:
    CurlAsyncSession = None

try:
    import cloudscraper
except ImportError:
    cloudscraper = None

# ==============================================================================
# 2. YAPILANDIRMA
# ==============================================================================

# ---- Telegram API ----
API_ID = int(os.getenv("API_ID", "16896485"))
API_HASH = os.getenv("API_HASH", "29b5bb9351b4cb3738d73abaf5eb28ca")

# ---- Session dosyası ----
SESSION_FILE = os.getenv("SESSION_FILE", "userbot_session")

# ---- Pasteview API (opsiyonel) ----
PASTEVIEW_API_KEY = os.getenv("PASTEVIEW_API_KEY", "pk_1d4bcf1ad02d9b0210303dc771f7434b6dc60a6287856bab956383fc4c4ce197").strip()

# ---- Opsiyonel FlareSolverr ----
FLARESOLVERR_URL = os.getenv("FLARESOLVERR_URL", "").strip()

# ---- Dinlenecek KAYNAK kanallar ----
SOURCE_CHANNELS = [
    -1003567202091,
    -1003444736576,
    -1003199632887,
    -1003772987277,
]

# ---- Hedef kanal ----
TARGET_CHANNEL = -1004334128912

# ---- URL anahtar kelimeleri ----
URL_KEYWORDS = ["pasteview", "pastebin", "justpaste"]

# ---- Boyut / timeout ----
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
HTTP_TIMEOUT_SECONDS = 20

# ---- Regex ----
TARGET_LINK_REGEX = r"https?://[^\s<>\"'\)\]]+"

# ---- Reklam domain kara listesi ----
JUNK_DOMAIN_KEYWORDS = [
    "bit.ly", "adf.ly", "ouo.io", "shrinkme.io", "bc.vc",
    "linkvertise.com", "tr.link", "ay.live", "reklam", "promo",
]

# ---- Paste sitesi kendi menü linkleri ----
PASTE_SITE_NOISE_PATHS = (
    "/login", "/register", "/signup", "/terms", "/privacy",
    "/contact", "/faq", "/about",
)

# ---- Anti-ban gecikme ----
MIN_DELAY_SECONDS = 2.0
MAX_DELAY_SECONDS = 5.0

# ---- Gönderim ayarları ----
INCLUDE_SOURCE_HEADER = False
SEND_AS_FILE = True
STRIP_ALL_LINKS_IN_FILE = True

# ---- Marka başlığı ----
FILE_BRAND_HEADER_LINE = "t.me/AzkabanCloud"
FILE_BRAND_HEADER_COUNT = 20
FILE_BRAND_HANDLE = "@azkabancloud"

# ---- Otomatik silme (0 = kapalı) ----
AUTO_DELETE_AFTER_HOURS = int(os.getenv("AUTO_DELETE_AFTER_HOURS", "24"))

# ==============================================================================
# 3. LOGLAMA
# ==============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("TelethonVDSUserbot")

# ==============================================================================
# 4. HTML AYRIŞTIRICI
# ==============================================================================

class PasteTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_paste_box = 0
        self.paste_chunks: List[str] = []
        self.fallback_chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "nav", "footer"):
            self._skip_depth += 1
        elif t in ("textarea", "pre"):
            self._in_paste_box += 1
        elif t == "a":
            for key, value in attrs:
                if key.lower() == "href" and value and value.startswith(("http://", "https://")):
                    self.fallback_chunks.append(f"\n{value}\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "nav", "footer") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t in ("textarea", "pre") and self._in_paste_box > 0:
            self._in_paste_box -= 1
            self.paste_chunks.append("\n")
        elif t in ("p", "div", "br", "li", "code", "tr"):
            self.fallback_chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_paste_box > 0:
            self.paste_chunks.append(data)
        elif data.strip():
            self.fallback_chunks.append(data)

    def get_text(self) -> str:
        paste_text = html.unescape("".join(self.paste_chunks)).strip()
        if paste_text:
            return paste_text
        return html.unescape(" ".join(self.fallback_chunks))

# ==============================================================================
# 5. YARDIMCILAR
# ==============================================================================

OWN_SENT_MESSAGE_IDS: set = set()
PROCESSED_MESSAGE_URLS: set = set()
AUTO_DELETE_TASKS: set = set()


def _remember_limited(store: set, item, max_size: int = 2000) -> None:
    if len(store) >= max_size:
        store.clear()
    store.add(item)


def extract_inline_urls(message) -> List[Tuple[str, str]]:
    found_buttons: List[Tuple[str, str]] = []
    if getattr(message, "buttons", None):
        for row in message.buttons:
            for btn in row:
                raw_btn = getattr(btn, "button", None)
                btn_url = getattr(btn, "url", None) or getattr(raw_btn, "url", None)
                if btn_url:
                    btn_text = getattr(btn, "text", None) or getattr(raw_btn, "text", None) or "İsimsiz Buton"
                    found_buttons.append((btn_text, btn_url))
        if found_buttons:
            return found_buttons

    markup = getattr(message, "reply_markup", None)
    if markup and hasattr(markup, "rows"):
        for row in markup.rows:
            for btn in row.buttons:
                btn_url = getattr(btn, "url", None)
                if btn_url:
                    found_buttons.append((getattr(btn, "text", "") or "İsimsiz Buton", btn_url))
    return found_buttons


def extract_candidate_urls(message) -> List[Tuple[str, str]]:
    candidates: List[Tuple[str, str]] = []
    seen_urls = set()

    for btn_text, btn_url in extract_inline_urls(message):
        if btn_url not in seen_urls:
            seen_urls.add(btn_url)
            candidates.append((f"Buton: {btn_text}", btn_url))

    for entity in getattr(message, "entities", None) or []:
        ent_url = getattr(entity, "url", None)
        if ent_url and ent_url not in seen_urls:
            seen_urls.add(ent_url)
            candidates.append(("Gizli Metin Linki", ent_url))

    raw_text = getattr(message, "raw_text", None) or getattr(message, "message", None) or ""
    if raw_text:
        for match in re.findall(r"https?://[^\s<>\"'\)\]]+", raw_text, flags=re.IGNORECASE):
            cleaned = match.rstrip(".,;:!?\"')>]")
            if cleaned and cleaned not in seen_urls:
                seen_urls.add(cleaned)
                candidates.append(("Mesaj Metni Linki", cleaned))
    return candidates


def is_target_paste_url(url: str) -> bool:
    lower_url = url.lower()
    return any(keyword in lower_url for keyword in URL_KEYWORDS)


def parse_downloaded_payload(status: int, content_type: str, raw_bytes: bytes) -> Tuple[Optional[str], Optional[str]]:
    if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        return None, f"İçerik maksimum sınırı ({MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB) aştı."

    try:
        raw_text = raw_bytes.decode("utf-8") if raw_bytes else ""
    except UnicodeDecodeError:
        raw_text = raw_bytes.decode("latin-1", errors="replace")

    lower_sample = raw_text[:3000].lower()

    if status in (403, 503):
        if any(m in lower_sample for m in ("cloudflare", "just a moment", "cf-browser-verification", "challenge-platform")):
            return None, f"Cloudflare koruması (HTTP {status})."
        return None, f"Erişim reddedildi (HTTP {status})."

    if status >= 400:
        return None, f"Kırık bağlantı (HTTP {status})."

    if not raw_bytes:
        return None, "Dosya boş (0 byte)."
    if not raw_text.strip():
        return None, "Dosya yalnızca boşluk içeriyor."

    if any(m in lower_sample for m in ("cf-browser-verification", "attention required! | cloudflare", "just a moment...")):
        return None, "Cloudflare doğrulama engeli."

    if "text/html" in (content_type or "").lower():
        parser = PasteTextExtractor()
        parser.feed(raw_text)
        extracted = parser.get_text()
        if not extracted.strip():
            return None, "HTML ayrıştırıldı, okunabilir metin yok."
        return extracted, None

    return raw_text, None


def _extract_pasteview_content_and_title(data) -> Tuple[Optional[str], Optional[str]]:
    title: Optional[str] = None
    candidates = [data]
    if isinstance(data, dict):
        if isinstance(data.get("title"), str) and data["title"].strip():
            title = data["title"].strip()
        for wrapper_key in ("paste", "data", "result"):
            inner = data.get(wrapper_key)
            if isinstance(inner, dict):
                candidates.insert(0, inner)
                if not title and isinstance(inner.get("title"), str) and inner["title"].strip():
                    title = inner["title"].strip()

    for obj in candidates:
        if isinstance(obj, dict):
            for content_key in ("content", "raw", "text", "body"):
                val = obj.get(content_key)
                if isinstance(val, str) and val.strip():
                    return val, title
    return None, title


async def fetch_via_pasteview_api(session, url: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    parsed = urlparse(url)
    if "pasteview.com" not in parsed.netloc.lower() or not PASTEVIEW_API_KEY:
        return None, None, None

    paste_id = parsed.path.strip("/").split("/")[-1]
    if not paste_id:
        return None, None, "Paste ID çıkarılamadı."

    api_url = f"https://pasteview.com/api/pastes/{paste_id}"
    headers = {"x-api-key": PASTEVIEW_API_KEY, "Accept": "application/json"}

    try:
        logger.info(f"Pasteview API deneniyor -> {api_url}")
        status_code = 0
        payload_bytes = b""

        if CurlAsyncSession is not None:
            async with CurlAsyncSession(impersonate="chrome") as c_session:
                resp = await c_session.get(api_url, headers=headers, timeout=HTTP_TIMEOUT_SECONDS, allow_redirects=True)
                status_code = resp.status_code
                payload_bytes = resp.content or b""
        else:
            timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)
            async with session.get(api_url, headers=headers, timeout=timeout) as resp:
                status_code = resp.status
                payload_bytes = await resp.read()

        if status_code >= 400:
            return None, None, f"Pasteview API HTTP {status_code}."

        data = json.loads(payload_bytes.decode("utf-8", errors="replace"))
        content_text, title = _extract_pasteview_content_and_title(data)
        if not content_text or not content_text.strip():
            return None, None, "Pasteview API boş döndü."
        return content_text, title, None
    except Exception as exc:
        return None, None, f"Pasteview API hatası: {exc}"


def _infer_title_from_response(headers, raw_bytes: bytes) -> Optional[str]:
    try:
        cd = headers.get("Content-Disposition") or headers.get("content-disposition") or ""
        if cd:
            m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";\r\n]+)"?', cd, flags=re.IGNORECASE)
            if m and m.group(1).strip():
                return m.group(1).strip()
        sample = raw_bytes[:16384].decode("utf-8", errors="ignore")
        tm = re.search(r"<title[^>]*>(.*?)</title>", sample, flags=re.IGNORECASE | re.DOTALL)
        if tm:
            title_txt = html.unescape(tm.group(1)).strip()
            if title_txt:
                return title_txt
    except Exception:
        pass
    return None


async def fetch_remote_content(session, url: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    last_error = "Bilinmeyen hata."

    api_text, api_title, api_err = await fetch_via_pasteview_api(session, url)
    if api_text is not None:
        return api_text, api_title, None
    if api_err:
        last_error = api_err
        logger.warning(api_err)

    if CurlAsyncSession is not None:
        for profile in ("chrome", "safari", "firefox"):
            try:
                logger.info(f"Katman 1 (curl_cffi/{profile})...")
                async with CurlAsyncSession(impersonate=profile) as c_session:
                    resp = await c_session.get(
                        url,
                        headers={
                            "Referer": "https://www.google.com/",
                            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
                            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
                        },
                        timeout=HTTP_TIMEOUT_SECONDS,
                        allow_redirects=True,
                    )
                    content_type = resp.headers.get("content-type", "")
                    raw_bytes = resp.content or b""
                    text, err = parse_downloaded_payload(resp.status_code, content_type, raw_bytes)
                    if text is not None:
                        return text, _infer_title_from_response(resp.headers, raw_bytes), None
                    last_error = err or last_error
            except Exception as exc:
                last_error = f"curl_cffi ({profile}) hatası: {exc}"

    if cloudscraper is not None:
        try:
            logger.info("Katman 2 (cloudscraper)...")

            def _sync():
                scraper = cloudscraper.create_scraper(
                    interpreter="native",
                    browser={"browser": "chrome", "platform": "windows", "desktop": True},
                )
                return scraper.get(url, timeout=HTTP_TIMEOUT_SECONDS, allow_redirects=True)

            resp = await asyncio.to_thread(_sync)
            content_type = resp.headers.get("Content-Type", "")
            raw_bytes = resp.content or b""
            text, err = parse_downloaded_payload(resp.status_code, content_type, raw_bytes)
            if text is not None:
                return text, _infer_title_from_response(resp.headers, raw_bytes), None
            last_error = err or last_error
        except Exception as exc:
            last_error = f"cloudscraper hatası: {exc}"

    if FLARESOLVERR_URL:
        try:
            logger.info("Katman 3 (FlareSolverr)...")
            timeout = aiohttp.ClientTimeout(total=max(HTTP_TIMEOUT_SECONDS, 45))
            async with session.post(
                FLARESOLVERR_URL,
                json={"cmd": "request.get", "url": url, "maxTimeout": 40000},
                timeout=timeout,
            ) as fs_resp:
                fs_data = await fs_resp.json()
                solution = fs_data.get("solution") or {}
                html_body = solution.get("response") or ""
                status_code = int(solution.get("status") or fs_resp.status)
                raw_bytes = html_body.encode("utf-8", errors="replace")
                text, err = parse_downloaded_payload(status_code, "text/html", raw_bytes)
                if text is not None:
                    return text, _infer_title_from_response({}, raw_bytes), None
                last_error = err or last_error
        except Exception as exc:
            last_error = f"FlareSolverr hatası: {exc}"

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "text/plain,text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    try:
        logger.info("Katman 4 (aiohttp)...")
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)
        async with session.get(url, headers=headers, timeout=timeout, allow_redirects=True) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > MAX_FILE_SIZE_BYTES:
                return None, None, f"Dosya boyutu limiti aşıyor ({cl} byte)."

            chunks = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                chunks.extend(chunk)
                if len(chunks) > MAX_FILE_SIZE_BYTES:
                    return None, None, f"İçerik {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB sınırını aştı."

            content_type = resp.headers.get("Content-Type") or ""
            raw_bytes = bytes(chunks)
            text, err = parse_downloaded_payload(resp.status, content_type, raw_bytes)
            if text is not None:
                return text, _infer_title_from_response(resp.headers, raw_bytes), None
            return None, None, err or last_error
    except asyncio.TimeoutError:
        return None, None, f"Bağlantı zaman aşımı ({HTTP_TIMEOUT_SECONDS} sn)."
    except aiohttp.ClientError as exc:
        return None, None, f"Ağ hatası: {exc}"
    except Exception as exc:
        return None, None, f"Beklenmeyen hata: {exc}"


async def human_delay(label: str) -> None:
    delay = random.uniform(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)
    logger.info(f"Anti-ban ({label}): {delay:.2f} sn...")
    await asyncio.sleep(delay)


def schedule_auto_delete(client, chat_id, msg_id: int) -> None:
    if AUTO_DELETE_AFTER_HOURS <= 0:
        return
    task_key = (str(chat_id), msg_id)
    if task_key in AUTO_DELETE_TASKS:
        return
    AUTO_DELETE_TASKS.add(task_key)

    async def _delete_later() -> None:
        try:
            await asyncio.sleep(AUTO_DELETE_AFTER_HOURS * 3600)
            await client.delete_messages(chat_id, [msg_id])
            logger.info(f"Oto silme -> ID {msg_id}")
        except asyncio.CancelledError:
            raise
        except FloodWaitError as flood_err:
            await asyncio.sleep(flood_err.seconds + 2)
            try:
                await client.delete_messages(chat_id, [msg_id])
                logger.info(f"FloodWait sonrası oto silme -> ID {msg_id}")
            except Exception as retry_exc:
                logger.warning(f"Oto silme tekrar hatası (ID {msg_id}): {retry_exc}")
        except Exception as exc:
            logger.warning(f"Oto silme hatası (ID {msg_id}): {exc}")
        finally:
            AUTO_DELETE_TASKS.discard(task_key)

    asyncio.create_task(_delete_later())


def build_safe_filename(source_url="", title=None, btn_text="", line_count=0) -> str:
    url_tail = urlparse(source_url).path.strip("/").split("/")[-1] if source_url else ""
    name_hint = " ".join(p for p in (title or "", btn_text or "", url_tail) if p).strip()
    lower_hint = name_hint.lower()

    if "hotmail" in lower_hint or "hots" in lower_hint:
        base = f"{line_count}x HOTMAILS {FILE_BRAND_HANDLE}"
    elif "mix" in lower_hint:
        base = f"{line_count}x MIX MAILS {FILE_BRAND_HANDLE}"
    else:
        clean_title = re.sub(r"\.txt$", "", (title or "").strip() or url_tail or "MAILS", flags=re.IGNORECASE).strip()
        base = f"{line_count}x {clean_title} {FILE_BRAND_HANDLE}"

    safe_base = re.sub(r'[\\/:*?"<>|\r\n]+', "_", base).strip(" ._")
    if not safe_base:
        safe_base = f"{line_count}x MAILS {FILE_BRAND_HANDLE}"
    safe_base = safe_base[:120]

    if not safe_base.lower().endswith(".txt"):
        safe_base = f"{safe_base}.txt"
    return safe_base


ANY_LINK_IN_FILE_PATTERN = re.compile(
    r"(?:https?://[^\s<>\"'\)\]]+|(?:t\.me|telegram\.me|telegram\.dog)/[^\s<>\"'\)\]]+|\bwww\.[^\s<>\"'\)\]]+)",
    re.IGNORECASE,
)


def clean_file_content(raw_text: str, source_url: str = "") -> Tuple[str, int, int]:
    pattern = ANY_LINK_IN_FILE_PATTERN if STRIP_ALL_LINKS_IN_FILE else re.compile(TARGET_LINK_REGEX, re.IGNORECASE)
    source_host = urlparse(source_url).netloc.lower() if source_url else ""
    removed_count = 0
    cleaned_lines: List[str] = []

    for line in raw_text.splitlines():
        matches = list(pattern.finditer(line))
        if not matches:
            if line.strip():
                cleaned_lines.append(line.strip())
            continue

        had_removed = False
        new_line = line
        for match in matches:
            raw_url = match.group(0)
            cleaned_url = raw_url.rstrip(".,;:!?\"')>]")
            if STRIP_ALL_LINKS_IN_FILE:
                removed_count += 1
                had_removed = True
                new_line = new_line.replace(raw_url, "").strip()
            else:
                parsed = urlparse(cleaned_url)
                lower_url = cleaned_url.lower()
                is_site_noise = bool(
                    source_host
                    and parsed.netloc.lower() == source_host
                    and (parsed.path in ("", "/") or any(p in parsed.path.lower() for p in PASTE_SITE_NOISE_PATHS))
                )
                is_junk = any(junk in lower_url for junk in JUNK_DOMAIN_KEYWORDS)
                if is_site_noise or is_junk:
                    removed_count += 1
                    had_removed = True
                    new_line = new_line.replace(raw_url, "").strip()

        if had_removed:
            stripped = new_line.strip()
            if not stripped or stripped.endswith((":", "-", "|", "->")):
                continue
            cleaned_lines.append(stripped)
        elif line.strip():
            cleaned_lines.append(line.strip())

    return "\n".join(cleaned_lines).strip(), removed_count, len(cleaned_lines)


async def deliver_cleaned_file_to_channel(
    client, raw_content, source_url, suggested_title, btn_text, destination_chat, destination_title,
) -> None:
    cleaned_text, removed_count, line_count = clean_file_content(raw_content, source_url=source_url)
    if not cleaned_text.strip() or line_count == 0:
        logger.warning(f"Temizleme sonrası satır kalmadı (Silinen: {removed_count}).")
        return

    if FILE_BRAND_HEADER_COUNT > 0 and FILE_BRAND_HEADER_LINE:
        brand_block = "\n".join([FILE_BRAND_HEADER_LINE] * FILE_BRAND_HEADER_COUNT)
        final_file_text = f"{brand_block}\n{cleaned_text}"
    else:
        final_file_text = cleaned_text

    file_name = build_safe_filename(source_url, title=suggested_title, btn_text=btn_text, line_count=line_count)
    file_bytes = io.BytesIO(final_file_text.encode("utf-8"))
    file_bytes.name = file_name

    caption_text: Optional[str] = None
    if INCLUDE_SOURCE_HEADER:
        display_name = file_name[:-4] if file_name.lower().endswith(".txt") else file_name
        caption_text = display_name[:1000]

    logger.info(f"Dosya hazır -> {file_name} | Satır: {line_count} | Silinen link: {removed_count}")
    await human_delay("Hedef kanala gönderim öncesi")

    try:
        sent_msg = await client.send_file(destination_chat, file=file_bytes, caption=caption_text, force_document=True)
        if sent_msg and getattr(sent_msg, "id", None):
            _remember_limited(OWN_SENT_MESSAGE_IDS, (destination_chat, sent_msg.id))
            schedule_auto_delete(client, destination_chat, sent_msg.id)
            logger.info(f"✓ Gönderildi -> {file_name} | ID: {sent_msg.id}")
    except FloodWaitError as flood_err:
        wait_sec = flood_err.seconds + 2
        logger.warning(f"FloodWait! {wait_sec} sn sonra tekrar...")
        await asyncio.sleep(wait_sec)
        file_bytes.seek(0)
        retry_msg = await client.send_file(destination_chat, file=file_bytes, caption=caption_text, force_document=True)
        if retry_msg and getattr(retry_msg, "id", None):
            _remember_limited(OWN_SENT_MESSAGE_IDS, (destination_chat, retry_msg.id))
            schedule_auto_delete(client, destination_chat, retry_msg.id)
            logger.info(f"✓ FloodWait sonrası gönderildi | ID: {retry_msg.id}")
    except ChatWriteForbiddenError:
        logger.error(f"Hedef kanala ({destination_chat}) yazma izni yok!")
    except RPCError as rpc_err:
        logger.error(f"Telegram RPC hatası: {rpc_err}")


TEXT_FILE_EXTENSIONS = (".txt", ".csv", ".log", ".ini", ".conf", ".list", "")


def is_supported_text_document(message) -> Optional[Tuple[str, int]]:
    doc = getattr(message, "document", None)
    if not doc:
        return None
    if getattr(message, "sticker", None) or getattr(message, "gif", None) or getattr(message, "video", None):
        return None
    if getattr(message, "voice", None) or getattr(message, "audio", None):
        return None

    file_obj = getattr(message, "file", None)
    file_name = (getattr(file_obj, "name", None) or "").strip()
    file_ext = (getattr(file_obj, "ext", None) or os.path.splitext(file_name)[1] or "").lower()
    mime_type = (getattr(doc, "mime_type", None) or "").lower()
    file_size = int(getattr(doc, "size", 0) or 0)

    if file_ext not in TEXT_FILE_EXTENSIONS and not mime_type.startswith("text/"):
        return None
    if not mime_type.startswith("text/") and file_ext not in (".txt", ".csv", ".log", ".list"):
        return None

    return (file_name or "dosya.txt"), file_size


async def process_telegram_document_pipeline(
    client, message, file_name, file_size, destination_chat, destination_title,
) -> None:
    if file_size > MAX_FILE_SIZE_BYTES:
        logger.warning(f"Telegram dosyası sınırı aşıyor ({file_size} byte): {file_name}")
        return

    await human_delay("Telegram dosyası indirme öncesi")
    logger.info(f"İndiriliyor -> {file_name} ({file_size} byte)")

    buf = io.BytesIO()
    try:
        await client.download_media(message, file=buf)
        raw_bytes = buf.getvalue()
    except Exception as exc:
        logger.error(f"Telegram dosyası indirilemedi ({file_name}): {exc}")
        return

    if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        logger.warning(f"İndirilen dosya sınırı aşıyor ({len(raw_bytes)} byte): {file_name}")
        return

    if not raw_bytes:
        logger.warning(f"Dosya boş (0 byte): {file_name}")
        return

    try:
        raw_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw_text = raw_bytes.decode("latin-1", errors="replace")

    if not raw_text.strip():
        logger.warning(f"Dosya boş içerik: {file_name}")
        return

    raw_msg_text = re.sub(r"https?://\S+", "", getattr(message, "raw_text", None) or "").strip()
    await deliver_cleaned_file_to_channel(
        client=client,
        raw_content=raw_text,
        source_url="",
        suggested_title=file_name,
        btn_text=raw_msg_text[:120],
        destination_chat=destination_chat,
        destination_title=destination_title,
    )


async def process_paste_pipeline(
    client, http_session, source_title, btn_text, target_url, destination_chat, destination_title,
) -> None:
    await human_delay("HTTP indirme öncesi")
    logger.info(f"İndiriliyor -> {target_url}")
    raw_content, suggested_title, fetch_error = await fetch_remote_content(http_session, target_url)

    if fetch_error or raw_content is None:
        logger.error(f"İndirilemedi ({target_url}): {fetch_error}")
        return

    logger.info(f"✓ İndirildi ({len(raw_content)} karakter).")

    if SEND_AS_FILE:
        await deliver_cleaned_file_to_channel(
            client=client,
            raw_content=raw_content,
            source_url=target_url,
            suggested_title=suggested_title,
            btn_text=btn_text,
            destination_chat=destination_chat,
            destination_title=destination_title,
        )
        return

    pattern = re.compile(TARGET_LINK_REGEX, re.IGNORECASE)
    matches = pattern.findall(raw_content)
    source_host = urlparse(target_url).netloc.lower() if target_url else ""
    seen = set()
    clean_links = []
    for raw_url in matches:
        cleaned_url = raw_url.rstrip(".,;:!?\"')>]")
        if not cleaned_url or cleaned_url in seen:
            continue
        seen.add(cleaned_url)
        parsed = urlparse(cleaned_url)
        if not parsed.scheme or not parsed.netloc:
            continue
        lower_url = cleaned_url.lower()
        if source_host and parsed.netloc.lower() == source_host:
            if parsed.path in ("", "/") or any(p in parsed.path.lower() for p in PASTE_SITE_NOISE_PATHS):
                continue
        if any(junk in lower_url for junk in JUNK_DOMAIN_KEYWORDS):
            continue
        clean_links.append(cleaned_url)

    if not clean_links:
        logger.warning(f"Geçerli link bulunamadı. Özet: {raw_content[:120]!r}")
        return

    final_text = "\n".join(clean_links)
    await human_delay("Hedef kanala gönderim öncesi")

    parts = [final_text[i:i + 4000] for i in range(0, len(final_text), 4000)]
    for idx, chunk in enumerate(parts, 1):
        try:
            sent = await client.send_message(destination_chat, chunk, link_preview=False)
            if sent and getattr(sent, "id", None):
                _remember_limited(OWN_SENT_MESSAGE_IDS, (destination_chat, sent.id))
                logger.info(f"✓ Gönderildi (Parça {idx}) | ID: {sent.id}")
        except FloodWaitError as flood_err:
            await asyncio.sleep(flood_err.seconds + 2)
            retry = await client.send_message(destination_chat, chunk, link_preview=False)
            if retry and getattr(retry, "id", None):
                _remember_limited(OWN_SENT_MESSAGE_IDS, (destination_chat, retry.id))
        except ChatWriteForbiddenError:
            logger.error(f"Hedef kanala yazma izni yok!")
        except RPCError as rpc_err:
            logger.error(f"Telegram RPC hatası: {rpc_err}")


async def auto_delete_sweep_loop(client, me_id: int) -> None:
    if AUTO_DELETE_AFTER_HOURS <= 0:
        return
    logger.info(f"Oto silme tarayıcısı aktif -> Hedef: {TARGET_CHANNEL}")
    while True:
        try:
            now_utc = datetime.now(timezone.utc)
            to_delete: List[int] = []
            async for msg in client.iter_messages(TARGET_CHANNEL, limit=100):
                msg_date = getattr(msg, "date", None)
                if not msg_date:
                    continue
                if msg_date.tzinfo is None:
                    msg_date = msg_date.replace(tzinfo=timezone.utc)
                age_sec = (now_utc - msg_date).total_seconds()
                if age_sec < AUTO_DELETE_AFTER_HOURS * 3600:
                    continue
                if not (getattr(msg, "out", False) or getattr(msg, "sender_id", None) == me_id):
                    continue
                file_obj = getattr(msg, "file", None)
                fname = (getattr(file_obj, "name", None) or "").lower()
                if getattr(msg, "document", None) and fname.endswith(f"{FILE_BRAND_HANDLE.lower()}.txt"):
                    to_delete.append(msg.id)

            if to_delete:
                await client.delete_messages(TARGET_CHANNEL, to_delete)
                logger.info(f"Oto silme tarama: {len(to_delete)} dosya silindi: {to_delete}")

            await asyncio.sleep(600)
        except asyncio.CancelledError:
            logger.info("Oto silme tarayıcısı durduruluyor...")
            raise
        except FloodWaitError as flood_err:
            await asyncio.sleep(flood_err.seconds + 5)
        except Exception as exc:
            logger.warning(f"Oto silme tarama uyarısı: {exc}")
            await asyncio.sleep(300)

# ==============================================================================
# 6. ANA DÖNGÜ
# ==============================================================================

async def main() -> None:
    logger.info("=" * 60)
    logger.info("Telethon VDS Userbot başlatılıyor...")
    logger.info("=" * 60)

    if API_ID == 0 or not API_HASH or API_HASH == "YOUR_API_HASH":
        logger.critical("API_ID ve API_HASH tanımlı değil!")
        sys.exit(1)

    client = TelegramClient(SESSION_FILE, API_ID, API_HASH)

    try:
        await client.connect()
        if not await client.is_user_authorized():
            logger.info("Oturum bulunamadı, giriş yapılıyor...")
            phone = os.getenv("PHONE_NUMBER", "").strip()
            if not phone:
                phone = input("Telefon numarası (örn. +905551234567): ").strip()
            await client.send_code_request(phone)
            code = input("Telegram'a gelen kod: ").strip()
            try:
                await client.sign_in(phone, code)
            except SessionPasswordNeededError:
                password = input("2FA şifresi: ").strip()
                await client.sign_in(password=password)

        me = await client.get_me()
        logger.info(f"✓ Giriş: {me.first_name} (@{me.username or 'yok'} | ID: {me.id})")
        logger.info(f"✓ Session dosyası: {SESSION_FILE}.session")
    except Exception as exc:
        logger.critical(f"Telegram girişi başarısız: {exc}")
        sys.exit(1)

    try:
        target_entity = await client.get_entity(TARGET_CHANNEL)
        target_title = getattr(target_entity, "title", str(TARGET_CHANNEL))
        logger.info(f"✓ Hedef kanal: {target_title} ({TARGET_CHANNEL})")
    except Exception as exc:
        logger.error(f"Hedef kanal ({TARGET_CHANNEL}) çözümlenemedi: {exc}")
        sys.exit(1)

    http_session = aiohttp.ClientSession()

    async def handle_channel_message(event, event_kind: str) -> None:
        try:
            if (event.chat_id, event.message.id) in OWN_SENT_MESSAGE_IDS:
                return

            chat = await event.get_chat()
            chat_title = getattr(chat, "title", None) or getattr(chat, "username", str(event.chat_id))
            logger.info(f"{event_kind} | Kaynak: {chat_title} | Mesaj ID: {event.message.id}")

            handled_anything = False

            doc_info = is_supported_text_document(event.message)
            if doc_info:
                doc_name, doc_size = doc_info
                doc_key = (event.chat_id, event.message.id, "telegram_document")
                if doc_key not in PROCESSED_MESSAGE_URLS:
                    _remember_limited(PROCESSED_MESSAGE_URLS, doc_key)
                    handled_anything = True
                    await process_telegram_document_pipeline(
                        client=client,
                        message=event.message,
                        file_name=doc_name,
                        file_size=doc_size,
                        destination_chat=TARGET_CHANNEL,
                        destination_title=target_title,
                    )

            candidate_urls = extract_candidate_urls(event.message)
            matching_targets = [(label, url) for label, url in candidate_urls if is_target_paste_url(url)]

            for label, target_url in matching_targets:
                dedup_key = (event.chat_id, event.message.id, target_url)
                if dedup_key in PROCESSED_MESSAGE_URLS:
                    continue
                _remember_limited(PROCESSED_MESSAGE_URLS, dedup_key)
                handled_anything = True
                try:
                    logger.info(f"Hedef link | {label} | {target_url}")
                    await process_paste_pipeline(
                        client=client,
                        http_session=http_session,
                        source_title=chat_title,
                        btn_text=label,
                        target_url=target_url,
                        destination_chat=TARGET_CHANNEL,
                        destination_title=target_title,
                    )
                except Exception as btn_exc:
                    logger.exception(f"Link işleme hatası ({target_url}): {btn_exc}")

            if not handled_anything:
                logger.info(f"Mesaj ID {event.message.id}: uygun link/dosya yok, atlanıyor.")

        except Exception as msg_exc:
            logger.exception(f"Mesaj işleme hatası: {msg_exc}")

    @client.on(events.NewMessage(chats=SOURCE_CHANNELS))
    async def handle_new_message(event):
        await handle_channel_message(event, "Yeni mesaj")

    @client.on(events.MessageEdited(chats=SOURCE_CHANNELS))
    async def handle_edited_message(event):
        await handle_channel_message(event, "Güncellenen mesaj")

    delete_sweep_task = None
    if AUTO_DELETE_AFTER_HOURS > 0:
        delete_sweep_task = asyncio.create_task(auto_delete_sweep_loop(client, me.id))

    logger.info("=" * 60)
    logger.info(f"DİNLEME AKTİF! Kaynaklar: {SOURCE_CHANNELS}")
    logger.info("=" * 60)

    try:
        await client.run_until_disconnected()
    finally:
        if delete_sweep_task:
            delete_sweep_task.cancel()
            await asyncio.gather(delete_sweep_task, return_exceptions=True)
        await http_session.close()
        logger.info("Kapatıldı.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Kullanıcı durdurdu (Ctrl+C).")
