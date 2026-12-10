# -*- coding: utf-8 -*-
"""
Ulp Searcher Bot - Çok Dilli, Renkli Butonlu, VIP/Cloud & Admin Panelli Telegram Botu
Desteklenen Diller: Türkçe (tr), İngilizce (en), Fransızca (fr), Arapça (ar), İtalyanca (it)
"""

import subprocess
import sys

def _auto_install_deps():
    try:
        import telebot
    except ImportError:
        print("[Bilgi] pyTelegramBotAPI eksik, bot pipleri kendi içinde indiriyor...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", "pyTelegramBotAPI>=4.26.0"])
        except Exception as e:
            print(f"[Uyarı] Otomatik pip kurulumu: {e}")

_auto_install_deps()

import copy
import hashlib
import html
import io
import json
import logging
import mmap
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock

import telebot
from telebot import types
from telebot.apihelper import ApiTelegramException

# ==============================================================================
# SABİTLER VE YAPILANDIRMA
# ==============================================================================

BOT_TOKEN = "9279330497:AAHRssu_3xwtLJJfD8_IumKHbQbuJB40WxI"  # BotFather'dan alınan Telegram bot tokeni
BOT_USERNAME = "UltimateUlpSearchBot"  # Dosya adlarında kullanılan bot kullanıcı adı
REQUIRED_CHANNEL = "@kanal_adi"  # Geriye dönük tekli kanal sabiti
REQUIRED_CHANNELS: List[Dict[str, Any]] = [
    {"id": -1004334128912, "invite_url": "https://t.me/+n8g59sgg9Yc5MWM8", "name": "Kanal 1"},
    {"id": -1006073170988, "invite_url": "https://t.me/+OTuow5ZXUZ03Mzlk", "name": "Kanal 2"},
    {"id": -1004403242787, "invite_url": "https://t.me/+E2JwN-lZmVZiNmU8", "name": "Kanal 3"},
]  # Zorunlu kanallar (katılma veya istek gönderme yeterli, istekler onaylanmaz)
ADMIN_IDS: List[int] = [9030805885]  # Admin paneline erişebilecek Telegram kullanıcı ID listesi
INITIAL_VIP_USER_IDS: List[int] = []  # İlk kurulumda tanımlanacak başlangıç VIP ID'leri

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VAULT_DIR = os.path.join(os.path.expanduser("~"), ".azkaban_ulp_vault")  # ZIP güncellemelerinde korunan kalıcı yedek kasa
BACKUP_DIR = os.path.join(BASE_DIR, "backups")  # Yerel başlangıç yedek klasörü

DATABASE_FILE = os.path.join(BASE_DIR, "data.txt")  # url:log:pass formatındaki büyük metin veritabanı
USER_LANGS_FILE = os.path.join(BASE_DIR, "user_langs.json")  # Kullanıcı dil tercihleri JSON dosyası
PREMIUM_USERS_FILE = os.path.join(BASE_DIR, "premium_users.json")  # Bot içi VIP üyelikleri JSON dosyası
CLOUD_USERS_FILE = os.path.join(BASE_DIR, "cloud_users.json")  # Private ULP Cloud üyelikleri JSON dosyası (VIP'den ayrı)
USERS_FILE = os.path.join(BASE_DIR, "users.json")  # Kayıtlı tüm kullanıcılar JSON dosyası
SEARCH_STATS_FILE = os.path.join(BASE_DIR, "search_stats.json")  # En çok aranan domain istatistikleri JSON dosyası
PAYMENTS_FILE = os.path.join(BASE_DIR, "payments.json")  # Kripto ödeme ve kanıt onay kayıtları JSON dosyası
JOIN_REQUESTS_FILE = os.path.join(BASE_DIR, "join_requests.json")  # Zorunlu kanal katılım istekleri JSON dosyası
USER_STATE_FILE = os.path.join(BASE_DIR, "user_state.json")  # Yeniden başlatmada korunan kullanıcı oturum & arama durumu
DB_META_FILE = os.path.join(BASE_DIR, "db_meta.json")  # Veritabanı değişiklik ve bildirim takip dosyası
REFERRALS_FILE = os.path.join(BASE_DIR, "referrals.json")  # Referans davet ve otomatik VIP ödül kayıtları

PERSISTENT_JSON_NAMES: Tuple[str, ...] = (
    "user_langs.json",
    "premium_users.json",
    "cloud_users.json",
    "users.json",
    "search_stats.json",
    "payments.json",
    "join_requests.json",
    "user_state.json",
    "db_meta.json",
    "referrals.json",
)
_PERSISTENT_JSON_SET = set(PERSISTENT_JSON_NAMES)

RESULTS_PER_PAGE = 500  # Normal kullanıcılara tek seferde gösterilecek maksimum sonuç sayısı
REFERRALS_REQUIRED_FOR_VIP = 15  # Otomatik VIP için gereken referans sayısı
REFERRAL_VIP_DAYS = 3  # 15 referans tamamlanınca otomatik verilen VIP süresi (tamamlanana kadar gizli tutulur)
MAX_TELEGRAM_DOC_BYTES = 45 * 1024 * 1024  # Telegram 50 MB dosya sınırı için güvenli 45 MB üst limit
RESULT_FILE_HEADER_LINE = "Searchy By @UltimateUlpSearchBot"
RESULT_FILE_HEADER_REPEAT = 20  # Her sonuç dosyasının ilk 20 satırına eklenecek başlık
MAX_MESSAGE_LENGTH = 4096  # Telegram tek mesaj maksimum karakter limiti
DEFAULT_LANG = "en"  # Eksik çeviri durumunda kullanılacak varsayılan dil

# ==============================================================================
# VIP, PRIVATE ULP CLOUD VE KRİPTO CÜZDANLAR
# ==============================================================================

CRYPTO_WALLETS: Dict[str, Dict[str, str]] = {
    "usdt_trc20": {"name": "USDT (TRC20)", "address": "TGN2RaADqVH2JCXHrhqPaUMsdFfrQ8fpTd"},
    "btc": {"name": "Bitcoin (BTC)", "address": "bc1qpg2mf28ja94sgazyvysmfx9fmvnx42k73tkz5d"},
    "ltc": {"name": "Litecoin (LTC)", "address": "ltc1qczrus9ypqs7fmgmwcmfr7cyuyj0wu5u2hc5r42"},
    "eth": {"name": "Ethereum (ETH)", "address": "0x2008C18E3eFB75f7eC774822A263B15523ac938a"},
    "bnb": {"name": "Binance Coin (BNB)", "address": "0x2008C18E3eFB75f7eC774822A263B15523ac938a"},
}

VIP_PLANS: Dict[str, Dict[str, Any]] = {
    "vip_3d": {
        "name": "3 Günlük VIP",
        "names": {"tr": "3 Günlük VIP", "en": "3 Days VIP", "fr": "VIP 3 Jours", "ar": "VIP 3 أيام", "it": "VIP 3 Giorni"},
        "price": "$10",
        "days": 3,
        "tier": "vip",
    },
    "vip_7d": {
        "name": "1 Haftalık VIP",
        "names": {"tr": "1 Haftalık VIP", "en": "1 Week VIP", "fr": "VIP 1 Semaine", "ar": "VIP أسبوع", "it": "VIP 1 Settimana"},
        "price": "$17",
        "days": 7,
        "tier": "vip",
    },
    "vip_30d": {
        "name": "1 Aylık VIP",
        "names": {"tr": "1 Aylık VIP", "en": "1 Month VIP", "fr": "VIP 1 Mois", "ar": "VIP شهر", "it": "VIP 1 Mese"},
        "price": "$35",
        "days": 30,
        "tier": "vip",
    },
    "vip_unlimited": {
        "name": "Sınırsız VIP",
        "names": {"tr": "Sınırsız VIP", "en": "Unlimited VIP", "fr": "VIP Illimité", "ar": "VIP غير محدود", "it": "VIP Illimitato"},
        "price": "$200",
        "days": None,
        "tier": "vip",
    },
}

CLOUD_PLANS: Dict[str, Dict[str, Any]] = {
    "cloud_3d": {
        "name": "3 Günlük Private ULP Cloud",
        "names": {"tr": "3 Günlük Private ULP Cloud", "en": "3 Days Private ULP Cloud", "fr": "Private ULP Cloud 3 Jours", "ar": "Private ULP Cloud 3 أيام", "it": "Private ULP Cloud 3 Giorni"},
        "price": "$15",
        "days": 3,
        "tier": "cloud",
    },
    "cloud_7d": {
        "name": "1 Haftalık Private ULP Cloud",
        "names": {"tr": "1 Haftalık Private ULP Cloud", "en": "1 Week Private ULP Cloud", "fr": "Private ULP Cloud 1 Semaine", "ar": "Private ULP Cloud أسبوع", "it": "Private ULP Cloud 1 Settimana"},
        "price": "$20",
        "days": 7,
        "tier": "cloud",
    },
    "cloud_14d": {
        "name": "2 Haftalık Private ULP Cloud",
        "names": {"tr": "2 Haftalık Private ULP Cloud", "en": "2 Weeks Private ULP Cloud", "fr": "Private ULP Cloud 2 Semaines", "ar": "Private ULP Cloud أسبوعين", "it": "Private ULP Cloud 2 Settimane"},
        "price": "$35",
        "days": 14,
        "tier": "cloud",
    },
    "cloud_30d": {
        "name": "1 Aylık Private ULP Cloud",
        "names": {"tr": "1 Aylık Private ULP Cloud", "en": "1 Month Private ULP Cloud", "fr": "Private ULP Cloud 1 Mois", "ar": "Private ULP Cloud شهر", "it": "Private ULP Cloud 1 Mese"},
        "price": "$50",
        "days": 30,
        "tier": "cloud",
    },
    "cloud_unlimited": {
        "name": "Sınırsız Private ULP Cloud",
        "names": {"tr": "Sınırsız Private ULP Cloud", "en": "Unlimited Private ULP Cloud", "fr": "Private ULP Cloud Illimité", "ar": "Private ULP Cloud غير محدود", "it": "Private ULP Cloud Illimitato"},
        "price": "$300",
        "days": None,
        "tier": "cloud",
    },
}

# ==============================================================================
# LOGLAMA YAPILANDIRMASI
# ==============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("UlpSearcherBot")

_file_lock = threading.RLock()
_json_cache: Dict[str, Tuple[Tuple[int, int, int], Any]] = {}
_db_lines_cache: Dict[str, Tuple[Tuple[int, int, int], int]] = {}
_search_cache: "OrderedDict[Tuple[str, Tuple[int, int, int], str], List[str]]" = OrderedDict()
_known_users_cache: Dict[str, Dict[str, str]] = {}
_keyboard_cache: Dict[Tuple[Any, ...], Any] = {}
_bg_executor = ThreadPoolExecutor(max_workers=16)
_db_notify_lock = threading.Lock()
_db_watcher_started = False
_bot_username_cache: Optional[str] = None
user_state: Dict[int, Dict[str, Any]] = {}

DOMAIN_REGEX = re.compile(
    r"^(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z]{2,63}$"
)

SUPPORTED_LANGUAGES: Dict[str, str] = {
    "tr": "🇹🇷 Türkçe",
    "en": "🇬🇧 English",
    "fr": "🇫🇷 Français",
    "ar": "🇸🇦 العربية",
    "it": "🇮🇹 Italiano",
}

# ==============================================================================
# ÇOK DİLLİ ÇEVİRİ SÖZLÜĞÜ (5 DİL)
# ==============================================================================

