# ==============================================================================
# TELETHON KİŞİSEL HESAP (USERBOT) - VDS UYUMLU (StringSession + Dosya Session)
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
import sys
import zipfile
from html.parser import HTMLParser
from typing import List, Optional, Tuple
from urllib.parse import urlparse

import aiohttp
from telethon import Button, TelegramClient, events, utils
from telethon.errors import (
    ChatWriteForbiddenError,
    FloodWaitError,
    RPCError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

try:
    from curl_cffi.requests import AsyncSession as CurlAsyncSession
except ImportError:
    CurlAsyncSession = None

try:
    import cloudscraper
except ImportError:
    cloudscraper = None

# ==============================================================================
# YAPILANDIRMA
# ==============================================================================

API_ID = int(os.getenv("API_ID", "38814304"))
API_HASH = os.getenv("API_HASH", "25c03200e61027afc376384bb0e10abe")
SESSION_STRING = os.getenv("SESSION_STRING", "").strip()
PHONE_NUMBER = os.getenv("PHONE_NUMBER", "+905381763082")
SHOW_SESSION_STRING = os.getenv("SHOW_SESSION_STRING", "False").lower() == "true"

# VDS'te kalıcı session dosyası (StringSession yoksa bu kullanılır)
SESSION_FILE_NAME = os.getenv("SESSION_FILE_NAME", "userbot_session")

PASTEVIEW_API_KEY = os.getenv(
    "PASTEVIEW_API_KEY",
    "pk_90e25e1d7a1e7dccabaf5eb060f6c862b66a32c2ba333b27acb762f3c6500ee5",
).strip()
FLARESOLVERR_URL = os.getenv("FLARESOLVERR_URL", "").strip()

SOURCE_CHANNELS = [
    -1003610075505,
    -1003444736576,
    -1003199632887,
    -1004408013335,
    -1001868225915,
    -1003772987277,
]
TARGET_CHANNEL = -1004334128912

TEST_ON_STARTUP = False
TEST_CHANNEL = -1004334128912
TEST_PASTE_URL = "https://pasteview.com/P-IvHIu"

URL_KEYWORDS = ["pasteview", "pastebin", "justpaste", "pastelink", "paste.ee", "paste2", "paste.gg", "paste.fo", "paste.rs", "paste.sh", "pasted", "pastes", "pastefy", "rentry", "dpaste", "hastebin", "controlc", "ghostbin", "cl1p", "textbin", "privatebin", "0bin", "telegra.ph", "pixeldrain", "gofile", "catbox", "mediafire", "dropbox", "drive.google", "gist.github", "raw.githubusercontent", "0x0.st", "transfer.sh", "paste"]

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
HTTP_TIMEOUT_SECONDS = 20
TARGET_LINK_REGEX = r"https?://[^\s<>\"'\)\]]+"

JUNK_DOMAIN_KEYWORDS = ["bit.ly","adf.ly","ouo.io","shrinkme.io","bc.vc","linkvertise.com","tr.link","ay.live","reklam","promo"]
PASTE_SITE_NOISE_PATHS = ("/login","/register","/signup","/terms","/privacy","/contact","/faq","/about")

MIN_DELAY_SECONDS = 2.0
MAX_DELAY_SECONDS = 5.0

INCLUDE_SOURCE_HEADER = False
SEND_AS_FILE = True
STRIP_ALL_LINKS_IN_FILE = True

FILE_BRAND_HEADER_LINE = "Telegram Channels t.me/watronsclouds"
FILE_BRAND_HEADER_COUNT = 20
FILE_BRAND_HANDLE = "@watronsclouds"

SEND_COOKIE_AS_ZIP = True
COOKIE_HINT_WORDS = ("cookie", "cookies", "çerez", "cerez")

AUTO_DELETE_AFTER_HOURS = int(os.getenv("AUTO_DELETE_AFTER_HOURS", "24"))
AUTO_DELETE_CUTOFF_DT = datetime(2026, 11, 24, 15, 45, 0, tzinfo=timezone.utc)

# VDS'te self-ping genelde gereksiz, varsayılan kapalı
SELF_PING_ENABLED = os.getenv("SELF_PING_ENABLED", "False").lower() == "true"
SELF_PING_INTERVAL_SECONDS = int(os.getenv("SELF_PING_INTERVAL_SECONDS", "300"))
SELF_PING_URL = os.getenv("SELF_PING_URL", "").strip()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("TelethonUserbot")


# ==============================================================================
# HTML PARSER
# ==============================================================================

class PasteTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._skip_depth = 0
        self._in_paste_box = 0
        self.paste_chunks = []
        self.fallback_chunks = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t in ("script","style","noscript","nav","footer"):
            self._skip_depth += 1
        elif t in ("textarea","pre"):
            self._in_paste_box += 1
        elif t == "a":
            for key, value in attrs:
                if key.lower() == "href" and value and value.startswith(("http://","https://")):
                    self.fallback_chunks.append(f"\n{value}\n")

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("script","style","noscript","nav","footer") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t in ("textarea","pre") and self._in_paste_box > 0:
            self._in_paste_box -= 1
            self.paste_chunks.append("\n")
        elif t in ("p","div","br","li","code","tr"):
            self.fallback_chunks.append("\n")

    def handle_data(self, data):
        if self._skip_depth > 0:
            return
        if self._in_paste_box > 0:
            self.paste_chunks.append(data)
        elif data.strip():
            self.fallback_chunks.append(data + " ")

    def get_text(self):
        paste_text = html.unescape("".join(self.paste_chunks)).strip()
        if paste_text:
            return paste_text
        raw_fallback = html.unescape("".join(self.fallback_chunks))
        return "\n".join(line.strip() for line in raw_fallback.splitlines() if line.strip())


OWN_SENT_MESSAGE_IDS = set()
PROCESSED_MESSAGE_URLS = set()


def _remember_limited(store, item, max_size=2000):
    if len(store) >= max_size:
        store.clear()
    store.add(item)


def extract_inline_urls(message):
    found_buttons = []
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


IGNORED_SOCIAL_HOSTS = ("t.me","telegram.me","telegram.dog","discord.gg","discord.com","twitter.com","x.com","instagram.com","youtube.com","youtu.be","tiktok.com","facebook.com","reddit.com")
PROMO_LABEL_WORDS = ("vouch","vouches","contact","buy","support","vip","satın","destek","iletişim")
DOWNLOAD_LABEL_CUES = ("download","click here","hits","txt","file","mail","hotmail","h00tm","mix","smtp","cookie","cookies","logs","cloud","indir","dosya","link","get")


def _normalize_candidate_url(raw_url):
    cleaned = (raw_url or "").strip().rstrip(".,;:!?\"')>]")
    if not cleaned:
        return ""
    if not re.match(r"^https?://", cleaned, flags=re.IGNORECASE):
        if "." in cleaned.split("/")[0]:
            cleaned = f"https://{cleaned}"
        else:
            return ""
    return cleaned


def _slice_telegram_entity_text(raw_text, offset, length):
    if not raw_text or length <= 0:
        return ""
    try:
        encoded = raw_text.encode("utf-16-le")
        chunk = encoded[offset * 2 : (offset + length) * 2]
        return chunk.decode("utf-16-le", errors="ignore").strip()
    except Exception:
        return raw_text[offset : offset + length].strip()


def extract_candidate_urls(message):
    candidates = []
    seen_urls = set()
    for btn_text, btn_url in extract_inline_urls(message):
        norm_url = _normalize_candidate_url(btn_url)
        if norm_url and norm_url not in seen_urls:
            seen_urls.add(norm_url)
            candidates.append((f"Buton: {btn_text}", norm_url))

    raw_text = getattr(message, "raw_text", None) or getattr(message, "message", None) or ""

    for entity in getattr(message, "entities", None) or []:
        ent_url = getattr(entity, "url", None)
        offset = getattr(entity, "offset", 0) or 0
        length = getattr(entity, "length", 0) or 0
        anchor_text = _slice_telegram_entity_text(raw_text, offset, length)
        if ent_url:
            norm_url = _normalize_candidate_url(ent_url)
            if norm_url and norm_url not in seen_urls:
                seen_urls.add(norm_url)
                label = f"Mesaj İçi Link ({anchor_text})" if anchor_text else "Mesaj İçi Link"
                candidates.append((label, norm_url))
        elif type(entity).__name__ == "MessageEntityUrl" and anchor_text:
            norm_url = _normalize_candidate_url(anchor_text)
            if norm_url and norm_url not in seen_urls:
                seen_urls.add(norm_url)
                candidates.append((f"Mesaj Linki ({anchor_text})", norm_url))

    media = getattr(message, "media", None)
    webpage = getattr(media, "webpage", None)
    webpage_url = getattr(webpage, "url", None)
    if webpage_url:
        norm_url = _normalize_candidate_url(webpage_url)
        if norm_url and norm_url not in seen_urls:
            seen_urls.add(norm_url)
            candidates.append(("Mesaj Önizleme Linki", norm_url))

    if raw_text:
        for match in re.findall(r"https?://[^\s<>\"'\)\]]+", raw_text, flags=re.IGNORECASE):
            norm_url = _normalize_candidate_url(match)
            if norm_url and norm_url not in seen_urls:
                seen_urls.add(norm_url)
                candidates.append(("Mesaj Metni Linki", norm_url))
        bare_pattern = (
            r"\b(?:pasteview\.com|pastebin\.com|justpaste\.it|pastelink\.net|paste\.ee|"
            r"rentry\.co|rentry\.org|dpaste\.com|dpaste\.org|hastebin\.com|controlc\.com|"
            r"pixeldrain\.com|gofile\.io|mediafire\.com|catbox\.moe|files\.catbox\.moe)"
            r"/[^\s<>\"'\)\]]+"
        )
        for match in re.findall(bare_pattern, raw_text, flags=re.IGNORECASE):
            norm_url = _normalize_candidate_url(match)
            if norm_url and norm_url not in seen_urls:
                seen_urls.add(norm_url)
                candidates.append(("Mesaj Metni Linki", norm_url))
    return candidates


def is_target_paste_url(url, label=""):
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    lower_url = url.lower()
    lower_label = (label or "").lower()
    if any(host == social or host.endswith(f".{social}") for social in IGNORED_SOCIAL_HOSTS):
        return False
    has_download_cue = any(cue in lower_label for cue in DOWNLOAD_LABEL_CUES)
    if any(promo in lower_label for promo in PROMO_LABEL_WORDS) and not has_download_cue:
        return False
    if any(keyword in lower_url for keyword in URL_KEYWORDS):
        return True
    lower_path = parsed.path.lower()
    if lower_path.endswith((".txt",".csv",".log",".zip","/raw","/download")):
        return True
    if has_download_cue and not lower_url.startswith(("mailto:","tg:")):
        return True
    return False


def parse_downloaded_payload(status, content_type, raw_bytes):
    if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        return None, f"İndirilen içerik maksimum sınırı ({MAX_FILE_SIZE_BYTES // (1024*1024)} MB) aştı."
    try:
        raw_text = raw_bytes.decode("utf-8") if raw_bytes else ""
    except UnicodeDecodeError:
        raw_text = raw_bytes.decode("latin-1", errors="replace")
    lower_sample = raw_text[:3000].lower()
    if status in (403, 503):
        if any(m in lower_sample for m in ("cloudflare","just a moment","cf-browser-verification","challenge-platform")):
            return None, f"Cloudflare koruması tespit edildi (HTTP {status})."
        return None, f"Erişim reddedildi veya sunucu meşgul (HTTP {status})."
    if status >= 400:
        return None, f"Kırık veya geçersiz bağlantı (HTTP {status})."
    if not raw_bytes:
        return None, "İndirilen dosya tamamen boş (0 byte)."
    if not raw_text.strip():
        return None, "Dosya indirildi ancak içi sadece boşluk."
    if any(m in lower_sample for m in ("cf-browser-verification","attention required! | cloudflare","just a moment...")):
        return None, "Sayfa içeriğinde Cloudflare doğrulama engeli var."
    if "text/html" in (content_type or "").lower() or "<html" in lower_sample:
        parser = PasteTextExtractor()
        parser.feed(raw_text)
        extracted = parser.get_text()
        if not extracted.strip():
            return None, "HTML ayrıştırıldı ancak metin bulunamadı."
        return extracted, None
    return raw_text, None


def _extract_strings_from_json(obj):
    results = []
    if isinstance(obj, str):
        if obj.strip():
            results.append(obj)
    elif isinstance(obj, dict):
        for key in ("content","text","body","raw","data"):
            if key in obj:
                results.extend(_extract_strings_from_json(obj[key]))
        for key, val in obj.items():
            if key not in ("content","text","body","raw","data"):
                results.extend(_extract_strings_from_json(val))
    elif isinstance(obj, list):
        for item in obj:
            results.extend(_extract_strings_from_json(item))
    return results


def _extract_pasteview_content_and_title(data):
    title = None
    candidates = [data]
    if isinstance(data, dict):
        if isinstance(data.get("title"), str) and data["title"].strip():
            title = data["title"].strip()
        for wrapper_key in ("paste","data","result"):
            inner = data.get(wrapper_key)
            if isinstance(inner, dict):
                candidates.insert(0, inner)
                if not title and isinstance(inner.get("title"), str) and inner["title"].strip():
                    title = inner["title"].strip()
    for obj in candidates:
        if isinstance(obj, dict):
            for content_key in ("content","raw","text","body"):
                val = obj.get(content_key)
                if isinstance(val, str) and val.strip():
                    return val, title
    fallback = "\n".join(_extract_strings_from_json(data)).strip()
    return (fallback or None), title


async def fetch_via_pasteview_api(session, url):
    parsed = urlparse(url)
    if "pasteview.com" not in parsed.netloc.lower() or not PASTEVIEW_API_KEY:
        return None, None, None
    paste_id = parsed.path.strip("/").split("/")[-1]
    if not paste_id:
        return None, None, "Pasteview URL içinden paste ID çıkarılamadı."
    api_url = f"https://pasteview.com/api/pastes/{paste_id}"
    headers = {"x-api-key": PASTEVIEW_API_KEY, "Accept": "application/json"}
    try:
        logger.info(f"Pasteview Resmi API deneniyor -> {api_url}")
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
            preview = payload_bytes[:200].decode("utf-8", errors="replace")
            return None, None, f"Pasteview API HTTP {status_code} döndürdü ({preview})."
        if len(payload_bytes) > MAX_FILE_SIZE_BYTES:
            return None, None, "Pasteview API yanıtı max dosya boyutunu aşıyor."
        data = json.loads(payload_bytes.decode("utf-8", errors="replace"))
        content_text, title = _extract_pasteview_content_and_title(data)
        if not content_text or not content_text.strip():
            return None, None, "Pasteview API yanıtı boş döndü."
        return content_text, title, None
    except Exception as exc:
        return None, None, f"Pasteview API hatası: {exc}"


def _infer_title_from_response(headers, raw_bytes):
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


def rewrite_to_raw_download_url(url):
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.strip("/")
    if not path:
        return url
    if host in ("pastebin.com","www.pastebin.com") and not path.startswith("raw/"):
        pid = path.split("/")[-1]
        if pid: return f"https://pastebin.com/raw/{pid}"
    if host in ("rentry.co","www.rentry.co","rentry.org","www.rentry.org") and not path.endswith("/raw"):
        return f"https://{host}/{path}/raw"
    if host in ("paste.ee","www.paste.ee") and path.startswith("p/"):
        return f"https://paste.ee/r/{path[2:]}"
    if host in ("dpaste.com","www.dpaste.com") and not path.endswith(".txt"):
        return f"https://dpaste.com/{path}.txt"
    if host in ("dpaste.org","www.dpaste.org") and not path.endswith("/raw"):
        return f"https://dpaste.org/{path}/raw"
    if host in ("hastebin.com","www.hastebin.com") and not path.startswith("raw/"):
        pid = path.split("/")[-1]
        if pid: return f"https://hastebin.com/raw/{pid}"
    if host in ("pixeldrain.com","www.pixeldrain.com") and path.startswith("u/"):
        fid = path.split("/")[1]
        if fid: return f"https://pixeldrain.com/api/file/{fid}?download"
    if host == "drive.google.com":
        m = re.search(r"/file/d/([^/]+)", parsed.path)
        if m: return f"https://drive.google.com/uc?export=download&id={m.group(1)}"
    if host in ("dropbox.com","www.dropbox.com"):
        if "dl=0" in url: return url.replace("dl=0","dl=1")
        if "dl=1" not in url:
            sep = "&" if "?" in url else "?"
            return f"{url}{sep}dl=1"
    if host == "gist.github.com" and not path.endswith("/raw"):
        return f"{url.rstrip('/')}/raw"
    return url


async def fetch_remote_content(session, url):
    raw_url = rewrite_to_raw_download_url(url)
    candidate_urls = [raw_url] if raw_url != url else []
    candidate_urls.append(url)
    last_error = "Bilinmeyen indirme hatası."
    for attempt_url in candidate_urls:
        text, title, err = await _fetch_single_url_layers(session, attempt_url)
        if text is not None:
            return text, title, None
        if err:
            last_error = err
            if attempt_url != url:
                logger.info(f"Ham URL ({attempt_url}) başarısız, orijinal deneniyor -> {url}")
    return None, None, last_error


async def _fetch_single_url_layers(session, url):
    last_error = "Bilinmeyen indirme hatası."

    api_text, api_title, api_err = await fetch_via_pasteview_api(session, url)
    if api_text is not None:
        return api_text, api_title, None
    if api_err:
        last_error = api_err
        logger.warning(api_err)

    if CurlAsyncSession is not None:
        for profile in ("chrome","safari","firefox"):
            try:
                logger.info(f"İndirme Katmanı 1 (curl_cffi / {profile}) deneniyor...")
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
                    content_type = resp.headers.get("content-type","")
                    raw_bytes = resp.content or b""
                    text, err = parse_downloaded_payload(resp.status_code, content_type, raw_bytes)
                    if text is not None:
                        return text, _infer_title_from_response(resp.headers, raw_bytes), None
                    last_error = err or last_error
                    logger.warning(f"curl_cffi ({profile}) başarısız: {last_error}")
            except Exception as exc:
                last_error = f"curl_cffi ({profile}) hatası: {exc}"
                logger.warning(last_error)

    if cloudscraper is not None:
        for interp in ("native","js2py"):
            try:
                logger.info(f"İndirme Katmanı 2 (cloudscraper | {interp}) deneniyor...")
                def _sync_cloudscraper(interpreter_name=interp):
                    scraper = cloudscraper.create_scraper(
                        interpreter=interpreter_name,
                        browser={"browser":"chrome","platform":"windows","desktop":True},
                    )
                    return scraper.get(url, timeout=HTTP_TIMEOUT_SECONDS, allow_redirects=True)
                resp = await asyncio.to_thread(_sync_cloudscraper)
                content_type = resp.headers.get("Content-Type","")
                raw_bytes = resp.content or b""
                text, err = parse_downloaded_payload(resp.status_code, content_type, raw_bytes)
                if text is not None:
                    return text, _infer_title_from_response(resp.headers, raw_bytes), None
                last_error = err or last_error
                logger.warning(f"cloudscraper ({interp}) başarısız: {last_error}")
            except Exception as exc:
                last_error = f"cloudscraper ({interp}) hatası: {exc}"
                logger.warning(last_error)

    if FLARESOLVERR_URL:
        try:
            logger.info("İndirme Katmanı 3 (FlareSolverr) deneniyor...")
            timeout = aiohttp.ClientTimeout(total=max(HTTP_TIMEOUT_SECONDS, 45))
            async with session.post(
                FLARESOLVERR_URL,
                json={"cmd":"request.get","url":url,"maxTimeout":40000},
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
                logger.warning(f"FlareSolverr başarısız: {last_error}")
        except Exception as exc:
            last_error = f"FlareSolverr hatası: {exc}"
            logger.warning(last_error)

    headers = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/124.0.0.0 Safari/537.36"),
        "Accept": "text/plain,text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    }
    try:
        timeout = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)
        async with session.get(url, headers=headers, timeout=timeout, allow_redirects=True) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > MAX_FILE_SIZE_BYTES:
                return None, None, f"Dosya boyutu limiti aşıyor ({int(cl)} byte)."
            chunks = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                chunks.extend(chunk)
                if len(chunks) > MAX_FILE_SIZE_BYTES:
                    return None, None, f"İndirilen içerik max sınırı ({MAX_FILE_SIZE_BYTES//(1024*1024)} MB) aştı."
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
        return None, None, f"Beklenmeyen indirme hatası: {exc}"


def clean_and_extract_links(raw_text, source_url=""):
    pattern = re.compile(TARGET_LINK_REGEX, re.IGNORECASE)
    matches = pattern.findall(raw_text)
    source_host = urlparse(source_url).netloc.lower() if source_url else ""
    seen = set()
    clean_links = []
    removed_count = 0
    for raw_url in matches:
        cleaned_url = raw_url.rstrip(".,;:!?\"')>]")
        if not cleaned_url or cleaned_url in seen:
            continue
        seen.add(cleaned_url)
        parsed = urlparse(cleaned_url)
        if not parsed.scheme or not parsed.netloc:
            removed_count += 1
            continue
        lower_url = cleaned_url.lower()
        if source_host and parsed.netloc.lower() == source_host:
            if parsed.path in ("","/") or any(p in parsed.path.lower() for p in PASTE_SITE_NOISE_PATHS):
                removed_count += 1
                continue
        if any(junk in lower_url for junk in JUNK_DOMAIN_KEYWORDS):
            removed_count += 1
            continue
        clean_links.append(cleaned_url)
    return clean_links, removed_count


def split_telegram_message(text, limit=4000):
    if len(text) <= limit:
        return [text]
    parts = []
    current = []
    current_len = 0
    for line in text.splitlines():
        line_len = len(line) + 1
        if current_len + line_len > limit and current:
            parts.append("\n".join(current))
            current = [line]
            current_len = line_len
        else:
            current.append(line)
            current_len += line_len
    if current:
        parts.append("\n".join(current))
    return parts


async def human_delay(label):
    delay = random.uniform(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)
    logger.info(f"Anti-ban ({label}): {delay:.2f} sn bekleniyor...")
    await asyncio.sleep(delay)


AUTO_DELETE_TASKS = set()


def schedule_auto_delete(client, chat_id, msg_id):
    if AUTO_DELETE_AFTER_HOURS <= 0:
        return
    task_key = (str(chat_id), msg_id)
    if task_key in AUTO_DELETE_TASKS:
        return
    AUTO_DELETE_TASKS.add(task_key)

    async def _delete_later():
        try:
            await asyncio.sleep(AUTO_DELETE_AFTER_HOURS * 3600)
            await client.delete_messages(chat_id, [msg_id])
            logger.info(f"Oto silme ({AUTO_DELETE_AFTER_HOURS} saat) -> Mesaj ID {msg_id}")
        except asyncio.CancelledError:
            raise
        except FloodWaitError as fw:
            await asyncio.sleep(fw.seconds + 2)
            try:
                await client.delete_messages(chat_id, [msg_id])
            except Exception as e:
                logger.warning(f"Oto silme tekrar hatası: {e}")
        except Exception as exc:
            logger.warning(f"Oto silme hatası (Mesaj ID {msg_id}): {exc}")
        finally:
            AUTO_DELETE_TASKS.discard(task_key)

    asyncio.create_task(_delete_later())


def _normalize_leetspeak(text):
    trans = str.maketrans({"0":"o","@":"a","4":"a","1":"i","!":"i","3":"e","$":"s","5":"s","7":"t"})
    normalized = (text or "").lower().translate(trans)
    return re.sub(r"([a-z])\1+", r"\1", normalized)


def _detect_mail_type_from_content(content_sample):
    if not content_sample:
        return None
    ms_domains = ("hotmail.","outlook.","live.","msn.","windowslive.")
    ms_count = 0
    total_emails = 0
    for line in content_sample.splitlines()[:600]:
        m = re.search(r"@([a-z0-9.-]+\.[a-z]{2,})", line, flags=re.IGNORECASE)
        if not m:
            continue
        total_emails += 1
        domain = m.group(1).lower()
        if any(domain.startswith(ms) for ms in ms_domains):
            ms_count += 1
    if total_emails >= 3:
        if ms_count / total_emails >= 0.65:
            return "HOTMAILS"
        return "MIX MAILS"
    return None


def _looks_like_cookie_content(name_hint="", content_sample=""):
    hint = (name_hint or "").lower()
    if any(w in hint for w in COOKIE_HINT_WORDS):
        return True
    sample = (content_sample or "")[:8000].lower()
    if any(w in sample for w in COOKIE_HINT_WORDS):
        return True
    cookie_line_re = re.compile(
        r"(?:^|\n)\s*(?:#\s*)?(?:[a-z0-9_.-]+\s+)?(?:TRUE|FALSE)\s+(?:/|\.)"
        r"|set-cookie\s*:"
        r"|\b(?:sessionid|session_id|auth_token|csrftoken|cf_clearance|__cf_bm)\s*=",
        re.IGNORECASE,
    )
    if cookie_line_re.search(sample):
        return True
    return False


def build_safe_filename(source_url="", title=None, btn_text="", line_count=0, message_hint="", content_sample=""):
    url_tail = urlparse(source_url).path.strip("/").split("/")[-1] if source_url else ""
    name_hint = " ".join(p for p in (title or "", message_hint or "", btn_text or "", url_tail) if p).strip()
    lower_hint = name_hint.lower()
    norm_hint = _normalize_leetspeak(name_hint)

    is_cookie = any(w in lower_hint for w in COOKIE_HINT_WORDS) or any(w in norm_hint for w in COOKIE_HINT_WORDS)
    is_smtp = "smtp" in lower_hint or "smtp" in norm_hint
    is_mix = "mix" in lower_hint or "mix" in norm_hint
    is_hotmail = (
        "hotmail" in lower_hint or "hots" in lower_hint
        or "hotmail" in norm_hint or "hotm" in norm_hint or "hots" in norm_hint
    )

    if is_cookie:
        base = f"HOTMAIL COOKIES {line_count}x {FILE_BRAND_HANDLE}"
        ext = ".zip"
    elif is_smtp:
        base = f"SMTP PUBLIC {line_count}x {FILE_BRAND_HANDLE}"
        ext = ".txt"
    elif is_mix and not is_hotmail:
        base = f"MIX MAILS {line_count}x {FILE_BRAND_HANDLE}"
        ext = ".txt"
    elif is_hotmail and not is_mix:
        base = f"HOTMAILS {line_count}x {FILE_BRAND_HANDLE}"
        ext = ".txt"
    else:
        detected = _detect_mail_type_from_content(content_sample)
        if detected == "HOTMAILS":
            base = f"HOTMAILS {line_count}x {FILE_BRAND_HANDLE}"
            ext = ".txt"
        elif detected == "MIX MAILS":
            base = f"MIX MAILS {line_count}x {FILE_BRAND_HANDLE}"
            ext = ".txt"
        else:
            clean_title = re.sub(r"\.(txt|csv|log|zip)$","",(title or "").strip() or url_tail or "MAILS", flags=re.IGNORECASE).strip()
            base = f"{clean_title.upper()} {line_count}x {FILE_BRAND_HANDLE}"
            ext = ".txt"

    safe_base = re.sub(r'[\\/:*?"<>|\r\n]+', "_", base).strip(" ._")
    if not safe_base:
        safe_base = f"MAILS {line_count}x {FILE_BRAND_HANDLE}"
    safe_base = safe_base[:110]
    return f"{safe_base}{ext}"


ANY_LINK_IN_FILE_PATTERN = re.compile(
    r"(?:https?://[^\s<>\"'\)\]]+|(?:t\.me|telegram\.me|telegram\.dog)/[^\s<>\"'\)\]]+|\bwww\.[^\s<>\"'\)\]]+)",
    re.IGNORECASE,
)


def clean_file_content(raw_text, source_url=""):
    pattern = ANY_LINK_IN_FILE_PATTERN if STRIP_ALL_LINKS_IN_FILE else re.compile(TARGET_LINK_REGEX, re.IGNORECASE)
    source_host = urlparse(source_url).netloc.lower() if source_url else ""
    removed_count = 0
    cleaned_lines = []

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
                    source_host and parsed.netloc.lower() == source_host
                    and (parsed.path in ("","/") or any(p in parsed.path.lower() for p in PASTE_SITE_NOISE_PATHS))
                )
                is_junk = any(junk in lower_url for junk in JUNK_DOMAIN_KEYWORDS)
                if is_site_noise or is_junk:
                    removed_count += 1
                    had_removed = True
                    new_line = new_line.replace(raw_url, "").strip()
        if had_removed:
            stripped = new_line.strip()
            if not stripped or stripped.endswith((":","-","|","->")):
                continue
            cleaned_lines.append(stripped)
        elif line.strip():
            cleaned_lines.append(line.strip())

    result = "\n".join(cleaned_lines).strip()
    return result, removed_count, len(cleaned_lines)


