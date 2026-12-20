import os
import re
from pathlib import Path
from collections import defaultdict

# ═══════════════════════════════════════════════════════════════
#  ÜLKE TESPİTİ
# ═══════════════════════════════════════════════════════════════

COUNTRY_NAMES = {
    "US": "USA", "GB": "UNITED KINGDOM", "CA": "CANADA", "AU": "AUSTRALIA",
    "DE": "GERMANY", "FR": "FRANCE", "IT": "ITALY", "ES": "SPAIN", "BR": "BRAZIL",
    "IN": "INDIA", "JP": "JAPAN", "KR": "SOUTH KOREA", "CN": "CHINA", "RU": "RUSSIA",
    "MX": "MEXICO", "SA": "SAUDI ARABIA", "AE": "UAE", "TR": "TURKEY", "NL": "NETHERLANDS",
    "SE": "SWEDEN", "NO": "NORWAY", "DK": "DENMARK", "FI": "FINLAND", "PL": "POLAND",
    "CZ": "CZECHIA", "GR": "GREECE", "PT": "PORTUGAL", "IE": "IRELAND", "CH": "SWITZERLAND",
    "AT": "AUSTRIA", "BE": "BELGIUM", "IS": "ICELAND", "NZ": "NEW ZEALAND", "SG": "SINGAPORE",
    "MY": "MALAYSIA", "ID": "INDONESIA", "TH": "THAILAND", "VN": "VIETNAM", "PH": "PHILIPPINES",
    "PK": "PAKISTAN", "AR": "ARGENTINA", "CL": "CHILE", "CO": "COLOMBIA", "IL": "ISRAEL",
    "IR": "IRAN", "EG": "EGYPT", "NG": "NIGERIA", "KE": "KENYA", "MA": "MOROCCO",
    "PE": "PERU", "BO": "BOLIVIA", "PY": "PARAGUAY", "UY": "URUGUAY", "VE": "VENEZUELA",
    "EC": "ECUADOR", "DO": "DOMINICAN REPUBLIC", "PA": "PANAMA", "GT": "GUATEMALA",
    "CR": "COSTA RICA", "HN": "HONDURAS", "SV": "EL SALVADOR", "NI": "NICARAGUA",
    "CU": "CUBA", "HT": "HAITI", "JM": "JAMAICA", "TT": "TRINIDAD AND TOBAGO",
    "BS": "BAHAMAS", "BB": "BARBADOS", "PR": "PUERTO RICO",
    "TN": "TUNISIA", "DZ": "ALGERIA", "LY": "LIBYA", "SD": "SUDAN", "ET": "ETHIOPIA",
    "TZ": "TANZANIA", "UG": "UGANDA", "RW": "RWANDA", "SN": "SENEGAL", "CI": "IVORY COAST",
    "CM": "CAMEROON", "ZW": "ZIMBABWE", "ZM": "ZAMBIA", "MZ": "MOZAMBIQUE", "AO": "ANGOLA",
    "BW": "BOTSWANA", "NA": "NAMIBIA", "MU": "MAURITIUS", "MG": "MADAGASCAR", "GH": "GHANA",
    "QA": "QATAR", "KW": "KUWAIT", "BH": "BAHRAIN", "OM": "OMAN", "JO": "JORDAN",
    "LB": "LEBANON", "SY": "SYRIA", "IQ": "IRAQ", "PS": "PALESTINE", "YE": "YEMEN",
    "KZ": "KAZAKHSTAN", "UZ": "UZBEKISTAN", "KG": "KYRGYZSTAN", "TJ": "TAJIKISTAN",
    "TM": "TURKMENISTAN", "AZ": "AZERBAIJAN", "AM": "ARMENIA", "GE": "GEORGIA",
    "MD": "MOLDOVA", "BY": "BELARUS", "LT": "LITHUANIA", "LV": "LATVIA", "EE": "ESTONIA",
    "HR": "CROATIA", "SI": "SLOVENIA", "RS": "SERBIA", "BA": "BOSNIA", "MK": "NORTH MACEDONIA",
    "AL": "ALBANIA", "ME": "MONTENEGRO", "CY": "CYPRUS", "MT": "MALTA", "LU": "LUXEMBOURG",
    "LI": "LIECHTENSTEIN", "MC": "MONACO", "AD": "ANDORRA", "SM": "SAN MARINO", "VA": "VATICAN",
    "LK": "SRI LANKA", "NP": "NEPAL", "BT": "BHUTAN", "MV": "MALDIVES", "AF": "AFGHANISTAN",
    "MM": "MYANMAR", "KH": "CAMBODIA", "LA": "LAOS", "BN": "BRUNEI", "PG": "PAPUA NEW GUINEA",
    "FJ": "FIJI", "WS": "SAMOA", "TO": "TONGA", "SB": "SOLOMON ISLANDS", "VU": "VANUATU",
    "UNKNOWN": "UNKNOWN"
}