MESSAGES: Dict[str, Dict[str, str]] = {
    "tr": {
        "select_language": "🌐 Lütfen kullanmak istediğiniz dili seçin:",
        "language_updated": "✅ Dil tercihiniz Türkçe olarak güncellendi.",
        "must_join_channel": "❌ Devam edebilmek için aşağıdaki zorunlu kanallara katılmalı veya katılım isteği göndermelisiniz:",
        "join_channel_btn": "📢 {label} · Katıl / İstek At",
        "check_membership_btn": "✅ Katıldım / İstek Attım",
        "not_joined_yet": "❌ Tüm zorunlu kanallara henüz katılmadığınız veya istek göndermediğiniz görünüyor. Daha önce istek gönderdiyseniz isteği iptal edip tekrar gönderin ve yeniden deneyin.",
        "main_menu_text": "🏠 @UltimateUlpSearchBot Ana Menü\n\nArama yapmak için Search butonuna basın veya aşağıdaki renkli butonlardan bir işlem seçin:",
        "search_domain_btn": "🔍 Search",
        "main_menu_btn": "🏠 Ana Menü",
        "change_lang_btn": "🌐 Dil Değiştir",
        "new_search_btn": "🔍 Search",
        "search_menu_text": "🔍 Domain Arama\n\nLütfen aramak istediğiniz domaini yazıp mesaj olarak gönderin (örnek: outlook.com):",
        "file_results_caption": "📄 {domain} sonuçları dosya olarak hazır!\n📊 Dosyadaki satır: {count} · Toplam veritabanı eşleşmesi: {total} · Başlangıç: {offset}",
        "file_format_normal": "📁 Tür: Normal (url:log:pass)",
        "file_format_nourl": "✂️ Tür: URL'siz (log:pass)",
        "file_results_auto_delete_notice": "⏳ Bu sonuç dosyaları güvenlik nedeniyle 2 dakika sonra otomatik olarak silinecektir.",
        "vip_unlock_hint": "💎 Tüm sonuçlara erişmek için VIP alın!",
        "ask_domain": "🔍 Aramak istediğiniz domain adresini yazın (örnek: outlook.com):",
        "searching": "🔍 {domain} için arama yapılıyor, lütfen bekleyin...",
        "results_header": "✅ {domain} için sonuçlar: {count} kayıt gösteriliyor (Tüm veritabanında toplam: {total} sonuç, başlangıç: {offset}):\n\n",
        "no_results": "❌ {domain} için veritabanında hiç sonuç bulunamadı (Toplam: 0).",
        "no_more_results": "❌ Gösterilecek başka sonuç kalmadı.",
        "more_results_btn": "🔍 Daha Fazla Sonuç",
        "buy_vip_btn": "💎 VIP Al",
        "admin_btn": "🛡️ Admin Paneli",
        "back_btn": "⬅️ Geri Dön",
        "more_options_prompt": "📊 Veritabanında {domain} için toplam {total} sonuç mevcut ({shown} tanesi gösterildi). Tüm sonuçlara erişmek için aşağıdan VIP alabilirsiniz:",
        "single_page_prompt": "📊 Veritabanında {domain} için toplam {total} sonuç bulundu. Tüm sonuçlara ve yüksek limitlere erişmek için VIP alabilirsiniz:",
        "premium_required": "💎 Tüm sonuçlara erişmek için bot içi VIP üyelik gereklidir. Aşağıdan hemen VIP paketi seçebilirsiniz:",
        "vip_menu_text": "💎 Bot İçi VIP Üyelik Paketleri\n\nBot içi VIP ile aramalarda 500 limitine takılmadan TÜM sonuçları tek seferde alabilirsiniz (Private ULP Cloud'dan ayrıdır):\n• 3 Günlük VIP: $10\n• 1 Haftalık VIP: $17\n• 1 Aylık VIP: $35\n• Sınırsız VIP: $200\n\nSatın almak istediğiniz VIP paketini seçin:",
        "cloud_menu_text": "☁️ Private ULP Cloud Paketleri\n\nBot içi VIP'den bağımsız özel Private ULP Cloud erişim paketleri:\n• 3 Günlük Cloud: $15\n• 1 Haftalık Cloud: $20\n• 2 Haftalık Cloud: $35\n• 1 Aylık Cloud: $50\n• Sınırsız Cloud: $300\n\nSatın almak istediğiniz Private Cloud paketini seçin:",
        "private_cloud_btn": "☁️ Private ULP Cloud",
        "vip_packages_btn": "💎 VIP Paketleri",
        "plan_selected_info": "✅ Seçilen Paket: {plan_name}\n💳 Tutar: {price}\n\nÖdeme yapmak istediğiniz kripto para ağını aşağıdan seçin:",
        "crypto_address_prompt": "💳 {plan_name} ({price})\n🪙 Ağ: {coin_name}\n\n📬 Ödeme Adresi (dokunup kopyalayın):\n{address}\n\nÖdemeyi gönderdikten sonra aşağıdaki yeşil butona basarak TXID / işlem kanıtını iletin.",
        "send_txid_btn": "✅ Ödeme Yaptım / Kanıt Gönder",
        "ask_txid_input": "📸 Lütfen ödeme dekontunun ekran görüntüsünü (fotoğraf/belge) veya TXID işlem numarasını mesaj olarak gönderin:",
        "txid_submitted": "⏳ Ödeme kanıtınız (#{order_id}) yöneticiye iletildi. Onaylandığında paketiniz otomatik olarak aktif edilecektir.",
        "payment_approved_user": "🎉 Ödemeniz onaylandı! {plan_name} paketiniz hesabınıza tanımlandı.",
        "payment_rejected_user": "❌ #{order_id} numaralı ödeme kanıtınız doğrulanamadığı için reddedildi.",
        "admin_unauthorized": "❌ Bu komutu yalnızca bot yöneticileri kullanabilir.",
        "admin_menu_text": "🛡️ Admin Yönetim Paneli\n\n👥 Toplam Kullanıcı: {total_users}\n💎 Aktif VIP: {total_vip}\n☁️ Aktif Private Cloud: {total_cloud}\n🔍 Toplam Arama: {total_searches}\n🗄️ Veritabanı Kaydı: {db_lines}",
        "admin_top_searches_btn": "🔥 En Çok Arananlar",
        "admin_stats_btn": "📊 Genel İstatistikler",
        "admin_top_searches_title": "🔥 En Çok Aranan Domainler (Top 10):\n\n",
        "admin_no_data": "Henüz kayıtlı istatistik verisi bulunmuyor.",
        "admin_give_vip_btn": "💎 VIP Ver",
        "admin_ask_vip_user": "💎 VIP Tanımlama\n\nVIP vermek istediğiniz kullanıcının sayısal Telegram ID numarasını gönderin (örnek: 123456789):",
        "admin_invalid_user_id": "❌ Geçersiz kullanıcı ID! Lütfen yalnızca rakamlardan oluşan bir Telegram ID girin.",
        "admin_choose_vip_duration": "💎 Hedef Kullanıcı: {target_id}\n\nVIP süresini seçin veya özel gün sayısı girin:",
        "admin_custom_days_btn": "✏️ Özel Gün Yaz",
        "admin_ask_custom_days": "✏️ Hedef Kullanıcı: {target_id}\n\nVIP süresini gün olarak yazın (örnek: 14 veya 45 — Sınırsız için 0 yazın):",
        "admin_invalid_days": "❌ Geçersiz gün sayısı! Lütfen 0 (sınırsız) veya pozitif bir tam sayı girin (örnek: 14).",
        "admin_vip_granted": "✅ {target_id} ID'li kullanıcıya {duration_label} VIP başarıyla tanımlandı!",
        "user_vip_granted_notify": "🎉 Yönetici tarafından hesabınıza {duration_label} VIP üyelik tanımlandı! Artık tüm arama sonuçlarını sınırsız alabilirsiniz.",
        "admin_vip_list_btn": "👥 VIP Kullanıcılar",
        "admin_vip_list_title": "👥 VIP Kullanıcılar Yönetim Ekranı ({count} kayıt · Sayfa {page}/{total_pages})\n\nSüresini görmek, güncellemek veya iptal etmek için bir kullanıcı seçin:",
        "admin_vip_list_empty": "📭 Şu anda kayıtlı VIP kullanıcı bulunmuyor.",
        "admin_vip_manage_title": "💎 VIP Kullanıcı Yönetimi\n\n👤 Kullanıcı: {user_display}\n🆔 ID: {target_id}\n📦 Paket: {plan}\n⏳ Kalan Süre: {remaining}\n📅 Bitiş: {expires_date}",
        "admin_vip_add_7d_btn": "➕ +7 Gün Ekle",
        "admin_vip_add_30d_btn": "➕ +30 Gün Ekle",
        "admin_vip_set_7d_btn": "🔄 7 Gün Yap",
        "admin_vip_set_30d_btn": "🔄 30 Gün Yap",
        "admin_vip_set_unlimited_btn": "♾️ Sınırsız Yap",
        "admin_vip_set_custom_btn": "✏️ Özel Gün Belirle",
        "admin_vip_revoke_btn": "🗑️ VIP İptal Et",
        "admin_vip_revoke_confirm_text": "⚠️ {target_id} ID'li kullanıcının VIP üyeliğini iptal etmek istediğinize emin misiniz?\n\n⏳ Mevcut Kalan Süre: {remaining}",
        "admin_vip_revoke_confirm_btn": "✅ Evet, VIP İptal Et",
        "admin_vip_cancel_btn": "⬅️ Vazgeç",
        "admin_vip_back_list_btn": "⬅️ VIP Listesi",
        "admin_vip_updated": "✅ {target_id} ID'li kullanıcının VIP süresi güncellendi: {duration_label}",
        "admin_vip_revoked": "🗑️ {target_id} ID'li kullanıcının VIP üyeliği iptal edildi.",
        "user_vip_revoked_notify": "ℹ️ VIP üyeliğiniz yönetici tarafından iptal edildi.",
        "admin_vip_not_found": "❌ Bu kullanıcı için kayıtlı VIP üyeliği bulunamadı.",
        "admin_vip_ask_set_custom_days": "✏️ Hedef Kullanıcı: {target_id}\n\nYeni VIP süresini bugünden itibaren gün olarak yazın (örnek: 15 — Sınırsız için 0):",
        "admin_notify_db_btn": "📢 DB Bildirimi Gönder",
        "db_updated_broadcast_added": "📢 Yeni Veritabanı Güncellemesi!\n\n🗄️ Veritabanına +{added_lines} yeni satır eklendi!\n📊 Güncel Toplam Kayıt: {db_lines}\n\n🔍 Hemen Search butonuna basarak yeni eklenen verilerde arama yapabilirsiniz!",
        "db_updated_broadcast": "📢 Veritabanı Güncellendi!\n\n🗄️ Yeni veritabanı aktif edildi.\n📊 Güncel Toplam Kayıt: {db_lines}\n\n🔍 Hemen Search butonuna basarak arama yapabilirsiniz!",
        "admin_db_notified": "📢 Veritabanı güncelleme bildirimi gönderildi!\n👥 Ulaşılan Kullanıcı: {sent}/{total_users}\n🗄️ Toplam Kayıt: {db_lines}",
        "error_db_not_found": "❌ Veritabanı dosyası bulunamadı. Lütfen yöneticiyle iletişime geçin.",
        "error_empty_query": "❌ Boş arama yapılamaz. Lütfen geçerli bir domain girin (örnek: outlook.com).",
        "error_invalid_domain": "❌ Geçersiz domain formatı! Lütfen geçerli bir domain girin (örnek: outlook.com).",
        "error_channel_not_found": "❌ Zorunlu kanal bulunamadı. Lütfen bot yöneticisine bildirin.",
        "error_bot_not_admin": "❌ Bot zorunlu kanalda yönetici değil veya üye listesine erişemiyor.",
        "error_channel_check": "❌ Kanal üyeliği kontrol edilirken bir hata oluştu. Lütfen daha sonra tekrar deneyin.",
        "error_no_active_query": "❌ Aktif bir arama sorgusu bulunamadı. Lütfen yeni bir domain yazın.",
        "error_generic": "❌ Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.",
        "referral_btn": "🎁 Referans (VIP Kazan)",
        "referral_menu_text": "🎁 Referans İle VIP Kazan\n\n👥 Mevcut Referans: {progress}/{target}\n📊 Toplam Davet Edilen: {total_refs}\n\n🔗 Davet Linkiniz (dokunup kopyalayın):\n{ref_link}\n\n💎 Arkadaşlarınızı davet ederek {target} referansa ulaştığınızda hesabınıza otomatik olarak VIP üyelik tanımlanır!",
        "referral_progress_notify": "🎉 Yeni bir referans kazandınız!\n👤 Katılan Kullanıcı: {invited_display}\n👥 İlerleme: {progress}/{target}\n\n💎 {target} referansa ulaştığınızda VIP üyeliğiniz otomatik olarak açılacaktır.",
        "referral_vip_unlocked_notify": "🎉 Tebrikler! {target}/{target} referans hedefine ulaştınız!\n\n💎 Hesabınıza {vip_days} Günlük VIP üyelik otomatik olarak tanımlandı! Artık tüm arama sonuçlarını sınırsız alabilirsiniz.",
        "admin_new_referral_notify": "🔔 Yeni Referans Bildirimi!\n\n👤 Davet Eden: {inviter_display} (ID: {inviter_id})\n🆕 Gelen Kullanıcı: {invited_display} (ID: {invited_id})\n📊 Referans Durumu: {progress}/{target} (Toplam: {total_refs})\n🎁 Durum: {reward_status}",
        "admin_ref_pending_status": "Devam ediyor (VIP için kalan: {remaining})",
        "admin_ref_unlocked_status": "✅ {target}/{target} TAMAMLANDI — {vip_days} Günlük VIP otomatik tanımlandı!",
    },
    "en": {
        "select_language": "🌐 Please select your preferred language:",
        "language_updated": "✅ Your language preference has been updated to English.",
        "must_join_channel": "❌ To continue, please join or send a join request to the required channels below:",
        "join_channel_btn": "📢 {label} · Join / Request",
        "check_membership_btn": "✅ Joined / Requested",
        "not_joined_yet": "❌ You have not joined or requested to join all required channels yet. If you requested before a bot update, cancel and re-send your request once, then try again.",
        "main_menu_text": "🏠 @UltimateUlpSearchBot Main Menu\n\nTap Search to send a domain or select an option below:",
        "search_domain_btn": "🔍 Search",
        "main_menu_btn": "🏠 Main Menu",
        "change_lang_btn": "🌐 Language",
        "new_search_btn": "🔍 Search",
        "search_menu_text": "🔍 Domain Search\n\nPlease type and send the domain you want to search (example: outlook.com):",
        "file_results_caption": "📄 Results for {domain} ready as file!\n📊 Lines in file: {count} · Total matches in database: {total} · Offset: {offset}",
        "file_format_normal": "📁 Type: Normal (url:log:pass)",
        "file_format_nourl": "✂️ Type: No-URL (log:pass)",
        "file_results_auto_delete_notice": "⏳ These result files will be automatically deleted after 2 minutes.",
        "vip_unlock_hint": "💎 Buy VIP to access all results!",
        "ask_domain": "🔍 Enter the domain you want to search (example: outlook.com):",
        "searching": "🔍 Searching for {domain}, please wait...",
        "results_header": "✅ Results for {domain}: showing {count} records (Total matches in database: {total}, offset: {offset}):\n\n",
        "no_results": "❌ No results found for {domain} in database (Total: 0).",
        "no_more_results": "❌ There are no more results to display.",
        "more_results_btn": "🔍 More Results",
        "buy_vip_btn": "💎 Buy VIP",
        "admin_btn": "🛡️ Admin Panel",
        "back_btn": "⬅️ Back",
        "more_options_prompt": "📊 Found {total} total matches for {domain} ({shown} shown). Buy VIP below to access all results:",
        "single_page_prompt": "📊 Found {total} total matches for {domain}. Buy VIP to access all results and higher limits:",
        "premium_required": "💎 In-bot VIP membership is required to access all results. Select a VIP plan below:",
        "vip_menu_text": "💎 In-Bot VIP Membership Plans\n\nIn-bot VIP unlocks ALL matching results without the 500-line limit (separate from Private ULP Cloud):\n• 3 Days VIP: $10\n• 1 Week VIP: $17\n• 1 Month VIP: $35\n• Unlimited VIP: $200\n\nSelect a VIP plan below:",
        "cloud_menu_text": "☁️ Private ULP Cloud Plans\n\nDedicated Private ULP Cloud access (separate from in-bot VIP):\n• 3 Days Cloud: $15\n• 1 Week Cloud: $20\n• 2 Weeks Cloud: $35\n• 1 Month Cloud: $50\n• Unlimited Cloud: $300\n\nSelect a Private Cloud plan below:",
        "private_cloud_btn": "☁️ Private ULP Cloud",
        "vip_packages_btn": "💎 VIP Plans",
        "plan_selected_info": "✅ Selected Plan: {plan_name}\n💳 Price: {price}\n\nChoose a cryptocurrency network below to pay:",
        "crypto_address_prompt": "💳 {plan_name} ({price})\n🪙 Network: {coin_name}\n\n📬 Wallet Address (tap to copy):\n{address}\n\nAfter sending payment, tap the green button below to submit your TXID.",
        "send_txid_btn": "✅ I Paid / Send Proof",
        "ask_txid_input": "📸 Please send a screenshot/photo of your payment receipt or your TXID transaction hash:",
        "txid_submitted": "⏳ Your payment proof (#{order_id}) was sent to the admin for approval. Your plan will activate automatically once approved.",
        "payment_approved_user": "🎉 Your payment was approved! {plan_name} is now active on your account.",
        "payment_rejected_user": "❌ Payment proof #{order_id} could not be verified and was rejected.",
        "admin_unauthorized": "❌ Only bot administrators can use this command.",
        "admin_menu_text": "🛡️ Admin Control Panel\n\n👥 Total Users: {total_users}\n💎 Active VIP: {total_vip}\n☁️ Active Private Cloud: {total_cloud}\n🔍 Total Searches: {total_searches}\n🗄️ Database Records: {db_lines}",
        "admin_top_searches_btn": "🔥 Top Searches",
        "admin_stats_btn": "📊 Overview Stats",
        "admin_top_searches_title": "🔥 Most Searched Domains (Top 10):\n\n",
        "admin_no_data": "No statistics recorded yet.",
        "admin_give_vip_btn": "💎 Grant VIP",
        "admin_ask_vip_user": "💎 Grant VIP\n\nSend the numeric Telegram User ID to grant VIP to (example: 123456789):",
        "admin_invalid_user_id": "❌ Invalid User ID! Please enter a numeric Telegram User ID.",
        "admin_choose_vip_duration": "💎 Target User: {target_id}\n\nChoose a VIP duration or enter custom days:",
        "admin_custom_days_btn": "✏️ Custom Days",
        "admin_ask_custom_days": "✏️ Target User: {target_id}\n\nEnter VIP duration in days (example: 14 or 45 — send 0 for Unlimited):",
        "admin_invalid_days": "❌ Invalid number of days! Please enter 0 (unlimited) or a positive integer (example: 14).",
        "admin_vip_granted": "✅ Successfully granted {duration_label} VIP to user {target_id}!",
        "user_vip_granted_notify": "🎉 An administrator granted {duration_label} VIP membership to your account! You now have full access to all search results.",
        "admin_vip_list_btn": "👥 VIP Users",
        "admin_vip_list_title": "👥 VIP Users Management ({count} records · Page {page}/{total_pages})\n\nSelect a user below to view, update, or revoke VIP:",
        "admin_vip_list_empty": "📭 There are no VIP users registered right now.",
        "admin_vip_manage_title": "💎 VIP User Management\n\n👤 User: {user_display}\n🆔 ID: {target_id}\n📦 Plan: {plan}\n⏳ Remaining: {remaining}\n📅 Expires: {expires_date}",
        "admin_vip_add_7d_btn": "➕ Add +7 Days",
        "admin_vip_add_30d_btn": "➕ Add +30 Days",
        "admin_vip_set_7d_btn": "🔄 Set 7 Days",
        "admin_vip_set_30d_btn": "🔄 Set 30 Days",
        "admin_vip_set_unlimited_btn": "♾️ Set Unlimited",
        "admin_vip_set_custom_btn": "✏️ Set Custom Days",
        "admin_vip_revoke_btn": "🗑️ Revoke VIP",
        "admin_vip_revoke_confirm_text": "⚠️ Are you sure you want to revoke VIP access for user {target_id}?\n\n⏳ Remaining: {remaining}",
        "admin_vip_revoke_confirm_btn": "✅ Yes, Revoke VIP",
        "admin_vip_cancel_btn": "⬅️ Cancel",
        "admin_vip_back_list_btn": "⬅️ VIP List",
        "admin_vip_updated": "✅ Updated VIP duration for user {target_id}: {duration_label}",
        "admin_vip_revoked": "🗑️ Revoked VIP membership for user {target_id}.",
        "user_vip_revoked_notify": "ℹ️ Your VIP membership has been revoked by an administrator.",
        "admin_vip_not_found": "❌ No VIP record found for this user.",
        "admin_vip_ask_set_custom_days": "✏️ Target User: {target_id}\n\nEnter the new VIP duration in days starting today (example: 15 — send 0 for Unlimited):",
        "admin_notify_db_btn": "📢 Notify DB Update",
        "db_updated_broadcast_added": "📢 New Database Update!\n\n🗄️ +{added_lines} new lines were added to the database!\n📊 Current Total Records: {db_lines}\n\n🔍 Tap Search now to query the newly added data!",
        "db_updated_broadcast": "📢 Database Updated!\n\n🗄️ A new database has been activated.\n📊 Current Total Records: {db_lines}\n\n🔍 Tap Search now to start searching!",
        "admin_db_notified": "📢 Database update notification sent!\n👥 Delivered to: {sent}/{total_users}\n🗄️ Total Records: {db_lines}",
        "error_db_not_found": "❌ Database file not found. Please contact the administrator.",
        "error_empty_query": "❌ Search query cannot be empty. Please enter a valid domain (example: outlook.com).",
        "error_invalid_domain": "❌ Invalid domain format! Please enter a valid domain (example: outlook.com).",
        "error_channel_not_found": "❌ Required channel was not found. Please notify the bot administrator.",
        "error_bot_not_admin": "❌ The bot is not an administrator in the required channel or cannot access members.",
        "error_channel_check": "❌ An error occurred while checking channel membership. Please try again later.",
        "error_no_active_query": "❌ No active search query found. Please enter a new domain.",
        "error_generic": "❌ An unexpected error occurred. Please try again.",
        "referral_btn": "🎁 Referral (Earn VIP)",
        "referral_menu_text": "🎁 Earn VIP via Referrals\n\n👥 Current Progress: {progress}/{target}\n📊 Total Invited: {total_refs}\n\n🔗 Your Invite Link (tap to copy):\n{ref_link}\n\n💎 Invite friends using your link — once you reach {target} referrals, VIP membership will be activated automatically on your account!",
        "referral_progress_notify": "🎉 You gained a new referral!\n👤 Joined User: {invited_display}\n👥 Progress: {progress}/{target}\n\n💎 Once you reach {target} referrals, your VIP membership will unlock automatically.",
        "referral_vip_unlocked_notify": "🎉 Congratulations! You reached {target}/{target} referrals!\n\n💎 {vip_days}-Day VIP membership has been automatically activated on your account! You now have unlimited access to all search results.",
        "admin_new_referral_notify": "🔔 New Referral Notification!\n\n👤 Inviter: {inviter_display} (ID: {inviter_id})\n🆕 Joined User: {invited_display} (ID: {invited_id})\n📊 Referral Progress: {progress}/{target} (Total: {total_refs})\n🎁 Status: {reward_status}",
        "admin_ref_pending_status": "In progress ({remaining} left for VIP)",
        "admin_ref_unlocked_status": "✅ {target}/{target} COMPLETED — {vip_days}-Day VIP automatically granted!",
    },
    "fr": {
        "select_language": "🌐 Veuillez sélectionner votre langue préférée :",
        "language_updated": "✅ Votre langue a été mise à jour en français.",
        "must_join_channel": "❌ Pour continuer, veuillez rejoindre ou envoyer une demande aux canaux requis ci-dessous :",
        "join_channel_btn": "📢 {label} · Rejoindre / Demander",
        "check_membership_btn": "✅ Rejoint / Demandé",
        "not_joined_yet": "❌ Vous n'avez pas encore rejoint ou envoyé de demande à tous les canaux requis. Si vous avez déjà demandé avant une mise à jour, annulez et renvoyez une fois.",
        "main_menu_text": "🏠 Menu Principal @UltimateUlpSearchBot\n\nAppuyez sur Search pour envoyer un domaine ou choisissez une option :",
        "search_domain_btn": "🔍 Search",
        "main_menu_btn": "🏠 Menu Principal",
        "change_lang_btn": "🌐 Langue",
        "new_search_btn": "🔍 Search",
        "search_menu_text": "🔍 Recherche de Domaine\n\nVeuillez saisir et envoyer le domaine à rechercher (ex : outlook.com) :",
        "file_results_caption": "📄 Résultats pour {domain} prêts en fichier !\n📊 Lignes : {count} · Total dans la base : {total} · Décalage : {offset}",
        "file_format_normal": "📁 Type : Normal (url:log:pass)",
        "file_format_nourl": "✂️ Type : Sans URL (log:pass)",
        "file_results_auto_delete_notice": "⏳ Ces fichiers de résultats seront automatiquement supprimés après 2 minutes.",
        "vip_unlock_hint": "💎 Achetez le VIP pour accéder à tous les résultats !",
        "ask_domain": "🔍 Entrez le nom de domaine à rechercher (exemple : outlook.com) :",
        "searching": "🔍 Recherche pour {domain} en cours, veuillez patienter...",
        "results_header": "✅ Résultats pour {domain} : {count} affichés (Total dans la base : {total}, décalage : {offset}) :\n\n",
        "no_results": "❌ Aucun résultat trouvé pour {domain} (Total : 0).",
        "no_more_results": "❌ Il n'y a plus de résultats à afficher.",
        "more_results_btn": "🔍 Plus de résultats",
        "buy_vip_btn": "💎 Acheter VIP",
        "admin_btn": "🛡️ Panneau Admin",
        "back_btn": "⬅️ Retour",
        "more_options_prompt": "📊 {total} résultats trouvés pour {domain} ({shown} affichés). Passez à VIP pour tout débloquer :",
        "single_page_prompt": "📊 {total} résultats trouvés pour {domain}. Passez à VIP pour accéder à tous les résultats :",
        "premium_required": "💎 Un abonnement VIP intégré au bot est requis pour accéder à tous les résultats.",
        "vip_menu_text": "💎 Offres VIP Intégrées au Bot\n\nDébloque TOUS les résultats sans la limite de 500 lignes (séparé de Private ULP Cloud) :\n• 3 Jours : $10 | 1 Semaine : $17\n• 1 Mois : $35 | Illimité : $200\n\nChoisissez une offre VIP :",
        "cloud_menu_text": "☁️ Offres Private ULP Cloud\n\nAccès Private ULP Cloud dédié (séparé du VIP du bot) :\n• 3 Jours : $15 | 1 Semaine : $20 | 2 Semaines : $35\n• 1 Mois : $50 | Illimité : $300\n\nChoisissez une offre Cloud :",
        "private_cloud_btn": "☁️ Private ULP Cloud",
        "vip_packages_btn": "💎 Offres VIP",
        "plan_selected_info": "✅ Offre choisie : {plan_name}\n💳 Prix : {price}\n\nChoisissez une cryptomonnaie ci-dessous :",
        "crypto_address_prompt": "💳 {plan_name} ({price})\n🪙 Réseau : {coin_name}\n\n📬 Adresse (appuyez pour copier) :\n{address}\n\nAprès paiement, cliquez ci-dessous pour envoyer votre TXID.",
        "send_txid_btn": "✅ J'ai payé / Envoyer preuve",
        "ask_txid_input": "📸 Veuillez envoyer une capture d'écran du reçu ou votre TXID :",
        "txid_submitted": "⏳ Preuve de paiement (#{order_id}) transmise à l'admin pour validation.",
        "payment_approved_user": "🎉 Paiement approuvé ! {plan_name} est maintenant actif.",
        "payment_rejected_user": "❌ Le paiement #{order_id} a été refusé.",
        "admin_unauthorized": "❌ Réservé aux administrateurs.",
        "admin_menu_text": "🛡️ Panneau Admin\n\n👥 Utilisateurs : {total_users}\n💎 VIP Actifs : {total_vip}\n☁️ Cloud Actifs : {total_cloud}\n🔍 Recherches : {total_searches}\n🗄️ Lignes DB : {db_lines}",
        "admin_top_searches_btn": "🔥 Top Recherches",
        "admin_stats_btn": "📊 Statistiques",
        "admin_top_searches_title": "🔥 Domaines les plus recherchés :\n\n",
        "admin_no_data": "Aucune donnée disponible.",
        "admin_give_vip_btn": "💎 Donner VIP",
        "admin_ask_vip_user": "💎 Attribuer VIP\n\nEnvoyez l'ID Telegram numérique de l'utilisateur (exemple : 123456789) :",
        "admin_invalid_user_id": "❌ ID utilisateur invalide ! Veuillez saisir un ID Telegram numérique.",
        "admin_choose_vip_duration": "💎 Utilisateur cible : {target_id}\n\nChoisissez une durée VIP ou saisissez un nombre de jours :",
        "admin_custom_days_btn": "✏️ Jours Personnalisés",
        "admin_ask_custom_days": "✏️ Utilisateur cible : {target_id}\n\nSaisissez la durée VIP en jours (ex : 14 ou 45 — 0 pour Illimité) :",
        "admin_invalid_days": "❌ Nombre de jours invalide ! Entrez 0 (illimité) ou un entier positif (ex : 14).",
        "admin_vip_granted": "✅ VIP ({duration_label}) attribué avec succès à l'utilisateur {target_id} !",
        "user_vip_granted_notify": "🎉 Un administrateur a attribué un abonnement VIP ({duration_label}) à votre compte ! Vous avez accès à tous les résultats.",
        "admin_vip_list_btn": "👥 Utilisateurs VIP",
        "admin_vip_list_title": "👥 Gestion des Utilisateurs VIP ({count} · Page {page}/{total_pages})\n\nSélectionnez un utilisateur pour modifier ou révoquer son VIP :",
        "admin_vip_list_empty": "📭 Aucun utilisateur VIP enregistré pour le moment.",
        "admin_vip_manage_title": "💎 Gestion Utilisateur VIP\n\n👤 Utilisateur : {user_display}\n🆔 ID : {target_id}\n📦 Offre : {plan}\n⏳ Temps restant : {remaining}\n📅 Expiration : {expires_date}",
        "admin_vip_add_7d_btn": "➕ +7 Jours",
        "admin_vip_add_30d_btn": "➕ +30 Jours",
        "admin_vip_set_7d_btn": "🔄 Mettre 7 Jours",
        "admin_vip_set_30d_btn": "🔄 Mettre 30 Jours",
        "admin_vip_set_unlimited_btn": "♾️ Mettre Illimité",
        "admin_vip_set_custom_btn": "✏️ Jours Personnalisés",
        "admin_vip_revoke_btn": "🗑️ Révoquer VIP",
        "admin_vip_revoke_confirm_text": "⚠️ Voulez-vous vraiment révoquer le VIP de {target_id} ?\n\n⏳ Temps restant : {remaining}",
        "admin_vip_revoke_confirm_btn": "✅ Oui, Révoquer VIP",
        "admin_vip_cancel_btn": "⬅️ Annuler",
        "admin_vip_back_list_btn": "⬅️ Liste VIP",
        "admin_vip_updated": "✅ Durée VIP mise à jour pour {target_id} : {duration_label}",
        "admin_vip_revoked": "🗑️ Abonnement VIP révoqué pour {target_id}.",
        "user_vip_revoked_notify": "ℹ️ Votre abonnement VIP a été révoqué par un administrateur.",
        "admin_vip_not_found": "❌ Aucun abonnement VIP trouvé pour cet utilisateur.",
        "admin_vip_ask_set_custom_days": "✏️ Utilisateur : {target_id}\n\nSaisissez la nouvelle durée VIP en jours (ex : 15 — 0 pour Illimité) :",
        "admin_notify_db_btn": "📢 Notifier MàJ DB",
        "db_updated_broadcast_added": "📢 Nouvelle Mise à Jour de la Base !\n\n🗄️ +{added_lines} nouvelles lignes ajoutées à la base !\n📊 Total Actuel : {db_lines}\n\n🔍 Appuyez sur Search pour rechercher dans les nouvelles données !",
        "db_updated_broadcast": "📢 Base de Données Mise à Jour !\n\n🗄️ Une nouvelle base de données est active.\n📊 Total Actuel : {db_lines}\n\n🔍 Appuyez sur Search pour lancer une recherche !",
        "admin_db_notified": "📢 Notification de mise à jour DB envoyée !\n👥 Utilisateurs atteints : {sent}/{total_users}\n🗄️ Total DB : {db_lines}",
        "error_db_not_found": "❌ Fichier de base de données introuvable.",
        "error_empty_query": "❌ La recherche ne peut pas être vide.",
        "error_invalid_domain": "❌ Format de domaine invalide !",
        "error_channel_not_found": "❌ Canal requis introuvable.",
        "error_bot_not_admin": "❌ Le bot n'est pas administrateur dans le canal.",
        "error_channel_check": "❌ Erreur lors de la vérification du canal.",
        "error_no_active_query": "❌ Aucune recherche active trouvée.",
        "error_generic": "❌ Une erreur inattendue est survenue.",
        "referral_btn": "🎁 Parrainage (VIP)",
        "referral_menu_text": "🎁 Obtenir le VIP par Parrainage\n\n👥 Progression actuelle : {progress}/{target}\n📊 Total invités : {total_refs}\n\n🔗 Votre lien d'invitation (appuyez pour copier) :\n{ref_link}\n\n💎 Invitez vos amis — dès que vous atteignez {target} parrainages, le VIP est activé automatiquement sur votre compte !",
        "referral_progress_notify": "🎉 Vous avez un nouveau parrainage !\n👤 Utilisateur inscrit : {invited_display}\n👥 Progression : {progress}/{target}\n\n💎 Dès {target} parrainages atteints, votre accès VIP sera débloqué automatiquement.",
        "referral_vip_unlocked_notify": "🎉 Félicitations ! Vous avez atteint {target}/{target} parrainages !\n\n💎 Un abonnement VIP de {vip_days} Jours a été activé automatiquement sur votre compte !",
        "admin_new_referral_notify": "🔔 Nouveau Parrainage !\n\n👤 Parrain : {inviter_display} (ID : {inviter_id})\n🆕 Filleul : {invited_display} (ID : {invited_id})\n📊 Progression : {progress}/{target} (Total : {total_refs})\n🎁 Statut : {reward_status}",
        "admin_ref_pending_status": "En cours ({remaining} restant(s) pour VIP)",
        "admin_ref_unlocked_status": "✅ {target}/{target} TERMINÉ — VIP {vip_days} Jours attribué automatiquement !",
    },
    "ar": {
        "select_language": "🌐 يرجى اختيار لغتك المفضلة:",
        "language_updated": "✅ تم تحديث لغتك المفضلة إلى العربية.",
        "must_join_channel": "❌ للمتابعة، يرجى الانضمام أو إرسال طلب انضمام إلى القنوات الإلزامية أدناه:",
        "join_channel_btn": "📢 {label} · انضمام / طلب",
        "check_membership_btn": "✅ تم الانضمام / إرسال الطلب",
        "not_joined_yet": "❌ يبدو أنك لم تنضم أو ترسل طلباً لجميع القنوات الإلزامية بعد. إذا كنت قد أرسلت طلباً مسبقاً، ألغِ الطلب وأعد إرساله مرة واحدة ثم حاول مجدداً.",
        "main_menu_text": "🏠 القائمة الرئيسية @UltimateUlpSearchBot\n\nاضغط على Search لإرسال النطاق أو اختر عملية من الأزرار أدناه:",
        "search_domain_btn": "🔍 Search",
        "main_menu_btn": "🏠 القائمة الرئيسية",
        "change_lang_btn": "🌐 اللغة",
        "new_search_btn": "🔍 Search",
        "search_menu_text": "🔍 البحث عن نطاق\n\nيرجى كتابة النطاق المطلوب وإرساله كرسالة (مثال: outlook.com):",
        "file_results_caption": "📄 نتائج {domain} جاهزة في ملف!\n📊 الأسطر في الملف: {count} · الإجمالي في القاعدة: {total} · الإزاحة: {offset}",
        "file_format_normal": "📁 النوع: عادي (url:log:pass)",
        "file_format_nourl": "✂️ النوع: بدون رابط (log:pass)",
        "file_results_auto_delete_notice": "⏳ سيتم حذف ملفات النتائج هذه تلقائياً بعد دقيقتين.",
        "vip_unlock_hint": "💎 اشترِ VIP للوصول إلى جميع النتائج!",
        "ask_domain": "🔍 أدخل النطاق الذي تريد البحث عنه (مثال: outlook.com):",
        "searching": "🔍 جاري البحث عن {domain}، يرجى الانتظار...",
        "results_header": "✅ نتائج {domain}: عرض {count} سجل (إجمالي قاعدة البيانات: {total}، الإزاحة: {offset}):\n\n",
        "no_results": "❌ لم يتم العثور على نتائج لـ {domain} (الإجمالي: 0).",
        "no_more_results": "❌ لا توجد نتائج أخرى لعرضها.",
        "more_results_btn": "🔍 المزيد من النتائج",
        "buy_vip_btn": "💎 شراء VIP",
        "admin_btn": "🛡️ لوحة المشرف",
        "back_btn": "⬅️ رجوع",
        "more_options_prompt": "📊 تم العثور على {total} نتيجة لـ {domain} (تم عرض {shown}). اشترِ VIP للوصول إلى جميع النتائج:",
        "single_page_prompt": "📊 تم العثور على {total} نتيجة لـ {domain}. يمكنك الترقية إلى VIP للوصول إلى جميع النتائج:",
        "premium_required": "💎 يلزم اشتراك VIP داخل البوت للوصول إلى جميع النتائج.",
        "vip_menu_text": "💎 باقات VIP داخل البوت\n\nاشتراك VIP داخل البوت يفتح جميع النتائج بلا حد 500 سطر (منفصل عن Private ULP Cloud):\n• 3 أيام: $10 | أسبوع: $17\n• شهر: $35 | غير محدود: $200\n\nاختر باقة VIP أدناه:",
        "cloud_menu_text": "☁️ باقات Private ULP Cloud\n\nخدمة Private ULP Cloud المستقلة (منفصلة عن VIP البوت):\n• 3 أيام: $15 | أسبوع: $20 | أسبوعين: $35\n• شهر: $50 | غير محدود: $300\n\nاختر باقة Cloud أدناه:",
        "private_cloud_btn": "☁️ Private ULP Cloud",
        "vip_packages_btn": "💎 باقات VIP",
        "plan_selected_info": "✅ الباقة المختارة: {plan_name}\n💳 السعر: {price}\n\nاختر شبكة الدفع بالعملات الرقمية أدناه:",
        "crypto_address_prompt": "💳 {plan_name} ({price})\n🪙 الشبكة: {coin_name}\n\n📬 عنوان المحفظة (اضغط للنسخ):\n{address}\n\nبعد الدفع اضغط على الزر الأخضر لإرسال TXID.",
        "send_txid_btn": "✅ تم الدفع / إرسال الإثبات",
        "ask_txid_input": "📸 يرجى إرسال صورة إيصال الدفع (لقطة شاشة) أو معرف المعاملة (TXID):",
        "txid_submitted": "⏳ تم إرسال إثبات الدفع (#{order_id}) للمشرف للموافقة والتفعيل التلقائي.",
        "payment_approved_user": "🎉 تمت الموافقة على الدفع! تم تفعيل {plan_name}.",
        "payment_rejected_user": "❌ تم رفض إثبات الدفع #{order_id}.",
        "admin_unauthorized": "❌ هذا الأمر متاح للمشرفين فقط.",
        "admin_menu_text": "🛡️ لوحة المشرف\n\n👥 المستخدمون: {total_users}\n💎 VIP نشط: {total_vip}\n☁️ Cloud نشط: {total_cloud}\n🔍 عمليات البحث: {total_searches}\n🗄️ سجلات القاعدة: {db_lines}",
        "admin_top_searches_btn": "🔥 الأكثر بحثاً",
        "admin_stats_btn": "📊 الإحصائيات",
        "admin_top_searches_title": "🔥 النطاقات الأكثر بحثاً:\n\n",
        "admin_no_data": "لا توجد إحصائيات مسجلة بعد.",
        "admin_give_vip_btn": "💎 منح VIP",
        "admin_ask_vip_user": "💎 منح VIP\n\nأرسل معرف Telegram الرقمي للمستخدم (مثال: 123456789):",
        "admin_invalid_user_id": "❌ معرف مستخدم غير صالح! يرجى إدخال معرف رقمي.",
        "admin_choose_vip_duration": "💎 المستخدم المستهدف: {target_id}\n\nاختر مدة VIP أو أدخل عدد الأيام المخصص:",
        "admin_custom_days_btn": "✏️ تحديد أيام مخصصة",
        "admin_ask_custom_days": "✏️ المستخدم المستهدف: {target_id}\n\nأدخل مدة VIP بالأيام (مثال: 14 أو 45 — أرسل 0 للاشتراك غير المحدود):",
        "admin_invalid_days": "❌ عدد أيام غير صالح! يرجى إدخال 0 (غير محدود) أو رقم صحيح موجب (مثال: 14).",
        "admin_vip_granted": "✅ تم منح اشتراك VIP ({duration_label}) للمستخدم {target_id} بنجاح!",
        "user_vip_granted_notify": "🎉 منحك المشرف عضوية VIP ({duration_label})! يمكنك الآن الوصول إلى جميع نتائج البحث.",
        "admin_vip_list_btn": "👥 مستخدمو VIP",
        "admin_vip_list_title": "👥 إدارة مستخدمي VIP ({count} سجل · صفحة {page}/{total_pages})\n\nاختر مستخدماً لعرض المدة المتبقية أو تعديلها أو إلغائها:",
        "admin_vip_list_empty": "📭 لا يوجد مستخدمو VIP مسجلون حالياً.",
        "admin_vip_manage_title": "💎 إدارة مستخدم VIP\n\n👤 المستخدم: {user_display}\n🆔 المعرف: {target_id}\n📦 الباقة: {plan}\n⏳ المدة المتبقية: {remaining}\n📅 الانتهاء: {expires_date}",
        "admin_vip_add_7d_btn": "➕ إضافة +7 أيام",
        "admin_vip_add_30d_btn": "➕ إضافة +30 يوماً",
        "admin_vip_set_7d_btn": "🔄 تعيين 7 أيام",
        "admin_vip_set_30d_btn": "🔄 تعيين 30 يوماً",
        "admin_vip_set_unlimited_btn": "♾️ تعيين غير محدود",
        "admin_vip_set_custom_btn": "✏️ تحديد أيام مخصصة",
        "admin_vip_revoke_btn": "🗑️ إلغاء VIP",
        "admin_vip_revoke_confirm_text": "⚠️ هل أنت متأكد من إلغاء اشتراك VIP للمستخدم {target_id}؟\n\n⏳ المدة المتبقية: {remaining}",
        "admin_vip_revoke_confirm_btn": "✅ نعم، إلغاء VIP",
        "admin_vip_cancel_btn": "⬅️ تراجع",
        "admin_vip_back_list_btn": "⬅️ قائمة VIP",
        "admin_vip_updated": "✅ تم تحديث مدة VIP للمستخدم {target_id}: {duration_label}",
        "admin_vip_revoked": "🗑️ تم إلغاء عضوية VIP للمستخدم {target_id}.",
        "user_vip_revoked_notify": "ℹ️ تم إلغاء عضوية VIP الخاصة بك من قبل المشرف.",
        "admin_vip_not_found": "❌ لم يتم العثور على سجل VIP لهذا المستخدم.",
        "admin_vip_ask_set_custom_days": "✏️ المستخدم المستهدف: {target_id}\n\nأدخل مدة VIP الجديدة بالأيام بدءاً من اليوم (مثال: 15 — أرسل 0 للاشتراك غير المحدود):",
        "admin_notify_db_btn": "📢 إشعار تحديث القاعدة",
        "db_updated_broadcast_added": "📢 تحديث جديد لقاعدة البيانات!\n\n🗄️ تمت إضافة +{added_lines} سطر جديد إلى قاعدة البيانات!\n📊 إجمالي السجلات الحالي: {db_lines}\n\n🔍 اضغط على Search الآن للبحث في البيانات المضافة حديثاً!",
        "db_updated_broadcast": "📢 تم تحديث قاعدة البيانات!\n\n🗄️ تم تفعيل قاعدة بيانات جديدة.\n📊 إجمالي السجلات الحالي: {db_lines}\n\n🔍 اضغط على Search للبدء بالبحث!",
        "admin_db_notified": "📢 تم إرسال إشعار تحديث قاعدة البيانات!\n👥 تم الإرسال إلى: {sent}/{total_users}\n🗄️ إجمالي السجلات: {db_lines}",
        "error_db_not_found": "❌ ملف قاعدة البيانات غير موجود.",
        "error_empty_query": "❌ لا يمكن أن يكون البحث فارغاً.",
        "error_invalid_domain": "❌ صيغة النطاق غير صالحة!",
        "error_channel_not_found": "❌ القناة المطلوبة غير موجودة.",
        "error_bot_not_admin": "❌ البوت ليس مشرفاً في القناة المطلوبة.",
        "error_channel_check": "❌ حدث خطأ أثناء التحقق من الاشتراك في القناة.",
        "error_no_active_query": "❌ لم يتم العثور على استعلام بحث نشط.",
        "error_generic": "❌ حدث خطأ غير متوقع.",
        "referral_btn": "🎁 الإحالة (اربح VIP)",
        "referral_menu_text": "🎁 احصل على VIP عبر الإحالة\n\n👥 التقدم الحالي: {progress}/{target}\n📊 إجمالي المدعوين: {total_refs}\n\n🔗 رابط الدعوة الخاص بك (اضغط للنسخ):\n{ref_link}\n\n💎 ادعُ أصدقاءك عبر رابطك — عند الوصول إلى {target} إحالة سيتم تفعيل عضوية VIP تلقائياً على حسابك!",
        "referral_progress_notify": "🎉 لقد حصلت على إحالة جديدة!\n👤 المستخدم المنضم: {invited_display}\n👥 التقدم: {progress}/{target}\n\n💎 عند الوصول إلى {target} إحالة سيتم فتح عضوية VIP تلقائياً.",
        "referral_vip_unlocked_notify": "🎉 تهانينا! لقد وصلت إلى {target}/{target} إحالة!\n\n💎 تم تفعيل عضوية VIP لمدة {vip_days} أيام تلقائياً على حسابك! يمكنك الآن الوصول إلى جميع النتائج بلا حدود.",
        "admin_new_referral_notify": "🔔 إشعار إحالة جديدة!\n\n👤 الداعي: {inviter_display} (ID: {inviter_id})\n🆕 المستخدم المنضم: {invited_display} (ID: {invited_id})\n📊 التقدم: {progress}/{target} (الإجمالي: {total_refs})\n🎁 الحالة: {reward_status}",
        "admin_ref_pending_status": "قيد التقدم (المتبقي لـ VIP: {remaining})",
        "admin_ref_unlocked_status": "✅ {target}/{target} مكتمل — تم منح VIP لمدة {vip_days} أيام تلقائياً!",
    },
    "it": {
        "select_language": "🌐 Seleziona la tua lingua preferita:",
        "language_updated": "✅ La tua lingua è stata aggiornata in italiano.",
        "must_join_channel": "❌ Per continuare, unisciti o invia una richiesta ai canali obbligatori qui sotto:",
        "join_channel_btn": "📢 {label} · Unisciti / Richiedi",
        "check_membership_btn": "✅ Iscritto / Richiesto",
        "not_joined_yet": "❌ Non risulta ancora la tua iscrizione o richiesta in tutti i canali obbligatori. Se avevi inviato una richiesta prima di un aggiornamento, annullala e reinviala una volta.",
        "main_menu_text": "🏠 Menu Principale @UltimateUlpSearchBot\n\nPremi Search per inviare un dominio o scegli un'opzione:",
        "search_domain_btn": "🔍 Search",
        "main_menu_btn": "🏠 Menu Principale",
        "change_lang_btn": "🌐 Lingua",
        "new_search_btn": "🔍 Search",
        "search_menu_text": "🔍 Ricerca Dominio\n\nScrivi e invia il dominio da cercare come messaggio (esempio: outlook.com):",
        "file_results_caption": "📄 Risultati per {domain} pronti come file!\n📊 Righe nel file: {count} · Totale nel database: {total} · Offset: {offset}",
        "file_format_normal": "📁 Tipo: Normale (url:log:pass)",
        "file_format_nourl": "✂️ Tipo: Senza URL (log:pass)",
        "file_results_auto_delete_notice": "⏳ Questi file di risultati verranno eliminati automaticamente dopo 2 minuti.",
        "vip_unlock_hint": "💎 Acquista VIP per accedere a tutti i risultati!",
        "ask_domain": "🔍 Inserisci il dominio da cercare (esempio: outlook.com):",
        "searching": "🔍 Ricerca di {domain} in corso, attendere prego...",
        "results_header": "✅ Risultati per {domain}: mostrati {count} record (Totale nel database: {total}, offset: {offset}):\n\n",
        "no_results": "❌ Nessun risultato trovato per {domain} (Totale: 0).",
        "no_more_results": "❌ Non ci sono altri risultati da mostrare.",
        "more_results_btn": "🔍 Altri risultati",
        "buy_vip_btn": "💎 Acquista VIP",
        "admin_btn": "🛡️ Pannello Admin",
        "back_btn": "⬅️ Indietro",
        "more_options_prompt": "📊 Trovati {total} risultati per {domain} ({shown} mostrati). Acquista VIP per accedere a tutti i risultati:",
        "single_page_prompt": "📊 Trovati {total} risultati per {domain}. Acquista VIP per accedere a tutti i risultati:",
        "premium_required": "💎 È necessario un abbonamento VIP nel bot per accedere a tutti i risultati.",
        "vip_menu_text": "💎 Piani VIP Nel Bot\n\nIl VIP nel bot sblocca TUTTI i risultati senza il limite di 500 righe (separato da Private ULP Cloud):\n• 3 Giorni: $10 | 1 Settimana: $17\n• 1 Mese: $35 | Illimitato: $200\n\nSeleziona un piano VIP:",
        "cloud_menu_text": "☁️ Piani Private ULP Cloud\n\nAccesso dedicato Private ULP Cloud (separato dal VIP del bot):\n• 3 Giorni: $15 | 1 Settimana: $20 | 2 Settimane: $35\n• 1 Mese: $50 | Illimitato: $300\n\nSeleziona un piano Cloud:",
        "private_cloud_btn": "☁️ Private ULP Cloud",
        "vip_packages_btn": "💎 Piani VIP",
        "plan_selected_info": "✅ Piano selezionato: {plan_name}\n💳 Prezzo: {price}\n\nScegli la rete crypto qui sotto:",
        "crypto_address_prompt": "💳 {plan_name} ({price})\n🪙 Rete: {coin_name}\n\n📬 Indirizzo (tocca per copiare):\n{address}\n\nDopo il pagamento premi il pulsante verde per inviare il TXID.",
        "send_txid_btn": "✅ Ho pagato / Invia prova",
        "ask_txid_input": "📸 Invia uno screenshot della ricevuta di pagamento oppure il tuo TXID:",
        "txid_submitted": "⏳ Prova di pagamento (#{order_id}) inviata all'admin per approvazione.",
        "payment_approved_user": "🎉 Pagamento approvato! {plan_name} è ora attivo.",
        "payment_rejected_user": "❌ La prova di pagamento #{order_id} è stata rifiutata.",
        "admin_unauthorized": "❌ Riservato agli amministratori.",
        "admin_menu_text": "🛡️ Pannello Admin\n\n👥 Utenti: {total_users}\n💎 VIP Attivi: {total_vip}\n☁️ Cloud Attivi: {total_cloud}\n🔍 Ricerche: {total_searches}\n🗄️ Record DB: {db_lines}",
        "admin_top_searches_btn": "🔥 Più Cercati",
        "admin_stats_btn": "📊 Statistiche",
        "admin_top_searches_title": "🔥 Domini più cercati:\n\n",
        "admin_no_data": "Nessuna statistica disponibile.",
        "admin_give_vip_btn": "💎 Assegna VIP",
        "admin_ask_vip_user": "💎 Assegna VIP\n\nInvia l'ID Telegram numerico dell'utente (esempio: 123456789):",
        "admin_invalid_user_id": "❌ ID utente non valido! Inserisci un ID Telegram numerico.",
        "admin_choose_vip_duration": "💎 Utente target: {target_id}\n\nScegli la durata VIP o inserisci i giorni personalizzati:",
        "admin_custom_days_btn": "✏️ Giorni Personalizzati",
        "admin_ask_custom_days": "✏️ Utente target: {target_id}\n\nInserisci la durata VIP in giorni (es: 14 o 45 — 0 per Illimitato):",
        "admin_invalid_days": "❌ Numero di giorni non valido! Inserisci 0 (illimitato) o un intero positivo (es: 14).",
        "admin_vip_granted": "✅ VIP ({duration_label}) assegnato con successo all'utente {target_id}!",
        "user_vip_granted_notify": "🎉 Un amministratore ha attivato l'abbonamento VIP ({duration_label}) sul tuo account! Ora hai accesso a tutti i risultati.",
        "admin_vip_list_btn": "👥 Utenti VIP",
        "admin_vip_list_title": "👥 Gestione Utenti VIP ({count} record · Pagina {page}/{total_pages})\n\nSeleziona un utente per vedere, aggiornare o revocare il VIP:",
        "admin_vip_list_empty": "📭 Al momento non ci sono utenti VIP registrati.",
        "admin_vip_manage_title": "💎 Gestione Utente VIP\n\n👤 Utente: {user_display}\n🆔 ID: {target_id}\n📦 Piano: {plan}\n⏳ Tempo rimanente: {remaining}\n📅 Scadenza: {expires_date}",
        "admin_vip_add_7d_btn": "➕ +7 Giorni",
        "admin_vip_add_30d_btn": "➕ +30 Giorni",
        "admin_vip_set_7d_btn": "🔄 Imposta 7 Giorni",
        "admin_vip_set_30d_btn": "🔄 Imposta 30 Giorni",
        "admin_vip_set_unlimited_btn": "♾️ Imposta Illimitato",
        "admin_vip_set_custom_btn": "✏️ Giorni Personalizzati",
        "admin_vip_revoke_btn": "🗑️ Revoca VIP",
        "admin_vip_revoke_confirm_text": "⚠️ Sei sicuro di voler revocare il VIP per l'utente {target_id}?\n\n⏳ Tempo rimanente: {remaining}",
        "admin_vip_revoke_confirm_btn": "✅ Sì, Revoca VIP",
        "admin_vip_cancel_btn": "⬅️ Annulla",
        "admin_vip_back_list_btn": "⬅️ Lista VIP",
        "admin_vip_updated": "✅ Durata VIP aggiornata per {target_id}: {duration_label}",
        "admin_vip_revoked": "🗑️ Abbonamento VIP revocato per l'utente {target_id}.",
        "user_vip_revoked_notify": "ℹ️ Il tuo abbonamento VIP è stato revocato da un amministratore.",
        "admin_vip_not_found": "❌ Nessun record VIP trovato per questo utente.",
        "admin_vip_ask_set_custom_days": "✏️ Utente target: {target_id}\n\nInserisci la nuova durata VIP in giorni da oggi (es: 15 — 0 per Illimitato):",
        "admin_notify_db_btn": "📢 Notifica Agg. DB",
        "db_updated_broadcast_added": "📢 Nuovo Aggiornamento Database!\n\n🗄️ +{added_lines} nuove righe aggiunte al database!\n📊 Totale Record Attuale: {db_lines}\n\n🔍 Premi Search ora per cercare nei nuovi dati!",
        "db_updated_broadcast": "📢 Database Aggiornato!\n\n🗄️ È stato attivato un nuovo database.\n📊 Totale Record Attuale: {db_lines}\n\n🔍 Premi Search per iniziare la ricerca!",
        "admin_db_notified": "📢 Notifica di aggiornamento DB inviata!\n👥 Utenti raggiunti: {sent}/{total_users}\n🗄️ Totale Record: {db_lines}",
        "error_db_not_found": "❌ File del database non trovato.",
        "error_empty_query": "❌ La ricerca non può essere vuota.",
        "error_invalid_domain": "❌ Formato del dominio non valido!",
        "error_channel_not_found": "❌ Canale richiesto non trovato.",
        "error_bot_not_admin": "❌ Il bot non è amministratore nel canale.",
        "error_channel_check": "❌ Errore durante la verifica del canale.",
        "error_no_active_query": "❌ Nessuna query di ricerca attiva trovata.",
        "error_generic": "❌ Si è verificato un errore imprevisto.",
        "referral_btn": "🎁 Inviti (Ottieni VIP)",
        "referral_menu_text": "🎁 Ottieni VIP con gli Inviti\n\n👥 Progresso attuale: {progress}/{target}\n📊 Totale invitati: {total_refs}\n\n🔗 Il tuo link di invito (tocca per copiare):\n{ref_link}\n\n💎 Invita i tuoi amici — al raggiungimento di {target} inviti, il VIP verrà attivato automaticamente sul tuo account!",
        "referral_progress_notify": "🎉 Hai ottenuto un nuovo invito!\n👤 Utente iscritto: {invited_display}\n👥 Progresso: {progress}/{target}\n\n💎 Al raggiungimento di {target} inviti, il VIP verrà sbloccato automaticamente.",
        "referral_vip_unlocked_notify": "🎉 Congratulazioni! Hai raggiunto {target}/{target} inviti!\n\n💎 Un abbonamento VIP di {vip_days} Giorni è stato attivato automaticamente sul tuo account!",
        "admin_new_referral_notify": "🔔 Notifica Nuovo Invito!\n\n👤 Invitante: {inviter_display} (ID: {inviter_id})\n🆕 Nuovo Utente: {invited_display} (ID: {invited_id})\n📊 Stato Inviti: {progress}/{target} (Totale: {total_refs})\n🎁 Stato: {reward_status}",
        "admin_ref_pending_status": "In corso ({remaining} rimanenti per VIP)",
        "admin_ref_unlocked_status": "✅ {target}/{target} COMPLETATO — VIP {vip_days} Giorni attivato automaticamente!",
    },
}

