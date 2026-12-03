import asyncio
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, simpledialog


# ================= OTOMATİK BAĞIMLILIK KURULUMU =================
def ensure_dependencies():
    def run(cmd):
        print(f"⚙️  {' '.join(cmd)}")
        subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    try:
        import playwright  # noqa: F401
    except ImportError:
        print("📦 playwright kuruluyor...")
        run([sys.executable, "-m", "pip", "install", "--quiet", "playwright"])

    print("🌐 Chromium kontrol ediliyor...")
    try:
        run([sys.executable, "-m", "playwright", "install", "chromium"])
    except subprocess.CalledProcessError:
        print("⚠️  Chromium kurulum sorunu, devam ediliyor...")


ensure_dependencies()

from playwright.async_api import async_playwright


# ================= TKINTER =================
def select_folder():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    folder = filedialog.askdirectory(title="Cookie (.txt) Klasörünü Seç")
    root.destroy()
    return Path(folder) if folder else None


def ask_keyword():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    kw = simpledialog.askstring("Keyword", "Aranacak kelime (örn: supercell):")
    root.destroy()
    return kw.strip() if kw and kw.strip() else None


# ================= COOKIE PARSE =================
def parse_cookie_bundle(file_path: Path):
    meta, cookies = {}, []
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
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
                k, v = clean.split(":", 1)
                meta[k.strip().lower()] = v.strip()
    return meta, cookies


# ================= GELEN KUTUSU ÖZETİ =================
async def inbox_summary(page):
    rows = await page.query_selector_all('[role="option"], [data-convid]')
    link = await page.query_selector(
        'a[aria-label*="Inbox"], a[aria-label*="Gelen"], '
        'button[aria-label*="Inbox"], button[aria-label*="Gelen"]'
    )
    aria = await link.get_attribute("aria-label") if link else ""
    return len(rows), (aria or "").strip()


# ================= KEYWORD ARAMA =================
async def search_keyword(page, keyword: str):
    """
    Arama yapar, DOM'da görünen sonuç satırı sayısını döner.
    NOT: Bu, gerçek toplam eşleşme sayısı DEĞİLDİR.
    Outlook web arayüzü, arama sonuçlarının toplam sayısını göstermez[citation:1].
    """
    try:
        search = await page.query_selector(
            'input[aria-label*="Search"], input[placeholder*="Search"], '
            'input[aria-label*="Ara"], input[placeholder*="Ara"], '
            'input[type="search"]'
        )
        if not search:
            return None, "Arama kutusu bulunamadı."

        await search.click()
        await search.fill(keyword)
        await page.keyboard.press("Enter")

        try:
            await page.wait_for_selector('[role="option"], [data-convid]', timeout=8000)
        except Exception:
            pass
        await page.wait_for_timeout(2500)

        rows = await page.query_selector_all('[role="option"], [data-convid]')
        return len(rows), f"'{keyword}' için görünen satır: {len(rows)}"
    except Exception as e:
        return None, f"Arama hatası: {e}"


# ================= REWARDS PUANI (SADECE BİLGİLENDİRME) =================
async def check_rewards_via_page(page):
    """
    rewards.bing.com sayfasını açmaya çalışır ve sayfadaki puanı okumaya çalışır.
    NOT: Bu yöntem GÜVENİLİR DEĞİLDİR. Rewards arka ucu OAuth token gerektirir,
    çerez değil[citation:3]. Sayfa yüklenmezse veya puan bulunamazsa None döner.
    """
    try:
        await page.goto("https://rewards.bing.com/", wait_until="domcontentloaded", timeout=20000)
        await page.wait_for_timeout(4000)
        # Puan göstergesi için yaygın seçiciler
        for sel in ['[data-bi-id*="balance"]', '.points', '[class*="balance"]', 'span[class*="point"]']:
            el = await page.query_selector(sel)
            if el:
                txt = (await el.inner_text()).strip()
                if txt:
                    return txt
        return None
    except Exception:
        return None


