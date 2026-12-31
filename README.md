# Kamp — Çoklu Cihaz Odak, Uyku Disiplini & Kilit Sistemi

**Kamp**, vize, final, bütünleme, YKS, KPSS, TUS, ALES veya yoğun proje dönemlerinde dikkat dağıtıcıları sıfıra indirmek için tasarlanmış; **Windows bilgisayar**, **tüm modern web tarayıcıları (Chrome, Edge, Brave, Opera, Vivaldi, Firefox)** ve **tüm Android telefonlar** arasında yerel ağ (LAN) üzerinden gerçek zamanlı senkronize çalışan açık kaynaklı bir disiplin ve derin odak ekosistemidir.

İstediğiniz **tarih aralığını** (örn. 3 günlük Vize, 7 günlük Final, 10 günlük Büt, 30 günlük Maraton) ve **çalışma stilini** (90/15 Hardcore Kamp, 60/10 Akademik, 50/10 veya 25/5 Pomodoro ya da tamamen özel süreler) tek ekrandan seçerek kendi kampınızı oluşturabilirsiniz.

---

## Öne Çıkan Özellikler

### 1. Esnek Kamp Planlayıcı & Çalışma Stilleri
- **Serbest Tarih Seçimi:** İstediğiniz başlangıç ve bitiş tarihini seçin; hemen bugün başlatın veya ileri bir tarih için geri sayımlı **PRE-CAMP** modunda kurup tüm cihazları önceden test edin.
- **Hazır & Özel Çalışma Stilleri:**
  - **Hardcore Kamp:** `90 dk Derin Odak / 15 dk Mola`
  - **Dengeli Akademik:** `60 dk Odak / 10 dk Mola`
  - **Uzun Pomodoro:** `50 dk Odak / 10 dk Mola`
  - **Klasik Pomodoro:** `25 dk Odak / 5 dk Mola`
  - **Özel Stil:** Odak süresi, mola süresi, günlük başlangıç/bitiş saatleri ve yemek molasını tamamen kendiniz belirleyin.
- **Kural Kilidi:** Kamp aktifleştiğinde (`CAMP_ACTIVE`) test araçları gizlenir ve kamp bitene kadar tarih/stil kuralları gevşetilemez.

### 2. Bilgisayar Disiplini (Windows 10 / 11)
- **Akıllı Çoklu Tarayıcı & Uygulama Koruması (`psutil`):**
  - `STUDY` modunda Discord, Steam, Epic Games, Riot Client, VALORANT, League of Legends, EA App, qBittorrent, Tor vb. oyun/eğlence süreçleri açıldığı an otomatik kapatılır ve ihlal kaydedilir.
  - Tarayıcılarda (**Chrome, Edge, Brave, Opera, Vivaldi, Firefox**) yalnızca **Kamp Web Eklentisi** yüklü ve aktif sinyal gönderen tarayıcıya izin verilir; eklentisiz açılan ikincil tarayıcılar otomatik kapatılır.
- **Çalışma Beyaz Listesi:** PDF okuyucular, Obsidian/Office/not araçları, Gemini, WhatsApp (ders notları için), Spotify ve odak eklentisi aktif tarayıcınız serbesttir.
- **Karşılıklı Watchdog (Bekçi Süreci):** `STUDY` modundayken uygulama Görev Yöneticisi'nden zorla kapatılırsa `watchdog.py` 2 saniye içinde yeniden başlatır ve ihlal kaydı düşer.
- **Periyodik "Hâlâ Çalışıyor musun?" Denetimi:** Rastgele 20–35 dakikada bir veya 10 dakikalık fare/klavye hareketsizliğinde onay penceresi açılır. 45 saniye içinde onay verilmezse uyarı çalar, **ders sayacı olduğu saniyede dondurulur** ve ihlal yazılır.
- **Her Zaman Üstte Mini Bar:** Ekran köşesinde kalan süreyi, seçili dersi, kamp yüzdesini ve Spotify çal/duraklat tuşunu gösteren minimal mat siyah çubuk.
- **Acil Durum Jokeri & Yüksek Sürtünmeli Kurtarma:** Kamp boyunca belirlediğiniz sayıda `15 dakikalık Acil Joker` hakkı vardır. Kritik teknik durumlar dışında çarpı (`X`) ile çıkış yoktur (acil çıkış için gerekçe yazma + 20 saniye kesintisiz basılı tutma gerekir).