# ==============================================================================
# YARDIMCI FONKSİYONLAR: RENKLİ BUTONLAR, ÇEVİRİ VE RTL
# ==============================================================================


def make_colored_button(
    text: str,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    style: Optional[str] = None,
) -> types.InlineKeyboardButton:
    """
    Telegram Bot API renkli buton (style: 'primary' | 'success' | 'danger') oluşturur.
    Hem yeni hem eski pyTelegramBotAPI sürümlerinde style alanının JSON payload'a
    kesin olarak yazılması için to_dict() metodunu sarar.
    """
    kwargs: Dict[str, Any] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if style in ("primary", "success", "danger"):
        try:
            btn = types.InlineKeyboardButton(**kwargs, style=style)
        except TypeError:
            btn = types.InlineKeyboardButton(**kwargs)
            setattr(btn, "style", style)
        orig_to_dict = getattr(btn, "to_dict", None)
        if callable(orig_to_dict):
            def _to_dict_with_style(_orig=orig_to_dict, _style=style):
                data = _orig()
                if isinstance(data, dict) and "style" not in data:
                    data["style"] = _style
                return data
            btn.to_dict = _to_dict_with_style
        return btn
    return types.InlineKeyboardButton(**kwargs)


def format_rtl_text(text: str) -> str:
    """Arapça gibi RTL diller için satırları sağdan sola hizalama işaretleri ile biçimlendirir."""
    rlm = "\u200F"
    formatted_lines = []
    for line in text.split("\n"):
        if line.strip():
            formatted_lines.append(line if line.startswith(rlm) else f"{rlm}{line}")
        else:
            formatted_lines.append(line)
    return "\n".join(formatted_lines)


def format_bold_html(text: str, already_html: bool = False) -> str:
    """Tüm bot mesajlarını HTML <b>...</b> ile kalın biçimlendirir; güvenli kaçış uygular."""
    if not text:
        return ""
    raw = text if already_html else html.escape(str(text), quote=False)
    stripped = raw.strip()
    if stripped.startswith("<b>") and stripped.endswith("</b>"):
        return raw
    return f"<b>{raw}</b>"


def send_bold_message(
    bot_instance: Any,
    chat_id: int,
    text: str,
    reply_markup: Any = None,
    already_html: bool = False,
    **kwargs: Any,
) -> Any:
    """Her bot mesajını kalın HTML formatında (parse_mode='HTML') gönderir."""
    bold_text = format_bold_html(text, already_html=already_html)
    kw = dict(kwargs)
    kw["parse_mode"] = "HTML"
    if reply_markup is not None:
        kw["reply_markup"] = reply_markup
    return bot_instance.send_message(chat_id, bold_text, **kw)


def strip_url_prefix(line: str) -> str:
    """Satırın başındaki URL ön ekini (https://domain.com: veya domain.com/path:) temizleyip log:pass döndürür."""
    s = (line or "").strip()
    if not s:
        return ""
    scheme_match = re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", s)
    if scheme_match:
        rest = s[scheme_match.end():]
        path_match = re.match(r"^[^/:\s]+(?::\d{1,5})?/[^:\s]*:", rest)
        if path_match:
            candidate = rest[path_match.end():].strip()
            if candidate:
                return candidate
        host_match = re.match(r"^[^/:\s]+:", rest)
        if host_match:
            candidate = rest[host_match.end():].strip()
            if candidate:
                return candidate
        if ":" in rest:
            candidate = rest.split(":", 1)[1].strip()
            if candidate:
                return candidate
        if "|" in rest:
            candidate = rest.split("|", 1)[1].strip()
            if candidate:
                return candidate
        return s
    if s.count(":") >= 2:
        candidate = s.split(":", 1)[1].strip()
        if candidate:
            return candidate
    return s


def get_message(lang: Optional[str], key: str, **kwargs: Any) -> str:
    """Kullanıcının diline göre çeviri metnini getirir; eksikse İngilizceye fallback yapar."""
    effective_lang = lang if lang in MESSAGES else DEFAULT_LANG
    lang_dict = MESSAGES.get(effective_lang, MESSAGES[DEFAULT_LANG])
    template = lang_dict.get(key)

    if not template:
        effective_lang = DEFAULT_LANG
        template = MESSAGES[DEFAULT_LANG].get(key, key)

    if effective_lang == "ar" and kwargs:
        safe_kwargs = {
            k: f"\u2066{v}\u2069" if isinstance(v, str) else v
            for k, v in kwargs.items()
        }
        text = template.format(**safe_kwargs)
    else:
        text = template.format(**kwargs) if kwargs else template

    if effective_lang == "ar":
        return format_rtl_text(text)
    return text


# ==============================================================================
# KALICI JSON YÖNETİMİ (DİL, KULLANICILAR, VIP/CLOUD, İSTATİSTİK)
# ==============================================================================


