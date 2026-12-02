"""
Hotmail Cookie Checker - otomatik dosya bulma.
Script'in bulunduğu klasördeki (ve alt klasörlerdeki) tüm .txt cookie
dosyalarını bulur, sırayla kontrol eder. Yol yazmana gerek yok.
"""

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

# Script'in bulunduğu klasör
BASE_DIR = Path(__file__).resolve().parent


def parse_netscape_cookies(file_path: Path):
    cookies = []
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 7:
                continue
            domain, flag, path, secure, expiry, name, value = parts[:7]
            cookies.append({
                "domain": domain,
                "path": path,
                "secure": secure.upper() == "TRUE",
                "expires": int(expiry) if expiry.isdigit() else -1,
                "name": name,
                "value": value,
            })
    return cookies


async def check(file_path: Path):
    cookies = parse_netscape_cookies(file_path)
    if not cookies:
        return False, "Cookie dosyası okunamadı veya boş."

    names = {c["name"] for c in cookies}
    if "__Host-MSAAUTHP" not in names and "ESTSAUTH" not in names:
        return False, "Kritik oturum çerezi bulunamadı."

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context()
        await ctx.add_cookies(cookies)
        page = await ctx.new_page()
        try:
            await page.goto("https://outlook.live.com/mail/0/",
                            wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(5000)
            url = page.url.lower()
            if "login.live.com" in url or "login.microsoftonline.com" in url:
                return False, "Oturum açma sayfasına yönlendirildi."
            inbox = await page.query_selector(
                '[aria-label*="Inbox"], [aria-label*="Gelen"], [data-app-section="MailList"]'
            )
            if inbox:
                return True, "Gelen kutusu yüklendi, oturum geçerli."
            return False, "Outlook açıldı ama gelen kutusu yok."
        except Exception as e:
            return False, f"Hata: {e}"
        finally:
            await browser.close()


async def main():
    # Script'in yanındaki ve alt klasörlerdeki tüm .txt dosyaları
    txt_files = [p for p in BASE_DIR.rglob("*.txt") if p.is_file()]

    if not txt_files:
        print("❌ Klasörde .txt dosyası bulunamadı.")
        return

    print(f"🔎 {len(txt_files)} dosya bulundu, kontrol ediliyor...\n")

    for path in txt_files:
        try:
            ok, msg = await check(path)
            print(f"{'✅' if ok else '❌'} {path.name} → {msg}")
        except Exception as e:
            print(f"⚠️  {path.name} → Hata: {e}")


if __name__ == "__main__":
    asyncio.run(main())