async def deliver_cleaned_file_to_channel(
    client, raw_content, source_url, suggested_title, btn_text,
    destination_chat, destination_title, message_hint=""
):
    cleaned_text, removed_count, line_count = clean_file_content(raw_content, source_url=source_url)
    if not cleaned_text.strip() or line_count == 0:
        logger.warning(f"Temizleme sonrası satır kalmadı (Silinen: {removed_count}).")
        return

    if FILE_BRAND_HEADER_COUNT > 0 and FILE_BRAND_HEADER_LINE:
        brand_block = "\n".join([FILE_BRAND_HEADER_LINE] * FILE_BRAND_HEADER_COUNT)
        final_file_text = f"{brand_block}\n{cleaned_text}"
    else:
        final_file_text = cleaned_text

    file_name = build_safe_filename(
        source_url, title=suggested_title, btn_text=btn_text,
        line_count=line_count, message_hint=message_hint, content_sample=cleaned_text,
    )

    cookie_hint_text = " ".join(p for p in (suggested_title or "", btn_text or "", message_hint or "", file_name or "") if p)
    is_cookie = _looks_like_cookie_content(cookie_hint_text, final_file_text)

    if is_cookie and SEND_COOKIE_AS_ZIP:
        base_name = re.sub(r"\.zip$", "", file_name)
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{base_name}/{base_name}.txt", final_file_text.encode("utf-8"))
        zip_buf.seek(0)
        zip_buf.name = file_name
        file_bytes = zip_buf
        logger.info(f"COOKIE algılandı -> ZIP: {file_name} (iç klasör: {base_name}/)")
    else:
        txt_buf = io.BytesIO(final_file_text.encode("utf-8"))
        txt_buf.name = file_name
        file_bytes = txt_buf

    caption_text = None
    if INCLUDE_SOURCE_HEADER:
        caption_text = file_name[:1000]

    logger.info(
        f"Dosya hazır -> {file_name} | Satır: {line_count} | "
        f"Üst Bilgi: {FILE_BRAND_HEADER_COUNT}x | Silinen Link: {removed_count}"
    )
    await human_delay("Hedef kanala gönderim öncesi")

    try:
        sent_msg = await client.send_file(destination_chat, file=file_bytes, caption=caption_text, force_document=True)
        if sent_msg and getattr(sent_msg, "id", None):
            _remember_limited(OWN_SENT_MESSAGE_IDS, sent_msg.id)
            schedule_auto_delete(client, destination_chat, sent_msg.id)
            logger.info(f"Gönderildi -> {file_name} | Mesaj ID: {sent_msg.id}")
        else:
            logger.error("Dosya gönderildi yanıtı boş.")
    except FloodWaitError as fw:
        wait_sec = fw.seconds + 2
        logger.warning(f"FloodWait! {wait_sec} sn bekleniyor...")
        await asyncio.sleep(wait_sec)
        file_bytes.seek(0)
        retry_msg = await client.send_file(destination_chat, file=file_bytes, caption=caption_text, force_document=True)
        if retry_msg and getattr(retry_msg, "id", None):
            _remember_limited(OWN_SENT_MESSAGE_IDS, retry_msg.id)
            schedule_auto_delete(client, destination_chat, retry_msg.id)
            logger.info(f"FloodWait sonrası gönderildi | Mesaj ID: {retry_msg.id}")
    except ChatWriteForbiddenError:
        logger.error(f"Hedef kanala ({destination_chat}) yazma izni yok!")
    except RPCError as e:
        logger.error(f"Telegram RPC hatası: {e}")


