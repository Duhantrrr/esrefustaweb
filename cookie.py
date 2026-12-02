import asyncio
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog


# ---------- 1) OTOMATİK PIP KURULUMU ----------
def ensure_dependencies():
    """Gerekli paketleri ve Playwright tarayıcısını otomatik kurar."""
    def run(cmd):
        print(f"⚙️  Çalıştırılıyor: {' '.join(cmd)}")
        subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    try:
        import playwright  # noqa: F401
    except ImportError:
        print("📦 playwright kuruluyor...")
        run([sys.executable, "-m", "pip", "install", "--quiet", "playwright"])

    # Chromium tarayıcısı kurulu mu kontrol et (basit yol: her zaman dene, zaten kuruluysa hızlı geçer)
    print("🌐 Chromium tarayıcısı kontrol ediliyor...")
    try:
        run([sys.executable, "-m", "playwright", "install", "chromium"])
    except subprocess.CalledProcessError:
        print("⚠️  Chromium kurulumunda sorun oldu, devam ediliyor...")


ensure_dependencies()

from playwright.async_api import async_playwright  # kurulumdan SONRA import


# ---------- 2) KLASÖR SEÇİMİ ----------
def select_folder() -> Path | None:
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    folder_path = filedialog.askdirectory(
        title="Cookie (.txt) Dosyalarının Bulunduğu Klasörü Seç"
    )
    root.destroy()
    return Path(folder_path) if folder_path else None


# ---------- 3) COOKIE PARSE ----------
def parse_cookie_bundle(file_path: Path):
    meta = {}
    cookies = []

    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if "\t" in line:
                parts = line.split("\t")
                if len(parts) >= 7:
                    domain, flag, path, secure, expiry, name, value = parts[:7]
                    if name:
                        cookies.append({
                            "domain": domain,
                            "path": path,
                            "secure": secure.upper() == "TRUE",
                            "expires": int(expiry) if expiry.isdigit() else -1,
                            "name": name,
                            "value": value,
                        })
                continue

            clean = line.lstrip("–- ").strip()
            if ":" in clean:
                key, val = clean.split(":", 1)
                meta[key.strip().lower()] = val.strip()

    return meta, cookies


# ---------- 4) GELEN KUTUSU SAYIMI ----------
async def check_inbox_status(page) -> tuple[bool, int, str]:
    """
    Dönen: (mesaj var mı, görünen ileti satırı sayısı, gelen kutusu etiketi)
    """
    msg_rows = await page.query_selector_all('[role="option"], [data-convid]')
    row_count = len(msg_rows)

    inbox_link = await page.query_selector(
        'a[aria-label*="Inbox"], a[aria-label*="Gelen"], '
        'button[aria-label*="Inbox"], button[aria-label*="Gelen"]'
    )
    inbox_aria = await inbox_link.get_attribute("aria-label") if inbox_link else ""

    return row_count > 0, row_count, (inbox_aria or "").strip()


# ---------- 5) TEK DOSYA KONTROLÜ ----------
async def check_with_browser(browser, file_path: Path):
    meta, cookies = parse_cookie_bundle(file_path)
    if not cookies:
        return False, "Cookie dosyası okunamadı veya boş."

    email_label = meta.get("email", file_path.stem)
    ctx = await browser.new_context()
    await ctx.add_cookies(cookies)
    page = await ctx.new_page()

    try:
        await page.goto(
            "https://outlook.live.com/mail/0/",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        try:
            await page.wait_for_selector(
                '[aria-label*="Inbox"], [aria-label*="Gelen"], [data-app-section="MailList"]',
                timeout=15000,
            )
        except Exception:
            pass

        url = page.url.lower()
        if "login.live.com" in url or "login.microsoftonline.com" in url:
            return False, f"[{email_label}] Oturum geçersiz (giriş ekranına yönlendirildi)."

        inbox = await page.query_selector(
            '[aria-label*="Inbox"], [aria-label*="Gelen"], [data-app-section="MailList"]'
        )
        if inbox or "outlook.live.com/mail" in url:
            has_msgs, row_count, inbox_aria = await check_inbox_status(page)
            # Gelen kutusu etiketi genelde "Inbox, 12 unread" gibi gelir; onu da göster
            info = f"Gelen kutusu: {inbox_aria or 'yüklendi'}, görünen ileti: {row_count}"
            return True, f"[{email_label}] Geçerli | {info}"

        return False, f"[{email_label}] Beklenmeyen sayfa: {page.url}"
    except Exception as e:
        return False, f"[{email_label}] Hata: {e}"
    finally:
        await ctx.close()


# ---------- 6) ANA AKIŞ ----------
async def run_checker(folder: Path):
    txt_files = sorted(p for p in folder.rglob("*.txt") if p.is_file())
    if not txt_files:
        print(f"❌ '{folder}' içinde .txt dosyası bulunamadı.")
        return

    print(f"📁 Seçilen klasör: {folder}")
    print(f"🔎 {len(txt_files)} dosya bulundu, kontrol başlıyor...\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            for path in txt_files:
                ok, msg = await check_with_browser(browser, path)
                print(f"{'✅' if ok else '❌'} {path.name} → {msg}")
        finally:
            await browser.close()


def main():
    folder = select_folder()
    if not folder:
        print("❌ Klasör seçilmedi, işlem iptal edildi.")
        return
    asyncio.run(run_checker(folder))


if __name__ == "__main__":
    main()
