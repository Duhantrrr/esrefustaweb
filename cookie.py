import asyncio
from pathlib import Path
import tkinter as tk
from tkinter import filedialog
from playwright.async_api import async_playwright


def select_folder() -> Path | None:
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)

    folder_path = filedialog.askdirectory(
        title="Cookie (.txt) Dosyalarının Bulunduğu Klasörü Seç"
    )
    root.destroy()

    return Path(folder_path) if folder_path else None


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


async def check_inbox_status(page) -> tuple[bool, int, str]:
    for sel in ['[role="option"]', '[data-convid]', '[aria-label*="Inbox"], [aria-label*="Gelen"]']:
        try:
            await page.wait_for_selector(sel, timeout=6000)
            break
        except Exception:
            continue

    msg_rows = await page.query_selector_all('[role="option"], [data-convid]')
    row_count = len(msg_rows)

    inbox_link = await page.query_selector(
        'a[aria-label*="Inbox"], a[aria-label*="Gelen"], button[aria-label*="Inbox"], button[aria-label*="Gelen"]'
    )
    inbox_aria = await inbox_link.get_attribute("aria-label") if inbox_link else ""

    return row_count > 0, row_count, (inbox_aria or "").strip()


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
            info = inbox_aria if inbox_aria else f"Görünen ileti satırı: {row_count}"
            return True, f"[{email_label}] Geçerli | {info}"

        return False, f"[{email_label}] Beklenmeyen sayfa: {page.url}"
    except Exception as e:
        return False, f"[{email_label}] Hata: {e}"
    finally:
        await ctx.close()


async def main():
    folder = await asyncio.to_thread(select_folder)
    if not folder:
        print("❌ Klasör seçilmedi, işlem iptal edildi.")
        return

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


if __name__ == "__main__":
    asyncio.run(main())