### 3. Uyku Disiplini & İki Aşamalı Hoparlör Alarmı (Opsiyonel / Ayarlanabilir)
- **Bluetooth & Kulaklık Tuzağı Koruması:** Sabah alarmından önce Windows COM `IPolicyConfig` ile ses çıkışı otomatik olarak dahili/masaüstü hoparlöre geçirilir ve `pycaw` ile ses `%100`'e kilitlenir.
- **İki Aşamalı Alarm Kapatma:** İlk buton sesi yalnızca **90 saniye** geçici susturur (erteleme değil). Alarmı tamamen kapatmak için **5 rastgele matematik sorusunu** doğru çözmek veya **disiplin metnini yapıştırma olmadan hatasız yazmak** zorunludur.
- **Sabah Rutini & Gece Zorunlu Uyku:** Alarm sonrası süre kilitli sabah rutini (`Su/Yüz` → `Kısa Spor` → `Masa Hazırlığı`) ve gece uyku saatinden 30 dk önce uyarı + otomatik S3 Uyku (`WakeToRun` sabah otomatik PC uyandırma) desteği.

### 4. Çapraz Tarayıcı Manifest V3 Odak Eklentisi (Chrome, Edge, Brave, Opera, Vivaldi, Firefox)
- **Tüm Tarayıcılarla Uyumlu:** Hem Chromium (`service_worker.js`) hem de Firefox (`background.scripts`) Manifest V3 standartlarını tek pakette destekler.
- **Hazır Kapsamlı Kara Liste:** Sosyal medya, dizi/yayın platformları, sözlük/forumlar, haber/spor/bahis, oyun, alışveriş siteleri ve uygunsuz URL anahtar kelimeleri gömülü gelir; tek tek site eklemenize gerek yoktur.
- **Akıllı YouTube Odak Modu:** `youtube.com/shorts/*` adresleri anında engellenir; normal ders ve konu anlatımı videoları serbesttir ancak sayfadaki Shorts rafları, yan öneriler ve yorumlar CSS ile tamamen gizlenir.
- **15 Saniye Heartbeat Koruması:** `STUDY` modunda tarayıcı açıkken eklenti devre dışı bırakılırsa 15 saniye içinde masaüstünde kırmızı uyarı açılır ve ders sayacı durdurulur.

### 5. Evrensel Android Uygulaması (Tüm Android Cihazlarla Uyumlu)
- **Tam Marka Uyumu (Android 8.0 – Android 15+):** **Samsung (One UI)**, **Xiaomi / Redmi / POCO (HyperOS & MIUI)**, **Google Pixel**, **OPPO / Realme / OnePlus (ColorOS & OxygenOS)**, **Vivo / iQOO**, **Huawei / Honor (EMUI & MagicOS)**, **Motorola**, **Nothing**, **ASUS** ve diğer tüm Android telefonlarla çalışır.
- **Dinamik Marka Rehberi & Başlatıcı Algılama:** Telefonun markasını, varsayılan ana ekran başlatıcısını (Launcher), telefon çeviricisini (Dialer) ve klavyesini otomatik algılar; markaya özel pil/arka plan koruma ekranına doğrudan yönlendirir.
- **DHCP Korumalı Otomatik Ağ Keşfi (UDP 8766):** Aynı Wi-Fi ağındayken bilgisayarın IP adresi değişse bile PC'yi otomatik bulup eşleşir (ek olarak QR kod ve manuel IP desteği vardır).
- **Tam Ekran Kilit & Bağlantı Kopma Koruması:** `STUDY` modunda telefonda yalnızca kalan ders süresi, seçili ders adı ve **Telefon / Arama Yap** kısayolu görünür. Sosyal medya, tarayıcılar, oyunlar ve Sistem Ayarları açıldığı an geri atılır. Telefonun Wi-Fi bağlantısı kapatılsa bile son bilinen blok bitiş saatine kadar kilit açılmaz.
- **Telefon Aramaları İstisnası:** Gelen ve giden telefon görüşmelerinde kilit katmanı otomatik olarak ince bir üst şeride küçülür; arama bittiğinde tam ekran kilit geri döner.