TEXT_FILE_EXTENSIONS = (".txt",".csv",".log",".ini",".conf",".list","")


def is_supported_text_document(message):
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
    is_text_mime = mime_type.startswith("text/") or mime_type in ("application/octet-stream","application/json","")
    if file_ext not in TEXT_FILE_EXTENSIONS and not mime_type.startswith("text/"):
        return None
    if not is_text_mime and file_ext not in (".txt",".csv",".log",".list"):
        return None
    return (file_name or "dosya.txt"), file_size


async def process_telegram_document_pipeline(client, message, file_name, file_size, destination_chat, destination_title):
    if file_size > MAX_FILE_SIZE_BYTES:
        logger.warning(f"Telegram dosyası boyut sınırını aşıyor: {file_name}")
        return
    await human_delay("Telegram dosyası indirme öncesi")
    logger.info(f"Telegram dosyası indiriliyor -> {file_name} ({file_size} byte)")
    buf = io.BytesIO()
    try:
        await client.download_media(message, file=buf)
        raw_bytes = buf.getvalue()
    except Exception as exc:
        logger.error(f"Telegram dosyası indirilemedi ({file_name}): {exc}")
        return
    if not raw_bytes:
        logger.warning(f"Telegram dosyası boş: {file_name}")
        return
    try:
        raw_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw_text = raw_bytes.decode("latin-1", errors="replace")
    if not raw_text.strip():
        logger.warning(f"Dosya sadece boşluk: {file_name}")
        return
    raw_msg_text = re.sub(r"https?://\S+", "", getattr(message, "raw_text", None) or "").strip()
    await deliver_cleaned_file_to_channel(
        client=client, raw_content=raw_text, source_url="",
        suggested_title=file_name, btn_text=raw_msg_text[:160],
        destination_chat=destination_chat, destination_title=destination_title,
        message_hint=raw_msg_text[:240],
    )