def _atomic_write_json_raw(file_path: str, data: Any) -> bool:
    parent = os.path.dirname(file_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{file_path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            f.flush()
        os.replace(tmp_path, file_path)
        return True
    except OSError:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False


def _read_valid_json_obj(file_path: str, allow_list: bool = False) -> Optional[Any]:
    if not file_path or not os.path.exists(file_path):
        return None
    try:
        if os.path.getsize(file_path) <= 0:
            return None
        with open(file_path, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        if not raw:
            return None
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
        if allow_list and isinstance(parsed, list):
            return parsed
        return None
    except (OSError, json.JSONDecodeError):
        return None


def _sync_live_json_to_vault(
    file_path: str,
    data: Any,
    base_dir: str = BASE_DIR,
    vault_dir: Optional[str] = VAULT_DIR,
) -> None:
    """Canlı BASE_DIR JSON dosyalarını otomatik olarak kullanıcı kasasına (VAULT_DIR) aynalar."""
    if not vault_dir:
        return
    try:
        abs_file = os.path.abspath(file_path)
        abs_base = os.path.abspath(base_dir)
        if os.path.dirname(abs_file) != abs_base:
            return
        fname = os.path.basename(abs_file)
        if fname not in _PERSISTENT_JSON_SET:
            return
        _atomic_write_json_raw(os.path.join(vault_dir, fname), data)
    except Exception:
        pass


def _copy_file_atomic(src_path: str, dst_path: str, prefer_hardlink_over_bytes: int = 256 * 1024 * 1024) -> None:
    parent = os.path.dirname(dst_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    size = os.path.getsize(src_path)
    if size > prefer_hardlink_over_bytes and not os.path.exists(dst_path):
        try:
            os.link(src_path, dst_path)
            return
        except OSError:
            pass
    tmp_path = f"{dst_path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        shutil.copy2(src_path, tmp_path)
        os.replace(tmp_path, dst_path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise


def _merge_join_requests_sources(*sources: Any) -> Dict[str, List[str]]:
    """Canlı, kasa ve yedek join_requests verilerini kayıpsız birleştirir (liste ve eski sözlük formatlarını destekler)."""
    merged: Dict[str, List[str]] = {}
    for src in sources:
        if not isinstance(src, dict):
            continue
        for raw_uid, raw_channels in src.items():
            uid = str(raw_uid).strip()
            if not uid:
                continue
            bucket = merged.setdefault(uid, [])
            if isinstance(raw_channels, list):
                items = [str(ch).strip() for ch in raw_channels if str(ch).strip()]
            elif isinstance(raw_channels, dict):
                items = [str(k).strip() for k in raw_channels.keys() if str(k).strip()]
            else:
                items = []
            for cid in items:
                if cid not in bucket:
                    bucket.append(cid)
    return merged


def ensure_persistent_files(
    base_dir: str = BASE_DIR,
    vault_dir: Optional[str] = VAULT_DIR,
    backup_dir: Optional[str] = BACKUP_DIR,
    initial_vip_ids: Optional[List[int]] = None,
    seed_sample_db: bool = True,
) -> Dict[str, str]:
    """
    ZIP güncellemesi, yeniden başlatma veya yeni klasöre taşıma sonrasında:
    - Mevcut data.txt ve tüm JSON dosyalarına ASLA zarar vermez / üzerine yazmaz.
    - join_requests.json dosyasını canlı + kasa + yedek ile birleştirerek kanal isteklerinin sıfırlanmasını önler.
    - Boş {} kalan, bozuk veya yeni klasörde eksik kalan JSON/DB dosyalarını kasadan (VAULT_DIR) geri yükler.
    - Her açılışta yerel yedek (backups/latest) alır.
    """
    report: Dict[str, str] = {}
    vip_seeds = INITIAL_VIP_USER_IDS if initial_vip_ids is None else initial_vip_ids

    with _file_lock:
        os.makedirs(base_dir, exist_ok=True)
        if vault_dir:
            try:
                os.makedirs(vault_dir, exist_ok=True)
            except OSError:
                vault_dir = None

        latest_backup = os.path.join(backup_dir, "latest") if backup_dir else None

        # 1) Mevcut sağlam JSON dosyalarının açılış yedeğini backups/latest altına al
        if latest_backup:
            for fname in PERSISTENT_JSON_NAMES:
                live_path = os.path.join(base_dir, fname)
                live_data = _read_valid_json_obj(live_path, allow_list=(fname == "premium_users.json"))
                if live_data:
                    _atomic_write_json_raw(os.path.join(latest_backup, fname), live_data)

        # 2) Tüm JSON depolarını koru, birleştir, kurtar veya ilk kez başlat
        for fname in PERSISTENT_JSON_NAMES:
            live_path = os.path.join(base_dir, fname)
            vault_path = os.path.join(vault_dir, fname) if vault_dir else None
            bak_path = os.path.join(latest_backup, fname) if latest_backup else None
            allow_list = fname == "premium_users.json"

            live_exists = os.path.exists(live_path)
            live_data = _read_valid_json_obj(live_path, allow_list=allow_list) if live_exists else None
            vault_data = _read_valid_json_obj(vault_path, allow_list=allow_list) if vault_path else None
            bak_data = _read_valid_json_obj(bak_path, allow_list=allow_list) if bak_path else None

            if fname == "join_requests.json" and (live_data is not None or vault_data is not None or bak_data is not None):
                if live_exists and live_data is None:
                    corrupt_bak = f"{live_path}.corrupt.{int(time.time())}"
                    try:
                        os.replace(live_path, corrupt_bak)
                    except OSError:
                        pass
                merged_join = _merge_join_requests_sources(vault_data, bak_data, live_data)
                live_norm = _merge_join_requests_sources(live_data)
                if live_data is None or (len(live_norm) == 0 and len(merged_join) > 0):
                    _atomic_write_json_raw(live_path, merged_join)
                    _json_cache.pop(live_path, None)
                    report[fname] = "restored_from_vault" if (vault_data or bak_data) else "initialized"
                elif merged_join != live_norm:
                    _atomic_write_json_raw(live_path, merged_join)
                    _json_cache.pop(live_path, None)
                    report[fname] = "merged_from_vault"
                else:
                    report[fname] = "kept"
                if vault_path and (merged_join or vault_data is None):
                    _atomic_write_json_raw(vault_path, merged_join)
                continue

            if live_data is not None:
                if len(live_data) == 0 and vault_data and len(vault_data) > 0:
                    _atomic_write_json_raw(live_path, vault_data)
                    _json_cache.pop(live_path, None)
                    report[fname] = "restored_from_vault"
                    continue
                if len(live_data) == 0 and bak_data and len(bak_data) > 0:
                    _atomic_write_json_raw(live_path, bak_data)
                    _json_cache.pop(live_path, None)
                    if vault_path:
                        _atomic_write_json_raw(vault_path, bak_data)
                    report[fname] = "restored_from_backup"
                    continue
                report[fname] = "kept"
                if vault_path and (live_data or vault_data is None):
                    _atomic_write_json_raw(vault_path, live_data)
                continue

            # Canlı dosya bozuksa silmeden .corrupt olarak kenara al
            if live_exists:
                corrupt_bak = f"{live_path}.corrupt.{int(time.time())}"
                try:
                    os.replace(live_path, corrupt_bak)
                except OSError:
                    pass

            if vault_data is not None:
                _atomic_write_json_raw(live_path, vault_data)
                _json_cache.pop(live_path, None)
                report[fname] = "restored_from_vault"
                continue

            if bak_data is not None:
                _atomic_write_json_raw(live_path, bak_data)
                _json_cache.pop(live_path, None)
                if vault_path:
                    _atomic_write_json_raw(vault_path, bak_data)
                report[fname] = "restored_from_backup"
                continue

            init_data: Dict[str, Any] = {}
            if fname == "premium_users.json" and vip_seeds:
                for uid in vip_seeds:
                    init_data[str(int(uid))] = {"plan": "vip_unlimited", "expires_at": None}
            _atomic_write_json_raw(live_path, init_data)
            _json_cache.pop(live_path, None)
            if vault_path:
                _atomic_write_json_raw(vault_path, init_data)
            report[fname] = "initialized"

        # 3) Veritabanı (data.txt) koruması ve klasörler arası otomatik taşıma
        live_db = os.path.join(base_dir, "data.txt")
        sample_db = os.path.join(base_dir, "data.sample.txt")
        registry_path = os.path.join(vault_dir, "db_registry.json") if vault_dir else None
        registry = (_read_valid_json_obj(registry_path) if registry_path else None) or {}
        if not isinstance(registry, dict):
            registry = {}
        known_paths = [p for p in registry.get("known_paths", []) if isinstance(p, str)]

        if os.path.exists(live_db) and os.path.getsize(live_db) > 0:
            abs_live_db = os.path.abspath(live_db)
            report["data.txt"] = "kept"
            if registry_path:
                if abs_live_db not in known_paths:
                    known_paths.append(abs_live_db)
                registry["last_path"] = abs_live_db
                registry["last_size"] = os.path.getsize(live_db)
                registry["known_paths"] = known_paths[-10:]
                _atomic_write_json_raw(registry_path, registry)
        else:
            candidates: List[str] = []
            last_p = registry.get("last_path")
            if isinstance(last_p, str):
                candidates.append(last_p)
            for kp in reversed(known_paths):
                if kp not in candidates:
                    candidates.append(kp)

            migrated_from: Optional[str] = None
            abs_target = os.path.abspath(live_db)
            for cand in candidates:
                try:
                    abs_cand = os.path.abspath(cand)
                    if abs_cand != abs_target and os.path.exists(abs_cand) and os.path.getsize(abs_cand) > 0:
                        _copy_file_atomic(abs_cand, live_db)
                        migrated_from = abs_cand
                        break
                except OSError:
                    continue

            if migrated_from:
                report["data.txt"] = "migrated_db"
                _db_lines_cache.pop(live_db, None)
                if registry_path:
                    if abs_target not in known_paths:
                        known_paths.append(abs_target)
                    registry["last_path"] = abs_target
                    registry["last_size"] = os.path.getsize(live_db)
                    registry["known_paths"] = known_paths[-10:]
                    _atomic_write_json_raw(registry_path, registry)
            elif seed_sample_db and os.path.exists(sample_db) and os.path.getsize(sample_db) > 0:
                _copy_file_atomic(sample_db, live_db)
                report["data.txt"] = "seeded_sample_db"
            else:
                report["data.txt"] = "missing"

    return report


def _read_json_ref(file_path: str, default: Any) -> Any:
    """Önbellekten kopyalama yapmadan hızlı salt-okunur JSON referansı döndürür."""
    with _file_lock:
        if not os.path.exists(file_path):
            _json_cache.pop(file_path, None)
            return default
        try:
            st = os.stat(file_path)
            sig = (st.st_mtime_ns, st.st_size, st.st_ino)
            cached = _json_cache.get(file_path)
            if cached is not None and cached[0] == sig:
                return cached[1]
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    _json_cache.pop(file_path, None)
                    return default
                parsed = json.loads(content)
                _json_cache[file_path] = (sig, parsed)
                return parsed
        except (json.JSONDecodeError, OSError) as exc:
            _json_cache.pop(file_path, None)
            logger.error("JSON okuma hatası (%s): %s", file_path, exc)
            # Canlı BASE_DIR dosyası bozulduysa kasadan otomatik kurtarmayı dene
            abs_file = os.path.abspath(file_path)
            fname = os.path.basename(abs_file)
            if os.path.dirname(abs_file) == os.path.abspath(BASE_DIR) and fname in _PERSISTENT_JSON_SET:
                vault_copy = _read_valid_json_obj(
                    os.path.join(VAULT_DIR, fname),
                    allow_list=(fname == "premium_users.json"),
                )
                if vault_copy is not None:
                    _atomic_write_json_raw(file_path, vault_copy)
                    return vault_copy
            return default


def _read_json(file_path: str, default: Any) -> Any:
    with _file_lock:
        val = _read_json_ref(file_path, default)
        if val is default:
            return default
        return copy.deepcopy(val) if isinstance(val, (dict, list)) else val


def _write_json(file_path: str, data: Any) -> None:
    with _file_lock:
        parent = os.path.dirname(file_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{file_path}.tmp.{os.getpid()}.{threading.get_ident()}"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
                f.flush()
            os.replace(tmp_path, file_path)
            try:
                st = os.stat(file_path)
                sig = (st.st_mtime_ns, st.st_size, st.st_ino)
                _json_cache[file_path] = (sig, copy.deepcopy(data) if isinstance(data, (dict, list)) else data)
            except OSError:
                _json_cache.pop(file_path, None)
            _sync_live_json_to_vault(file_path, data)
        except OSError as exc:
            _json_cache.pop(file_path, None)
            logger.error("JSON yazma hatası (%s): %s", file_path, exc)
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass


def load_user_langs(file_path: str = USER_LANGS_FILE) -> Dict[str, str]:
    data = _read_json_ref(file_path, {})
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def save_user_lang(
    user_id: int,
    lang: str,
    file_path: str = USER_LANGS_FILE,
    state_file: str = USER_STATE_FILE,
) -> None:
    if lang not in SUPPORTED_LANGUAGES:
        lang = DEFAULT_LANG
    with _file_lock:
        raw = _read_json_ref(file_path, {})
        data = dict(raw) if isinstance(raw, dict) else {}
        if data.get(str(user_id)) != lang:
            data[str(user_id)] = lang
            _write_json(file_path, data)
    update_user_state(user_id, state_file=state_file, lang=lang)


def get_user_lang(
    user_id: int,
    file_path: str = USER_LANGS_FILE,
    state_file: str = USER_STATE_FILE,
) -> Optional[str]:
    langs = _read_json_ref(file_path, {})
    saved_lang = langs.get(str(user_id)) if isinstance(langs, dict) else None
    if saved_lang in SUPPORTED_LANGUAGES:
        state = user_state.get(user_id)
        if state is not None:
            state["lang"] = saved_lang
        return saved_lang
    state = get_user_state(user_id, state_file=state_file)
    if state and state.get("lang") in SUPPORTED_LANGUAGES and isinstance(langs, dict) and str(user_id) in langs:
        return state["lang"]
    return None


def register_user(
    user_id: int, username: Optional[str] = None, file_path: str = USERS_FILE
) -> bool:
    """Yeni kullanıcıyı kaydeder. Bilinen kullanıcılar RAM önbelleğinden O(1) hızda geçilir."""
    uid = str(user_id)
    incoming_username = username.strip() if isinstance(username, str) else ""
    with _file_lock:
        known_map = _known_users_cache.get(file_path)
        if known_map is not None and uid in known_map:
            cached_uname = known_map[uid]
            if not incoming_username or incoming_username == cached_uname:
                return False

        raw = _read_json_ref(file_path, {})
        data = dict(raw) if isinstance(raw, dict) else {}
        if known_map is None:
            known_map = {
                str(k): (v.get("username") if isinstance(v, dict) and isinstance(v.get("username"), str) else "")
                for k, v in data.items()
            }
            _known_users_cache[file_path] = known_map

        is_new = uid not in data
        existing = data.get(uid) if isinstance(data.get(uid), dict) else {}
        existing_username = existing.get("username") if isinstance(existing.get("username"), str) else ""
        clean_username = incoming_username or existing_username
        if is_new or clean_username != existing_username:
            data[uid] = {
                "username": clean_username,
                "joined_at": existing.get("joined_at") or int(time.time()),
                "last_seen": int(time.time()),
            }
            _write_json(file_path, data)
            known_map[uid] = clean_username
        elif uid not in known_map:
            known_map[uid] = clean_username
        return is_new


def load_premium_records(file_path: str = PREMIUM_USERS_FILE) -> Dict[str, Dict[str, Any]]:
    """
    premium_users.json dosyasını okur.
    Hem eski [123, 456] liste formatını hem yeni {"123": {"plan": ..., "expires_at": ...}} formatını destekler.
    """
    raw = _read_json_ref(file_path, {})
    records: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, list):
        for uid in raw:
            try:
                records[str(int(uid))] = {"plan": "vip_unlimited", "expires_at": None}
            except (TypeError, ValueError):
                continue
        return records
    if isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, dict):
                records[str(k)] = v
        return records
    return {}


def grant_vip_plan(
    user_id: int,
    plan_id: str,
    days: Optional[int],
    file_path: str = PREMIUM_USERS_FILE,
) -> None:
    """Kullanıcıya süreli veya sınırsız bot içi VIP paketi tanımlar (aktif süre varsa üzerine ekler)."""
    with _file_lock:
        records = load_premium_records(file_path)
        uid = str(user_id)
        if days is None:
            expires_at = None
        else:
            existing = records.get(uid) or {}
            old_exp = existing.get("expires_at")
            if uid in records and old_exp is None:
                expires_at = None
            else:
                base_ts = max(time.time(), float(old_exp)) if old_exp else time.time()
                expires_at = int(base_ts + days * 86400)
        records[uid] = {"plan": plan_id, "expires_at": expires_at}
        _write_json(file_path, records)


def is_premium_user(user_id: int, file_path: str = PREMIUM_USERS_FILE) -> bool:
    """Kullanıcının süresi dolmamış aktif bot içi VIP üyeliği olup olmadığını O(1) bellekten kontrol eder."""
    raw = _read_json_ref(file_path, {})
    uid = str(user_id)
    if isinstance(raw, list):
        return user_id in raw or uid in raw
    if not isinstance(raw, dict):
        return False
    rec = raw.get(uid)
    if not isinstance(rec, dict):
        return False
    expires_at = rec.get("expires_at")
    if expires_at is None:
        return True
    try:
        return float(expires_at) > time.time()
    except (TypeError, ValueError):
        return False


def set_vip_duration(
    user_id: int,
    days: Optional[int],
    file_path: str = PREMIUM_USERS_FILE,
) -> None:
    """Kullanıcının VIP süresini bugünden itibaren belirtilen güne veya sınırsıza günceller."""
    with _file_lock:
        records = load_premium_records(file_path)
        uid = str(user_id)
        if days is None or days <= 0:
            plan_id = "vip_unlimited"
            expires_at: Optional[int] = None
        else:
            plan_id = f"vip_{int(days)}d"
            expires_at = int(time.time() + int(days) * 86400)
        records[uid] = {"plan": plan_id, "expires_at": expires_at}
        _write_json(file_path, records)


def extend_vip_duration(
    user_id: int,
    add_days: int,
    file_path: str = PREMIUM_USERS_FILE,
) -> Optional[int]:
    """Mevcut VIP kullanıcının süresine gün ekler (süresi dolmuşsa bugünden başlatır; sınırsızsa korur)."""
    with _file_lock:
        records = load_premium_records(file_path)
        uid = str(user_id)
        existing = records.get(uid) or {}
        if uid in records and existing.get("expires_at") is None:
            return None
        old_exp = existing.get("expires_at")
        now_ts = time.time()
        try:
            base_ts = max(now_ts, float(old_exp)) if old_exp is not None else now_ts
        except (TypeError, ValueError):
            base_ts = now_ts
        new_exp = int(base_ts + int(add_days) * 86400)
        total_days = max(1, int(round((new_exp - now_ts) / 86400)))
        records[uid] = {"plan": f"vip_{total_days}d", "expires_at": new_exp}
        _write_json(file_path, records)
        return total_days


def resolve_bot_username(bot_instance: Any = None) -> str:
    """Referans davet linki için aktif bot kullanıcı adını döndürür."""
    global _bot_username_cache
    if _bot_username_cache:
        return _bot_username_cache
    if bot_instance is not None and not isinstance(bot_instance, MagicMock):
        try:
            me = bot_instance.get_me()
            uname = getattr(me, "username", None)
            if isinstance(uname, str) and uname.strip():
                _bot_username_cache = uname.strip().lstrip("@")
                return _bot_username_cache
        except Exception:
            pass
    return BOT_USERNAME


def build_referral_link(user_id: int, bot_instance: Any = None) -> str:
    """Kullanıcıya özel referans davet linki üretir."""
    return f"https://t.me/{resolve_bot_username(bot_instance)}?start=ref_{int(user_id)}"


def parse_referral_start_arg(text: Optional[str]) -> Optional[int]:
    """'/start ref_12345' veya '/start@Bot ref_12345' içinden geçerli davetçi ID'sini ayrıştırır."""
    if not text or not isinstance(text, str):
        return None
    parts = text.strip().split(maxsplit=1)
    if len(parts) < 2:
        return None
    arg = parts[1].strip()
    if arg.startswith("ref_"):
        arg = arg[4:].strip()
    if re.fullmatch(r"\d{3,20}", arg):
        return int(arg)
    return None


def _normalize_referrals_store(raw: Any) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {}
    counts = raw.get("counts") if isinstance(raw.get("counts"), dict) else {}
    cycles = raw.get("rewarded_cycles") if isinstance(raw.get("rewarded_cycles"), dict) else {}
    invited = raw.get("invited") if isinstance(raw.get("invited"), dict) else {}
    referred_by = raw.get("referred_by") if isinstance(raw.get("referred_by"), dict) else {}
    return {
        "counts": dict(counts),
        "rewarded_cycles": dict(cycles),
        "invited": {str(k): list(v) if isinstance(v, list) else [] for k, v in invited.items()},
        "referred_by": dict(referred_by),
    }


def get_referral_status(
    user_id: int,
    referrals_file: str = REFERRALS_FILE,
) -> Dict[str, int]:
    """Kullanıcının mevcut döngü referans ilerlemesini ve toplam davet sayısını döndürür."""
    store = _normalize_referrals_store(_read_json_ref(referrals_file, {}))
    uid = str(int(user_id))
    total_refs = int(store["counts"].get(uid, 0) or 0)
    cycles = int(store["rewarded_cycles"].get(uid, 0) or 0)
    progress = max(0, total_refs - cycles * REFERRALS_REQUIRED_FOR_VIP)
    remaining = max(0, REFERRALS_REQUIRED_FOR_VIP - progress)
    return {
        "total_refs": total_refs,
        "cycles": cycles,
        "progress": progress,
        "remaining": remaining,
        "target": REFERRALS_REQUIRED_FOR_VIP,
    }


def _format_user_display(uid: int, username: Optional[str] = None, users_file: str = USERS_FILE) -> str:
    clean = (username or "").strip().lstrip("@") if isinstance(username, str) else ""
    if not clean:
        users = _read_json_ref(users_file, {})
        if isinstance(users, dict):
            rec = users.get(str(uid))
            if isinstance(rec, dict) and isinstance(rec.get("username"), str):
                clean = rec["username"].strip().lstrip("@")
    return f"@{clean}" if clean else f"ID {uid}"


def process_referral_join(
    bot_instance: Any,
    inviter_id: Optional[int],
    invited_user_id: int,
    invited_username: Optional[str] = None,
    is_new_user: bool = False,
    referrals_file: str = REFERRALS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    users_file: str = USERS_FILE,
    langs_file: str = USER_LANGS_FILE,
    state_file: str = USER_STATE_FILE,
) -> Dict[str, Any]:
    """
    Yeni kullanıcıyı geçerli davetçiye işler:
    - 15 referansa ulaşana kadar kullanıcıya 3 gün bilgisi SÖYLENMEZ.
    - 15 referans tamamlandığında otomatik 3 günlük VIP tanımlanır ve kullanıcıya bildirilir.
    - Her yeni referansta tüm ADMIN_IDS yöneticilerine bildirim gönderilir.
    """
    if inviter_id is None or inviter_id <= 0 or inviter_id == invited_user_id or not is_new_user:
        return {"recorded": False, "unlocked_vip": False}

    with _file_lock:
        store = _normalize_referrals_store(_read_json_ref(referrals_file, {}))
        inviter_key = str(int(inviter_id))
        invited_key = str(int(invited_user_id))
        if invited_key in store["referred_by"]:
            return {"recorded": False, "unlocked_vip": False}

        inv_list = list(store["invited"].get(inviter_key, []))
        if int(invited_user_id) in inv_list:
            return {"recorded": False, "unlocked_vip": False}

        inv_list.append(int(invited_user_id))
        store["invited"][inviter_key] = inv_list
        store["referred_by"][invited_key] = int(inviter_id)
        total_refs = max(len(inv_list), int(store["counts"].get(inviter_key, 0) or 0) + 1)
        store["counts"][inviter_key] = total_refs

        cycles = int(store["rewarded_cycles"].get(inviter_key, 0) or 0)
        unlocked_vip = False
        if total_refs >= (cycles + 1) * REFERRALS_REQUIRED_FOR_VIP:
            cycles += 1
            store["rewarded_cycles"][inviter_key] = cycles
            unlocked_vip = True
            progress_display = REFERRALS_REQUIRED_FOR_VIP
            remaining = 0
        else:
            progress_display = max(1, total_refs - cycles * REFERRALS_REQUIRED_FOR_VIP)
            remaining = max(0, REFERRALS_REQUIRED_FOR_VIP - progress_display)

        _write_json(referrals_file, store)

    if unlocked_vip:
        extend_vip_duration(int(inviter_id), REFERRAL_VIP_DAYS, file_path=premium_file)

    inviter_lang = get_user_lang(int(inviter_id), langs_file, state_file) or DEFAULT_LANG
    invited_display = _format_user_display(int(invited_user_id), invited_username, users_file=users_file)
    inviter_display = _format_user_display(int(inviter_id), None, users_file=users_file)

    # 1) Davet edene bildirim (15 tamamlanmadan 3 gün bilgisi KESİNLİKLE verilmez)
    if unlocked_vip:
        user_notify_text = get_message(
            inviter_lang,
            "referral_vip_unlocked_notify",
            target=REFERRALS_REQUIRED_FOR_VIP,
            vip_days=REFERRAL_VIP_DAYS,
            total_refs=total_refs,
        )
    else:
        user_notify_text = get_message(
            inviter_lang,
            "referral_progress_notify",
            invited_display=invited_display,
            progress=progress_display,
            target=REFERRALS_REQUIRED_FOR_VIP,
            total_refs=total_refs,
        )

    try:
        send_bold_message(bot_instance, int(inviter_id), user_notify_text)
    except Exception as exc:
        logger.debug("Davetçi referans bildirimi gönderilemedi (%s): %s", inviter_id, exc)

    # 2) Her yeni referansta admine bildirim gönder
    for admin_id in ADMIN_IDS:
        admin_lang = get_user_lang(int(admin_id), langs_file, state_file) or "tr"
        if unlocked_vip:
            reward_status = get_message(
                admin_lang,
                "admin_ref_unlocked_status",
                target=REFERRALS_REQUIRED_FOR_VIP,
                vip_days=REFERRAL_VIP_DAYS,
            )
        else:
            reward_status = get_message(
                admin_lang,
                "admin_ref_pending_status",
                remaining=remaining,
            )
        admin_text = get_message(
            admin_lang,
            "admin_new_referral_notify",
            inviter_display=inviter_display,
            inviter_id=int(inviter_id),
            invited_display=invited_display,
            invited_id=int(invited_user_id),
            progress=progress_display,
            target=REFERRALS_REQUIRED_FOR_VIP,
            total_refs=total_refs,
            reward_status=reward_status,
        )
        try:
            send_bold_message(bot_instance, int(admin_id), admin_text)
        except Exception as exc:
            logger.debug("Admine referans bildirimi gönderilemedi (%s): %s", admin_id, exc)

    return {
        "recorded": True,
        "unlocked_vip": unlocked_vip,
        "inviter_id": int(inviter_id),
        "invited_user_id": int(invited_user_id),
        "progress": progress_display,
        "total_refs": total_refs,
        "remaining": remaining,
    }


def revoke_vip_plan(user_id: int, file_path: str = PREMIUM_USERS_FILE) -> bool:
    """Kullanıcının bot içi VIP üyeliğini iptal eder ve kaydı kaldırır."""
    with _file_lock:
        records = load_premium_records(file_path)
        uid = str(user_id)
        if uid not in records:
            return False
        records.pop(uid, None)
        _write_json(file_path, records)
        return True


def format_vip_remaining(expires_at: Any, lang: str = DEFAULT_LANG) -> str:
    """VIP bitiş zamanını okunabilir kalan süre metnine çevirir."""
    eff = lang if lang in SUPPORTED_LANGUAGES else "en"
    if expires_at is None:
        return format_vip_duration_label(None, eff)
    try:
        rem = float(expires_at) - time.time()
    except (TypeError, ValueError):
        return format_vip_duration_label(None, eff)
    if rem <= 0:
        expired_map = {
            "tr": "Süresi Doldu",
            "en": "Expired",
            "fr": "Expiré",
            "ar": "منتهي الصلاحية",
            "it": "Scaduto",
        }
        return expired_map.get(eff, "Expired")
    days = int(rem // 86400)
    hours = int((rem % 86400) // 3600)
    mins = max(1, int((rem % 3600) // 60))
    if eff == "tr":
        return f"{days}g {hours}s" if days > 0 else (f"{hours}s {mins}dk" if hours > 0 else f"{mins}dk")
    if eff == "fr":
        return f"{days}j {hours}h" if days > 0 else (f"{hours}h {mins}m" if hours > 0 else f"{mins}m")
    if eff == "ar":
        return f"{days} يوم {hours} س" if days > 0 else (f"{hours} س {mins} د" if hours > 0 else f"{mins} د")
    if eff == "it":
        return f"{days}g {hours}o" if days > 0 else (f"{hours}o {mins}m" if hours > 0 else f"{mins}m")
    return f"{days}d {hours}h" if days > 0 else (f"{hours}h {mins}m" if hours > 0 else f"{mins}m")


def list_vip_users(
    users_file: str = USERS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
) -> List[Dict[str, Any]]:
    """Tüm VIP kullanıcılarını kalan süre ve kullanıcı adı bilgileriyle sıralı listeler."""
    premium = load_premium_records(premium_file)
    users = _read_json_ref(users_file, {})
    if not isinstance(users, dict):
        users = {}
    now_ts = time.time()
    items: List[Dict[str, Any]] = []
    for uid_str, rec in premium.items():
        try:
            uid_int = int(uid_str)
        except (TypeError, ValueError):
            continue
        expires_at = rec.get("expires_at")
        if expires_at is None:
            is_active = True
            remaining_sec: Optional[int] = None
            sort_key = (0, 0, uid_int)
        else:
            try:
                exp_f = float(expires_at)
                diff = int(exp_f - now_ts)
                is_active = diff > 0
                remaining_sec = max(0, diff)
                sort_key = (1 if is_active else 2, -remaining_sec, uid_int)
            except (TypeError, ValueError):
                is_active = False
                remaining_sec = 0
                sort_key = (2, 0, uid_int)
        user_meta = users.get(uid_str) if isinstance(users.get(uid_str), dict) else {}
        username = (user_meta.get("username") or "").strip() if isinstance(user_meta, dict) else ""
        items.append({
            "user_id": uid_int,
            "username": username or None,
            "plan": str(rec.get("plan") or "vip"),
            "expires_at": expires_at,
            "is_active": is_active,
            "remaining_sec": remaining_sec,
            "_sort_key": sort_key,
        })
    items.sort(key=lambda x: x["_sort_key"])
    for item in items:
        item.pop("_sort_key", None)
    return items


def load_cloud_records(file_path: str = CLOUD_USERS_FILE) -> Dict[str, Dict[str, Any]]:
    """cloud_users.json dosyasındaki Private ULP Cloud kayıtlarını okur."""
    raw = _read_json_ref(file_path, {})
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    return {}


def grant_cloud_plan(
    user_id: int,
    plan_id: str,
    days: Optional[int],
    file_path: str = CLOUD_USERS_FILE,
) -> None:
    """Kullanıcıya VIP'den bağımsız Private ULP Cloud erişimi tanımlar."""
    with _file_lock:
        records = load_cloud_records(file_path)
        uid = str(user_id)
        if days is None:
            expires_at = None
        else:
            existing = records.get(uid) or {}
            old_exp = existing.get("expires_at")
            if uid in records and old_exp is None:
                expires_at = None
            else:
                base_ts = max(time.time(), float(old_exp)) if old_exp else time.time()
                expires_at = int(base_ts + days * 86400)
        records[uid] = {"plan": plan_id, "expires_at": expires_at}
        _write_json(file_path, records)


def is_cloud_user(user_id: int, file_path: str = CLOUD_USERS_FILE) -> bool:
    """Kullanıcının aktif Private ULP Cloud erişimi olup olmadığını kontrol eder."""
    records = load_cloud_records(file_path)
    rec = records.get(str(user_id))
    if not rec:
        return False
    expires_at = rec.get("expires_at")
    if expires_at is None:
        return True
    try:
        return float(expires_at) > time.time()
    except (TypeError, ValueError):
        return False


def record_search_stat(domain: str, file_path: str = SEARCH_STATS_FILE) -> None:
    """En çok aranan domain istatistiklerini günceller."""
    with _file_lock:
        data = _read_json(file_path, {})
        if not isinstance(data, dict):
            data = {}
        key = domain.strip().lower()
        data[key] = int(data.get(key, 0)) + 1
        _write_json(file_path, data)


def count_db_lines(db_file: str = DATABASE_FILE) -> int:
    """4 MB mmap taraması ile data.txt toplam satır sayısını önbellekli hesaplar."""
    if not db_file or not os.path.exists(db_file):
        return 0
    try:
        st = os.stat(db_file)
    except OSError:
        return 0
    if st.st_size <= 0:
        return 0
    db_sig = (st.st_mtime_ns, st.st_size, st.st_ino)
    cached_count = _db_lines_cache.get(db_file)
    if cached_count is not None and cached_count[0] == db_sig:
        return cached_count[1]
    db_lines = 0
    last_byte = b""
    with open(db_file, "rb") as f:
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            while True:
                chunk = mm.read(4 * 1024 * 1024)
                if not chunk:
                    break
                db_lines += chunk.count(b"\n")
                last_byte = chunk[-1:]
    if last_byte and last_byte != b"\n":
        db_lines += 1
    _db_lines_cache[db_file] = (db_sig, db_lines)
    return db_lines


def compute_db_fingerprint(db_file: str = DATABASE_FILE) -> str:
    """Büyük veritabanlarını saniyeler içinde karşılaştırmak için boyut + baş/son blok parmak izi üretir."""
    if not db_file or not os.path.exists(db_file):
        return ""
    try:
        size = os.path.getsize(db_file)
    except OSError:
        return ""
    if size <= 0:
        return ""
    h = hashlib.sha256()
    h.update(str(size).encode("ascii"))
    try:
        with open(db_file, "rb") as f:
            h.update(f.read(4096))
            if size > 4096:
                f.seek(max(0, size - 4096))
                h.update(f.read(4096))
    except OSError:
        return ""
    return f"{size}:{h.hexdigest()[:24]}"


def get_admin_stats(
    users_file: str = USERS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    stats_file: str = SEARCH_STATS_FILE,
    db_file: str = DATABASE_FILE,
    cloud_file: str = CLOUD_USERS_FILE,
) -> Dict[str, Any]:
    """Admin paneli için tüm istatistikleri derler."""
    users = _read_json_ref(users_file, {})
    premium = load_premium_records(premium_file)
    cloud = load_cloud_records(cloud_file)
    searches = _read_json_ref(stats_file, {})

    now_ts = time.time()
    active_vips = 0
    for rec in premium.values():
        exp = rec.get("expires_at")
        try:
            if exp is None or float(exp) > now_ts:
                active_vips += 1
        except (TypeError, ValueError):
            continue

    active_cloud = 0
    for rec in cloud.values():
        exp = rec.get("expires_at")
        try:
            if exp is None or float(exp) > now_ts:
                active_cloud += 1
        except (TypeError, ValueError):
            continue

    total_searches = sum(int(v) for v in searches.values()) if isinstance(searches, dict) else 0
    top_searches = sorted(searches.items(), key=lambda x: x[1], reverse=True)[:10] if isinstance(searches, dict) else []
    db_lines = count_db_lines(db_file)

    return {
        "total_users": len(users) if isinstance(users, dict) else 0,
        "total_vip": active_vips,
        "total_cloud": active_cloud,
        "total_searches": total_searches,
        "db_lines": db_lines,
        "top_searches": top_searches,
    }


def broadcast_db_update_notification(
    bot_instance: Any,
    db_lines: int,
    added_lines: int = 0,
    users_file: str = USERS_FILE,
    langs_file: str = USER_LANGS_FILE,
    state_file: str = USER_STATE_FILE,
    delay_sec: float = 0.04,
) -> Tuple[int, int]:
    """Yeni veritabanı eklendiğinde veya güncellendiğinde tüm kayıtlı kullanıcılara kendi dilinde kalın HTML bildirim gönderir."""
    users = _read_json_ref(users_file, {})
    if not isinstance(users, dict) or not users:
        return 0, 0
    user_ids: List[int] = []
    for raw_uid in users.keys():
        try:
            user_ids.append(int(raw_uid))
        except (TypeError, ValueError):
            continue
    sent_count = 0
    for uid in user_ids:
        u_lang = get_user_lang(uid, langs_file, state_file) or DEFAULT_LANG
        msg_key = "db_updated_broadcast_added" if added_lines > 0 else "db_updated_broadcast"
        text = get_message(u_lang, msg_key, db_lines=db_lines, added_lines=added_lines)
        try:
            send_bold_message(
                bot_instance,
                uid,
                text,
                reply_markup=build_db_update_keyboard(u_lang),
            )
            sent_count += 1
        except Exception as exc:
            logger.debug("DB güncelleme bildirimi gönderilemedi (%s): %s", uid, exc)
        if delay_sec > 0 and not isinstance(bot_instance, MagicMock):
            time.sleep(delay_sec)
    logger.info("DB güncelleme bildirimi tamamlandı: %s/%s kullanıcıya ulaşıldı.", sent_count, len(user_ids))
    return sent_count, len(user_ids)


def check_and_notify_db_update(
    bot_instance: Any,
    db_file: str = DATABASE_FILE,
    meta_file: str = DB_META_FILE,
    users_file: str = USERS_FILE,
    langs_file: str = USER_LANGS_FILE,
    state_file: str = USER_STATE_FILE,
    async_broadcast: bool = True,
    force_notify: bool = False,
) -> Dict[str, Any]:
    """
    data.txt değiştiğinde veya yeni satırlar eklendiğinde otomatik algılar ve kullanıcılara bildirim gönderir.
    İlk kurulumda mevcut DB'yi başlangıç tabanı olarak kaydeder; sonraki her büyüme veya dosya değişiminde bildirim yollar.
    """
    with _db_notify_lock:
        cur_lines = count_db_lines(db_file)
        cur_fp = compute_db_fingerprint(db_file)
        if cur_lines <= 0 or not cur_fp:
            return {"notified": False, "reason": "empty", "db_lines": 0, "added_lines": 0, "sent": 0, "total_users": 0}

        meta = _read_json(meta_file, {})
        prev_lines = 0
        prev_fp = ""
        if isinstance(meta, dict):
            try:
                prev_lines = int(meta.get("last_lines", 0) or 0)
            except (TypeError, ValueError):
                prev_lines = 0
            prev_fp = str(meta.get("last_fingerprint", "") or "")

        if not force_notify and (not prev_fp or prev_lines <= 0):
            _write_json(
                meta_file,
                {
                    "last_lines": cur_lines,
                    "last_fingerprint": cur_fp,
                    "updated_at": int(time.time()),
                },
            )
            return {
                "notified": False,
                "reason": "baseline_initialized",
                "db_lines": cur_lines,
                "added_lines": 0,
                "sent": 0,
                "total_users": 0,
            }

        changed = (cur_lines != prev_lines) or (cur_fp != prev_fp)
        if not force_notify and not changed:
            return {
                "notified": False,
                "reason": "unchanged",
                "db_lines": cur_lines,
                "added_lines": 0,
                "sent": 0,
                "total_users": 0,
            }

        added_lines = max(0, cur_lines - prev_lines) if prev_lines > 0 else 0
        _write_json(
            meta_file,
            {
                "last_lines": cur_lines,
                "last_fingerprint": cur_fp,
                "updated_at": int(time.time()),
            },
        )
        _db_lines_cache.pop(db_file, None)

        if async_broadcast and not isinstance(bot_instance, MagicMock):
            _bg_executor.submit(
                broadcast_db_update_notification,
                bot_instance,
                cur_lines,
                added_lines,
                users_file,
                langs_file,
                state_file,
            )
            return {
                "notified": True,
                "async": True,
                "db_lines": cur_lines,
                "added_lines": added_lines,
                "sent": 0,
                "total_users": len(_read_json_ref(users_file, {}) or {}),
            }

        sent, total = broadcast_db_update_notification(
            bot_instance,
            cur_lines,
            added_lines=added_lines,
            users_file=users_file,
            langs_file=langs_file,
            state_file=state_file,
        )
        return {
            "notified": True,
            "async": False,
            "db_lines": cur_lines,
            "added_lines": added_lines,
            "sent": sent,
            "total_users": total,
        }


def _start_db_watcher_thread(bot_instance: Any, interval_sec: float = 30.0) -> None:
    """Bot çalışırken data.txt dosyasını hafif stat kontrolü ile izler ve yeni DB eklendiğinde otomatik bildirim atar."""
    global _db_watcher_started
    if _db_watcher_started:
        return
    _db_watcher_started = True

    def _watch_loop() -> None:
        last_sig = None
        if os.path.exists(DATABASE_FILE):
            try:
                st0 = os.stat(DATABASE_FILE)
                last_sig = (st0.st_mtime_ns, st0.st_size, st0.st_ino)
            except OSError:
                last_sig = None
        while True:
            time.sleep(interval_sec)
            try:
                if not os.path.exists(DATABASE_FILE):
                    continue
                st = os.stat(DATABASE_FILE)
                cur_sig = (st.st_mtime_ns, st.st_size, st.st_ino)
                if cur_sig != last_sig and st.st_size > 0:
                    last_sig = cur_sig
                    _db_lines_cache.pop(DATABASE_FILE, None)
                    check_and_notify_db_update(bot_instance, async_broadcast=True)
            except Exception as exc:
                logger.debug("DB izleme döngüsü uyarısı: %s", exc)

    t = threading.Thread(target=_watch_loop, daemon=True)
    t.start()


def create_payment_order(
    user_id: int,
    plan_id: str,
    coin_key: str,
    txid: str,
    file_path: str = PAYMENTS_FILE,
    proof_type: str = "text",
    proof_file_id: Optional[str] = None,
    username: Optional[str] = None,
) -> Dict[str, Any]:
    """Yeni kripto ödeme kanıtı (TXID / fotoğraf / dekont) siparişi oluşturur."""
    with _file_lock:
        data = _read_json(file_path, {})
        if not isinstance(data, dict):
            data = {}
        order_id = str(int(time.time() * 1000))[-8:]
        while order_id in data:
            order_id = str(int(order_id) + 1)
        order = {
            "order_id": order_id,
            "user_id": int(user_id),
            "username": (username or "").strip(),
            "plan_id": plan_id,
            "coin": coin_key,
            "txid": (txid or "").strip(),
            "proof_type": proof_type,
            "proof_file_id": proof_file_id,
            "status": "pending",
            "created_at": int(time.time()),
        }
        data[order_id] = order
        _write_json(file_path, data)
        return order


def resolve_payment_order(
    order_id: str,
    approved: bool,
    payments_file: str = PAYMENTS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    cloud_file: str = CLOUD_USERS_FILE,
) -> Optional[Dict[str, Any]]:
    """Admin onay/ret kararına göre VIP veya Private Cloud siparişini ayrı ayrı tanımlar."""
    with _file_lock:
        data = _read_json(payments_file, {})
        if not isinstance(data, dict) or order_id not in data:
            return None
        order = dict(data[order_id])
        if order.get("status") != "pending":
            order["_already_resolved"] = True
            return order
        order["status"] = "approved" if approved else "rejected"
        data[order_id] = order
        _write_json(payments_file, data)
        if approved:
            plan_id = order["plan_id"]
            if plan_id in VIP_PLANS:
                plan = VIP_PLANS[plan_id]
                grant_vip_plan(int(order["user_id"]), plan_id, plan["days"], premium_file)
            elif plan_id in CLOUD_PLANS:
                plan = CLOUD_PLANS[plan_id]
                grant_cloud_plan(int(order["user_id"]), plan_id, plan["days"], cloud_file)
        return order


def _default_user_state() -> Dict[str, Any]:
    return {
        "lang": DEFAULT_LANG,
        "last_query": None,
        "last_offset": 0,
        "awaiting_txid": None,
        "awaiting_search": False,
        "admin_action": None,
        "search_messages": {},
    }


def load_user_states(file_path: str = USER_STATE_FILE) -> Dict[int, Dict[str, Any]]:
    """Diskteki user_state.json dosyasını yükleyip bellek içi sözlüğü yeniler."""
    raw = _read_json(file_path, {})
    loaded: Dict[int, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                uid = int(k)
            except (TypeError, ValueError):
                continue
            if isinstance(v, dict):
                merged = _default_user_state()
                merged.update(v)
                loaded[uid] = merged
    return loaded


def get_user_state(user_id: int, state_file: str = USER_STATE_FILE) -> Dict[str, Any]:
    """Kullanıcı durumunu önce bellekten, yoksa diskten (user_state.json) okur."""
    with _file_lock:
        if user_id in user_state:
            return user_state[user_id]
        raw = _read_json_ref(state_file, {})
        if isinstance(raw, dict) and str(user_id) in raw and isinstance(raw[str(user_id)], dict):
            merged = _default_user_state()
            merged.update(raw[str(user_id)])
            user_state[user_id] = merged
            return merged
        return _default_user_state()


def update_user_state(
    user_id: int, state_file: Optional[str] = USER_STATE_FILE, **kwargs: Any
) -> Dict[str, Any]:
    """Kullanıcı durumunu günceller ve yalnızca değişiklik varsa diske yazar."""
    with _file_lock:
        current = user_state.get(user_id)
        if current is None:
            current = get_user_state(user_id, state_file) if state_file else _default_user_state()
            user_state[user_id] = current
        changed = False
        for k, v in kwargs.items():
            if current.get(k) != v:
                current[k] = v
                changed = True
        if state_file and (changed or not os.path.exists(state_file)):
            raw_ref = _read_json_ref(state_file, {})
            raw = dict(raw_ref) if isinstance(raw_ref, dict) else {}
            raw[str(user_id)] = current
            _write_json(state_file, raw)
        return current


def record_search_message(
    user_id: int,
    message_id: int,
    query: str,
    offset: int,
    count: int,
    state_file: Optional[str] = USER_STATE_FILE,
) -> None:
    """Gönderilen arama sonucu dosyasının mesaj ID'si ile sorgu/offset bilgisini eşler."""
    with _file_lock:
        state = get_user_state(user_id, state_file) if state_file else user_state.setdefault(user_id, _default_user_state())
        search_msgs = dict(state.get("search_messages") or {})
        search_msgs[str(message_id)] = {
            "query": query,
            "offset": int(offset),
            "count": int(count),
        }
        if len(search_msgs) > 30:
            oldest_keys = list(search_msgs.keys())[:-30]
            for old_k in oldest_keys:
                search_msgs.pop(old_k, None)
        update_user_state(user_id, state_file=state_file, search_messages=search_msgs)


# ==============================================================================
# VERİTABANI ARAMA (MMAP - NORMAL 500 / VIP TÜM SONUÇLAR + TOPLAM SAYI)
# ==============================================================================


def search_database(
    file_path: str,
    query: str,
    limit: Optional[int] = RESULTS_PER_PAGE,
    offset: int = 0,
) -> Tuple[List[str], bool, int]:
    """
    8 MB C-seviyesi mmap blok taraması + LRU sorgu önbelleği ile 10x hızlı veritabanı araması.
    limit=None verildiğinde VIP kullanıcılar için offset sonrasındaki TÜM eşleşmeleri döndürür.
    Dönüş: (eşleşen_satırlar, daha_fazla_sonuç_var_mı, toplam_eşleşme_sayısı)
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Veritabanı dosyası bulunamadı: {file_path}")
    if limit is not None and limit <= 0:
        raise ValueError("limit değeri 0'dan büyük olmalıdır.")
    if offset < 0:
        raise ValueError("offset değeri negatif olamaz.")

    clean_query = (query or "").strip().lower()
    st = os.stat(file_path)
    if not clean_query or st.st_size == 0:
        return [], False, 0

    db_sig = (st.st_mtime_ns, st.st_size, st.st_ino)
    cache_key = (file_path, db_sig, clean_query)
    with _file_lock:
        cached_all = _search_cache.get(cache_key)
        if cached_all is not None:
            _search_cache.move_to_end(cache_key)
            total_cached = len(cached_all)
            sliced = cached_all[offset:] if limit is None else cached_all[offset : offset + limit]
            return list(sliced), total_cached > (offset + len(sliced)), total_cached

    results: List[str] = []
    collected_for_cache: List[str] = []
    cache_eligible = True
    max_cache_lines = 25000
    total_matches = 0

    if clean_query.isascii():
        q_bytes = clean_query.encode("ascii")
        chunk_size = 8 * 1024 * 1024
        with open(file_path, "rb") as f:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                pos = 0
                file_size = st.st_size
                while pos < file_size:
                    end = pos + chunk_size
                    if end >= file_size:
                        end = file_size
                    else:
                        nl = mm.find(b"\n", end)
                        end = (nl + 1) if nl != -1 else file_size
                    chunk = mm[pos:end]
                    pos = end
                    chunk_lower = chunk.lower()
                    if q_bytes not in chunk_lower:
                        continue
                    idx = 0
                    chunk_len = len(chunk)
                    while idx < chunk_len:
                        hit = chunk_lower.find(q_bytes, idx)
                        if hit == -1:
                            break
                        line_start = chunk.rfind(b"\n", 0, hit)
                        line_start = 0 if line_start == -1 else line_start + 1
                        line_end = chunk.find(b"\n", hit)
                        if line_end == -1:
                            line_end = chunk_len
                        raw_line = chunk[line_start:line_end].strip()
                        if raw_line:
                            decoded = raw_line.decode("utf-8", errors="ignore")
                            if cache_eligible:
                                if len(collected_for_cache) < max_cache_lines:
                                    collected_for_cache.append(decoded)
                                else:
                                    cache_eligible = False
                                    collected_for_cache.clear()
                            if total_matches >= offset and (limit is None or len(results) < limit):
                                results.append(decoded)
                            total_matches += 1
                        idx = line_end + 1
    else:
        with open(file_path, "rb") as f:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                for raw_line in iter(mm.readline, b""):
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue
                    if clean_query in line.lower():
                        if cache_eligible:
                            if len(collected_for_cache) < max_cache_lines:
                                collected_for_cache.append(line)
                            else:
                                cache_eligible = False
                                collected_for_cache.clear()
                        if total_matches >= offset and (limit is None or len(results) < limit):
                            results.append(line)
                        total_matches += 1

    if cache_eligible and total_matches > 0:
        with _file_lock:
            _search_cache[cache_key] = collected_for_cache
            _search_cache.move_to_end(cache_key)
            while len(_search_cache) > 16:
                _search_cache.popitem(last=False)

    has_more = total_matches > (offset + len(results))
    return results, has_more, total_matches


def validate_domain(domain: Optional[str]) -> Tuple[bool, Optional[str]]:
    if domain is None or not domain.strip():
        return False, "error_empty_query"
    cleaned = domain.strip().lower()
    if not DOMAIN_REGEX.match(cleaned):
        return False, "error_invalid_domain"
    return True, None


def split_message(text: str, max_length: int = MAX_MESSAGE_LENGTH) -> List[str]:
    if not text:
        return []
    if max_length <= 0:
        raise ValueError("max_length pozitif olmalıdır.")
    if len(text) <= max_length:
        return [text]

    chunks: List[str] = []
    current_chunk = ""

    for line in text.splitlines(keepends=True):
        if len(line) > max_length:
            if current_chunk:
                chunks.append(current_chunk.rstrip("\n"))
                current_chunk = ""
            for i in range(0, len(line), max_length):
                part = line[i : i + max_length].rstrip("\n")
                if part:
                    chunks.append(part)
            continue

        if len(current_chunk) + len(line) > max_length:
            if current_chunk:
                chunks.append(current_chunk.rstrip("\n"))
            current_chunk = line
        else:
            current_chunk += line

    if current_chunk:
        chunks.append(current_chunk.rstrip("\n"))

    return chunks


# ==============================================================================
# KANAL ÜYELİK VE KATILMA İSTEĞİ (JOIN REQUEST) KONTROLÜ
# ==============================================================================


def record_join_request(
    user_id: int, chat_id: int, file_path: str = JOIN_REQUESTS_FILE
) -> None:
    """Kullanıcının zorunlu kanala gönderdiği katılım isteğini veya üyeliğini kalıcı olarak kaydeder."""
    with _file_lock:
        data = _read_json(file_path, {})
        if not isinstance(data, dict):
            data = {}
        uid = str(user_id)
        cid = str(chat_id)
        raw_channels = data.get(uid)
        if isinstance(raw_channels, list):
            channels_list = [str(x).strip() for x in raw_channels if str(x).strip()]
        elif isinstance(raw_channels, dict):
            channels_list = [str(k).strip() for k in raw_channels.keys() if str(k).strip()]
        else:
            channels_list = []
        if cid not in channels_list:
            channels_list.append(cid)
        data[uid] = channels_list
        _write_json(file_path, data)


def has_join_request(
    user_id: int, chat_id: int, file_path: str = JOIN_REQUESTS_FILE
) -> bool:
    """Kullanıcının ilgili kanala daha önce katıldığını veya istek gönderdiğini O(1) önbellekten kontrol eder."""
    data = _read_json_ref(file_path, {})
    if not isinstance(data, dict):
        return False
    raw_channels = data.get(str(user_id))
    target_cid = str(chat_id).strip()
    if isinstance(raw_channels, list):
        return any(str(item).strip() == target_cid for item in raw_channels)
    if isinstance(raw_channels, dict):
        return any(str(k).strip() == target_cid for k in raw_channels.keys())
    return False


def check_channel_membership(
    bot_instance: Any,
    user_id: int,
    channel: Any = REQUIRED_CHANNEL,
    join_requests_file: str = JOIN_REQUESTS_FILE,
) -> Tuple[bool, Optional[str]]:
    channel_id = channel["id"] if isinstance(channel, dict) else channel
    try:
        if has_join_request(user_id, int(channel_id), join_requests_file):
            return True, None
    except (TypeError, ValueError):
        pass

    try:
        member = bot_instance.get_chat_member(channel_id, user_id)
        status = getattr(member, "status", None)
        is_confirmed = status in ("member", "administrator", "creator") or (
            status == "restricted" and getattr(member, "is_member", False)
        )
        if is_confirmed:
            try:
                record_join_request(user_id, int(channel_id), join_requests_file)
            except (TypeError, ValueError):
                pass
            return True, None
        return False, None
    except ApiTelegramException as exc:
        desc = str(getattr(exc, "description", exc)).lower()
        code = getattr(exc, "error_code", None)
        if "user not found" in desc or "participant_id_invalid" in desc:
            return False, None
        if "chat not found" in desc or "username not occupied" in desc:
            return False, "error_channel_not_found"
        if code == 403 or "administrator" in desc or "member list is inaccessible" in desc:
            return False, "error_bot_not_admin"
        return False, "error_channel_check"
    except Exception as exc:
        logger.error("Kanal kontrolü hatası: %s", exc)
        return False, "error_channel_check"


def check_all_channels_membership(
    bot_instance: Any,
    user_id: int,
    channels: Optional[List[Dict[str, Any]]] = None,
    join_requests_file: str = JOIN_REQUESTS_FILE,
) -> Tuple[bool, Optional[str], List[Dict[str, Any]]]:
    """
    Tüm zorunlu kanalları hızlıca kontrol eder.
    Önbellekte olmayan kanallar birden fazlaysa paralel kontrol yapılır.
    Dönüş: (tumu_tamam_mi, hata_anahtari, eksik_kanallar)
    """
    target_channels = channels if channels is not None else REQUIRED_CHANNELS
    uncached: List[Dict[str, Any]] = []
    for ch in target_channels:
        cid = ch["id"] if isinstance(ch, dict) else ch
        try:
            if has_join_request(user_id, int(cid), join_requests_file):
                continue
        except (TypeError, ValueError):
            pass
        uncached.append(ch)

    if not uncached:
        return True, None, []

    if len(uncached) == 1:
        ok, err_key = check_channel_membership(bot_instance, user_id, uncached[0], join_requests_file)
        if err_key:
            return False, err_key, []
        return ok, None, ([] if ok else [uncached[0]])

    missing: List[Dict[str, Any]] = []
    results = list(
        _bg_executor.map(
            lambda ch_item: (
                ch_item,
                check_channel_membership(bot_instance, user_id, ch_item, join_requests_file),
            ),
            uncached,
        )
    )
    for ch_item, (ok, err_key) in results:
        if err_key:
            return False, err_key, []
        if not ok:
            missing.append(ch_item)
    return len(missing) == 0, None, missing


# ==============================================================================
# RENKLİ INLINE KLAVYELER (STYLE: PRIMARY / SUCCESS / DANGER)
# ==============================================================================

COLOR_PALETTE = ("danger", "primary", "success")


def build_language_keyboard() -> types.InlineKeyboardMarkup:
    cache_key = ("lang",)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    lang_colors = {"tr": "danger", "en": "primary", "fr": "success", "ar": "primary", "it": "danger"}
    buttons = [
        make_colored_button(
            text=label,
            callback_data=f"lang_{code}",
            style=lang_colors.get(code, "primary"),
        )
        for code, label in SUPPORTED_LANGUAGES.items()
    ]
    markup.add(*buttons)
    _keyboard_cache[cache_key] = markup
    return markup


def build_channel_join_keyboard(
    lang: str, missing_channels: Optional[List[Dict[str, Any]]] = None
) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=1)
    channels = missing_channels if missing_channels else REQUIRED_CHANNELS
    channel_colors = ("primary", "danger", "primary")
    for idx, ch in enumerate(channels):
        label = ch.get("name") or f"Kanal {idx + 1}"
        invite_url = ch.get("invite_url") or f"https://t.me/c/{str(ch['id'])[4:]}"
        btn_text = get_message(lang, "join_channel_btn", label=label)
        markup.add(
            make_colored_button(
                text=btn_text,
                url=invite_url,
                style=channel_colors[idx % len(channel_colors)],
            )
        )
    markup.add(
        make_colored_button(
            text=get_message(lang, "check_membership_btn"),
            callback_data="check_sub",
            style="success",
        )
    )
    return markup


def build_main_menu_keyboard(lang: str, is_admin: bool = False) -> types.InlineKeyboardMarkup:
    """Ana menü için Search, VIP, Private Cloud, Referans, Dil ve (yalnızca adminlere özel) Admin Paneli butonları."""
    cache_key = ("main", lang, bool(is_admin))
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(get_message(lang, "search_domain_btn"), callback_data="menu_search", style="primary"),
        make_colored_button(get_message(lang, "vip_packages_btn"), callback_data="menu_vip", style="success"),
    )
    markup.add(
        make_colored_button(get_message(lang, "private_cloud_btn"), callback_data="menu_cloud", style="danger"),
        make_colored_button(get_message(lang, "change_lang_btn"), callback_data="menu_lang", style="primary"),
    )
    markup.add(
        make_colored_button(get_message(lang, "referral_btn"), callback_data="menu_referral", style="success"),
    )
    if is_admin:
        markup.add(make_colored_button(get_message(lang, "admin_btn"), callback_data="admin_stats", style="danger"))
    _keyboard_cache[cache_key] = markup
    return markup


def build_referral_keyboard(lang: str) -> types.InlineKeyboardMarkup:
    """Referans ekranı altında Search ve Ana Menü butonları."""
    cache_key = ("referral_menu", lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(get_message(lang, "new_search_btn"), callback_data="menu_search", style="success"),
        make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="primary"),
    )
    _keyboard_cache[cache_key] = markup
    return markup


def build_search_menu_keyboard(lang: str) -> types.InlineKeyboardMarkup:
    """Kullanıcıdan domain yazıp göndermesini beklerken yalnızca Ana Menü dönüş butonu gösterir."""
    cache_key = ("search_menu", lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="danger"))
    _keyboard_cache[cache_key] = markup
    return markup


def build_search_action_keyboard(
    lang: str,
    has_more: bool,
    domain: Optional[str] = None,
    next_offset: Optional[int] = None,
    is_vip: bool = False,
) -> types.InlineKeyboardMarkup:
    """Dosya sonucu altında renkli Daha Fazla, VIP Al, Search ve Ana Menü butonlarını oluşturur."""
    markup = types.InlineKeyboardMarkup(row_width=2)
    row1 = []
    if has_more:
        more_cb = "more_results"
        if domain and next_offset is not None:
            candidate = f"more_results|{int(next_offset)}|{domain.strip().lower()}"
            if len(candidate.encode("utf-8")) <= 64:
                more_cb = candidate
        row1.append(make_colored_button(get_message(lang, "more_results_btn"), callback_data=more_cb, style="primary"))
    if not is_vip:
        row1.append(make_colored_button(get_message(lang, "buy_vip_btn"), callback_data="menu_vip", style="success"))
    if row1:
        markup.add(*row1)
    markup.add(
        make_colored_button(get_message(lang, "new_search_btn"), callback_data="menu_search", style="primary"),
        make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="danger"),
    )
    return markup


def get_plan_name(plan_id: str, lang: str = DEFAULT_LANG) -> str:
    """Seçilen VIP veya Cloud paketinin adını kullanıcının diline göre döndürür."""
    plan = VIP_PLANS.get(plan_id) or CLOUD_PLANS.get(plan_id)
    if not plan:
        return plan_id
    names = plan.get("names")
    if isinstance(names, dict):
        eff_lang = lang if lang in MESSAGES else DEFAULT_LANG
        return str(names.get(eff_lang) or names.get(DEFAULT_LANG) or plan.get("name") or plan_id)
    return str(plan.get("name") or plan_id)


def build_vip_keyboard(lang: str) -> types.InlineKeyboardMarkup:
    """Yalnızca Bot İçi VIP paketlerini kullanıcının dilinde gösterir (Private Cloud ile karıştırılmaz)."""
    cache_key = ("vip", lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    plan_buttons = [
        make_colored_button(
            text=f"{get_plan_name(pid, lang)} ({info['price']})",
            callback_data=f"select_plan_{pid}",
            style=COLOR_PALETTE[idx % len(COLOR_PALETTE)],
        )
        for idx, (pid, info) in enumerate(VIP_PLANS.items())
    ]
    markup.add(*plan_buttons)
    markup.add(make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="danger"))
    _keyboard_cache[cache_key] = markup
    return markup


def build_cloud_keyboard(lang: str) -> types.InlineKeyboardMarkup:
    """Yalnızca Private ULP Cloud paketlerini kullanıcının dilinde gösterir (Bot içi VIP'den ayrıdır)."""
    cache_key = ("cloud", lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    plan_buttons = [
        make_colored_button(
            text=f"{get_plan_name(pid, lang)} ({info['price']})",
            callback_data=f"select_plan_{pid}",
            style=COLOR_PALETTE[idx % len(COLOR_PALETTE)],
        )
        for idx, (pid, info) in enumerate(CLOUD_PLANS.items())
    ]
    markup.add(*plan_buttons)
    markup.add(make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="primary"))
    _keyboard_cache[cache_key] = markup
    return markup


def format_vip_duration_label(days: Optional[int], lang: str) -> str:
    effective_lang = lang if lang in MESSAGES else DEFAULT_LANG
    if days is None or days <= 0:
        unlimited_map = {
            "tr": "Sınırsız",
            "en": "Unlimited",
            "fr": "Illimité",
            "ar": "غير محدود",
            "it": "Illimitato",
        }
        return unlimited_map.get(effective_lang, "Unlimited")
    day_suffix_map = {
        "tr": f"{days} Günlük",
        "en": f"{days} Days",
        "fr": f"{days} Jours",
        "ar": f"{days} يوم",
        "it": f"{days} Giorni",
    }
    return day_suffix_map.get(effective_lang, f"{days} Days")


def build_admin_keyboard(lang: str) -> types.InlineKeyboardMarkup:
    cache_key = ("admin_v5", lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(get_message(lang, "admin_top_searches_btn"), callback_data="admin_top_searches", style="primary"),
        make_colored_button(get_message(lang, "admin_stats_btn"), callback_data="admin_stats", style="success"),
    )
    markup.add(
        make_colored_button(get_message(lang, "admin_vip_list_btn"), callback_data="admin_vip_list", style="success"),
        make_colored_button(get_message(lang, "admin_give_vip_btn"), callback_data="admin_give_vip", style="primary"),
    )
    markup.add(make_colored_button(get_message(lang, "admin_notify_db_btn"), callback_data="admin_notify_db", style="primary"))
    markup.add(make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="danger"))
    _keyboard_cache[cache_key] = markup
    return markup


def build_db_update_keyboard(lang: str) -> types.InlineKeyboardMarkup:
    cache_key = ("db_update_kb", lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(get_message(lang, "new_search_btn"), callback_data="menu_search", style="success"),
        make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="primary"),
    )
    _keyboard_cache[cache_key] = markup
    return markup



def build_admin_back_keyboard(lang: str) -> types.InlineKeyboardMarkup:
    cache_key = ("admin_back", lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(make_colored_button(get_message(lang, "back_btn"), callback_data="admin_stats", style="danger"))
    _keyboard_cache[cache_key] = markup
    return markup


def build_admin_vip_list_keyboard(
    vip_users: List[Dict[str, Any]],
    lang: str,
    page: int = 0,
    per_page: int = 6,
) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=1)
    total = len(vip_users)
    total_pages = max(1, (total + per_page - 1) // per_page)
    safe_page = max(0, min(page, total_pages - 1))
    start = safe_page * per_page
    end = start + per_page
    for item in vip_users[start:end]:
        uid = item["user_id"]
        uname = f"@{item['username']}" if item.get("username") else f"ID {uid}"
        rem_text = format_vip_remaining(item.get("expires_at"), lang)
        icon = "♾️" if item.get("expires_at") is None else ("💎" if item.get("is_active") else "⌛")
        btn_style = "success" if item.get("is_active") else "danger"
        markup.add(
            make_colored_button(
                f"{icon} {uname} ({uid}) · {rem_text}",
                callback_data=f"admin_vip_mgr_{uid}",
                style=btn_style,
            )
        )
    if total_pages > 1:
        nav_btns = []
        if safe_page > 0:
            nav_btns.append(make_colored_button("⬅️", callback_data=f"admin_vip_list_{safe_page - 1}", style="primary"))
        if safe_page + 1 < total_pages:
            nav_btns.append(make_colored_button("➡️", callback_data=f"admin_vip_list_{safe_page + 1}", style="primary"))
        if nav_btns:
            markup.row(*nav_btns)
    markup.row(
        make_colored_button(get_message(lang, "admin_give_vip_btn"), callback_data="admin_give_vip", style="primary"),
        make_colored_button(get_message(lang, "back_btn"), callback_data="admin_stats", style="danger"),
    )
    return markup


def build_admin_vip_manage_keyboard(target_id: int, lang: str) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(get_message(lang, "admin_vip_add_7d_btn"), callback_data=f"admin_vip_ext_{target_id}__7", style="success"),
        make_colored_button(get_message(lang, "admin_vip_add_30d_btn"), callback_data=f"admin_vip_ext_{target_id}__30", style="success"),
    )
    markup.add(
        make_colored_button(get_message(lang, "admin_vip_set_7d_btn"), callback_data=f"admin_vip_set_{target_id}__7", style="primary"),
        make_colored_button(get_message(lang, "admin_vip_set_30d_btn"), callback_data=f"admin_vip_set_{target_id}__30", style="primary"),
    )
    markup.add(
        make_colored_button(get_message(lang, "admin_vip_set_unlimited_btn"), callback_data=f"admin_vip_set_{target_id}__0", style="primary"),
        make_colored_button(get_message(lang, "admin_vip_set_custom_btn"), callback_data=f"admin_vip_setcustom_{target_id}", style="primary"),
    )
    markup.add(
        make_colored_button(get_message(lang, "admin_vip_revoke_btn"), callback_data=f"admin_vip_rev_ask_{target_id}", style="danger"),
        make_colored_button(get_message(lang, "admin_vip_back_list_btn"), callback_data="admin_vip_list", style="danger"),
    )
    return markup


def build_admin_vip_revoke_confirm_keyboard(target_id: int, lang: str) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(get_message(lang, "admin_vip_revoke_confirm_btn"), callback_data=f"admin_vip_rev_do_{target_id}", style="danger"),
        make_colored_button(get_message(lang, "admin_vip_cancel_btn"), callback_data=f"admin_vip_mgr_{target_id}", style="primary"),
    )
    return markup


def build_admin_vip_duration_keyboard(target_id: int, lang: str) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(f"💎 {format_vip_duration_label(3, lang)}", callback_data=f"admin_vip_dur_{target_id}__3", style="primary"),
        make_colored_button(f"💎 {format_vip_duration_label(7, lang)}", callback_data=f"admin_vip_dur_{target_id}__7", style="success"),
        make_colored_button(f"💎 {format_vip_duration_label(30, lang)}", callback_data=f"admin_vip_dur_{target_id}__30", style="primary"),
        make_colored_button(f"💎 {format_vip_duration_label(None, lang)}", callback_data=f"admin_vip_dur_{target_id}__0", style="success"),
    )
    markup.add(
        make_colored_button(get_message(lang, "admin_custom_days_btn"), callback_data=f"admin_vip_custom_{target_id}", style="primary"),
        make_colored_button(get_message(lang, "back_btn"), callback_data="admin_stats", style="danger"),
    )
    return markup


def build_crypto_coin_keyboard(plan_id: str, lang: str) -> types.InlineKeyboardMarkup:
    """Seçilen paket için 5 kripto ödeme ağı butonunu oluşturur."""
    cache_key = ("coins", plan_id, lang)
    if cache_key in _keyboard_cache:
        return _keyboard_cache[cache_key]
    markup = types.InlineKeyboardMarkup(row_width=2)
    coin_colors = {"usdt_trc20": "success", "btc": "danger", "ltc": "primary", "eth": "primary", "bnb": "success"}
    buttons = [
        make_colored_button(
            text=info["name"],
            callback_data=f"pay_coin_{plan_id}__{ckey}",
            style=coin_colors.get(ckey, "primary"),
        )
        for ckey, info in CRYPTO_WALLETS.items()
    ]
    markup.add(*buttons)
    back_cb = "menu_cloud" if plan_id in CLOUD_PLANS else "menu_vip"
    markup.add(make_colored_button(get_message(lang, "back_btn"), callback_data=back_cb, style="danger"))
    _keyboard_cache[cache_key] = markup
    return markup


def build_txid_submit_keyboard(plan_id: str, coin_key: str, lang: str) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        make_colored_button(
            get_message(lang, "send_txid_btn"),
            callback_data=f"submit_txid_{plan_id}__{coin_key}",
            style="success",
        ),
        make_colored_button(get_message(lang, "back_btn"), callback_data=f"select_plan_{plan_id}", style="danger"),
    )
    return markup


def build_awaiting_proof_keyboard(plan_id: str, coin_key: str, lang: str) -> types.InlineKeyboardMarkup:
    """Kullanıcı ödeme kanıtı (fotoğraf/TXID) gönderirken gösterilen geri dönüş butonları."""
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button(get_message(lang, "back_btn"), callback_data=f"pay_coin_{plan_id}__{coin_key}", style="danger"),
        make_colored_button(get_message(lang, "main_menu_btn"), callback_data="menu_main", style="primary"),
    )
    return markup


def build_admin_payment_keyboard(order_id: str) -> types.InlineKeyboardMarkup:
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_colored_button("✅ Onayla", callback_data=f"approve_pay_{order_id}", style="success"),
        make_colored_button("❌ Reddet", callback_data=f"reject_pay_{order_id}", style="danger"),
    )
    return markup


# ==============================================================================
# TELEGRAM BOT NESNESİ VE İŞLEYİCİLER (HANDLERS)
# ==============================================================================

try:
    import requests
    from requests.adapters import HTTPAdapter

    _http_session = requests.Session()
    _http_adapter = HTTPAdapter(pool_connections=32, pool_maxsize=32)
    _http_session.mount("https://", _http_adapter)
    _http_session.mount("http://", _http_adapter)
    if hasattr(telebot, "apihelper"):
        telebot.apihelper.SESSION = _http_session
except Exception:
    pass

try:
    bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=16)
except TypeError:
    bot = telebot.TeleBot(BOT_TOKEN)


def build_result_filename(domain: str, line_count: int, mode: str = "normal") -> str:
    """Sonuç dosyası adını normal (url:log:pass) veya no-url (log:pass) biçiminde oluşturur."""
    safe_domain = re.sub(r'[\\/:*?"<>|]+', "_", (domain or "results").strip().lower())
    suffix = " no-url" if mode == "nourl" else ""
    return f"{safe_domain} {int(line_count)}{suffix} @{BOT_USERNAME}.txt"


def split_lines_for_telegram_doc(
    results: List[str], max_bytes: int = MAX_TELEGRAM_DOC_BYTES
) -> List[List[str]]:
    """Çok büyük VIP sonuçlarını Telegram'ın 50 MB dosya sınırını aşmayacak parçalara böler."""
    if not results:
        return []
    chunks: List[List[str]] = []
    current_chunk: List[str] = []
    current_bytes = 0
    for line in results:
        line_bytes = len((line + "\n").encode("utf-8"))
        if current_chunk and current_bytes + line_bytes > max_bytes:
            chunks.append(current_chunk)
            current_chunk = [line]
            current_bytes = line_bytes
        else:
            current_chunk.append(line)
            current_bytes += line_bytes
    if current_chunk:
        chunks.append(current_chunk)
    return chunks


def send_results_as_file(
    bot_instance: Any,
    chat_id: int,
    lang: str,
    domain: str,
    results: List[str],
    offset: int,
    has_more: bool,
    total_matches: int,
    is_vip: bool = False,
    state_user_id: Optional[int] = None,
    state_file: str = USER_STATE_FILE,
) -> None:
    """Sonuçları 2 türde (1: normal url:log:pass, 2: URL'siz log:pass) gönderir ve sadece dosyaları 2 dk sonra siler."""
    next_offset = int(offset) + len(results)
    markup = build_search_action_keyboard(
        lang,
        has_more,
        domain=domain,
        next_offset=next_offset,
        is_vip=is_vip,
    )
    header_lines = [RESULT_FILE_HEADER_LINE] * RESULT_FILE_HEADER_REPEAT
    header_bytes = len(("\n".join(header_lines) + "\n").encode("utf-8"))
    doc_chunks = split_lines_for_telegram_doc(
        results,
        max_bytes=max(1024, MAX_TELEGRAM_DOC_BYTES - header_bytes),
    )
    total_parts = len(doc_chunks)
    running_offset = int(offset)

    for idx, chunk_lines in enumerate(doc_chunks):
        variants = [
            ("normal", chunk_lines, "file_format_normal"),
            ("nourl", [strip_url_prefix(line) for line in chunk_lines], "file_format_nourl"),
        ]
        for v_idx, (mode, lines_out, format_key) in enumerate(variants):
            part_filename = build_result_filename(domain, len(lines_out), mode=mode)
            if total_parts > 1:
                part_filename = part_filename[:-4] + f" (Part {idx + 1}-{total_parts}).txt"
            content = ("\n".join(header_lines + lines_out) + "\n").encode("utf-8")
            doc_stream = io.BytesIO(content)
            doc_stream.name = part_filename

            caption_parts = [
                get_message(
                    lang,
                    "file_results_caption",
                    domain=domain,
                    count=len(lines_out),
                    total=total_matches,
                    offset=running_offset,
                ),
                get_message(lang, format_key),
            ]
            if not is_vip:
                caption_parts.append(get_message(lang, "vip_unlock_hint"))
            caption_parts.append(get_message(lang, "file_results_auto_delete_notice"))
            caption = format_bold_html("\n\n".join(caption_parts))

            is_last_sent = (idx == total_parts - 1) and (v_idx == len(variants) - 1)
            part_markup = markup if is_last_sent else None
            doc_kw: Dict[str, Any] = {"caption": caption, "reply_markup": part_markup, "parse_mode": "HTML"}
            try:
                sent_msg = bot_instance.send_document(
                    chat_id,
                    doc_stream,
                    visible_file_name=part_filename,
                    **doc_kw,
                )
            except TypeError:
                doc_stream.seek(0)
                sent_msg = bot_instance.send_document(
                    chat_id,
                    doc_stream,
                    **doc_kw,
                )

            sent_msg_id = getattr(sent_msg, "message_id", None)
            target_state_uid = state_user_id if state_user_id is not None else chat_id
            if isinstance(sent_msg_id, int):
                schedule_auto_delete(bot_instance, chat_id, sent_msg_id, 120)
                if is_last_sent:
                    record_search_message(
                        target_state_uid,
                        sent_msg_id,
                        domain,
                        offset,
                        len(results),
                        state_file=state_file,
                    )
        running_offset += len(chunk_lines)


def send_chunked_results(
    bot_instance: Any,
    chat_id: int,
    lang: str,
    domain: str,
    results: List[str],
    offset: int,
    has_more: bool,
    total_matches: int,
) -> None:
    """Geriye dönük uyumluluk sarmalayıcısı: sonuçları .txt dosyası olarak gönderir."""
    send_results_as_file(bot_instance, chat_id, lang, domain, results, offset, has_more, total_matches)


def schedule_auto_delete(bot_instance: Any, chat_id: int, message_id: int, delay: int = 120):
    def _del():
        if delay > 0:
            time.sleep(delay)
        try:
            bot_instance.delete_message(chat_id, message_id)
        except Exception:
            pass

    if isinstance(bot_instance, MagicMock) and delay > 1:
        recorded = bot_instance.__dict__.get("_scheduled_deletes")
        if not isinstance(recorded, list):
            recorded = []
            bot_instance._scheduled_deletes = recorded
        recorded.append((chat_id, message_id, delay))
        return
    threading.Thread(target=_del, daemon=True).start()


def edit_or_send(
    bot_instance: Any,
    chat_id: int,
    text: str,
    reply_markup: Any = None,
    message_id: Optional[int] = None,
    is_document: bool = False,
    is_media_caption: bool = False,
    parse_mode: Optional[str] = None,
) -> Any:
    """Buton tıklamalarında yeni mesaj atmak yerine mevcut metin mesajını veya medya açıklamasını kalın HTML ile düzenler."""
    already_html = parse_mode == "HTML"
    bold_text = format_bold_html(text, already_html=already_html)
    extra_kw: Dict[str, Any] = {"parse_mode": "HTML"}

    if message_id is not None and is_media_caption:
        try:
            bot_instance.edit_message_caption(
                caption=bold_text,
                chat_id=chat_id,
                message_id=message_id,
                reply_markup=reply_markup,
                **extra_kw,
            )
            return None
        except ApiTelegramException as exc:
            desc = str(getattr(exc, "description", exc)).lower()
            if "message is not modified" in desc:
                return None
            logger.debug("Medya açıklaması düzenlenemedi: %s", exc)
        except Exception as exc:
            logger.debug("edit_message_caption hatası: %s", exc)
    if message_id is not None and not is_document and not is_media_caption:
        try:
            bot_instance.edit_message_text(
                text=bold_text,
                chat_id=chat_id,
                message_id=message_id,
                reply_markup=reply_markup,
                **extra_kw,
            )
            return None
        except ApiTelegramException as exc:
            desc = str(getattr(exc, "description", exc)).lower()
            if "message is not modified" in desc:
                return None
            logger.debug("Mesaj düzenlenemedi, yeni mesaj gönderiliyor: %s", exc)
        except Exception as exc:
            logger.debug("edit_message_text hatası: %s", exc)
    return bot_instance.send_message(chat_id, bold_text, reply_markup=reply_markup, **extra_kw)


def prompt_after_language(
    bot_instance: Any,
    chat_id: int,
    user_id: int,
    lang: str,
    message_id: Optional[int] = None,
    is_document: bool = False,
    join_requests_file: str = JOIN_REQUESTS_FILE,
) -> None:
    is_member, err_key, missing = check_all_channels_membership(
        bot_instance, user_id, join_requests_file=join_requests_file
    )
    if err_key:
        edit_or_send(bot_instance, chat_id, get_message(lang, err_key), message_id=message_id, is_document=is_document)
        return
    if not is_member:
        edit_or_send(
            bot_instance,
            chat_id,
            get_message(lang, "must_join_channel"),
            reply_markup=build_channel_join_keyboard(lang, missing),
            message_id=message_id,
            is_document=is_document,
        )
        return
    edit_or_send(
        bot_instance,
        chat_id,
        get_message(lang, "main_menu_text"),
        reply_markup=build_main_menu_keyboard(lang, is_admin=user_id in ADMIN_IDS),
        message_id=message_id,
        is_document=is_document,
    )


@bot.chat_join_request_handler()
def handle_chat_join_request(
    join_request: Any,
    bot_instance: Any = None,
    join_requests_file: str = JOIN_REQUESTS_FILE,
    users_file: str = USERS_FILE,
) -> None:
    """Zorunlu kanallara gelen katılma isteklerini onaylamadan sadece kaydeder."""
    chat = getattr(join_request, "chat", None)
    from_user = getattr(join_request, "from_user", None)
    if not chat or not from_user:
        return
    chat_id = chat.id
    user_id = from_user.id
    username = getattr(from_user, "username", None)
    register_user(user_id, username, users_file)
    managed_ids = {int(ch["id"]) for ch in REQUIRED_CHANNELS}
    if int(chat_id) in managed_ids:
        record_join_request(user_id, int(chat_id), join_requests_file)
        logger.info("Katılım isteği kaydedildi (onaylanmadı): user=%s chat=%s", user_id, chat_id)


def handle_chat_member_update(
    chat_member_updated: Any,
    join_requests_file: str = JOIN_REQUESTS_FILE,
) -> None:
    """Kullanıcı zorunlu kanala doğrudan katıldığında katılımını kalıcı olarak kaydeder."""
    chat = getattr(chat_member_updated, "chat", None)
    new_member = getattr(chat_member_updated, "new_chat_member", None)
    target_user = getattr(new_member, "user", None) or getattr(chat_member_updated, "from_user", None)
    if not chat or not new_member or not target_user:
        return
    status = getattr(new_member, "status", None)
    is_confirmed = status in ("member", "administrator", "creator") or (
        status == "restricted" and getattr(new_member, "is_member", False)
    )
    if not is_confirmed:
        return
    managed_ids = {int(ch["id"]) for ch in REQUIRED_CHANNELS}
    try:
        if int(chat.id) in managed_ids:
            record_join_request(target_user.id, int(chat.id), join_requests_file)
            logger.info("Kanal üyeliği kalıcı kaydedildi: user=%s chat=%s", target_user.id, chat.id)
    except (TypeError, ValueError):
        pass


if hasattr(bot, "chat_member_handler"):
    bot.chat_member_handler()(handle_chat_member_update)


def apply_admin_vip_grant(
    bot_instance: Any,
    admin_chat_id: int,
    admin_lang: str,
    target_uid: int,
    days: Optional[int],
    langs_file: str = USER_LANGS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    users_file: str = USERS_FILE,
    state_file: str = USER_STATE_FILE,
    message_id: Optional[int] = None,
    is_document: bool = False,
) -> None:
    effective_days = None if days is None or days <= 0 else int(days)
    plan_id = "vip_unlimited" if effective_days is None else f"vip_{effective_days}d"
    register_user(target_uid, None, users_file)
    grant_vip_plan(target_uid, plan_id, effective_days, premium_file)

    duration_for_admin = format_vip_duration_label(effective_days, admin_lang)
    target_lang = get_user_lang(target_uid, langs_file, state_file) or DEFAULT_LANG
    duration_for_user = format_vip_duration_label(effective_days, target_lang)

    try:
        send_bold_message(
            bot_instance,
            target_uid,
            get_message(target_lang, "user_vip_granted_notify", duration_label=duration_for_user),
        )
    except Exception as exc:
        logger.debug("Hedef kullanıcıya VIP bildirimi gönderilemedi (%s): %s", target_uid, exc)

    edit_or_send(
        bot_instance,
        admin_chat_id,
        get_message(admin_lang, "admin_vip_granted", target_id=target_uid, duration_label=duration_for_admin),
        reply_markup=build_admin_keyboard(admin_lang),
        message_id=message_id,
        is_document=is_document,
    )


def render_admin_vip_list_screen(
    bot_instance: Any,
    admin_chat_id: int,
    admin_lang: str,
    page: int = 0,
    users_file: str = USERS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    message_id: Optional[int] = None,
    is_document: bool = False,
    notice_prefix: str = "",
) -> None:
    vip_users = list_vip_users(users_file=users_file, premium_file=premium_file)
    if not vip_users:
        body = get_message(admin_lang, "admin_vip_list_empty")
    else:
        total_pages = max(1, (len(vip_users) + 5) // 6)
        safe_page = max(0, min(page, total_pages - 1))
        body = get_message(
            admin_lang,
            "admin_vip_list_title",
            count=len(vip_users),
            page=safe_page + 1,
            total_pages=total_pages,
        )
    text = f"{notice_prefix}\n\n{body}" if notice_prefix else body
    edit_or_send(
        bot_instance,
        admin_chat_id,
        text,
        reply_markup=build_admin_vip_list_keyboard(vip_users, admin_lang, page=page),
        message_id=message_id,
        is_document=is_document,
    )


def render_admin_vip_manage_screen(
    bot_instance: Any,
    admin_chat_id: int,
    admin_lang: str,
    target_uid: int,
    users_file: str = USERS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    message_id: Optional[int] = None,
    is_document: bool = False,
    notice_prefix: str = "",
) -> None:
    vip_users = list_vip_users(users_file=users_file, premium_file=premium_file)
    entry = next((item for item in vip_users if item["user_id"] == target_uid), None)
    if not entry:
        render_admin_vip_list_screen(
            bot_instance,
            admin_chat_id,
            admin_lang,
            users_file=users_file,
            premium_file=premium_file,
            message_id=message_id,
            is_document=is_document,
            notice_prefix=get_message(admin_lang, "admin_vip_not_found"),
        )
        return
    user_display = f"@{entry['username']}" if entry.get("username") else f"ID {target_uid}"
    remaining = format_vip_remaining(entry.get("expires_at"), admin_lang)
    exp = entry.get("expires_at")
    if exp is None:
        expires_date = format_vip_duration_label(None, admin_lang)
    else:
        try:
            expires_date = time.strftime("%d.%m.%Y %H:%M", time.localtime(float(exp)))
        except (TypeError, ValueError, OSError):
            expires_date = str(exp)
    body = get_message(
        admin_lang,
        "admin_vip_manage_title",
        user_display=user_display,
        target_id=target_uid,
        plan=entry.get("plan") or "vip",
        remaining=remaining,
        expires_date=expires_date,
    )
    text = f"{notice_prefix}\n\n{body}" if notice_prefix else body
    edit_or_send(
        bot_instance,
        admin_chat_id,
        text,
        reply_markup=build_admin_vip_manage_keyboard(target_uid, admin_lang),
        message_id=message_id,
        is_document=is_document,
    )


def render_referral_screen(
    bot_instance: Any,
    chat_id: int,
    user_id: int,
    lang: str,
    referrals_file: str = REFERRALS_FILE,
    message_id: Optional[int] = None,
    is_document: bool = False,
) -> None:
    """Kullanıcıya referans ilerlemesini ve kopyalanabilir davet linkini gösterir (3 gün süresi gizli tutulur)."""
    status = get_referral_status(user_id, referrals_file=referrals_file)
    ref_link = build_referral_link(user_id, bot_instance)
    raw_msg = get_message(
        lang,
        "referral_menu_text",
        progress=status["progress"],
        target=status["target"],
        total_refs=status["total_refs"],
        ref_link=f"__REF_OPEN__{ref_link}__REF_CLOSE__",
    )
    html_msg = (
        html.escape(raw_msg)
        .replace("__REF_OPEN__", "<code>")
        .replace("__REF_CLOSE__", "</code>")
    )
    edit_or_send(
        bot_instance,
        chat_id,
        html_msg,
        reply_markup=build_referral_keyboard(lang),
        message_id=message_id,
        is_document=is_document,
        parse_mode="HTML",
    )


@bot.message_handler(commands=["start"])
def handle_start(
    message: types.Message,
    bot_instance: Any = None,
    users_file: str = USERS_FILE,
    langs_file: str = USER_LANGS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    state_file: str = USER_STATE_FILE,
    referrals_file: str = REFERRALS_FILE,
) -> None:
    active_bot = bot_instance or bot
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    chat_id = message.chat.id
    username = getattr(message.from_user, "username", None)
    inviter_id = parse_referral_start_arg(getattr(message, "text", None))
    is_new_user = register_user(user_id, username, users_file)
    update_user_state(user_id, state_file=state_file, awaiting_txid=None, awaiting_search=False, admin_action=None)

    if inviter_id is not None and is_new_user:
        process_referral_join(
            active_bot,
            inviter_id=inviter_id,
            invited_user_id=user_id,
            invited_username=username,
            is_new_user=True,
            referrals_file=referrals_file,
            premium_file=premium_file,
            users_file=users_file,
            langs_file=langs_file,
            state_file=state_file,
        )

    lang = get_user_lang(user_id, langs_file, state_file)
    if not lang:
        send_bold_message(
            active_bot,
            chat_id,
            get_message(DEFAULT_LANG, "select_language"),
            reply_markup=build_language_keyboard(),
        )
        return

    prompt_after_language(active_bot, chat_id, user_id, lang)


@bot.message_handler(commands=["ref", "referans", "referral"])
def handle_ref_cmd(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    chat_id = message.chat.id
    register_user(user_id, getattr(message.from_user, "username", None))
    update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action=None)
    lang = get_user_lang(user_id)
    if not lang:
        send_bold_message(
            bot,
            chat_id,
            get_message(DEFAULT_LANG, "select_language"),
            reply_markup=build_language_keyboard(),
        )
        return
    is_member, err_key, missing = check_all_channels_membership(bot, user_id)
    if err_key:
        send_bold_message(bot, chat_id, get_message(lang, err_key))
        return
    if not is_member:
        send_bold_message(
            bot,
            chat_id,
            get_message(lang, "must_join_channel"),
            reply_markup=build_channel_join_keyboard(lang, missing),
        )
        return
    render_referral_screen(bot, chat_id, user_id, lang)


@bot.message_handler(commands=["menu", "help"])
def handle_menu_cmd(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    chat_id = message.chat.id
    register_user(user_id, getattr(message.from_user, "username", None))
    update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action=None)
    lang = get_user_lang(user_id)
    if not lang:
        send_bold_message(
            bot,
            chat_id,
            get_message(DEFAULT_LANG, "select_language"),
            reply_markup=build_language_keyboard(),
        )
        return
    prompt_after_language(bot, chat_id, user_id, lang)


@bot.message_handler(commands=["lang"])
def handle_lang(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    register_user(user_id, getattr(message.from_user, "username", None))
    update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action=None)
    current_lang = get_user_lang(user_id) or DEFAULT_LANG
    send_bold_message(
        bot,
        message.chat.id,
        get_message(current_lang, "select_language"),
        reply_markup=build_language_keyboard(),
    )


@bot.message_handler(commands=["vip"])
def handle_vip_cmd(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    register_user(user_id, getattr(message.from_user, "username", None))
    update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action=None)
    lang = get_user_lang(user_id) or DEFAULT_LANG
    send_bold_message(
        bot,
        message.chat.id,
        get_message(lang, "vip_menu_text"),
        reply_markup=build_vip_keyboard(lang),
    )


@bot.message_handler(commands=["cloud"])
def handle_cloud_cmd(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    register_user(user_id, getattr(message.from_user, "username", None))
    update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action=None)
    lang = get_user_lang(user_id) or DEFAULT_LANG
    send_bold_message(
        bot,
        message.chat.id,
        get_message(lang, "cloud_menu_text"),
        reply_markup=build_cloud_keyboard(lang),
    )


@bot.message_handler(commands=["admin"])
def handle_admin(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    lang = get_user_lang(user_id) or DEFAULT_LANG
    if user_id not in ADMIN_IDS:
        send_bold_message(bot, message.chat.id, get_message(lang, "admin_unauthorized"))
        return
    update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action=None)
    stats = get_admin_stats()
    send_bold_message(
        bot,
        message.chat.id,
        get_message(lang, "admin_menu_text", **stats),
        reply_markup=build_admin_keyboard(lang),
    )


@bot.message_handler(commands=["notifydb"])
def handle_notifydb_cmd(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    lang = get_user_lang(user_id) or DEFAULT_LANG
    if user_id not in ADMIN_IDS:
        send_bold_message(bot, message.chat.id, get_message(lang, "admin_unauthorized"))
        return
    res = check_and_notify_db_update(bot, async_broadcast=False, force_notify=True)
    send_bold_message(
        bot,
        message.chat.id,
        get_message(
            lang,
            "admin_db_notified",
            sent=res.get("sent", 0),
            total_users=res.get("total_users", 0),
            db_lines=res.get("db_lines", 0),
        ),
        reply_markup=build_admin_keyboard(lang),
    )


@bot.message_handler(commands=["viplist", "vipusers"])
def handle_viplist_cmd(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    lang = get_user_lang(user_id) or DEFAULT_LANG
    if user_id not in ADMIN_IDS:
        send_bold_message(bot, message.chat.id, get_message(lang, "admin_unauthorized"))
        return
    update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action=None)
    render_admin_vip_list_screen(bot, message.chat.id, lang)


@bot.message_handler(commands=["givevip"])
def handle_givevip_cmd(message: types.Message) -> None:
    if not getattr(message, "from_user", None):
        return
    user_id = message.from_user.id
    lang = get_user_lang(user_id) or DEFAULT_LANG
    if user_id not in ADMIN_IDS:
        send_bold_message(bot, message.chat.id, get_message(lang, "admin_unauthorized"))
        return
    parts = (getattr(message, "text", None) or "").strip().split()
    if len(parts) < 2:
        update_user_state(user_id, awaiting_txid=None, awaiting_search=False, admin_action={"step": "awaiting_vip_user_id"})
        send_bold_message(
            bot,
            message.chat.id,
            get_message(lang, "admin_ask_vip_user"),
            reply_markup=build_admin_back_keyboard(lang),
        )
        return
    raw_uid = parts[1].strip()
    if not re.fullmatch(r"\d{3,20}", raw_uid):
        send_bold_message(bot, message.chat.id, get_message(lang, "admin_invalid_user_id"))
        return
    target_uid = int(raw_uid)
    if len(parts) == 2:
        update_user_state(user_id, admin_action=None)
        send_bold_message(
            bot,
            message.chat.id,
            get_message(lang, "admin_choose_vip_duration", target_id=target_uid),
            reply_markup=build_admin_vip_duration_keyboard(target_uid, lang),
        )
        return
    raw_days = parts[2].strip()
    if not re.fullmatch(r"\d{1,5}", raw_days) or int(raw_days) > 36500:
        send_bold_message(bot, message.chat.id, get_message(lang, "admin_invalid_days"))
        return
    days_val = int(raw_days)
    apply_admin_vip_grant(bot, message.chat.id, lang, target_uid, None if days_val == 0 else days_val)


def fast_answer_callback(
    bot_instance: Any,
    call_id: str,
    text: Optional[str] = None,
    show_alert: bool = False,
    async_send: bool = False,
) -> None:
    """Buton yükleme animasyonunu bekletmeden sonlandırır; async_send=True ile UI düzenlemesiyle paralel çalışır."""
    def _send() -> None:
        try:
            if text is not None:
                bot_instance.answer_callback_query(call_id, text, show_alert=show_alert)
            else:
                bot_instance.answer_callback_query(call_id)
        except Exception:
            pass

    if async_send and not isinstance(bot_instance, MagicMock):
        _bg_executor.submit(_send)
    else:
        _send()


@bot.callback_query_handler(func=lambda call: True)
def handle_callback(
    call: types.CallbackQuery,
    bot_instance: Any = None,
    db_file: str = DATABASE_FILE,
    langs_file: str = USER_LANGS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    cloud_file: str = CLOUD_USERS_FILE,
    state_file: str = USER_STATE_FILE,
    users_file: str = USERS_FILE,
    payments_file: str = PAYMENTS_FILE,
    join_requests_file: str = JOIN_REQUESTS_FILE,
    stats_file: str = SEARCH_STATS_FILE,
    meta_file: Optional[str] = None,
) -> None:
    active_bot = bot_instance or bot
    if not getattr(call, "from_user", None) or not getattr(call, "message", None):
        return
    user_id = call.from_user.id
    username = getattr(call.from_user, "username", None)
    register_user(user_id, username, users_file)

    chat_id = call.message.chat.id
    msg_id = getattr(call.message, "message_id", None)
    content_type = getattr(call.message, "content_type", None)
    is_doc_msg = content_type == "document" or bool(getattr(call.message, "document", None))
    is_media_msg = content_type in ("photo", "document") or bool(
        getattr(call.message, "photo", None) or getattr(call.message, "document", None)
    )
    data = call.data or ""
    lang = get_user_lang(user_id, langs_file, state_file) or DEFAULT_LANG

    try:
        if data.startswith("lang_"):
            selected_lang = data.split("lang_", 1)[1]
            if selected_lang not in SUPPORTED_LANGUAGES:
                selected_lang = DEFAULT_LANG
            fast_answer_callback(active_bot, call.id, get_message(selected_lang, "language_updated"), async_send=True)
            save_user_lang(user_id, selected_lang, langs_file, state_file)
            update_user_state(user_id, state_file=state_file, lang=selected_lang, awaiting_search=False, awaiting_txid=None, admin_action=None)
            prompt_after_language(
                active_bot,
                chat_id,
                user_id,
                selected_lang,
                message_id=msg_id,
                is_document=is_doc_msg,
                join_requests_file=join_requests_file,
            )
            return

        if data == "check_sub":
            is_member, err_key, missing = check_all_channels_membership(
                active_bot, user_id, join_requests_file=join_requests_file
            )
            if err_key:
                fast_answer_callback(active_bot, call.id, async_send=True)
                edit_or_send(active_bot, chat_id, get_message(lang, err_key), message_id=msg_id, is_document=is_doc_msg)
                return
            if not is_member:
                fast_answer_callback(active_bot, call.id, get_message(lang, "not_joined_yet"), show_alert=True)
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "must_join_channel"),
                    reply_markup=build_channel_join_keyboard(lang, missing),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
                return
            fast_answer_callback(active_bot, call.id, async_send=True)
            edit_or_send(
                active_bot,
                chat_id,
                get_message(lang, "main_menu_text"),
                reply_markup=build_main_menu_keyboard(lang, is_admin=user_id in ADMIN_IDS),
                message_id=msg_id,
                is_document=is_doc_msg,
            )
            return

        if data == "menu_main":
            fast_answer_callback(active_bot, call.id, async_send=True)
            update_user_state(user_id, state_file=state_file, awaiting_search=False, awaiting_txid=None, admin_action=None)
            edit_or_send(
                active_bot,
                chat_id,
                get_message(lang, "main_menu_text"),
                reply_markup=build_main_menu_keyboard(lang, is_admin=user_id in ADMIN_IDS),
                message_id=msg_id,
                is_document=is_doc_msg,
            )
            return

        if data == "menu_lang":
            fast_answer_callback(active_bot, call.id, async_send=True)
            update_user_state(user_id, state_file=state_file, awaiting_search=False, awaiting_txid=None, admin_action=None)
            edit_or_send(
                active_bot,
                chat_id,
                get_message(lang, "select_language"),
                reply_markup=build_language_keyboard(),
                message_id=msg_id,
                is_document=is_doc_msg,
            )
            return

        if data == "menu_search":
            fast_answer_callback(active_bot, call.id, async_send=True)
            is_member, err_key, missing = check_all_channels_membership(
                active_bot, user_id, join_requests_file=join_requests_file
            )
            if err_key:
                edit_or_send(active_bot, chat_id, get_message(lang, err_key), message_id=msg_id, is_document=is_doc_msg)
                return
            if not is_member:
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "must_join_channel"),
                    reply_markup=build_channel_join_keyboard(lang, missing),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
                return
            update_user_state(user_id, state_file=state_file, awaiting_search=True, awaiting_txid=None, admin_action=None)
            edit_or_send(
                active_bot,
                chat_id,
                get_message(lang, "search_menu_text"),
                reply_markup=build_search_menu_keyboard(lang),
                message_id=msg_id,
                is_document=is_doc_msg,
            )
            return

        if data == "more_results" or data.startswith("more_results|"):
            fast_answer_callback(active_bot, call.id, async_send=True)
            if not is_premium_user(user_id, premium_file):
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "premium_required"),
                    reply_markup=build_vip_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
                return

            query: Optional[str] = None
            next_offset: Optional[int] = None

            if data.startswith("more_results|"):
                parts = data.split("|", 2)
                if len(parts) == 3:
                    try:
                        next_offset = max(0, int(parts[1]))
                        query = parts[2].strip().lower()
                    except ValueError:
                        query = None
                        next_offset = None

            state = get_user_state(user_id, state_file)
            if not query and msg_id is not None:
                msg_meta = (state.get("search_messages") or {}).get(str(msg_id))
                if isinstance(msg_meta, dict) and msg_meta.get("query"):
                    query = str(msg_meta["query"])
                    next_offset = int(msg_meta.get("offset", 0)) + int(msg_meta.get("count", RESULTS_PER_PAGE))

            if not query and state.get("last_query"):
                query = str(state["last_query"])
                next_offset = int(state.get("last_offset", 0)) + RESULTS_PER_PAGE

            if not query or next_offset is None:
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "error_no_active_query"),
                    reply_markup=build_search_menu_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
                return

            try:
                results, has_more, total_matches = search_database(
                    db_file, query, limit=None, offset=next_offset
                )
            except FileNotFoundError:
                edit_or_send(active_bot, chat_id, get_message(lang, "error_db_not_found"), message_id=msg_id, is_document=is_doc_msg)
                return

            if not results:
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "no_more_results"),
                    reply_markup=build_search_menu_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
                return

            update_user_state(user_id, state_file=state_file, last_query=query, last_offset=next_offset)
            send_results_as_file(
                active_bot,
                chat_id,
                lang,
                query,
                results,
                next_offset,
                has_more,
                total_matches,
                is_vip=True,
                state_user_id=user_id,
                state_file=state_file,
            )
            return

        if data == "menu_vip":
            fast_answer_callback(active_bot, call.id, async_send=True)
            update_user_state(user_id, state_file=state_file, awaiting_search=False, awaiting_txid=None, admin_action=None)
            edit_or_send(
                active_bot,
                chat_id,
                get_message(lang, "vip_menu_text"),
                reply_markup=build_vip_keyboard(lang),
                message_id=msg_id,
                is_document=is_doc_msg,
            )
            return

        if data == "menu_cloud":
            fast_answer_callback(active_bot, call.id, async_send=True)
            update_user_state(user_id, state_file=state_file, awaiting_search=False, awaiting_txid=None, admin_action=None)
            edit_or_send(
                active_bot,
                chat_id,
                get_message(lang, "cloud_menu_text"),
                reply_markup=build_cloud_keyboard(lang),
                message_id=msg_id,
                is_document=is_doc_msg,
            )
            return

        if data == "menu_referral":
            fast_answer_callback(active_bot, call.id, async_send=True)
            update_user_state(user_id, state_file=state_file, awaiting_search=False, awaiting_txid=None, admin_action=None)
            render_referral_screen(
                active_bot,
                chat_id,
                user_id,
                lang,
                message_id=msg_id,
                is_document=is_doc_msg,
            )
            return

        if data.startswith("select_plan_"):
            fast_answer_callback(active_bot, call.id, async_send=True)
            pid = data.split("select_plan_", 1)[1]
            plan = VIP_PLANS.get(pid) or CLOUD_PLANS.get(pid)
            if plan:
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(
                        lang,
                        "plan_selected_info",
                        plan_name=get_plan_name(pid, lang),
                        price=plan["price"],
                    ),
                    reply_markup=build_crypto_coin_keyboard(pid, lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            return

        if data.startswith("pay_coin_"):
            fast_answer_callback(active_bot, call.id, async_send=True)
            raw_pair = data.split("pay_coin_", 1)[1]
            if "__" in raw_pair:
                pid, ckey = raw_pair.split("__", 1)
                plan = VIP_PLANS.get(pid) or CLOUD_PLANS.get(pid)
                wallet = CRYPTO_WALLETS.get(ckey)
                if plan and wallet:
                    raw_msg = get_message(
                        lang,
                        "crypto_address_prompt",
                        plan_name=get_plan_name(pid, lang),
                        price=str(plan["price"]),
                        coin_name=wallet["name"],
                        address=f"__ADDR_OPEN__{wallet['address']}__ADDR_CLOSE__",
                    )
                    html_msg = (
                        html.escape(raw_msg)
                        .replace("__ADDR_OPEN__", "<code>")
                        .replace("__ADDR_CLOSE__", "</code>")
                    )
                    edit_or_send(
                        active_bot,
                        chat_id,
                        html_msg,
                        reply_markup=build_txid_submit_keyboard(pid, ckey, lang),
                        message_id=msg_id,
                        is_document=is_doc_msg,
                        parse_mode="HTML",
                    )
            return

        if data.startswith("submit_txid_"):
            fast_answer_callback(active_bot, call.id, async_send=True)
            raw_pair = data.split("submit_txid_", 1)[1]
            if "__" in raw_pair:
                pid, ckey = raw_pair.split("__", 1)
                update_user_state(
                    user_id,
                    state_file=state_file,
                    awaiting_txid={"plan_id": pid, "coin": ckey},
                    awaiting_search=False,
                )
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "ask_txid_input"),
                    reply_markup=build_awaiting_proof_keyboard(pid, ckey, lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            return

        if data.startswith("approve_pay_") or data.startswith("reject_pay_"):
            if user_id not in ADMIN_IDS:
                fast_answer_callback(active_bot, call.id)
                edit_or_send(active_bot, chat_id, get_message(lang, "admin_unauthorized"), message_id=msg_id, is_document=is_doc_msg)
                return
            approved = data.startswith("approve_pay_")
            order_id = data.split("_", 2)[2]
            order = resolve_payment_order(
                order_id,
                approved,
                payments_file=payments_file,
                premium_file=premium_file,
                cloud_file=cloud_file,
            )
            if not order:
                fast_answer_callback(active_bot, call.id)
                return
            if order.get("_already_resolved"):
                fast_answer_callback(active_bot, call.id, "Bu sipariş zaten işlenmiş.", show_alert=True)
                return
            fast_answer_callback(active_bot, call.id)
            target_uid = int(order["user_id"])
            target_lang = get_user_lang(target_uid, langs_file, state_file) or DEFAULT_LANG
            plan = VIP_PLANS.get(order["plan_id"]) or CLOUD_PLANS.get(order["plan_id"])
            if approved and plan:
                send_bold_message(
                    active_bot,
                    target_uid,
                    get_message(target_lang, "payment_approved_user", plan_name=get_plan_name(order["plan_id"], target_lang)),
                )
            elif not approved:
                send_bold_message(
                    active_bot,
                    target_uid,
                    get_message(target_lang, "payment_rejected_user", order_id=order_id),
                )
            status_badge = "✅ ONAYLANDI" if approved else "❌ REDDEDİLDİ"
            edit_or_send(
                active_bot,
                chat_id,
                f"Sipariş #{order_id} ({get_plan_name(order['plan_id'], lang)}) -> {status_badge}",
                message_id=msg_id,
                is_document=is_doc_msg,
                is_media_caption=is_media_msg,
            )
            return

        if data.startswith("admin_"):
            fast_answer_callback(active_bot, call.id, async_send=True)
            if user_id not in ADMIN_IDS:
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_unauthorized"),
                    reply_markup=build_main_menu_keyboard(lang, is_admin=False),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
                return
            if data == "admin_stats":
                update_user_state(user_id, state_file=state_file, admin_action=None)
                stats = get_admin_stats(
                    users_file=users_file,
                    premium_file=premium_file,
                    stats_file=stats_file,
                    db_file=db_file,
                    cloud_file=cloud_file,
                )
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_menu_text", **stats),
                    reply_markup=build_admin_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data == "admin_top_searches":
                update_user_state(user_id, state_file=state_file, admin_action=None)
                stats = get_admin_stats(
                    users_file=users_file,
                    premium_file=premium_file,
                    stats_file=stats_file,
                    db_file=db_file,
                    cloud_file=cloud_file,
                )
                lines = [f"{i}. {dom} — {cnt}" for i, (dom, cnt) in enumerate(stats["top_searches"], 1)]
                body = "\n".join(lines) if lines else get_message(lang, "admin_no_data")
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_top_searches_title") + body,
                    reply_markup=build_admin_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data == "admin_give_vip":
                update_user_state(
                    user_id,
                    state_file=state_file,
                    awaiting_search=False,
                    awaiting_txid=None,
                    admin_action={"step": "awaiting_vip_user_id"},
                )
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_ask_vip_user"),
                    reply_markup=build_admin_back_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data.startswith("admin_vip_dur_"):
                raw_pair = data.split("admin_vip_dur_", 1)[1]
                if "__" in raw_pair:
                    raw_uid, raw_days = raw_pair.split("__", 1)
                    try:
                        target_uid = int(raw_uid)
                        days_val = int(raw_days)
                    except ValueError:
                        return
                    update_user_state(user_id, state_file=state_file, admin_action=None)
                    apply_admin_vip_grant(
                        active_bot,
                        chat_id,
                        lang,
                        target_uid,
                        None if days_val <= 0 else days_val,
                        langs_file=langs_file,
                        premium_file=premium_file,
                        users_file=users_file,
                        state_file=state_file,
                        message_id=msg_id,
                        is_document=is_doc_msg,
                    )
            elif data.startswith("admin_vip_custom_"):
                raw_uid = data.split("admin_vip_custom_", 1)[1]
                try:
                    target_uid = int(raw_uid)
                except ValueError:
                    return
                update_user_state(
                    user_id,
                    state_file=state_file,
                    awaiting_search=False,
                    awaiting_txid=None,
                    admin_action={"step": "awaiting_vip_days", "target_user_id": target_uid},
                )
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_ask_custom_days", target_id=target_uid),
                    reply_markup=build_admin_back_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data == "admin_vip_list" or data.startswith("admin_vip_list_"):
                page = 0
                if data.startswith("admin_vip_list_"):
                    try:
                        page = int(data.split("admin_vip_list_", 1)[1])
                    except ValueError:
                        page = 0
                update_user_state(user_id, state_file=state_file, admin_action=None)
                render_admin_vip_list_screen(
                    active_bot,
                    chat_id,
                    lang,
                    page=page,
                    users_file=users_file,
                    premium_file=premium_file,
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data.startswith("admin_vip_mgr_"):
                try:
                    target_uid = int(data.split("admin_vip_mgr_", 1)[1])
                except ValueError:
                    return
                update_user_state(user_id, state_file=state_file, admin_action=None)
                render_admin_vip_manage_screen(
                    active_bot,
                    chat_id,
                    lang,
                    target_uid,
                    users_file=users_file,
                    premium_file=premium_file,
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data.startswith("admin_vip_ext_"):
                raw_pair = data.split("admin_vip_ext_", 1)[1]
                if "__" in raw_pair:
                    raw_uid, raw_days = raw_pair.split("__", 1)
                    try:
                        target_uid = int(raw_uid)
                        add_days = int(raw_days)
                    except ValueError:
                        return
                    update_user_state(user_id, state_file=state_file, admin_action=None)
                    new_days = extend_vip_duration(target_uid, add_days, premium_file)
                    dur_label = format_vip_duration_label(new_days, lang)
                    target_lang = get_user_lang(target_uid, langs_file, state_file) or DEFAULT_LANG
                    try:
                        send_bold_message(
                            active_bot,
                            target_uid,
                            get_message(target_lang, "user_vip_granted_notify", duration_label=format_vip_duration_label(new_days, target_lang)),
                        )
                    except Exception:
                        pass
                    render_admin_vip_manage_screen(
                        active_bot,
                        chat_id,
                        lang,
                        target_uid,
                        users_file=users_file,
                        premium_file=premium_file,
                        message_id=msg_id,
                        is_document=is_doc_msg,
                        notice_prefix=get_message(lang, "admin_vip_updated", target_id=target_uid, duration_label=dur_label),
                    )
            elif data.startswith("admin_vip_set_"):
                raw_pair = data.split("admin_vip_set_", 1)[1]
                if "__" in raw_pair:
                    raw_uid, raw_days = raw_pair.split("__", 1)
                    try:
                        target_uid = int(raw_uid)
                        days_val = int(raw_days)
                    except ValueError:
                        return
                    eff_days = None if days_val <= 0 else days_val
                    update_user_state(user_id, state_file=state_file, admin_action=None)
                    set_vip_duration(target_uid, eff_days, premium_file)
                    dur_label = format_vip_duration_label(eff_days, lang)
                    target_lang = get_user_lang(target_uid, langs_file, state_file) or DEFAULT_LANG
                    try:
                        send_bold_message(
                            active_bot,
                            target_uid,
                            get_message(target_lang, "user_vip_granted_notify", duration_label=format_vip_duration_label(eff_days, target_lang)),
                        )
                    except Exception:
                        pass
                    render_admin_vip_manage_screen(
                        active_bot,
                        chat_id,
                        lang,
                        target_uid,
                        users_file=users_file,
                        premium_file=premium_file,
                        message_id=msg_id,
                        is_document=is_doc_msg,
                        notice_prefix=get_message(lang, "admin_vip_updated", target_id=target_uid, duration_label=dur_label),
                    )
            elif data.startswith("admin_vip_setcustom_"):
                try:
                    target_uid = int(data.split("admin_vip_setcustom_", 1)[1])
                except ValueError:
                    return
                update_user_state(
                    user_id,
                    state_file=state_file,
                    awaiting_search=False,
                    awaiting_txid=None,
                    admin_action={"step": "awaiting_vip_set_days", "target_user_id": target_uid},
                )
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_vip_ask_set_custom_days", target_id=target_uid),
                    reply_markup=build_admin_back_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data.startswith("admin_vip_rev_ask_"):
                try:
                    target_uid = int(data.split("admin_vip_rev_ask_", 1)[1])
                except ValueError:
                    return
                vip_users = list_vip_users(users_file=users_file, premium_file=premium_file)
                entry = next((item for item in vip_users if item["user_id"] == target_uid), None)
                if not entry:
                    render_admin_vip_list_screen(
                        active_bot,
                        chat_id,
                        lang,
                        users_file=users_file,
                        premium_file=premium_file,
                        message_id=msg_id,
                        is_document=is_doc_msg,
                        notice_prefix=get_message(lang, "admin_vip_not_found"),
                    )
                    return
                rem = format_vip_remaining(entry.get("expires_at"), lang)
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_vip_revoke_confirm_text", target_id=target_uid, remaining=rem),
                    reply_markup=build_admin_vip_revoke_confirm_keyboard(target_uid, lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            elif data.startswith("admin_vip_rev_do_"):
                try:
                    target_uid = int(data.split("admin_vip_rev_do_", 1)[1])
                except ValueError:
                    return
                update_user_state(user_id, state_file=state_file, admin_action=None)
                removed = revoke_vip_plan(target_uid, premium_file)
                if removed:
                    target_lang = get_user_lang(target_uid, langs_file, state_file) or DEFAULT_LANG
                    try:
                        send_bold_message(active_bot, target_uid, get_message(target_lang, "user_vip_revoked_notify"))
                    except Exception:
                        pass
                    notice = get_message(lang, "admin_vip_revoked", target_id=target_uid)
                else:
                    notice = get_message(lang, "admin_vip_not_found")
                render_admin_vip_list_screen(
                    active_bot,
                    chat_id,
                    lang,
                    users_file=users_file,
                    premium_file=premium_file,
                    message_id=msg_id,
                    is_document=is_doc_msg,
                    notice_prefix=notice,
                )
            elif data == "admin_notify_db":
                update_user_state(user_id, state_file=state_file, admin_action=None)
                eff_meta = meta_file or (
                    DB_META_FILE
                    if db_file == DATABASE_FILE
                    else os.path.join(os.path.dirname(db_file), "db_meta.json")
                )
                res = check_and_notify_db_update(
                    active_bot,
                    db_file=db_file,
                    meta_file=eff_meta,
                    users_file=users_file,
                    langs_file=langs_file,
                    state_file=state_file,
                    async_broadcast=False,
                    force_notify=True,
                )
                edit_or_send(
                    active_bot,
                    chat_id,
                    get_message(
                        lang,
                        "admin_db_notified",
                        sent=res.get("sent", 0),
                        total_users=res.get("total_users", 0),
                        db_lines=res.get("db_lines", 0),
                    ),
                    reply_markup=build_admin_keyboard(lang),
                    message_id=msg_id,
                    is_document=is_doc_msg,
                )
            return

        fast_answer_callback(active_bot, call.id)
    except Exception as exc:
        logger.error("Callback işlenirken hata: %s", exc)
        send_bold_message(active_bot, chat_id, get_message(lang, "error_generic"))


def notify_admins_payment_proof(
    bot_instance: Any,
    order: Dict[str, Any],
    username: Optional[str] = None,
    admin_ids: Optional[List[int]] = None,
) -> None:
    """Ödeme kanıtını (metin TXID, fotoğraf veya belge) Onayla/Reddet butonlarıyla yöneticilere iletir."""
    plan = VIP_PLANS.get(order["plan_id"]) or CLOUD_PLANS.get(order["plan_id"])
    wallet = CRYPTO_WALLETS.get(order["coin"])
    service_label = "Private ULP Cloud" if order["plan_id"] in CLOUD_PLANS else "Bot İçi VIP"
    uname = f"@{username}" if username else (f"@{order['username']}" if order.get("username") else "Yok")
    admin_note = (
        f"💳 Yeni Ödeme Kanıtı (#{order['order_id']})\n"
        f"👤 Kullanıcı: {uname} (ID: {order['user_id']})\n"
        f"📦 Hizmet: {service_label}\n"
        f"💎 Paket: {plan['name'] if plan else order['plan_id']} ({plan['price'] if plan else ''})\n"
        f"🪙 Ağ: {wallet['name'] if wallet else order['coin']}\n"
        f"🧾 Kanıt / TXID: {order.get('txid') or 'Görsel/Dekont Ekte'}\n\n"
        f"❓ Bu ödemeyi onaylıyor musunuz?"
    )
    kb = build_admin_payment_keyboard(order["order_id"])
    targets = admin_ids if admin_ids is not None else ADMIN_IDS
    proof_type = order.get("proof_type", "text")
    proof_file_id = order.get("proof_file_id")

    bold_admin_note = format_bold_html(admin_note)
    for aid in targets:
        try:
            if proof_type == "photo" and proof_file_id:
                bot_instance.send_photo(aid, proof_file_id, caption=bold_admin_note, reply_markup=kb, parse_mode="HTML")
            elif proof_type == "document" and proof_file_id:
                bot_instance.send_document(aid, proof_file_id, caption=bold_admin_note, reply_markup=kb, parse_mode="HTML")
            else:
                bot_instance.send_message(aid, bold_admin_note, reply_markup=kb, parse_mode="HTML")
        except Exception as exc:
            logger.error("Admin bildirim gönderim hatası (%s): %s", aid, exc)


@bot.message_handler(
    func=lambda message: bool(
        getattr(message, "from_user", None)
        and (get_user_state(message.from_user.id) or {}).get("awaiting_txid")
    ),
    content_types=["photo", "document"],
)
def handle_payment_proof_media(
    message: types.Message,
    bot_instance: Any = None,
    langs_file: str = USER_LANGS_FILE,
    payments_file: str = PAYMENTS_FILE,
    state_file: str = USER_STATE_FILE,
    users_file: str = USERS_FILE,
) -> None:
    """Kullanıcının ödeme kanıtı olarak gönderdiği ekran görüntüsü veya dekont belgesini yöneticiye iletir."""
    if not getattr(message, "from_user", None):
        return
    active_bot = bot_instance or bot
    user_id = message.from_user.id
    chat_id = message.chat.id
    username = getattr(message.from_user, "username", None)
    register_user(user_id, username, users_file)
    lang = get_user_lang(user_id, langs_file, state_file) or DEFAULT_LANG
    pending_tx = (get_user_state(user_id, state_file) or {}).get("awaiting_txid")
    if not pending_tx:
        return

    proof_type = "photo" if getattr(message, "photo", None) else "document"
    if proof_type == "photo":
        proof_file_id = message.photo[-1].file_id
    else:
        proof_file_id = message.document.file_id
    caption_text = (getattr(message, "caption", None) or "").strip() or (
        "Ekran görüntüsü (fotoğraf)" if proof_type == "photo" else "Dekont belgesi"
    )

    update_user_state(user_id, state_file=state_file, awaiting_txid=None)
    order = create_payment_order(
        user_id,
        pending_tx["plan_id"],
        pending_tx["coin"],
        caption_text,
        file_path=payments_file,
        proof_type=proof_type,
        proof_file_id=proof_file_id,
        username=username,
    )
    send_bold_message(
        active_bot,
        chat_id,
        get_message(lang, "txid_submitted", order_id=order["order_id"]),
        reply_markup=build_main_menu_keyboard(lang, is_admin=user_id in ADMIN_IDS),
    )
    notify_admins_payment_proof(active_bot, order, username=username)


@bot.message_handler(func=lambda message: True, content_types=["text"])
def handle_domain_search(
    message: types.Message,
    bot_instance: Any = None,
    db_file: str = DATABASE_FILE,
    langs_file: str = USER_LANGS_FILE,
    stats_file: str = SEARCH_STATS_FILE,
    premium_file: str = PREMIUM_USERS_FILE,
    cloud_file: str = CLOUD_USERS_FILE,
    state_file: str = USER_STATE_FILE,
    users_file: str = USERS_FILE,
    payments_file: str = PAYMENTS_FILE,
    join_requests_file: str = JOIN_REQUESTS_FILE,
) -> None:
    if not getattr(message, "from_user", None):
        return
    active_bot = bot_instance or bot
    user_id = message.from_user.id
    chat_id = message.chat.id
    username = getattr(message.from_user, "username", None)
    register_user(user_id, username, users_file)
    lang = get_user_lang(user_id, langs_file, state_file)

    if not lang:
        send_bold_message(
            active_bot,
            chat_id,
            get_message(DEFAULT_LANG, "select_language"),
            reply_markup=build_language_keyboard(),
        )
        return

    # Admin VIP tanımlama adımı aktifse (özel kullanıcı ID veya özel gün sayısı girişi)
    if user_id in ADMIN_IDS:
        admin_action = (get_user_state(user_id, state_file) or {}).get("admin_action")
        if isinstance(admin_action, dict):
            step = admin_action.get("step")
            raw_admin_input = (message.text or "").strip()
            if step == "awaiting_vip_user_id":
                if not re.fullmatch(r"\d{3,20}", raw_admin_input):
                    send_bold_message(
                        active_bot,
                        chat_id,
                        get_message(lang, "admin_invalid_user_id"),
                        reply_markup=build_admin_back_keyboard(lang),
                    )
                    return
                target_uid = int(raw_admin_input)
                update_user_state(user_id, state_file=state_file, admin_action=None)
                send_bold_message(
                    active_bot,
                    chat_id,
                    get_message(lang, "admin_choose_vip_duration", target_id=target_uid),
                    reply_markup=build_admin_vip_duration_keyboard(target_uid, lang),
                )
                return
            if step == "awaiting_vip_days":
                target_uid = int(admin_action.get("target_user_id") or 0)
                if not target_uid or not re.fullmatch(r"\d{1,5}", raw_admin_input) or int(raw_admin_input) > 36500:
                    send_bold_message(
                        active_bot,
                        chat_id,
                        get_message(lang, "admin_invalid_days"),
                        reply_markup=build_admin_back_keyboard(lang),
                    )
                    return
                days_val = int(raw_admin_input)
                update_user_state(user_id, state_file=state_file, admin_action=None)
                apply_admin_vip_grant(
                    active_bot,
                    chat_id,
                    lang,
                    target_uid,
                    None if days_val <= 0 else days_val,
                    langs_file=langs_file,
                    premium_file=premium_file,
                    users_file=users_file,
                    state_file=state_file,
                )
                return
            if step == "awaiting_vip_set_days":
                target_uid = int(admin_action.get("target_user_id") or 0)
                if not target_uid or not re.fullmatch(r"\d{1,5}", raw_admin_input) or int(raw_admin_input) > 36500:
                    send_bold_message(
                        active_bot,
                        chat_id,
                        get_message(lang, "admin_invalid_days"),
                        reply_markup=build_admin_back_keyboard(lang),
                    )
                    return
                days_val = int(raw_admin_input)
                eff_days = None if days_val <= 0 else days_val
                update_user_state(user_id, state_file=state_file, admin_action=None)
                set_vip_duration(target_uid, eff_days, premium_file)
                dur_label = format_vip_duration_label(eff_days, lang)
                target_lang = get_user_lang(target_uid, langs_file, state_file) or DEFAULT_LANG
                try:
                    send_bold_message(
                        active_bot,
                        target_uid,
                        get_message(target_lang, "user_vip_granted_notify", duration_label=format_vip_duration_label(eff_days, target_lang)),
                    )
                except Exception:
                    pass
                render_admin_vip_manage_screen(
                    active_bot,
                    chat_id,
                    lang,
                    target_uid,
                    users_file=users_file,
                    premium_file=premium_file,
                    notice_prefix=get_message(lang, "admin_vip_updated", target_id=target_uid, duration_label=dur_label),
                )
                return

    is_member, err_key, missing = check_all_channels_membership(
        active_bot, user_id, join_requests_file=join_requests_file
    )
    if err_key:
        send_bold_message(active_bot, chat_id, get_message(lang, err_key))
        return
    if not is_member:
        send_bold_message(
            active_bot,
            chat_id,
            get_message(lang, "must_join_channel"),
            reply_markup=build_channel_join_keyboard(lang, missing),
        )
        return

    # Kullanıcı TXID / ödeme kanıtı gönderme modundaysa
    pending_tx = (get_user_state(user_id, state_file) or {}).get("awaiting_txid")
    if pending_tx:
        txid_text = (message.text or "").strip()
        if not txid_text:
            send_bold_message(
                active_bot,
                chat_id,
                get_message(lang, "ask_txid_input"),
                reply_markup=build_awaiting_proof_keyboard(pending_tx["plan_id"], pending_tx["coin"], lang),
            )
            return
        update_user_state(user_id, state_file=state_file, awaiting_txid=None)
        order = create_payment_order(
            user_id,
            pending_tx["plan_id"],
            pending_tx["coin"],
            txid_text,
            file_path=payments_file,
            proof_type="text",
            username=username,
        )
        send_bold_message(
            active_bot,
            chat_id,
            get_message(lang, "txid_submitted", order_id=order["order_id"]),
            reply_markup=build_main_menu_keyboard(lang, is_admin=user_id in ADMIN_IDS),
        )
        notify_admins_payment_proof(active_bot, order, username=username)
        return

    raw_text = message.text or ""
    valid, validation_err = validate_domain(raw_text)
    if not valid and validation_err:
        send_bold_message(
            active_bot,
            chat_id,
            get_message(lang, validation_err),
            reply_markup=build_search_menu_keyboard(lang),
        )
        return

    domain = raw_text.strip().lower()
    update_user_state(user_id, state_file=state_file, awaiting_search=False)
    record_search_stat(domain, stats_file)
    is_vip = is_premium_user(user_id, premium_file)

    try:
        results, has_more, total_matches = search_database(
            db_file,
            domain,
            limit=None if is_vip else RESULTS_PER_PAGE,
            offset=0,
        )
    except FileNotFoundError:
        send_bold_message(
            active_bot,
            chat_id,
            get_message(lang, "error_db_not_found"),
            reply_markup=build_main_menu_keyboard(lang, is_admin=user_id in ADMIN_IDS),
        )
        return
    except Exception as exc:
        logger.error("Veritabanı aramasında hata: %s", exc)
        send_bold_message(active_bot, chat_id, get_message(lang, "error_generic"))
        return

    if not results:
        send_bold_message(
            active_bot,
            chat_id,
            get_message(lang, "no_results", domain=domain),
            reply_markup=build_search_menu_keyboard(lang),
        )
        return

    update_user_state(user_id, state_file=state_file, lang=lang, last_query=domain, last_offset=0)
    send_results_as_file(
        active_bot,
        chat_id,
        lang,
        domain,
        results,
        0,
        has_more,
        total_matches,
        is_vip=is_vip,
        state_user_id=user_id,
        state_file=state_file,
    )


# ==============================================================================
# OTOMATİK TEST PAKETİ (UNIT TEST + EDGE CASE + HATA SENARYOLARI)
# ==============================================================================


class TestUlpSearcherBot(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "data.txt")
        self.langs_path = os.path.join(self.temp_dir.name, "user_langs.json")
        self.premium_path = os.path.join(self.temp_dir.name, "premium_users.json")
        self.cloud_path = os.path.join(self.temp_dir.name, "cloud_users.json")
        self.stats_path = os.path.join(self.temp_dir.name, "search_stats.json")
        self.users_path = os.path.join(self.temp_dir.name, "users.json")
        self.state_path = os.path.join(self.temp_dir.name, "user_state.json")
        self.payments_path = os.path.join(self.temp_dir.name, "payments.json")
        self.join_req_path = os.path.join(self.temp_dir.name, "join_requests.json")
        self.referrals_path = os.path.join(self.temp_dir.name, "referrals.json")
        user_state.clear()
        _json_cache.clear()
        _db_lines_cache.clear()
        _search_cache.clear()
        _known_users_cache.clear()
        _keyboard_cache.clear()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()
        user_state.clear()
        _json_cache.clear()
        _db_lines_cache.clear()
        _search_cache.clear()
        _known_users_cache.clear()
        _keyboard_cache.clear()

    def test_1_search_database_500_and_total(self) -> None:
        with open(self.db_path, "w", encoding="utf-8") as f:
            for i in range(1250):
                f.write(f"https://outlook.com:user{i}:pass{i}\n")
        res, more, total = search_database(self.db_path, "outlook.com", limit=500, offset=0)
        self.assertEqual(len(res), 500)
        self.assertTrue(more)
        self.assertEqual(total, 1250)

        res2, more2, total2 = search_database(self.db_path, "outlook.com", limit=500, offset=1000)
        self.assertEqual(len(res2), 250)
        self.assertFalse(more2)
        self.assertEqual(total2, 1250)

    def test_2_colored_buttons_and_plans(self) -> None:
        kb = build_search_action_keyboard("tr", has_more=True)
        self.assertTrue(len(kb.keyboard) >= 2)
        self.assertEqual(VIP_PLANS["vip_3d"]["price"], "$10")
        self.assertEqual(VIP_PLANS["vip_unlimited"]["price"], "$200")
        self.assertEqual(CLOUD_PLANS["cloud_3d"]["price"], "$15")
        self.assertEqual(CLOUD_PLANS["cloud_unlimited"]["price"], "$300")

    def test_3_referral_menu_and_vip_upsell_on_normal_results(self) -> None:
        main_cbs = {b.callback_data for row in build_main_menu_keyboard("tr", is_admin=True).keyboard for b in row}
        self.assertIn("menu_referral", main_cbs)
        for lc in ("tr", "en", "fr", "ar", "it"):
            for k in ("referral_btn", "referral_menu_text", "referral_progress_notify"):
                txt_l = get_message(lc, k).lower()
                for forbidden in ("3 gün", "3 day", "3 jour", "3 أيام", "3 giorn"):
                    self.assertNotIn(forbidden, txt_l)
        fake_bot = MagicMock()
        sample_rows = [f"https://outlook.com:u{i}:p{i}" for i in range(25)]
        send_results_as_file(
            fake_bot, 999, "tr", "outlook.com", sample_rows, 0, False, 25, is_vip=False, state_file=self.state_path
        )
        caption = fake_bot.send_document.call_args.kwargs["caption"]
        self.assertIn("VIP", caption)
        self.assertIn("Tüm sonuçlara erişmek için VIP alın", caption)

    def test_4_admin_stats(self) -> None:
        register_user(1000, "alice", self.users_path)
        record_search_stat("outlook.com", self.stats_path)
        record_search_stat("outlook.com", self.stats_path)
        stats = get_admin_stats(self.users_path, self.premium_path, self.stats_path, self.db_path, self.cloud_path)
        self.assertEqual(stats["total_users"], 1)
        self.assertEqual(stats["total_searches"], 2)
        self.assertEqual(stats["top_searches"][0], ("outlook.com", 2))

    def test_5_translations_and_rtl(self) -> None:
        base_keys = set(MESSAGES["en"].keys())
        for lang_code in ("tr", "en", "fr", "ar", "it"):
            self.assertEqual(set(MESSAGES[lang_code].keys()), base_keys)
        ar_msg = get_message("ar", "searching", domain="outlook.com")
        self.assertTrue(ar_msg.startswith("\u200F"))

    def test_6_message_splitting_4096(self) -> None:
        long_text = "\n".join(f"https://outlook.com:user{i:04d}:pass{i:04d}" for i in range(300))
        chunks = split_message(long_text, 4096)
        self.assertGreaterEqual(len(chunks), 3)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 4096)

    def test_7_crypto_wallets_and_payment_flow(self) -> None:
        self.assertEqual(CRYPTO_WALLETS["usdt_trc20"]["address"], "TGN2RaADqVH2JCXHrhqPaUMsdFfrQ8fpTd")
        self.assertEqual(CRYPTO_WALLETS["btc"]["address"], "bc1qpg2mf28ja94sgazyvysmfx9fmvnx42k73tkz5d")
        self.assertEqual(CRYPTO_WALLETS["ltc"]["address"], "ltc1qczrus9ypqs7fmgmwcmfr7cyuyj0wu5u2hc5r42")
        self.assertEqual(CRYPTO_WALLETS["eth"]["address"], "0x2008C18E3eFB75f7eC774822A263B15523ac938a")
        self.assertEqual(CRYPTO_WALLETS["bnb"]["address"], "0x2008C18E3eFB75f7eC774822A263B15523ac938a")

        order = create_payment_order(4444, "cloud_30d", "usdt_trc20", "txid_sample_123", self.payments_path)
        self.assertEqual(order["status"], "pending")
        resolved = resolve_payment_order(order["order_id"], True, self.payments_path, self.premium_path, self.cloud_path)
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved["status"], "approved")
        self.assertTrue(is_cloud_user(4444, self.cloud_path))
        self.assertFalse(is_premium_user(4444, self.premium_path))

    def test_8_multi_channel_join_request_and_colored_buttons(self) -> None:
        fake_bot = MagicMock()
        fake_bot.get_chat_member.return_value = MagicMock(status="left")

        ok, err, missing = check_all_channels_membership(fake_bot, 7777, REQUIRED_CHANNELS, self.join_req_path)
        self.assertFalse(ok)
        self.assertIsNone(err)
        self.assertEqual(len(missing), 3)

        for ch in REQUIRED_CHANNELS:
            req = MagicMock()
            req.chat.id = ch["id"]
            req.from_user.id = 7777
            req.from_user.username = "req_user"
            handle_chat_join_request(
                req,
                bot_instance=fake_bot,
                join_requests_file=self.join_req_path,
                users_file=self.users_path,
            )

        self.assertEqual(fake_bot.approve_chat_join_request.call_count, 0)
        ok_after, err_after, missing_after = check_all_channels_membership(
            fake_bot, 7777, REQUIRED_CHANNELS, self.join_req_path
        )
        self.assertTrue(ok_after)
        self.assertIsNone(err_after)
        self.assertEqual(len(missing_after), 0)

        lang_kb = build_language_keyboard()
        styles = {getattr(b, "style", None) for row in lang_kb.keyboard for b in row}
        self.assertEqual(styles, {"danger", "primary", "success"})

    def test_9_document_file_results_and_inline_menus(self) -> None:
        self.assertEqual(build_result_filename("outlook.com", 500), "outlook.com 500 @UltimateUlpSearchBot.txt")
        self.assertEqual(build_result_filename("outlook.com", 500, mode="nourl"), "outlook.com 500 no-url @UltimateUlpSearchBot.txt")
        fake_bot = MagicMock()
        fake_bot.send_document.side_effect = [MagicMock(message_id=9101), MagicMock(message_id=9102)]
        sample_rows = [f"https://outlook.com:u{i}:p{i}" for i in range(500)]
        send_results_as_file(
            fake_bot, 999, "tr", "outlook.com", sample_rows, 0, True, 1250, state_file=self.state_path
        )
        self.assertEqual(fake_bot.send_document.call_count, 2)
        normal_call = fake_bot.send_document.call_args_list[0]
        nourl_call = fake_bot.send_document.call_args_list[1]
        self.assertEqual(normal_call.kwargs["visible_file_name"], "outlook.com 500 @UltimateUlpSearchBot.txt")
        self.assertEqual(nourl_call.kwargs["visible_file_name"], "outlook.com 500 no-url @UltimateUlpSearchBot.txt")
        normal_text = normal_call.args[1].getvalue().decode("utf-8")
        nourl_text = nourl_call.args[1].getvalue().decode("utf-8")
        normal_lines = normal_text.splitlines()
        nourl_lines = nourl_text.splitlines()
        self.assertEqual(normal_lines[:20], ["Searchy By @UltimateUlpSearchBot"] * 20)
        self.assertEqual(nourl_lines[:20], ["Searchy By @UltimateUlpSearchBot"] * 20)
        self.assertEqual(normal_lines[20], "https://outlook.com:u0:p0")
        self.assertEqual(nourl_lines[20], "u0:p0")
        self.assertNotIn("https://", "\n".join(nourl_lines[20:]))
        self.assertIn("outlook.com", nourl_call.kwargs["caption"])
        self.assertEqual(nourl_call.kwargs["parse_mode"], "HTML")
        self.assertTrue(nourl_call.kwargs["caption"].startswith("<b>"))
        main_kb = build_main_menu_keyboard("tr", is_admin=True)
        self.assertTrue(len(main_kb.keyboard) >= 3)
        search_kb = build_search_menu_keyboard("tr")
        search_callbacks = [b.callback_data for row in search_kb.keyboard for b in row]
        self.assertEqual(search_callbacks, ["menu_main"])

    def test_10_separate_vip_cloud_edit_message_and_admin_only(self) -> None:
        user_kb = build_main_menu_keyboard("tr", is_admin=False)
        user_cbs = {b.callback_data for row in user_kb.keyboard for b in row}
        self.assertNotIn("admin_stats", user_cbs)

        admin_kb = build_main_menu_keyboard("tr", is_admin=True)
        admin_cbs = {b.callback_data for row in admin_kb.keyboard for b in row}
        self.assertIn("admin_stats", admin_cbs)

        vip_cbs = {b.callback_data for row in build_vip_keyboard("tr").keyboard for b in row}
        self.assertNotIn("menu_cloud", vip_cbs)
        cloud_cbs = {b.callback_data for row in build_cloud_keyboard("tr").keyboard for b in row}
        self.assertNotIn("menu_vip", cloud_cbs)

        fake_bot = MagicMock()
        edit_or_send(fake_bot, 123, "güncel metin", reply_markup=user_kb, message_id=55, is_document=False)
        fake_bot.edit_message_text.assert_called_once()
        fake_bot.send_message.assert_not_called()

        save_user_lang(5555, "tr", self.langs_path, self.state_path)
        update_user_state(5555, state_file=self.state_path, awaiting_txid={"plan_id": "vip_3d", "coin": "usdt_trc20"})
        media_msg = MagicMock()
        media_msg.from_user.id = 5555
        media_msg.from_user.username = "odeme_yapan"
        media_msg.chat.id = 5555
        media_msg.photo = [MagicMock(file_id="photo_file_999")]
        media_msg.document = None
        media_msg.caption = "Dekont ekte"
        handle_payment_proof_media(
            media_msg,
            bot_instance=fake_bot,
            langs_file=self.langs_path,
            payments_file=self.payments_path,
            state_file=self.state_path,
            users_file=self.users_path,
        )
        fake_bot.send_photo.assert_called_once()
        admin_caption = fake_bot.send_photo.call_args.kwargs.get("caption", "")
        self.assertIn("onaylıyor musunuz", admin_caption.lower())
        admin_markup = fake_bot.send_photo.call_args.kwargs.get("reply_markup")
        admin_cbs = [b.callback_data for row in admin_markup.keyboard for b in row]
        self.assertTrue(any(cb.startswith("approve_pay_") for cb in admin_cbs))
        self.assertTrue(any(cb.startswith("reject_pay_") for cb in admin_cbs))

    def test_11_restart_persistence_and_user_state(self) -> None:
        # Kullanıcılar, dil, VIP ve arama durumu diske yazıldıktan sonra RAM temizlense bile korunmalı
        register_user(8801, "kalici_uye", self.users_path)
        save_user_lang(8801, "tr", self.langs_path, self.state_path)
        grant_vip_plan(8801, "vip_30d", 30, self.premium_path)
        update_user_state(8801, state_file=self.state_path, last_query="outlook.com", last_offset=0)
        record_search_message(8801, 4242, "outlook.com", 0, 500, state_file=self.state_path)

        # Bot yeniden başlatmasını simüle et (RAM sözlüğü tamamen sıfırlanır)
        user_state.clear()
        _json_cache.clear()
        _db_lines_cache.clear()
        reloaded = load_user_states(self.state_path)
        user_state.update(reloaded)

        self.assertEqual(get_user_lang(8801, self.langs_path, self.state_path), "tr")
        self.assertTrue(is_premium_user(8801, self.premium_path))
        restored_state = get_user_state(8801, self.state_path)
        self.assertEqual(restored_state["last_query"], "outlook.com")
        self.assertIn("4242", restored_state["search_messages"])
        stats = get_admin_stats(self.users_path, self.premium_path, self.stats_path, self.db_path, self.cloud_path)
        self.assertEqual(stats["total_users"], 1)
        self.assertEqual(stats["total_vip"], 1)

    def test_12_vip_receives_all_results_and_more_results_callback(self) -> None:
        with open(self.db_path, "w", encoding="utf-8") as f:
            for i in range(1250):
                f.write(f"https://outlook.com:user{i}:pass{i}\n")

        fake_bot = MagicMock()
        fake_bot.get_chat_member.return_value = MagicMock(status="member")
        fake_bot.send_document.return_value = MagicMock(message_id=7001)

        # 1) Normal kullanıcı aramasında ilk 500 gönderilir, more_results|500|outlook.com butonu çıkar
        save_user_lang(9001, "tr", self.langs_path, self.state_path)
        msg = MagicMock()
        msg.from_user.id = 9001
        msg.from_user.username = "normal_user"
        msg.chat.id = 9001
        msg.text = "outlook.com"
        handle_domain_search(
            msg,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            stats_file=self.stats_path,
            premium_file=self.premium_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
        )
        self.assertEqual(fake_bot.send_document.call_count, 2)
        first_normal_kw = fake_bot.send_document.call_args_list[0].kwargs
        first_call_kw = fake_bot.send_document.call_args_list[1].kwargs
        self.assertEqual(first_normal_kw["visible_file_name"], "outlook.com 500 @UltimateUlpSearchBot.txt")
        self.assertEqual(first_call_kw["visible_file_name"], "outlook.com 500 no-url @UltimateUlpSearchBot.txt")
        self.assertIn("Tüm sonuçlara erişmek için VIP alın", first_call_kw["caption"])
        first_cbs = [b.callback_data for row in first_call_kw["reply_markup"].keyboard for b in row]
        self.assertIn("more_results|500|outlook.com", first_cbs)

        # 2) Normal kullanıcı more_results butonuna basarsa VIP menüsü açılır
        call_non_vip = MagicMock()
        call_non_vip.id = "cb1"
        call_non_vip.from_user.id = 9001
        call_non_vip.from_user.username = "normal_user"
        call_non_vip.message.chat.id = 9001
        call_non_vip.message.message_id = 7001
        call_non_vip.message.content_type = "document"
        call_non_vip.data = "more_results|500|outlook.com"
        handle_callback(
            call_non_vip,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        fake_bot.send_message.assert_called()

        # 3) Kullanıcı VIP olduktan ve bot yeniden başlatıldıktan sonra bile more_results kalan TÜM 750 sonucu gönderir
        grant_vip_plan(9001, "vip_30d", 30, self.premium_path)
        user_state.clear()
        fake_bot.reset_mock()
        fake_bot.send_document.return_value = MagicMock(message_id=7002)
        call_non_vip.data = "more_results"
        handle_callback(
            call_non_vip,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        self.assertEqual(fake_bot.send_document.call_count, 2)
        vip_more_normal_kw = fake_bot.send_document.call_args_list[0].kwargs
        vip_more_kw = fake_bot.send_document.call_args_list[1].kwargs
        self.assertEqual(vip_more_normal_kw["visible_file_name"], "outlook.com 750 @UltimateUlpSearchBot.txt")
        self.assertEqual(vip_more_kw["visible_file_name"], "outlook.com 750 no-url @UltimateUlpSearchBot.txt")

        # 4) VIP kullanıcı doğrudan yeni arama yaptığında TÜM 1250 sonuç tek seferde (2 formatta) gider
        fake_bot.reset_mock()
        fake_bot.send_document.side_effect = [MagicMock(message_id=7003), MagicMock(message_id=7004)]
        handle_domain_search(
            msg,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            stats_file=self.stats_path,
            premium_file=self.premium_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
        )
        vip_full_normal_kw = fake_bot.send_document.call_args_list[0].kwargs
        vip_full_kw = fake_bot.send_document.call_args_list[1].kwargs
        self.assertEqual(vip_full_normal_kw["visible_file_name"], "outlook.com 1250 @UltimateUlpSearchBot.txt")
        self.assertEqual(vip_full_kw["visible_file_name"], "outlook.com 1250 no-url @UltimateUlpSearchBot.txt")
        self.assertNotIn("Tüm sonuçlara erişmek için VIP alın", vip_full_kw["caption"])

    def test_13_edge_cases_double_approve_corrupt_json_and_large_split(self) -> None:
        # Bozuk/boş JSON dosyası çökmeden default değer döndürmeli
        with open(self.users_path, "w", encoding="utf-8") as f:
            f.write("{corrupt")
        self.assertEqual(_read_json(self.users_path, {}), {})

        # BASE_DIR mutlak yol olmalı
        self.assertTrue(os.path.isabs(USERS_FILE))
        self.assertTrue(os.path.isabs(DATABASE_FILE))

        # Aynı ödeme iki kez onaylanırsa ikinci seferde kullanıcıya çift bildirim gitmemeli
        save_user_lang(9100, "tr", self.langs_path, self.state_path)
        order = create_payment_order(9100, "vip_3d", "btc", "tx_double_test", self.payments_path)
        fake_bot = MagicMock()
        admin_call = MagicMock()
        admin_call.id = "adm1"
        admin_call.from_user.id = ADMIN_IDS[0]
        admin_call.from_user.username = "admin"
        admin_call.message.chat.id = ADMIN_IDS[0]
        admin_call.message.message_id = 888
        admin_call.message.content_type = "text"
        admin_call.message.document = None
        admin_call.message.photo = None
        admin_call.data = f"approve_pay_{order['order_id']}"

        handle_callback(
            admin_call,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        self.assertEqual(fake_bot.send_message.call_count, 1)
        handle_callback(
            admin_call,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        self.assertEqual(fake_bot.send_message.call_count, 1)

        # Büyük dosya parçalama testi
        parts = split_lines_for_telegram_doc(["a" * 30, "b" * 30, "c" * 30], max_bytes=65)
        self.assertEqual(len(parts), 2)

    def test_14_admin_give_vip_custom_days_and_persistent_channel_verification(self) -> None:
        # 1) Admin panelinden VIP Ver -> kullanıcı ID -> özel gün (14 gün) akışı
        save_user_lang(ADMIN_IDS[0], "tr", self.langs_path, self.state_path)
        save_user_lang(778899, "tr", self.langs_path, self.state_path)
        fake_bot = MagicMock()
        fake_bot.get_chat_member.return_value = MagicMock(status="member")

        admin_cb = MagicMock()
        admin_cb.id = "cb_gv"
        admin_cb.from_user.id = ADMIN_IDS[0]
        admin_cb.from_user.username = "admin"
        admin_cb.message.chat.id = ADMIN_IDS[0]
        admin_cb.message.message_id = 301
        admin_cb.message.content_type = "text"
        admin_cb.message.document = None
        admin_cb.message.photo = None
        admin_cb.data = "admin_give_vip"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )

        id_msg = MagicMock()
        id_msg.from_user.id = ADMIN_IDS[0]
        id_msg.from_user.username = "admin"
        id_msg.chat.id = ADMIN_IDS[0]
        id_msg.text = "778899"
        handle_domain_search(
            id_msg,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            stats_file=self.stats_path,
            premium_file=self.premium_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
        )

        admin_cb.data = "admin_vip_custom_778899"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )

        days_msg = MagicMock()
        days_msg.from_user.id = ADMIN_IDS[0]
        days_msg.from_user.username = "admin"
        days_msg.chat.id = ADMIN_IDS[0]
        days_msg.text = "14"
        handle_domain_search(
            days_msg,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            stats_file=self.stats_path,
            premium_file=self.premium_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
        )
        self.assertTrue(is_premium_user(778899, self.premium_path))
        recs = load_premium_records(self.premium_path)
        self.assertEqual(recs["778899"]["plan"], "vip_14d")
        self.assertIsNotNone(recs["778899"]["expires_at"])

        # Sınırsız buton ile 0 gün tanımlanabilmeli
        admin_cb.data = "admin_vip_dur_778899__0"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        recs_unlim = load_premium_records(self.premium_path)
        self.assertIsNone(recs_unlim["778899"]["expires_at"])

        # 2) Daha önce kanala katılmış kullanıcı yeniden başlatmadan sonra tekrar istek atmak zorunda kalmamalı
        ok_first, err_first, _ = check_all_channels_membership(fake_bot, 665544, REQUIRED_CHANNELS, self.join_req_path)
        self.assertTrue(ok_first)
        self.assertIsNone(err_first)

        # Bot yeniden başlatılıyor ve get_chat_member left dönse bile kalıcı join_requests.json kaydından geçmeli
        user_state.clear()
        _json_cache.clear()
        _db_lines_cache.clear()
        fake_bot.get_chat_member.return_value = MagicMock(status="left")
        ok_after_restart, err_after_restart, missing_after = check_all_channels_membership(
            fake_bot, 665544, REQUIRED_CHANNELS, self.join_req_path
        )
        self.assertTrue(ok_after_restart)
        self.assertIsNone(err_after_restart)
        self.assertEqual(missing_after, [])

    def test_15_localized_plan_names_and_fast_cache(self) -> None:
        # 1) VIP ve Cloud plan butonları kullanıcının diline göre çevrilmeli (TR/EN/FR/AR/IT)
        en_vip_texts = [b.text for row in build_vip_keyboard("en").keyboard for b in row]
        self.assertIn("3 Days VIP ($10)", en_vip_texts)
        self.assertIn("Unlimited VIP ($200)", en_vip_texts)
        self.assertNotIn("3 Günlük VIP ($10)", en_vip_texts)

        fr_cloud_texts = [b.text for row in build_cloud_keyboard("fr").keyboard for b in row]
        self.assertIn("Private ULP Cloud 3 Jours ($15)", fr_cloud_texts)
        self.assertIn("Private ULP Cloud Illimité ($300)", fr_cloud_texts)

        ar_vip_texts = [b.text for row in build_vip_keyboard("ar").keyboard for b in row]
        self.assertTrue(any("VIP 3 أيام" in t and "$10" in t for t in ar_vip_texts))

        it_cloud_texts = [b.text for row in build_cloud_keyboard("it").keyboard for b in row]
        self.assertIn("Private ULP Cloud 1 Mese ($50)", it_cloud_texts)

        # select_plan_ callback mesajı da İngilizce gelmeli
        save_user_lang(9922, "en", self.langs_path, self.state_path)
        fake_bot = MagicMock()
        cb = MagicMock()
        cb.id = "cb_en_plan"
        cb.from_user.id = 9922
        cb.from_user.username = "en_user"
        cb.message.chat.id = 9922
        cb.message.message_id = 401
        cb.message.content_type = "text"
        cb.message.document = None
        cb.message.photo = None
        cb.data = "select_plan_vip_3d"
        handle_callback(
            cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        edited_text = fake_bot.edit_message_text.call_args.kwargs["text"]
        self.assertIn("3 Days VIP", edited_text)
        self.assertIn("$10", edited_text)

        # 2) Değişmeyen update_user_state diske gereksiz yazım yapmamalı ve admin_give_vip data.txt saymamalı
        update_user_state(9922, state_file=self.state_path, awaiting_search=False)
        mtime_before = os.stat(self.state_path).st_mtime_ns
        update_user_state(9922, state_file=self.state_path, awaiting_search=False)
        mtime_after = os.stat(self.state_path).st_mtime_ns
        self.assertEqual(mtime_before, mtime_after)

        # Satır sonu karakteri (\n) olmayan DB dosyasında da db_lines doğru sayılmalı
        with open(self.db_path, "w", encoding="utf-8") as f:
            f.write("https://a.com:u1:p1\nhttps://b.com:u2:p2")
        stats = get_admin_stats(self.users_path, self.premium_path, self.stats_path, self.db_path, self.cloud_path)
        self.assertEqual(stats["db_lines"], 2)

    def test_16_fast_chunked_search_cache_and_tap_to_copy_address(self) -> None:
        # 1) Çift domain geçen satır tek sayılmalı ve LRU sorgu önbelleği çalışmalı
        with open(self.db_path, "w", encoding="utf-8") as f:
            f.write("https://outlook.com:user1@outlook.com:pass1\n")
            f.write("https://OUTLOOK.COM:user2:pass2\n")
            f.write("https://gmail.com:user3:pass3\n")
        res, more, total = search_database(self.db_path, "outlook.com", limit=500, offset=0)
        self.assertEqual(total, 2)
        self.assertEqual(len(res), 2)
        self.assertFalse(more)
        res_cached, more_cached, total_cached = search_database(self.db_path, "outlook.com", limit=1, offset=1)
        self.assertEqual(total_cached, 2)
        self.assertEqual(len(res_cached), 1)
        self.assertFalse(more_cached)

        # 2) pay_coin_ mesajı Telegram HTML <code> adres etiketi ve parse_mode="HTML" ile gitmeli
        save_user_lang(9933, "tr", self.langs_path, self.state_path)
        fake_bot = MagicMock()
        cb = MagicMock()
        cb.id = "cb_coin_copy"
        cb.from_user.id = 9933
        cb.from_user.username = "copy_user"
        cb.message.chat.id = 9933
        cb.message.message_id = 402
        cb.message.content_type = "text"
        cb.message.document = None
        cb.message.photo = None
        cb.data = "pay_coin_vip_3d__usdt_trc20"
        handle_callback(
            cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        edit_kw = fake_bot.edit_message_text.call_args.kwargs
        self.assertEqual(edit_kw.get("parse_mode"), "HTML")
        self.assertIn("<code>TGN2RaADqVH2JCXHrhqPaUMsdFfrQ8fpTd</code>", edit_kw.get("text", ""))

    def test_17_admin_vip_management_list_update_and_revoke(self) -> None:
        # 1) VIP kullanıcıları oluştur, listele ve sıralamayı/kalan süreyi doğrula
        register_user(7101, "vip_timed", self.users_path)
        register_user(7102, "vip_unlim", self.users_path)
        register_user(7103, "vip_expired", self.users_path)
        grant_vip_plan(7101, "vip_7d", 7, self.premium_path)
        grant_vip_plan(7102, "vip_unlimited", None, self.premium_path)
        _write_json(self.premium_path, {
            **load_premium_records(self.premium_path),
            "7103": {"plan": "vip_3d", "expires_at": int(time.time() - 3600)},
        })
        listed = list_vip_users(self.users_path, self.premium_path)
        self.assertEqual([x["user_id"] for x in listed], [7102, 7101, 7103])
        self.assertTrue(listed[0]["is_active"])
        self.assertTrue(listed[1]["is_active"])
        self.assertFalse(listed[2]["is_active"])

        # 2) Admin panelinden admin_vip_list açılmalı ve admin dışı kullanıcı engellenmeli
        save_user_lang(9030805885, "tr", self.langs_path, self.state_path)
        save_user_lang(7101, "tr", self.langs_path, self.state_path)
        fake_bot = MagicMock()

        unauth_cb = MagicMock()
        unauth_cb.id = "cb_vip_unauth"
        unauth_cb.from_user.id = 7101
        unauth_cb.from_user.username = "vip_timed"
        unauth_cb.message.chat.id = 7101
        unauth_cb.message.message_id = 500
        unauth_cb.message.content_type = "text"
        unauth_cb.message.document = None
        unauth_cb.message.photo = None
        unauth_cb.data = "admin_vip_list"
        handle_callback(
            unauth_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        self.assertIn("yöneticileri", fake_bot.edit_message_text.call_args.kwargs.get("text", ""))

        admin_cb = MagicMock()
        admin_cb.id = "cb_vip_list"
        admin_cb.from_user.id = 9030805885
        admin_cb.from_user.username = "boss"
        admin_cb.message.chat.id = 9030805885
        admin_cb.message.message_id = 501
        admin_cb.message.content_type = "text"
        admin_cb.message.document = None
        admin_cb.message.photo = None
        admin_cb.data = "admin_vip_list"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        list_markup = fake_bot.edit_message_text.call_args.kwargs["reply_markup"]
        list_cbs = [btn.callback_data for row in list_markup.keyboard for btn in row]
        self.assertIn("admin_vip_mgr_7101", list_cbs)
        self.assertIn("admin_vip_mgr_7102", list_cbs)

        # 3) Süre uzatma (+7 gün) ve özel gün ile süre güncelleme
        admin_cb.data = "admin_vip_ext_7101__7"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        rec_ext = load_premium_records(self.premium_path)["7101"]
        self.assertGreater(rec_ext["expires_at"], time.time() + 13 * 86400)

        admin_cb.data = "admin_vip_setcustom_7101"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        days_msg = MagicMock()
        days_msg.from_user.id = 9030805885
        days_msg.from_user.username = "boss"
        days_msg.chat.id = 9030805885
        days_msg.text = "2"
        handle_domain_search(
            days_msg,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        rec_set = load_premium_records(self.premium_path)["7101"]
        self.assertEqual(rec_set["plan"], "vip_2d")
        self.assertLess(rec_set["expires_at"], time.time() + 3 * 86400)

        # 4) Onaylı VIP iptali (admin_vip_rev_ask_ -> admin_vip_rev_do_)
        admin_cb.data = "admin_vip_rev_ask_7101"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        confirm_markup = fake_bot.edit_message_text.call_args.kwargs["reply_markup"]
        confirm_cbs = [btn.callback_data for row in confirm_markup.keyboard for btn in row]
        self.assertIn("admin_vip_rev_do_7101", confirm_cbs)

        admin_cb.data = "admin_vip_rev_do_7101"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
        )
        self.assertFalse(is_premium_user(7101, self.premium_path))
        self.assertNotIn("7101", load_premium_records(self.premium_path))

    def test_18_dual_format_files_bold_messages_and_file_only_auto_delete(self) -> None:
        # 1) URL temizleme (no-url formatı) edge case testleri
        self.assertEqual(strip_url_prefix("https://outlook.com:user1@mail.com:pass123"), "user1@mail.com:pass123")
        self.assertEqual(strip_url_prefix("https://site.com:8443/login:ali:sifre99"), "ali:sifre99")
        self.assertEqual(strip_url_prefix("https://bank.com:12345:mypass"), "12345:mypass")
        self.assertEqual(strip_url_prefix("domain.com:testuser:testpass"), "testuser:testpass")
        self.assertEqual(strip_url_prefix("user@domain.com:plainpass"), "user@domain.com:plainpass")

        # 2) send_results_as_file hem Normal hem No-URL dosyası gönderir, ikisi de kalın HTML caption ve 120s otomatik silme alır
        fake_bot = MagicMock()
        fake_bot.send_document.side_effect = [MagicMock(message_id=8801), MagicMock(message_id=8802)]
        rows = [
            "https://outlook.com:alpha@outlook.com:PassA!",
            "https://portal.example.com:8443/auth:beta:PassB!",
        ]
        send_results_as_file(
            fake_bot,
            5001,
            "tr",
            "outlook.com",
            rows,
            0,
            False,
            2,
            is_vip=True,
            state_user_id=5001,
            state_file=self.state_path,
        )
        self.assertEqual(fake_bot.send_document.call_count, 2)
        c_normal = fake_bot.send_document.call_args_list[0]
        c_nourl = fake_bot.send_document.call_args_list[1]
        self.assertEqual(c_normal.kwargs["visible_file_name"], "outlook.com 2 @UltimateUlpSearchBot.txt")
        self.assertEqual(c_nourl.kwargs["visible_file_name"], "outlook.com 2 no-url @UltimateUlpSearchBot.txt")
        self.assertIsNone(c_normal.kwargs["reply_markup"])
        self.assertIsNotNone(c_nourl.kwargs["reply_markup"])
        expected_header = ["Searchy By @UltimateUlpSearchBot"] * 20
        normal_decoded = c_normal.args[1].getvalue().decode("utf-8").splitlines()
        nourl_decoded = c_nourl.args[1].getvalue().decode("utf-8").splitlines()
        self.assertEqual(normal_decoded[:20], expected_header)
        self.assertEqual(nourl_decoded[:20], expected_header)
        self.assertEqual(
            normal_decoded[20:],
            ["https://outlook.com:alpha@outlook.com:PassA!", "https://portal.example.com:8443/auth:beta:PassB!"],
        )
        self.assertEqual(
            nourl_decoded[20:],
            ["alpha@outlook.com:PassA!", "beta:PassB!"],
        )
        for call_item in (c_normal, c_nourl):
            cap = call_item.kwargs["caption"]
            self.assertTrue(cap.startswith("<b>") and cap.endswith("</b>"))
            self.assertEqual(call_item.kwargs["parse_mode"], "HTML")
            self.assertIn("2 dakika", cap.lower())
        self.assertEqual(fake_bot.__dict__.get("_scheduled_deletes", []), [(5001, 8801, 120), (5001, 8802, 120)])

        # delay=0 ile gerçek silme çağrısı doğrulanır
        del_bot = MagicMock()
        schedule_auto_delete(del_bot, 5001, 9999, delay=0)
        time.sleep(0.05)
        del_bot.delete_message.assert_called_once_with(5001, 9999)

        # 3) Normal metin mesajları (send_bold_message & edit_or_send) kalın HTML olur, ASLA 2 dk silme bildirimi/zamanlayıcısı almaz
        text_bot = MagicMock()
        send_bold_message(text_bot, 5001, "Merhaba <test> & menü")
        sent_text = text_bot.send_message.call_args.args[1]
        self.assertEqual(sent_text, "<b>Merhaba &lt;test&gt; &amp; menü</b>")
        self.assertEqual(text_bot.send_message.call_args.kwargs.get("parse_mode"), "HTML")
        self.assertEqual(text_bot.__dict__.get("_scheduled_deletes", []), [])

        edit_or_send(text_bot, 5001, get_message("tr", "main_menu_text"), reply_markup=build_main_menu_keyboard("tr"), message_id=10)
        edited_text = text_bot.edit_message_text.call_args.kwargs["text"]
        self.assertTrue(edited_text.startswith("<b>") and edited_text.endswith("</b>"))
        self.assertEqual(text_bot.edit_message_text.call_args.kwargs.get("parse_mode"), "HTML")
        self.assertNotIn("otomatik olarak silinecektir", edited_text.lower())
        self.assertEqual(text_bot.__dict__.get("_scheduled_deletes", []), [])

        # 4) Admin menüsünde ve mesajlarda premium custom emoji kalıntısı olmamalı
        admin_cbs = [btn.callback_data for row in build_admin_keyboard("tr").keyboard for btn in row]
        self.assertNotIn("admin_emojis", admin_cbs)
        self.assertNotIn("<tg-emoji", get_message("tr", "main_menu_text"))

    def test_19_zip_upgrade_database_and_state_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as sandbox:
            v1_dir = os.path.join(sandbox, "bot_v1")
            v2_dir = os.path.join(sandbox, "bot_v2")
            vault_dir = os.path.join(sandbox, "vault")
            backup_dir = os.path.join(v1_dir, "backups")
            os.makedirs(v1_dir, exist_ok=True)

            # 1) Mevcut v1 kurulumunda kullanıcının gerçek veritabanı ve dolu kayıtları var
            real_db = os.path.join(v1_dir, "data.txt")
            with open(real_db, "w", encoding="utf-8") as f:
                f.write("https://ozel-db.com:gercek_kullanici:GercekSifre123!\n")
            with open(os.path.join(v1_dir, "data.sample.txt"), "w", encoding="utf-8") as f:
                f.write("https://sample.com:demo:demo\n")

            v1_users = {"4242": {"username": "eski_uye", "joined_at": 1700000000, "last_seen": 1700000100}}
            v1_vip = {"4242": {"plan": "vip_unlimited", "expires_at": None}}
            v1_cloud = {"4242": {"plan": "cloud_30d", "expires_at": 1999999999}}
            v1_langs = {"4242": "tr"}
            v1_join = {"4242": {"-1004334128912": 1700000001}}
            _atomic_write_json_raw(os.path.join(v1_dir, "users.json"), v1_users)
            _atomic_write_json_raw(os.path.join(v1_dir, "premium_users.json"), v1_vip)
            _atomic_write_json_raw(os.path.join(v1_dir, "cloud_users.json"), v1_cloud)
            _atomic_write_json_raw(os.path.join(v1_dir, "user_langs.json"), v1_langs)
            _atomic_write_json_raw(os.path.join(v1_dir, "join_requests.json"), v1_join)

            # Aynı klasöre yeni ZIP açılıp yeniden başlatıldığında HİÇBİR kayıt/veritabanı silinmemeli
            rep1 = ensure_persistent_files(
                base_dir=v1_dir,
                vault_dir=vault_dir,
                backup_dir=backup_dir,
                initial_vip_ids=[999999],
                seed_sample_db=True,
            )
            self.assertEqual(rep1["data.txt"], "kept")
            self.assertEqual(rep1["users.json"], "kept")
            self.assertEqual(rep1["premium_users.json"], "kept")
            with open(real_db, "r", encoding="utf-8") as f:
                self.assertIn("ozel-db.com:gercek_kullanici:GercekSifre123!", f.read())
            self.assertIn("4242", _read_json(os.path.join(v1_dir, "users.json"), {}))
            self.assertIn("4242", _read_json(os.path.join(v1_dir, "premium_users.json"), {}))
            # İlk VIP ID sonradan mevcut premium_users.json üzerine zorla yazılmamalı
            self.assertNotIn("999999", _read_json(os.path.join(v1_dir, "premium_users.json"), {}))
            self.assertTrue(os.path.exists(os.path.join(backup_dir, "latest", "users.json")))

            # _sync_live_json_to_vault canlı yazımı da vault'a aktarmalı
            _sync_live_json_to_vault(
                os.path.join(v1_dir, "search_stats.json"),
                {"ozel-db.com": 17},
                base_dir=v1_dir,
                vault_dir=vault_dir,
            )

            # 2) Yeni ZIP bambaşka bir klasöre (v2_dir) çıkarıldığında bile database + tüm JSON'lar kasadan aktarılmalı
            os.makedirs(v2_dir, exist_ok=True)
            with open(os.path.join(v2_dir, "data.sample.txt"), "w", encoding="utf-8") as f:
                f.write("https://sample.com:demo:demo\n")

            rep2 = ensure_persistent_files(
                base_dir=v2_dir,
                vault_dir=vault_dir,
                backup_dir=os.path.join(v2_dir, "backups"),
                initial_vip_ids=[999999],
                seed_sample_db=True,
            )
            self.assertEqual(rep2["data.txt"], "migrated_db")
            self.assertEqual(rep2["users.json"], "restored_from_vault")
            self.assertEqual(rep2["premium_users.json"], "restored_from_vault")
            self.assertEqual(rep2["cloud_users.json"], "restored_from_vault")
            self.assertEqual(rep2["search_stats.json"], "restored_from_vault")
            with open(os.path.join(v2_dir, "data.txt"), "r", encoding="utf-8") as f:
                v2_db_text = f.read()
                self.assertIn("ozel-db.com:gercek_kullanici:GercekSifre123!", v2_db_text)
                self.assertNotIn("sample.com:demo:demo", v2_db_text)
            self.assertEqual(_read_json(os.path.join(v2_dir, "user_langs.json"), {}), {"4242": "tr"})
            self.assertEqual(_read_json(os.path.join(v2_dir, "search_stats.json"), {}), {"ozel-db.com": 17})

            # 3) Bozuk JSON dosyası durumunda veri kaybı olmadan vault'tan kurtarma
            with open(os.path.join(v2_dir, "users.json"), "w", encoding="utf-8") as f:
                f.write("{bozuk_json")
            rep3 = ensure_persistent_files(
                base_dir=v2_dir,
                vault_dir=vault_dir,
                backup_dir=os.path.join(v2_dir, "backups"),
            )
            self.assertEqual(rep3["users.json"], "restored_from_vault")
            self.assertIn("4242", _read_json(os.path.join(v2_dir, "users.json"), {}))

            # 4) Tamamen sıfır ilk kurulumda (önceki kasa yok) örnek DB + başlangıç VIP ID hazır gelmeli
            fresh_dir = os.path.join(sandbox, "fresh_bot")
            fresh_vault = os.path.join(sandbox, "fresh_vault")
            os.makedirs(fresh_dir, exist_ok=True)
            with open(os.path.join(fresh_dir, "data.sample.txt"), "w", encoding="utf-8") as f:
                f.write("https://outlook.com:demo:demo\n")
            rep4 = ensure_persistent_files(
                base_dir=fresh_dir,
                vault_dir=fresh_vault,
                backup_dir=os.path.join(fresh_dir, "backups"),
                initial_vip_ids=[777888],
                seed_sample_db=True,
            )
            self.assertEqual(rep4["data.txt"], "seeded_sample_db")
            self.assertEqual(rep4["premium_users.json"], "initialized")
            self.assertTrue(is_premium_user(777888, os.path.join(fresh_dir, "premium_users.json")))
            self.assertTrue(os.path.exists(os.path.join(fresh_dir, "data.txt")))

    def test_20_db_update_notification_and_join_request_union_merge(self) -> None:
        # 1) İlk açılışta mevcut DB başlangıç tabanı olarak kaydedilir (gereksiz bildirim gitmez)
        with open(self.db_path, "w", encoding="utf-8") as f:
            f.write("https://init.com:a:1\nhttps://init.com:b:2\nhttps://init.com:c:3\n")
        save_user_lang(101, "tr", self.langs_path, self.state_path)
        save_user_lang(202, "en", self.langs_path, self.state_path)
        register_user(101, "tr_uye", self.users_path)
        register_user(202, "en_uye", self.users_path)
        meta_path = os.path.join(self.temp_dir.name, "db_meta.json")
        fake_bot = MagicMock()

        res_init = check_and_notify_db_update(
            fake_bot,
            db_file=self.db_path,
            meta_file=meta_path,
            users_file=self.users_path,
            langs_file=self.langs_path,
            state_file=self.state_path,
            async_broadcast=False,
        )
        self.assertFalse(res_init["notified"])
        self.assertEqual(res_init["reason"], "baseline_initialized")
        self.assertEqual(fake_bot.send_message.call_count, 0)

        # 2) data.txt dosyasına yeni satırlar eklendiğinde tüm kullanıcılara kendi dilinde kalın bildirim gitmeli
        with open(self.db_path, "a", encoding="utf-8") as f:
            for i in range(5):
                f.write(f"https://yenidb.com:u{i}:p{i}\n")
        _db_lines_cache.clear()
        res_growth = check_and_notify_db_update(
            fake_bot,
            db_file=self.db_path,
            meta_file=meta_path,
            users_file=self.users_path,
            langs_file=self.langs_path,
            state_file=self.state_path,
            async_broadcast=False,
        )
        self.assertTrue(res_growth["notified"])
        self.assertEqual(res_growth["added_lines"], 5)
        self.assertEqual(res_growth["sent"], 2)
        sent_by_uid = {c.args[0]: c.args[1] for c in fake_bot.send_message.call_args_list}
        self.assertIn("+5", sent_by_uid[101])
        self.assertIn("Veritabanına", sent_by_uid[101])
        self.assertTrue(sent_by_uid[101].startswith("<b>") and sent_by_uid[101].endswith("</b>"))
        self.assertIn("+5", sent_by_uid[202])
        self.assertIn("New Database Update", sent_by_uid[202])

        # 3) Admin panelinden manuel DB Bildirimi Gönder butonu da çalışmalı
        fake_bot.reset_mock()
        save_user_lang(ADMIN_IDS[0], "tr", self.langs_path, self.state_path)
        admin_cb = MagicMock()
        admin_cb.id = "cb_ndb"
        admin_cb.from_user.id = ADMIN_IDS[0]
        admin_cb.from_user.username = "admin"
        admin_cb.message.chat.id = ADMIN_IDS[0]
        admin_cb.message.message_id = 771
        admin_cb.message.content_type = "text"
        admin_cb.message.document = None
        admin_cb.message.photo = None
        admin_cb.data = "admin_notify_db"
        handle_callback(
            admin_cb,
            bot_instance=fake_bot,
            db_file=self.db_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            cloud_file=self.cloud_path,
            state_file=self.state_path,
            users_file=self.users_path,
            payments_file=self.payments_path,
            join_requests_file=self.join_req_path,
            stats_file=self.stats_path,
            meta_file=meta_path,
        )
        self.assertEqual(fake_bot.send_message.call_count, 3)
        self.assertIn("3/3", fake_bot.edit_message_text.call_args.kwargs["text"])

        # 4) Yeniden başlatmada boş {} join_requests.json kasadaki kanal isteklerini ASLA silmemeli; birleşmeli
        with tempfile.TemporaryDirectory() as jbox:
            live_dir = os.path.join(jbox, "live")
            vault_dir = os.path.join(jbox, "vault")
            backup_dir = os.path.join(live_dir, "backups")
            os.makedirs(live_dir, exist_ok=True)
            os.makedirs(vault_dir, exist_ok=True)

            # Kasada 2 kanal (biri eski dict formatında), canlıda boş {} veya tek kanal var
            _atomic_write_json_raw(
                os.path.join(vault_dir, "join_requests.json"),
                {"5555": {"-1004334128912": 1700000001, "-1006073170988": 1700000002}},
            )
            _atomic_write_json_raw(os.path.join(live_dir, "join_requests.json"), {})
            rep_empty = ensure_persistent_files(
                base_dir=live_dir, vault_dir=vault_dir, backup_dir=backup_dir, seed_sample_db=False
            )
            self.assertEqual(rep_empty["join_requests.json"], "restored_from_vault")

            # Üçüncü kanalı da ekleyip canlıya sadece 1 kanal yazılsa bile union-merge tüm 3 kanalı korumalı
            _atomic_write_json_raw(
                os.path.join(live_dir, "join_requests.json"),
                {"5555": ["-1004403242787"]},
            )
            rep_merge = ensure_persistent_files(
                base_dir=live_dir, vault_dir=vault_dir, backup_dir=backup_dir, seed_sample_db=False
            )
            self.assertEqual(rep_merge["join_requests.json"], "merged_from_vault")
            check_bot = MagicMock()
            check_bot.get_chat_member.return_value = MagicMock(status="left")
            ok_all, err_all, missing_all = check_all_channels_membership(
                check_bot, 5555, REQUIRED_CHANNELS, os.path.join(live_dir, "join_requests.json")
            )
            self.assertTrue(ok_all)
            self.assertIsNone(err_all)
            self.assertEqual(missing_all, [])
            check_bot.get_chat_member.assert_not_called()

    def test_21_referral_vip_15_auto_grant_hidden_duration_and_admin_alert(self) -> None:
        inviter_id = 7001
        register_user(inviter_id, "davetci", self.users_path)
        save_user_lang(inviter_id, "tr", self.langs_path, self.state_path)
        for aid in ADMIN_IDS:
            save_user_lang(int(aid), "tr", self.langs_path, self.state_path)

        fake_bot = MagicMock()
        # Davet linki parse ve kendi kendini/mevcut kullanıcıyı davet reddi
        self.assertEqual(parse_referral_start_arg("/start ref_7001"), 7001)
        self.assertEqual(parse_referral_start_arg("/start@UltimateUlpSearchBot ref_7001"), 7001)
        self.assertIsNone(parse_referral_start_arg("/start"))

        # Referans ekranı 3 gün bilgisini kesinlikle içermemeli
        render_referral_screen(fake_bot, inviter_id, inviter_id, "tr", referrals_file=self.referrals_path)
        menu_msg = fake_bot.send_message.call_args.args[1]
        self.assertIn("0/15", menu_msg)
        self.assertIn("?start=ref_7001", menu_msg)
        self.assertNotIn("3 gün", menu_msg.lower())
        fake_bot.reset_mock()

        # İlk 14 referans: kullanıcıya 3 gün bilgisi SÖYLENMEMELİ, admin her referansta bildirim almalı
        for idx in range(1, 15):
            invited_uid = 8000 + idx
            msg = MagicMock()
            msg.text = f"/start ref_{inviter_id}"
            msg.from_user = MagicMock(id=invited_uid, username=f"arkadas{idx}")
            msg.chat = MagicMock(id=invited_uid)
            handle_start(
                msg,
                bot_instance=fake_bot,
                users_file=self.users_path,
                langs_file=self.langs_path,
                premium_file=self.premium_path,
                state_file=self.state_path,
                referrals_file=self.referrals_path,
            )
            self.assertFalse(is_premium_user(inviter_id, self.premium_path))

            sent_to_inviter = [
                c.args[1] for c in fake_bot.send_message.call_args_list if c.args[0] == inviter_id
            ]
            sent_to_admin = [
                c.args[1] for c in fake_bot.send_message.call_args_list if c.args[0] == ADMIN_IDS[0]
            ]
            self.assertEqual(len(sent_to_inviter), 1)
            self.assertIn(f"{idx}/15", sent_to_inviter[0])
            self.assertNotIn("3 gün", sent_to_inviter[0].lower())
            self.assertEqual(len(sent_to_admin), 1)
            self.assertIn(f"{idx}/15", sent_to_admin[0])
            self.assertIn("7001", sent_to_admin[0])
            self.assertIn(str(invited_uid), sent_to_admin[0])
            fake_bot.reset_mock()

        # Mevcut bir kullanıcının tekrar /start ref_7001 atması referansı artırmamalı
        dup_msg = MagicMock()
        dup_msg.text = f"/start ref_{inviter_id}"
        dup_msg.from_user = MagicMock(id=8001, username="arkadas1")
        dup_msg.chat = MagicMock(id=8001)
        handle_start(
            dup_msg,
            bot_instance=fake_bot,
            users_file=self.users_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            state_file=self.state_path,
            referrals_file=self.referrals_path,
        )
        self.assertEqual(get_referral_status(inviter_id, self.referrals_path)["progress"], 14)
        self.assertFalse(is_premium_user(inviter_id, self.premium_path))
        fake_bot.reset_mock()

        # 15. referans geldiğinde OTOMATİK 3 günlük VIP verilmeli, kullanıcıya 3 günlük VIP bildirimi ve admine bildirim gitmeli
        final_msg = MagicMock()
        final_msg.text = f"/start ref_{inviter_id}"
        final_msg.from_user = MagicMock(id=8015, username="arkadas15")
        final_msg.chat = MagicMock(id=8015)
        handle_start(
            final_msg,
            bot_instance=fake_bot,
            users_file=self.users_path,
            langs_file=self.langs_path,
            premium_file=self.premium_path,
            state_file=self.state_path,
            referrals_file=self.referrals_path,
        )
        self.assertTrue(is_premium_user(inviter_id, self.premium_path))
        vip_rec = load_premium_records(self.premium_path)[str(inviter_id)]
        rem_sec = float(vip_rec["expires_at"]) - time.time()
        self.assertGreater(rem_sec, 2.9 * 86400)
        self.assertLess(rem_sec, 3.1 * 86400)

        inviter_unlock_msgs = [
            c.args[1] for c in fake_bot.send_message.call_args_list if c.args[0] == inviter_id
        ]
        admin_unlock_msgs = [
            c.args[1] for c in fake_bot.send_message.call_args_list if c.args[0] == ADMIN_IDS[0]
        ]
        self.assertEqual(len(inviter_unlock_msgs), 1)
        self.assertIn("15/15", inviter_unlock_msgs[0])
        self.assertIn("3 Günlük VIP", inviter_unlock_msgs[0])
        self.assertEqual(len(admin_unlock_msgs), 1)
        self.assertIn("15/15", admin_unlock_msgs[0])
        self.assertIn("3 Günlük VIP", admin_unlock_msgs[0])


def run_tests() -> bool:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestUlpSearcherBot)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    if "--test" in sys.argv:
        success = run_tests()
        sys.exit(0 if success else 1)
    persist_report = ensure_persistent_files()
    logger.info("Kalıcı veri kontrolü tamamlandı: %s", persist_report)
    user_state.update(load_user_states(USER_STATE_FILE))
    logger.info("Ulp Searcher Bot başlatılıyor (kalıcı kullanıcılar: %s)...", len(_read_json_ref(USERS_FILE, {})))
    try:
        db_init_report = check_and_notify_db_update(bot, async_broadcast=True)
        if db_init_report.get("notified"):
            logger.info("Yeni veritabanı değişikliği tespit edildi, kullanıcılara bildirim başlatıldı: %s", db_init_report)
    except Exception as exc:
        logger.warning("Açılış DB güncelleme kontrolü uyarısı: %s", exc)
    _start_db_watcher_thread(bot, interval_sec=30.0)
    bot.infinity_polling(
        timeout=20,
        long_polling_timeout=20,
        skip_pending=False,
        allowed_updates=["message", "callback_query", "chat_join_request", "chat_member"],
    )