PROVIDER_COUNTRY = {
    "gmail.com": "US", "googlemail.com": "US", "yahoo.com": "US", "ymail.com": "US",
    "outlook.com": "US", "hotmail.com": "US", "live.com": "US", "msn.com": "US",
    "aol.com": "US", "icloud.com": "US", "me.com": "US", "mac.com": "US",
    "gmx.com": "US", "gmx.net": "DE", "gmx.de": "DE", "web.de": "DE", "t-online.de": "DE",
    "freenet.de": "DE", "1und1.de": "DE", "mail.com": "US", "zoho.com": "US",
    "yandex.com": "RU", "yandex.ru": "RU", "blueyonder.co.uk": "GB", "ntlworld.com": "GB",
    "virginmedia.com": "GB", "btinternet.com": "GB", "sky.com": "GB", "talktalk.net": "GB",
    "orange.fr": "FR", "free.fr": "FR", "laposte.net": "FR", "libero.it": "IT",
    "seznam.cz": "CZ", "wp.pl": "PL", "o2.pl": "PL", "interia.pl": "PL",
    "rambler.ru": "RU", "mail.ru": "RU", "naver.com": "KR", "qq.com": "CN",
    "comcast.net": "US", "verizon.net": "US", "att.net": "US", "cox.net": "US",
    "sbcglobal.net": "US", "bellsouth.net": "US", "charter.net": "US", "shaw.ca": "CA",
    "rogers.com": "CA", "telus.net": "CA", "bigpond.com": "AU", "optusnet.com.au": "AU",
    "xtra.co.nz": "NZ", "posteo.de": "DE", "mailbox.org": "DE", "windstream.net": "US",
    "tinyworld.co.uk": "GB", "tiscali.co.uk": "GB", "lineone.net": "GB",
    "uol.com.br": "BR", "bol.com.br": "BR", "ig.com.br": "BR", "terra.com.br": "BR",
    "zipmail.com.br": "BR", "r7.com": "BR", "globo.com": "BR", "globomail.com": "BR"
}

TLD_COUNTRY = {
    "uk": "GB", "de": "DE", "fr": "FR", "it": "IT", "es": "ES", "nl": "NL",
    "be": "BE", "ch": "CH", "at": "AT", "se": "SE", "no": "NO", "dk": "DK",
    "fi": "FI", "ie": "IE", "pt": "PT", "pl": "PL", "cz": "CZ", "sk": "SK",
    "hu": "HU", "ro": "RO", "bg": "BG", "gr": "GR", "tr": "TR", "ru": "RU",
    "ua": "UA", "us": "US", "ca": "CA", "au": "AU", "nz": "NZ", "za": "ZA",
    "in": "IN", "pk": "PK", "bd": "BD", "jp": "JP", "kr": "KR", "cn": "CN",
    "tw": "TW", "hk": "HK", "sg": "SG", "my": "MY", "th": "TH", "vn": "VN",
    "ph": "PH", "id": "ID", "br": "BR", "mx": "MX", "ar": "AR", "cl": "CL",
    "co": "CO", "il": "IL", "ir": "IR", "sa": "SA", "ae": "AE", "eg": "EG",
    "ng": "NG", "ke": "KE", "ma": "MA", "pe": "PE", "bo": "BO", "py": "PY",
    "uy": "UY", "ve": "VE", "ec": "EC", "do": "DO", "pa": "PA", "gt": "GT",
    "cr": "CR", "hn": "HN", "sv": "SV", "ni": "NI", "cu": "CU", "ht": "HT",
    "jm": "JM", "tt": "TT", "bs": "BS", "bb": "BB", "pr": "PR",
    "tn": "TN", "dz": "DZ", "ly": "LY", "sd": "SD", "et": "ET", "tz": "TZ",
    "ug": "UG", "rw": "RW", "sn": "SN", "ci": "CI", "cm": "CM", "zw": "ZW",
    "zm": "ZM", "mz": "MZ", "ao": "AO", "bw": "BW", "na": "NA", "mu": "MU",
    "mg": "MG", "gh": "GH", "qa": "QA", "kw": "KW", "bh": "BH", "om": "OM",
    "jo": "JO", "lb": "LB", "sy": "SY", "iq": "IQ", "ps": "PS", "ye": "YE",
    "kz": "KZ", "uz": "UZ", "kg": "KG", "tj": "TJ", "tm": "TM", "az": "AZ",
    "am": "AM", "ge": "GE", "md": "MD", "by": "BY", "lt": "LT", "lv": "LV",
    "ee": "EE", "hr": "HR", "si": "SI", "rs": "RS", "ba": "BA", "mk": "MK",
    "al": "AL", "me": "ME", "cy": "CY", "mt": "MT", "is": "IS", "lu": "LU",
    "li": "LI", "mc": "MC", "ad": "AD", "sm": "SM", "va": "VA",
    "lk": "LK", "np": "NP", "bt": "BT", "mv": "MV", "af": "AF", "mm": "MM",
    "kh": "KH", "la": "LA", "bn": "BN", "pg": "PG", "fj": "FJ", "ws": "WS",
    "to": "TO", "sb": "SB", "vu": "VU",
}