async def process_paste_pipeline(client, http_session, source_title, btn_text, target_url, destination_chat, destination_title, message_hint=""):
    await human_delay("HTTP indirme öncesi")
    logger.info(f"Dosya indiriliyor -> {target_url}")
    raw_content, suggested_title, fetch_error = await fetch_remote_content(http_session, target_url)
    if fetch_error or raw_content is None:
        logger.error(f"Dosya indirilemedi ({target_url}): {fetch_error}")
        return
    logger.info(f"Dosya indirildi ({len(raw_content)} karakter).")

    if SEND_AS_FILE:
        await deliver_cleaned_file_to_channel(
            client=client, raw_content=raw_content, source_url=target_url,
            suggested_title=suggested_title, btn_text=btn_text,
            destination_chat=destination_chat, destination_title=destination_title,
            message_hint=message_hint,
        )
        return

    clean_links, removed_count = clean_and_extract_links(raw_content, source_url=target_url)
    if not clean_links:
        logger.warning(f"Temiz link yok (Elenen: {removed_count}).")
        return
    logger.info(f"Linkler temizlendi | Geçerli: {len(clean_links)} | Elenen: {removed_count}")
    lines = []
    if INCLUDE_SOURCE_HEADER:
        lines.append(f"Kaynak: {source_title} | Buton: {btn_text}")
        lines.append("-"*32)
    lines.extend(clean_links)
    final_text = "\n".join(lines)
    await human_delay("Hedef kanala gönderim öncesi")
    for part_idx, chunk in enumerate(split_telegram_message(final_text), start=1):
        try:
            sent_msg = await client.send_message(destination_chat, chunk, link_preview=False)
            if sent_msg and getattr(sent_msg, "id", None):
                _remember_limited(OWN_SENT_MESSAGE_IDS, sent_msg.id)
                logger.info(f"Kanala gönderildi (Parça {part_idx}) | Mesaj ID: {sent_msg.id}")
        except FloodWaitError as fw:
            await asyncio.sleep(fw.seconds + 2)
            retry_msg = await client.send_message(destination_chat, chunk, link_preview=False)
            if retry_msg:
                _remember_limited(OWN_SENT_MESSAGE_IDS, retry_msg.id)
        except ChatWriteForbiddenError:
            logger.error(f"Hedef kanala ({destination_chat}) yazma izni yok!")
        except RPCError as e:
            logger.error(f"Telegram RPC hatası: {e}")