# ================= TEK DOSYA KONTROLÜ =================
async def check_one(browser, file_path: Path, keyword: str, try_rewards: bool):
    meta, cookies = parse_cookie_bundle(file_path)
    if not cookies:
        return {"file": file_path.name, "email": file_path.stem,
                "valid": False, "error": "Cookie okunamadı/boş.",
                "keyword": keyword, "visible_rows": 0, "keyword_results": None,
                "rewards_page_text": None}

    email_label = meta.get("email", file_path.stem)
    ctx = await browser.new_context()
    await ctx.add_cookies(cookies)
    page = await ctx.new_page()

    result = {
        "file": file_path.name,
        "email": email_label,
        "valid": False,
        "inbox_label": "",
        "visible_rows": 0,
        "keyword": keyword,
        "keyword_results": None,
        "rewards_page_text": None,
        "error": None,
    }

    try:
        await page.goto("https://outlook.live.com/mail/0/",
                        wait_until="domcontentloaded", timeout=30000)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        await page.wait_for_timeout(3000)

        try:
            url = page.url.lower()
        except Exception:
            result["error"] = "Sayfa bağlamı kayboldu."
            return result

        if "login.live.com" in url or "login.microsoftonline.com" in url:
            result["error"] = "Giriş ekranına yönlendirildi (geçersiz)."
            return result

        try:
            inbox = await page.query_selector(
                '[aria-label*="Inbox"], [aria-label*="Gelen"], [data-app-section="MailList"]'
            )
        except Exception:
            result["error"] = "Element sorgusu başarısız."
            return result

        if not (inbox or "outlook.live.com/mail" in url):
            result["error"] = "Gelen kutusu açılmadı."
            return result

        result["valid"] = True
        rows, aria = await inbox_summary(page)
        result["visible_rows"] = rows
        result["inbox_label"] = aria

        found, search_msg = await search_keyword(page, keyword)
        result["keyword_results"] = found
        if found is None:
            result["error"] = search_msg

        # Rewards'ı dene (isteğe bağlı, güvenilir değil)
        if try_rewards:
            rewards_txt = await check_rewards_via_page(page)
            result["rewards_page_text"] = rewards_txt

    except Exception as e:
        result["error"] = f"Hata: {e}"
    finally:
        await ctx.close()

    return result


# ================= KAYIT =================
def save_results(results: list[dict], out_dir: Path):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_path = out_dir / f"outlook_results_{timestamp}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    txt_path = out_dir / f"outlook_results_{timestamp}.txt"
    with open(txt_path, "w", encoding="utf-8") as f:
        for r in results:
            status = "✅" if r["valid"] else "❌"
            line = (
                f"{status} {r['email']} | "
                f"Geçerli: {r['valid']} | "
                f"Gelen kutusu: {r['inbox_label'] or '-'} | "
                f"Görünen ileti: {r['visible_rows']} | "
                f"'{r['keyword']}' görünen sonuç: {r['keyword_results']} | "
                f"Rewards (sayfa): {r['rewards_page_text'] or '-'}"
            )
            if r["error"]:
                line += f" | Not: {r['error']}"
            f.write(line + "\n")

    print(f"\n💾 JSON: {json_path}")
    print(f"💾 TXT : {txt_path}")


# ================= ANA =================
async def run(folder: Path, keyword: str, try_rewards: bool):
    files = sorted(p for p in folder.rglob("*.txt") if p.is_file())
    if not files:
        print(f"❌ '{folder}' içinde .txt yok.")
        return

    print(f"📁 {folder} | {len(files)} dosya | keyword: '{keyword}' | rewards denemesi: {try_rewards}\n")

    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            for path in files:
                r = await check_one(browser, path, keyword, try_rewards)
                results.append(r)
                status = "✅" if r["valid"] else "❌"
                print(f"{status} {r['file']} → {r['email']} | görünen: {r['visible_rows']} | "
                      f"keyword: {r['keyword_results']} | rewards: {r['rewards_page_text']}"
                      + (f" | {r['error']}" if r["error"] else ""))
        finally:
            await browser.close()

    save_results(results, folder)


def main():
    folder = select_folder()
    if not folder:
        print("❌ Klasör seçilmedi.")
        return
    keyword = ask_keyword()
    if not keyword:
        print("❌ Keyword girilmedi.")
        return

    # Rewards denemesi isteğe bağlı (konsolda sorulur)
    ans = input("Rewards puanı da okunmaya çalışılsın mı? (e/h): ").strip().lower()
    try_rewards = ans == "e"

    asyncio.run(run(folder, keyword, try_rewards))


if __name__ == "__main__":
    main()