HEADER_LINES = (
    "ULP SEARCHER - https://t.me/UltimateUlpSearchBot\n"
    "TELEGRAM CHANNELS - https://t.me/+G921UrFoR4oyNWI0\n"
) * 10


def country_for(email: str) -> str:
    if "@" not in email:
        return "UNKNOWN"
    domain = email.split("@", 1)[1].lower()
    if domain in PROVIDER_COUNTRY:
        return PROVIDER_COUNTRY[domain]
    tld = domain.rsplit(".", 1)[-1]
    if tld in TLD_COUNTRY:
        return TLD_COUNTRY[tld]
    if len(tld) == 2:
        return tld.upper()
    return "UNKNOWN"


# ═══════════════════════════════════════════════════════════════
#  ANA FONKSİYON
# ═══════════════════════════════════════════════════════════════

def split_by_country(input_file: str, output_dir: str = None):
    input_path = Path(input_file)
    if not input_path.exists():
        print(f"❌ Dosya bulunamadı: {input_file}")
        return

    if output_dir is None:
        output_dir = input_path.parent / f"Countries_{input_path.stem}"

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    by_country = defaultdict(list)
    total = 0
    errors = 0

    print(f"📂 Okunuyor: {input_path}")
    with open(input_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or ":" not in line:
                continue
            email = line.split(":", 1)[0].strip()
            if "@" not in email:
                errors += 1
                continue
            cc = country_for(email)
            by_country[cc].append(line)
            total += 1

    print(f"✅ {total:,} satır okundu, {len(by_country)} ülke bulundu")
    if errors:
        print(f"⚠️  {errors} geçersiz satır atlandı")

    for cc, lines in sorted(by_country.items(), key=lambda x: -len(x[1])):
        name = COUNTRY_NAMES.get(cc, cc)
        filename = f"{name} [{len(lines)}] @watronsgeteway.txt"
        path = out / filename
        with open(path, "w", encoding="utf-8") as f:
            f.write(HEADER_LINES)
            f.write(f"# {name} ({cc}) - {len(lines)} accounts\n\n")
            for line in lines:
                f.write(line + "\n")
        print(f"  ✔ {filename}")

    print(f"\n📁 Kaydedildi: {out}")


# ═══════════════════════════════════════════════════════════════
#  ÇALIŞTIR
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        split_by_country(sys.argv[1])
    else:
        # Tkinter ile dosya seç
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            path = filedialog.askopenfilename(
                title="mail:pass dosyasını seç",
                filetypes=[("Text", "*.txt"), ("Tüm dosyalar", "*.*")]
            )
            root.destroy()
            if path:
                split_by_country(path)
            else:
                print("Dosya seçilmedi.")
        except Exception as e:
            print(f"Tkinter hatası: {e}")
            print("Kullanım: python ulke_ayir.py combos.txt")
