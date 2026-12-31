"""
Sınav Haftası — Genel Odak, Uyku Disiplini & Çoklu Cihaz Kilit Sistemi
Merkezi Konfigürasyon, Dinamik Blok Üretici, Çalışma Stilleri ve Kara/Beyaz Listeler.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

# Klasör Yolları
DESKTOP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = DESKTOP_DIR.parent
DATA_DIR = DESKTOP_DIR / "data"
REPORTS_DIR = PROJECT_ROOT / "reports"
ASSETS_DIR = DESKTOP_DIR / "assets"
DB_PATH = DATA_DIR / "sinav_haftasi.sqlite3"
APK_PATH = PROJECT_ROOT / "android_app" / "releases" / "SinavHaftasi-Universal.apk"

# Ağ Portları (Ortam değişkeni ile özelleştirilebilir; varsayılan 8765 / 8766)
API_HOST = "0.0.0.0"
API_PORT = int(os.environ.get("SINAV_API_PORT", "8765"))
UDP_DISCOVERY_PORT = int(os.environ.get("SINAV_UDP_PORT", "8766"))
DISCOVERY_MAGIC = "SINAV_HAFTASI_BEACON_V1"

# Windows Görev / Başlangıç / Güvenlik Duvarı İsimleri
TASK_WAKE_NAME = "SinavHaftasi_AutoWake"
STARTUP_REG_NAME = "SinavHaftasiFocusApp"
FIREWALL_RULE_TCP = "SinavHaftasi_API_TCP_8765"
FIREWALL_RULE_UDP = "SinavHaftasi_UDP_8766"

# Hazır Çalışma Stili Şablonları
STUDY_STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "hardcore_90_15": {
        "label": "Hardcore Kamp (90 dk Derin Odak / 15 dk Mola)",
        "focus_min": 90,
        "break_min": 15,
        "lunch_enabled": True,
        "lunch_start": "12:00",
        "lunch_min": 60,
    },
    "academic_60_10": {
        "label": "Dengeli Akademik (60 dk Odak / 10 dk Mola)",
        "focus_min": 60,
        "break_min": 10,
        "lunch_enabled": True,
        "lunch_start": "12:30",
        "lunch_min": 60,
    },
    "pomodoro_50_10": {
        "label": "Uzun Pomodoro (50 dk Odak / 10 dk Mola)",
        "focus_min": 50,
        "break_min": 10,
        "lunch_enabled": True,
        "lunch_start": "13:00",
        "lunch_min": 60,
    },
    "classic_25_5": {
        "label": "Klasik Pomodoro (25 dk Odak / 5 dk Mola)",
        "focus_min": 25,
        "break_min": 5,
        "lunch_enabled": True,
        "lunch_start": "12:30",
        "lunch_min": 45,
    },
    "custom": {
        "label": "Özel Stil (Süreleri Kendim Belirleyeceğim)",
        "focus_min": 90,
        "break_min": 15,
        "lunch_enabled": True,
        "lunch_start": "12:00",
        "lunch_min": 60,
    },
}


@dataclass(frozen=True)
class CampProfile:
    """Kullanıcının kendi tarihlerine ve çalışma stiline göre özelleştirdiği kamp profili."""
    camp_name: str
    start_date: date
    end_date: date
    style_key: str
    focus_minutes: int
    break_minutes: int
    day_start_time: time      # Örn: 07:00
    day_end_time: time        # Örn: 19:00
    lunch_enabled: bool
    lunch_start_time: time    # Örn: 12:00
    lunch_minutes: int        # Örn: 60
    morning_alarm_enabled: bool
    alarm_time: time          # Örn: 06:00 (PC 5 dk önce WakeToRun ile uyanır)
    morning_routine_enabled: bool
    mandatory_sleep_enabled: bool
    sleep_time: time          # Örn: 23:00 (30 dk önce uyarı çıkar)
    total_jokers: int         # Kamp boyunca toplam 15 dk Acil Joker hakkı
    configured: bool          # Kullanıcı ilk kurulum sihirbazını onayladı mı?

    @property
    def total_days(self) -> int:
        return max(1, (self.end_date - self.start_date).days + 1)

    @property
    def wake_time(self) -> time:
        dt = datetime.combine(date(2027, 1, 1), self.alarm_time) - timedelta(minutes=5)
        if dt.date() < date(2027, 1, 1):
            return time(0, 0, 0)
        return dt.time()

    @property
    def sleep_warning_time(self) -> time:
        dt = datetime.combine(date(2027, 1, 2), self.sleep_time) - timedelta(minutes=30)
        return dt.time()

    @property
    def camp_start_dt(self) -> datetime:
        first_t = self.wake_time if self.morning_alarm_enabled else self.day_start_time
        return datetime.combine(self.start_date, first_t)

    @property
    def camp_end_dt(self) -> datetime:
        return datetime.combine(self.end_date, self.day_end_time)


def default_camp_profile() -> CampProfile:
    tomorrow = date.today() + timedelta(days=1)
    end_d = tomorrow + timedelta(days=6)  # Varsayılan 7 günlük Sınav Haftası
    return CampProfile(
        camp_name="Sınav Haftası Odak Kampı",
        start_date=tomorrow,
        end_date=end_d,
        style_key="hardcore_90_15",
        focus_minutes=90,
        break_minutes=15,
        day_start_time=time(7, 0),
        day_end_time=time(19, 0),
        lunch_enabled=True,
        lunch_start_time=time(12, 0),
        lunch_minutes=60,
        morning_alarm_enabled=True,
        alarm_time=time(6, 0),
        morning_routine_enabled=True,
        mandatory_sleep_enabled=True,
        sleep_time=time(23, 0),
        total_jokers=2,
        configured=False,
    )


@dataclass(frozen=True)
class ScheduledSlot:
    slot_type: str        # "STUDY" | "BREAK" | "LUNCH_BREAK"
    block_index: int      # STUDY blokları için 1..N, molalar için 0
    label: str
    start_time: time
    end_time: time
    duration_min: int


def build_daily_schedule(profile: CampProfile) -> list[ScheduledSlot]:
    """
    Seçilen çalışma başlangıç/bitiş saatleri, odak/mola süreleri ve öğle arasına göre
    günün tam blok çizelgesini otomatik ve boşluksuz olarak üretir.
    """
    base_day = date(2027, 1, 1)
    cur_dt = datetime.combine(base_day, profile.day_start_time)
    day_end_dt = datetime.combine(base_day, profile.day_end_time)
    if day_end_dt <= cur_dt:
        day_end_dt = cur_dt + timedelta(hours=8)

    focus_min = max(15, min(180, int(profile.focus_minutes)))
    break_min = max(5, min(45, int(profile.break_minutes)))
    min_tail_study_min = max(15, min(25, focus_min // 2))

    lunch_start_dt = datetime.combine(base_day, profile.lunch_start_time)
    lunch_end_dt = lunch_start_dt + timedelta(minutes=max(20, int(profile.lunch_minutes)))
    use_lunch = (
        profile.lunch_enabled
        and cur_dt < lunch_start_dt < day_end_dt
        and lunch_end_dt < day_end_dt
    )
    lunch_placed = not use_lunch

    slots: list[ScheduledSlot] = []
    block_idx = 0

    while cur_dt < day_end_dt:
        # Öğle molası zamanı geldiyse veya çok yaklaştıysa öğle molasını yerleştir
        if not lunch_placed and cur_dt >= lunch_start_dt:
            actual_l_end = min(day_end_dt, cur_dt + timedelta(minutes=profile.lunch_minutes))
            dur = int((actual_l_end - cur_dt).total_seconds() // 60)
            if dur > 0:
                slots.append(
                    ScheduledSlot(
                        "LUNCH_BREAK",
                        0,
                        "Yemek & Dinlenme Arası",
                        cur_dt.time(),
                        actual_l_end.time(),
                        dur,
                    )
                )
            cur_dt = actual_l_end
            lunch_placed = True
            continue

        # Sonraki sınır (öğle arası veya gün sonu)
        limit_dt = lunch_start_dt if (not lunch_placed and cur_dt < lunch_start_dt) else day_end_dt
        avail_min = int((limit_dt - cur_dt).total_seconds() // 60)

        if avail_min < min_tail_study_min:
            if not lunch_placed and limit_dt == lunch_start_dt:
                # Öğle arasına çok kısa süre kaldıysa doğrudan öğle arasını başlat
                actual_l_end = min(day_end_dt, lunch_start_dt + timedelta(minutes=profile.lunch_minutes))
                dur = int((actual_l_end - cur_dt).total_seconds() // 60)
                if dur > 0:
                    slots.append(
                        ScheduledSlot(
                            "LUNCH_BREAK",
                            0,
                            "Yemek & Dinlenme Arası",
                            cur_dt.time(),
                            actual_l_end.time(),
                            dur,
                        )
                    )
                cur_dt = actual_l_end
                lunch_placed = True
                continue
            else:
                break

        study_dur = min(focus_min, avail_min)
        study_end = cur_dt + timedelta(minutes=study_dur)
        block_idx += 1
        label = (
            f"Blok {block_idx} — Derin Odak"
            if study_dur >= focus_min
            else f"Blok {block_idx} — Pekiştirme ({study_dur} dk)"
        )
        slots.append(
            ScheduledSlot(
                "STUDY",
                block_idx,
                label,
                cur_dt.time(),
                study_end.time(),
                study_dur,
            )
        )
        cur_dt = study_end

        # Sonrasında mola sığıyor mu kontrol et
        rem_to_limit = int((limit_dt - cur_dt).total_seconds() // 60)
        if rem_to_limit >= (break_min + min_tail_study_min):
            brk_end = cur_dt + timedelta(minutes=break_min)
            slots.append(
                ScheduledSlot(
                    "BREAK",
                    0,
                    "Kısa Mola",
                    cur_dt.time(),
                    brk_end.time(),
                    break_min,
                )
            )
            cur_dt = brk_end
        elif not lunch_placed and limit_dt == lunch_start_dt:
            # Öğle molasına bağla
            cur_dt = lunch_start_dt
        else:
            # Gün sonuna çok az kaldıysa bitir veya son kısa blok yap
            if rem_to_limit < min_tail_study_min:
                break

    return slots


# Sabah Rutini Adımları (Alarm kapandıktan ders başlangıcına kadar)
MORNING_ROUTINE_STEPS = [
    {
        "id": "hygiene",
        "title": "Su içme, tuvalet ve yüz yıkama",
        "duration_sec": 10 * 60,
        "minimal_only": False,
    },
    {
        "id": "sport",
        "title": "Kısa Spor",
        "duration_sec": 15 * 60,
        "minimal_only": True,  # Ekranda yalnızca sayaç ve "Kısa Spor" başlığı yazar
    },
    {
        "id": "tea_desk",
        "title": "Çay/kahve koyma, masayı hazırlama",
        "duration_sec": 15 * 60,
        "minimal_only": False,
    },
    {
        "id": "buffer",
        "title": "Ders Başlangıcına Hazırlık Süresi",
        "duration_sec": 20 * 60,
        "minimal_only": False,
    },
]

# Sabit Güvenlik & Denetim Parametreleri
MANDATORY_SLEEP_GRACE_SEC = 60
EMERGENCY_JOKER_DURATION_SEC = 15 * 60
SAFE_EXIT_HOLD_SECONDS = 20

CHECKIN_MIN_INTERVAL_SEC = 20 * 60
CHECKIN_MAX_INTERVAL_SEC = 35 * 60
IDLE_TRIGGER_SEC = 10 * 60
CHECKIN_RESPONSE_TIMEOUT_SEC = 45

FIREFOX_HEARTBEAT_TIMEOUT_SEC = 15
ALARM_MUTE_DURATION_SEC = 90
ALARM_MATH_QUESTION_COUNT = 5

DEFAULT_SUBJECTS = [
    "Analiz",
    "Lineer Cebir",
    "Diferansiyel Denklemler",
    "Olasılık ve İstatistik",
    "Fizik",
    "Veri Yapıları & Algoritmalar",
    "Ayrık Matematik",
    "Genel Tekrar",
]

SPOTIFY_FOCUS_PRESETS = [
    ("Vivaldi & Barok Odak", "spotify:playlist:37i9dQZF1DWWEJlAGA9gs0"),
    ("Derin Odak (Enstrümantal)", "spotify:playlist:37i9dQZF1DWZeKCadgRdKQ"),
    ("Klasik Okuma & Çalışma", "spotify:playlist:37i9dQZF1DX9sIqqvKsjG8"),
    ("Yoğun Konsantrasyon Piyano", "spotify:playlist:37i9dQZF1DX4sWSpwq3LiO"),
]

# Ortak Mat Siyah / Grafit Koyu Tema Renk Paleti
THEME_COLORS = {
    "bg_main": "#0D0E11",
    "bg_card": "#16181E",
    "border": "#252830",
    "text_primary": "#E4E6EB",
    "text_secondary": "#8B90A0",
    "emerald": "#2E8B57",
    "crimson": "#C0392B",
    "amber": "#D48806",
}

# ==============================================================================
# BEYAZ LİSTE VE KARA LİSTE (BİREBİR KORUNMUŞTUR — DOKUNULMADI)
# ==============================================================================

WHITELISTED_PROCESSES = {
    # Sistem & Geliştirme/Çalışma
    "explorer.exe", "dwm.exe", "taskhostw.exe", "sihost.exe", "ctfmon.exe",
    "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
    "applicationframehost.exe", "systemsettings.exe", "audiodg.exe", "conhost.exe",
    "python.exe", "pythonw.exe",
    # İzinli Çalışma Uygulamaları (Tarayıcılara YALNIZCA Kamp Web Eklentisi aktifken izin verilir!)
    "firefox.exe", "chrome.exe", "msedge.exe", "brave.exe", "opera.exe", "opera_gx.exe", "vivaldi.exe",
    "spotify.exe",       # Odak müziği
    "whatsapp.exe",      # Ders notları için
    "whatsapp.root.exe",
    "gemini.exe",        # Gemini masaüstü uygulaması
    # PDF Okuyucular ve Not Araçları
    "acrord32.exe", "acrobat.exe", "sumatrapdf.exe", "foxitpdfreader.exe",
    "foxitreader.exe", "okular.exe", "xournalpp.exe", "obsidian.exe",
    "notepad.exe", "notepad++.exe", "calc.exe", "calculatorapp.exe",
    "winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe",
}

# Kamp Web Eklentisini destekleyen tarayıcılar (STUDY modunda eklenti heartbeat gönderdiği sürece izin verilir;
# eklentisiz açılan tarayıcılar 12 sn içinde otomatik kapatılır veya sayacı durdurur!)
SUPPORTED_EXTENSION_BROWSERS: dict[str, tuple[str, str]] = {
    "firefox.exe": ("firefox", "Mozilla Firefox"),
    "waterfox.exe": ("firefox", "Waterfox"),
    "librewolf.exe": ("firefox", "LibreWolf"),
    "zen.exe": ("firefox", "Zen Browser"),
    "floorp.exe": ("firefox", "Floorp"),
    "chrome.exe": ("chrome", "Google Chrome"),
    "msedge.exe": ("edge", "Microsoft Edge"),
    "brave.exe": ("brave", "Brave Browser"),
    "opera.exe": ("opera", "Opera Browser"),
    "opera_gx.exe": ("opera", "Opera GX"),
    "vivaldi.exe": ("vivaldi", "Vivaldi Browser"),
    "chromium.exe": ("chrome", "Chromium Browser"),
    "arc.exe": ("chrome", "Arc Browser"),
}

BLACKLISTED_PROCESSES = {
    # Eklenti Desteklemeyen / Kaçış Tarayıcıları (Anında kapatılır)
    "tor.exe": "Tor Browser",
    "iexplore.exe": "Internet Explorer",
    # Sohbet / Eğlence / Yayın
    "discord.exe": "Discord",
    "telegram.exe": "Telegram",
    "twitch.exe": "Twitch",
    "netflix.exe": "Netflix",
    "tiktok.exe": "TikTok",
    "instagram.exe": "Instagram",
    "stremio.exe": "Stremio",
    "qbittorrent.exe": "qBittorrent",
    "utorrent.exe": "uTorrent",
    # Oyun Başlatıcıları (Steam, Epic, Riot, EA, Ubisoft, Battle.net, Xbox vb.)
    "steam.exe": "Steam",
    "steamwebhelper.exe": "Steam Web Helper",
    "epicgameslauncher.exe": "Epic Games Launcher",
    "riotclientservices.exe": "Riot Client",
    "riotclientux.exe": "Riot Client",
    "leagueclient.exe": "League of Legends",
    "leagueclientux.exe": "League of Legends",
    "valorant.exe": "VALORANT",
    "valorant-win64-shipping.exe": "VALORANT",
    "eadesktop.exe": "EA Desktop App",
    "eabackgroundservice.exe": "EA App",
    "origin.exe": "EA Origin",
    "upc.exe": "Ubisoft Connect",
    "ubisoftconnect.exe": "Ubisoft Connect",
    "battle.net.exe": "Blizzard Battle.net",
    "galaxyclient.exe": "GOG Galaxy",
    "xboxpcapp.exe": "Xbox App",
    "xboxapp.exe": "Xbox App",
    "playnite.desktopapp.exe": "Playnite",
    "cs2.exe": "Counter-Strike 2",
    "dota2.exe": "Dota 2",
    "genshinimpact.exe": "Genshin Impact",
    "minecraftlauncher.exe": "Minecraft Launcher",
    "javaw.exe": "Minecraft / Java Oyun",
    "robloxplayerbeta.exe": "Roblox",
    "gtavlauncher.exe": "GTA V Launcher",
    "gta5.exe": "GTA V",
    "playgtav.exe": "GTA V",
    "launcher.exe": "Rockstar Games Launcher",
    "rockstarservice.exe": "Rockstar Games",
}

ALARM_TYPING_TEXTS = [
    "Bugün belirlediğim çalışma kampının kritik bir günü ve masaya tam odakla oturmaya hazırım.",
    "Bahane üretmek yok; her derin odak bloğu sınav ve hedef başarımı doğrudan belirleyecek.",
    "Uykumu aldım, zihnim açık ve bugün planlanan tüm ders bloklarını eksiksiz tamamlayacağım.",
    "Disiplin, anlık isteklere değil belirlediğim hedefe sadık kalmaktır; şimdi çalışma zamanı.",
    "Telefon kilitli, dikkat dağıtıcılar kapalı, yalnızca önümdeki derse ve çözümlere odaklanıyorum.",
]