### 6. Görsel Ödül Matrisi & Otomatik Sonlandırma
- GitHub katkı grafiği mantığında dinamik **Blok Matrisi** (tamamlanan bloklar mat zümrüt `#2E8B57`, uyarı/joker `#D48806`, ihlal `#C0392B`) ve ders bazlı çalışma dağılımı.
- Kamp bitiş saatinde (`POST-CAMP`) otomatik olarak:
  1. Final raporu `reports/` klasörüne `.json` ve `.html` olarak kaydedilir,
  2. Windows Task Scheduler uyandırma görevi ve Startup kaydı temizlenir,
  3. Zorunlu gece uykusu kapatılır,
  4. Android telefon ve tarayıcı kilitleri açılır ve telefonda tek tuşla Device Admin kaldırma butonu görünür.

---

## Mimari ve Klasör Yapısı

```text
kamp/
├── BASLAT_SINAV_HAFTASI.bat          # Tek tıkla kurulum (.venv) ve masaüstü uygulamasını başlatır
├── KURULUM_WINDOWS_YONETICI.bat      # Güvenlik duvarı (8765/8766), Wake Timers ve Startup kurulumu
├── desktop_app/                      # Python 3.11+ & PySide6 Masaüstü Uygulaması + FastAPI + Watchdog
├── browser_extension/                # Chrome, Edge, Brave, Opera, Vivaldi & Firefox MV3 Eklentisi
│   └── dist/
│       ├── kamp_extension_chromium.zip
│       └── kamp_extension_firefox.xpi
├── android_app/                      # Evrensel Kotlin / Jetpack Compose Android Projesi
│   └── releases/
│       └── SinavHaftasi-Universal.apk # Doğrudan kuruluma hazır imzalı evrensel Android APK
└── .github/workflows/build-apk.yml   # GitHub Actions otomatik APK derleme iş akışı
```

---

## Kurulum Rehberi (3 Adımda Başlangıç)