async def run_startup_test(client, http_session, target_title):
    logger.info(f"Başlangıç testi | Kanal: {TEST_CHANNEL} | URL: {TEST_PASTE_URL}")
    try:
        test_entity = await client.get_entity(TEST_CHANNEL)
        test_chat_title = getattr(test_entity, "title", str(TEST_CHANNEL))
    except Exception as exc:
        logger.error(f"Test kanalı çözümlenemedi: {exc}")
        return
    if SEND_AS_FILE:
        await process_paste_pipeline(
            client=client, http_session=http_session,
            source_title=f"{test_chat_title} (Test)", btn_text="Pasteview Test",
            target_url=TEST_PASTE_URL, destination_chat=TARGET_CHANNEL,
            destination_title=target_title,
        )


def resolve_self_ping_url():
    base = SELF_PING_URL.strip()
    if base:
        parsed = urlparse(base)
        if parsed.scheme and parsed.netloc:
            if parsed.path in ("","/"):
                return f"{base.rstrip('/')}/health"
            return base
        return f"https://{base.lstrip('/')}"
    return "http://127.0.0.1:8080/health"


async def self_ping_loop(session):
    interval = max(30, SELF_PING_INTERVAL_SECONDS)
    ping_url = resolve_self_ping_url()
    logger.info(f"Self-Ping aktif -> {ping_url} (Her {interval} sn)")
    while True:
        try:
            await asyncio.sleep(interval)
            timeout = aiohttp.ClientTimeout(total=15)
            async with session.get(ping_url, headers={"User-Agent":"Telethon-SelfPing/1.0"}, timeout=timeout) as resp:
                await resp.read()
                logger.info(f"Self-Ping OK -> {ping_url} (HTTP {resp.status})")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning(f"Self-Ping uyarı: {exc}")


async def auto_delete_sweep_loop(client, me_id):
    if AUTO_DELETE_AFTER_HOURS <= 0:
        return
    logger.info(f"Oto silme tarayıcısı aktif -> Hedef: {TARGET_CHANNEL}")
    while True:
        try:
            now_utc = datetime.now(timezone.utc)
            to_delete = []
            async for msg in client.iter_messages(TARGET_CHANNEL, limit=100):
                msg_date = getattr(msg, "date", None)
                if not msg_date:
                    continue
                if msg_date.tzinfo is None:
                    msg_date = msg_date.replace(tzinfo=timezone.utc)
                if msg_date < AUTO_DELETE_CUTOFF_DT:
                    break
                age_sec = (now_utc - msg_date).total_seconds()
                if age_sec < AUTO_DELETE_AFTER_HOURS * 3600:
                    continue
                if not (getattr(msg, "out", False) or getattr(msg, "sender_id", None) == me_id):
                    continue
                file_obj = getattr(msg, "file", None)
                fname = (getattr(file_obj, "name", None) or "").lower()
                if getattr(msg, "document", None) and (
                    fname.endswith(f"{FILE_BRAND_HANDLE.lower()}.txt")
                    or fname.endswith(f"{FILE_BRAND_HANDLE.lower()}.zip")
                ):
                    to_delete.append(msg.id)
            if to_delete:
                await client.delete_messages(TARGET_CHANNEL, to_delete)
                logger.info(f"Tarama ile {len(to_delete)} eski dosya silindi: {to_delete}")
            await asyncio.sleep(600)
        except asyncio.CancelledError:
            raise
        except FloodWaitError as fw:
            await asyncio.sleep(fw.seconds + 5)
        except Exception as exc:
            logger.warning(f"Oto silme tarama uyarı: {exc}")
            await asyncio.sleep(300)