### Gereksinimler
- **Bilgisayar:** Windows 10 veya Windows 11, [Python 3.11+](https://www.python.org/downloads/) ve favori web tarayıcınız (Chrome, Edge, Brave, Opera, Vivaldi veya Firefox).
- **Telefon:** Android 8.0 (API 26) veya üzeri herhangi bir Android telefon (PC ile aynı yerel ağ / Wi-Fi üzerinde).

### 1. Windows Masaüstü Kurulumu
1. Depoyu indirin veya klonlayın:
   ```bash
   git clone https://github.com/Rimekami/kamp.git
   cd kamp
   ```
2. **`KURULUM_WINDOWS_YONETICI.bat`** dosyasına çift tıklayıp yönetici onayını verin. *(İlk çalıştırmada Python sanal ortamını otomatik kurar, güç planı uyandırma zamanlayıcılarını açar ve yerel ağ için `TCP 8765` + `UDP 8766` güvenlik duvarı izinlerini ekler).*
3. **`BASLAT_SINAV_HAFTASI.bat`** dosyasına çift tıklayarak uygulamayı açın.
4. Açılan **Kamp Tarih Aralığı & Çalışma Stili Kurulumu** penceresinden kendi sınav tarihlerinizi, çalışma/mola sürenizi ve ders listenizi seçip kaydedin.

### 2. Web Tarayıcı Eklentisi Kurulumu

#### A) Chrome / Brave / Microsoft Edge / Opera / Vivaldi İçin
1. Tarayıcınızın eklenti yönetim sayfasını açın:
   - **Chrome:** `chrome://extensions`
   - **Edge:** `edge://extensions`
   - **Brave:** `brave://extensions`
   - **Opera:** `opera://extensions`
   - **Vivaldi:** `vivaldi://extensions`
2. Sağ üstten (Edge'de sol alttan) **Geliştirici Modu (Developer Mode)** anahtarını açın.
3. **"Paketlenmemiş öğe yükle" (Load unpacked)** butonuna tıklayın ve proje içindeki **`browser_extension`** klasörünü seçin.
4. Eklenti kartındaki **Detaylar (Details)** butonuna girip **"Gizli modda izin ver" / "InPrivate modunda izin ver"** seçeneğini açın.

#### B) Mozilla Firefox İçin
1. Adres çubuğuna `about:debugging#/runtime/this-firefox` yazın.
2. **"Geçici Eklenti Yükle..."** butonuna tıklayıp `browser_extension/manifest.json` dosyasını seçin *(Firefox Developer Edition / ESR üzerinde `browser_extension/dist/kamp_extension_firefox.xpi` paketini kalıcı olarak da yükleyebilirsiniz)*.
3. `about:addons` sayfasından eklentiye tıklayıp **"Gizli pencerelerde çalışmasına izin ver"** ayarını **İzin ver** yapın.

### 3. Android APK Kurulumu (Samsung, Xiaomi, Pixel, Oppo, Vivo, Huawei vb.)
1. Telefonunuzu bilgisayarınızla aynı Wi-Fi ağına bağlayın.
2. Masaüstü uygulamasının sağ panelindeki **QR Kodu** telefon kamerasıyla okutun (veya telefon tarayıcısından `http://<PC_IP_ADRESI>:8765/pair` adresine girin) ve **`SinavHaftasi-Universal.apk`** dosyasını indirip kurun *(dosyaya doğrudan `android_app/releases/SinavHaftasi-Universal.apk` veya GitHub Releases sekmesinden de ulaşabilirsiniz)*.
3. Uygulamayı açtığınızda `UDP 8766` üzerinden bilgisayarınızı otomatik bulur.
4. Uygulama ana ekranındaki **5 maddelik Cihaz Kurulum Kontrol Listesini** tamamlayın:
   - **Üstte Gösterme İzni**
   - **Erişilebilirlik Servisi** *(Android 13/14/15 cihazlarda "Kısıtlanmış Ayar" uyarısı çıkarsa: Telefon **Ayarlar → Uygulamalar → Sınav Haftası** ekranına gidip sağ üstteki `⋮` menüsünden **"Kısıtlanmış ayarlara izin ver"** seçeneğine dokunun, ardından Erişilebilirlik'ten servisi açın).*
   - **Cihaz Yöneticisi (Device Admin)**
   - **Pil Kısıtlamasını Kaldırma (Kısıtlanmamış / Unrestricted)**
   - **Markaya Özel Arka Plan / Otomatik Başlatma İzni** *(Uygulama telefon markanızı otomatik algılayarak ilgili ayar ekranını açar).*

---

## Kaynak Koddan Android APK Derleme (Opsiyonel)

Hazır APK `android_app/releases/SinavHaftasi-Universal.apk` içinde yer alır. Kendiniz derlemek isterseniz JDK 17 ve Android SDK 34 ile:

```bash
cd android_app
./gradlew assembleRelease
```

Her GitHub push işleminde `.github/workflows/build-apk.yml` üzerinden GitHub Actions da APK'yı otomatik derler.

---

## Lisans

Bu proje [MIT Lisansı](LICENSE) altında açık kaynak olarak sunulmuştur.