# ==============================================================================
# ANA DÖNGÜ (VDS)
# ==============================================================================

async def main():
    logger.info("Telethon Userbot başlatılıyor (VDS modu)...")

    if API_ID == 0 or API_HASH == "YOUR_API_HASH":
        logger.critical("API_ID ve API_HASH tanımlanmamış!")
        return

    # VDS: StringSession varsa onu kullan, yoksa kalıcı dosya session
    if SESSION_STRING:
        session = StringSession(SESSION_STRING)
        logger.info("StringSession kullanılıyor (kalıcı).")
    else:
        session = SESSION_FILE_NAME  # Telethon otomatik olarak .session dosyası oluşturur
        logger.info(f"Dosya session kullanılıyor -> {SESSION_FILE_NAME}.session (kalıcı)")

    client = TelegramClient(session, API_ID, API_HASH)

    try:
        await client.connect()
        if not await client.is_user_authorized():
            if not PHONE_NUMBER:
                logger.critical("PHONE_NUMBER gerekli! İlk giriş için telefon numarası tanımlayın.")
                return
            logger.info(f"Oturum yok, {PHONE_NUMBER} numarasına kod gönderiliyor...")
            await client.send_code_request(PHONE_NUMBER)
            code = input("Telegram'a gelen kodu girin: ").strip()
            try:
                await client.sign_in(PHONE_NUMBER, code)
            except SessionPasswordNeededError:
                password = input("2FA şifrenizi girin: ").strip()
                await client.sign_in(password=password)

        me = await client.get_me()
        logger.info(f"Giriş OK: {me.first_name} (@{me.username or 'yok'} | ID: {me.id})")

        # İlk kez session üretildiyse StringSession'ı göster (Render'a taşımak için)
        if not SESSION_STRING:
            current_session_str = client.session.save()
            logger.info("=" * 60)
            logger.info(f"SESSION_STRING: {current_session_str}")
            logger.info("Bu değeri saklayın; Render'a taşırsanız StringSession olarak kullanılır.")
            logger.info("=" * 60)
        elif SHOW_SESSION_STRING:
            logger.info(f"SESSION_STRING: {client.session.save()}")

        try:
            await client.get_dialogs(limit=200)
        except Exception as dlg_exc:
            logger.warning(f"Diyalog önbelleği ısıtma uyarısı: {dlg_exc}")
    except Exception as exc:
        logger.critical(f"Telegram girişi başarısız: {exc}")
        return

    resolved_source_chats = list(SOURCE_CHANNELS)
    for src in SOURCE_CHANNELS:
        try:
            src_entity = await client.get_entity(src)
            src_title = getattr(src_entity, "title", None) or getattr(src_entity, "username", str(src))
            src_peer_id = utils.get_peer_id(src_entity)
            if src_peer_id not in resolved_source_chats:
                resolved_source_chats.append(src_peer_id)
            logger.info(f"Kaynak doğrulandı: {src_title} ({src_peer_id})")
        except Exception as src_exc:
            logger.warning(f"Kaynak ({src}) çözümlenemedi: {src_exc}")

    try:
        target_entity = await client.get_entity(TARGET_CHANNEL)
        target_title = getattr(target_entity, "title", str(TARGET_CHANNEL))
        logger.info(f"Hedef doğrulandı: {target_title} ({TARGET_CHANNEL})")
    except Exception as exc:
        logger.error(f"Hedef kanal ({TARGET_CHANNEL}) çözümlenemedi: {exc}")
        return

    http_session = aiohttp.ClientSession()

    async def handle_channel_message(event, event_kind):
        try:
            if event.message.id in OWN_SENT_MESSAGE_IDS:
                return
            chat = await event.get_chat()
            chat_title = getattr(chat, "title", None) or getattr(chat, "username", str(event.chat_id))
            logger.info(f"{event_kind} | Kaynak: {chat_title} | Mesaj ID: {event.message.id}")

            handled_anything = False

            doc_info = is_supported_text_document(event.message)
            if doc_info:
                doc_name, doc_size = doc_info
                doc_dedup_key = (event.chat_id, event.message.id, "telegram_document")
                if doc_dedup_key not in PROCESSED_MESSAGE_URLS:
                    _remember_limited(PROCESSED_MESSAGE_URLS, doc_dedup_key)
                    handled_anything = True
                    await process_telegram_document_pipeline(
                        client=client, message=event.message, file_name=doc_name,
                        file_size=doc_size, destination_chat=TARGET_CHANNEL,
                        destination_title=target_title,
                    )

            candidate_urls = extract_candidate_urls(event.message)
            if candidate_urls:
                logger.info("Linkler: " + ", ".join(f"[{lbl}] -> {u}" for lbl, u in candidate_urls))

            matching_targets = [(label, url) for label, url in candidate_urls if is_target_paste_url(url, label)]
            raw_msg_hint = re.sub(r"https?://\S+", "", getattr(event.message, "raw_text", None) or "").strip()[:240]

            for label, target_url in matching_targets:
                dedup_key = (event.chat_id, event.message.id, target_url)
                if dedup_key in PROCESSED_MESSAGE_URLS:
                    continue
                _remember_limited(PROCESSED_MESSAGE_URLS, dedup_key)
                handled_anything = True
                try:
                    logger.info(f"Hedef link | {label} | {target_url}")
                    await process_paste_pipeline(
                        client=client, http_session=http_session,
                        source_title=chat_title, btn_text=label, target_url=target_url,
                        destination_chat=TARGET_CHANNEL, destination_title=target_title,
                        message_hint=raw_msg_hint,
                    )
                except Exception as btn_exc:
                    logger.exception(f"Link işleme hatası ({target_url}): {btn_exc}")
                    continue

            if not handled_anything:
                logger.info(f"Mesaj ID {event.message.id} atlandı (uygun dosya/link yok).")
        except Exception as msg_exc:
            logger.exception(f"Mesaj işleme hatası: {msg_exc}")

    @client.on(events.NewMessage(chats=resolved_source_chats))
    async def handle_new_message(event):
        await handle_channel_message(event, "Yeni mesaj")

    @client.on(events.MessageEdited(chats=resolved_source_chats))
    async def handle_edited_message(event):
        await handle_channel_message(event, "Güncellenen mesaj")

    if TEST_ON_STARTUP:
        try:
            await run_startup_test(client, http_session, target_title)
        except Exception as test_exc:
            logger.error(f"Başlangıç testi hatası: {test_exc}")

    ping_task = None
    if SELF_PING_ENABLED:
        ping_task = asyncio.create_task(self_ping_loop(http_session))

    delete_sweep_task = None
    if AUTO_DELETE_AFTER_HOURS > 0:
        delete_sweep_task = asyncio.create_task(auto_delete_sweep_loop(client, me.id))

    logger.info(f"Dinleme aktif! Kaynaklar: {resolved_source_chats}")
    try:
        await client.run_until_disconnected()
    finally:
        if ping_task:
            ping_task.cancel()
            await asyncio.gather(ping_task, return_exceptions=True)
        if delete_sweep_task:
            delete_sweep_task.cancel()
            await asyncio.gather(delete_sweep_task, return_exceptions=True)
        await http_session.close()
        logger.info("Kaynaklar temiz şekilde kapatıldı.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Kullanıcı tarafından durduruldu (Ctrl+C).")
