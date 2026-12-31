package com.sinavhaftasi.lock.service

import android.accessibilityservice.AccessibilityService
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.provider.Settings
import android.telecom.TelecomManager
import android.view.accessibility.AccessibilityEvent
import com.sinavhaftasi.lock.model.CampStateStore

/**
 * Sınav Haftası — Evrensel Erişilebilirlik Uygulama Engelleyici (Tüm Android Markalarıyla Uyumlu)
 * - Cihazın varsayılan Arama (Dialer), Ana Ekran Başlatıcısı (Launcher) ve Klavyesini (IME)
 *   çalışma zamanında dinamik olarak tespit eder (Samsung One UI, Xiaomi HyperOS/MIUI, Pixel,
 *   Oppo/Realme/OnePlus, Vivo, Huawei/Honor, Motorola, Nothing, Asus, Nova Launcher vb. tam uyum).
 * - STUDY modunda beyaz liste dışındaki tüm uygulamaları (sosyal medya, tarayıcılar, oyunlar ve
 *   Sistem Ayarları dahil) anında geri atıp kilit katmanına döndürür.
 */
class CampAccessibilityService : AccessibilityService() {

    companion object {
        private val KNOWN_CALL_PACKAGES = setOf(
            // AOSP & Google
            "com.android.incallui",
            "com.google.android.dialer",
            "com.android.dialer",
            "com.android.server.telecom",
            "com.android.phone",
            // Samsung One UI
            "com.samsung.android.dialer",
            "com.samsung.android.incallui",
            "com.samsung.android.app.telephonyui",
            // Xiaomi / Redmi / POCO
            "com.miui.incallui",
            "com.xiaomi.incallui",
            // OPPO / Realme / OnePlus
            "com.oplus.dialer",
            "com.coloros.phonemanager",
            "com.oneplus.dialer",
            // Huawei / Honor / Vivo / ASUS
            "com.android.contacts",
            "com.huawei.contacts",
            "com.hihonor.contacts",
            "com.vivo.dialer",
            "com.asus.contacts"
        )

        private val KNOWN_CONTACTS_PACKAGES = KNOWN_CALL_PACKAGES + setOf(
            "com.google.android.contacts",
            "com.samsung.android.app.contacts",
            "com.miui.contacts",
            "com.coloros.contacts",
            "com.oplus.contacts"
        )

        private val SYSTEM_PASSIVE_PACKAGES = setOf(
            "com.sinavhaftasi.lock",
            "com.android.systemui"
        )

        private val COMMON_KEYBOARD_PACKAGES = setOf(
            "com.google.android.inputmethod.latin",
            "com.samsung.android.honeyboard",
            "com.sec.android.inputmethod",
            "com.swiftkey.languageprovider",
            "com.touchtype.swiftkey",
            "com.miui.inputmethod",
            "com.xiaomi.inputmethod",
            "com.baidu.input_mi",
            "com.huawei.ohos.inputmethod"
        )

        private fun resolveSystemDefaultDialer(context: Context): String {
            return try {
                val tm = context.getSystemService(Context.TELECOM_SERVICE) as? TelecomManager
                tm?.defaultDialerPackage ?: ""
            } catch (_: Exception) {
                ""
            }
        }

        fun isAlwaysAllowedCallPackage(context: Context, pkg: String): Boolean {
            if (pkg.isBlank()) return false
            if (pkg in KNOWN_CALL_PACKAGES && pkg != "com.android.contacts") return true
            val defDialer = resolveSystemDefaultDialer(context)
            return defDialer.isNotEmpty() && pkg == defDialer
        }

        fun isDialerOrContactsPackage(context: Context, pkg: String): Boolean {
            if (pkg.isBlank()) return false
            if (pkg in KNOWN_CONTACTS_PACKAGES) return true
            val defDialer = resolveSystemDefaultDialer(context)
            return defDialer.isNotEmpty() && pkg == defDialer
        }
    }

    private var lastBounceEpochMs: Long = 0L

    override fun onServiceConnected() {
        super.onServiceConnected()
        CampStateStore.loadInitial(this)
        CampMonitorService.startServiceSafely(this, CampMonitorService.ACTION_ENSURE_OVERLAY)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val pkg = event?.packageName?.toString() ?: return
        if (pkg.isBlank()) return

        if (!isInputMethodPackage(pkg) && pkg != "com.android.systemui") {
            CampStateStore.currentForegroundPackage = pkg
        }

        if (!CampStateStore.isEffectiveStudyLockActive(this)) {
            return
        }

        if (isPackageAllowedDuringStudy(pkg)) {
            if (isDialerOrContactsPackage(this, pkg)) {
                CampMonitorService.startServiceSafely(this, CampMonitorService.ACTION_ENSURE_OVERLAY)
            }
            return
        }

        val now = System.currentTimeMillis()
        if (now - lastBounceEpochMs > 300L) {
            lastBounceEpochMs = now
            performGlobalAction(GLOBAL_ACTION_HOME)
            CampMonitorService.startServiceSafely(this, CampMonitorService.ACTION_ENSURE_OVERLAY)
        }
    }

    private fun isPackageAllowedDuringStudy(pkg: String): Boolean {
        if (pkg in SYSTEM_PASSIVE_PACKAGES) return true
        if (isAlwaysAllowedCallPackage(this, pkg)) return true
        if (isInputMethodPackage(pkg)) return true

        val am = getSystemService(Context.AUDIO_SERVICE) as? AudioManager
        val mode = am?.mode ?: AudioManager.MODE_NORMAL
        if (
            mode == AudioManager.MODE_RINGTONE ||
            mode == AudioManager.MODE_IN_CALL ||
            mode == AudioManager.MODE_IN_COMMUNICATION
        ) {
            if (isDialerOrContactsPackage(this, pkg)) return true
        }

        if (CampStateStore.isDialerPassActive() && isDialerOrContactsPackage(this, pkg)) {
            return true
        }

        if (isHomeLauncherPackage(pkg)) {
            CampMonitorService.startServiceSafely(this, CampMonitorService.ACTION_ENSURE_OVERLAY)
            return true
        }

        return false
    }

    private fun isHomeLauncherPackage(pkg: String): Boolean {
        if (
            pkg == "com.sec.android.app.launcher" ||
            pkg == "com.google.android.apps.nexuslauncher" ||
            pkg == "com.miui.home" ||
            pkg.endsWith(".launcher") ||
            pkg.contains("launcher")
        ) {
            return true
        }
        return try {
            val homeIntent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
            val resolveInfo = packageManager.resolveActivity(homeIntent, PackageManager.MATCH_DEFAULT_ONLY)
            val homePkg = resolveInfo?.activityInfo?.packageName ?: ""
            homePkg.isNotEmpty() && pkg == homePkg
        } catch (_: Exception) {
            false
        }
    }

    private fun isInputMethodPackage(pkg: String): Boolean {
        if (pkg in COMMON_KEYBOARD_PACKAGES) return true
        return try {
            val defaultIme = Settings.Secure.getString(
                contentResolver,
                Settings.Secure.DEFAULT_INPUT_METHOD
            ) ?: ""
            val imePkg = defaultIme.substringBefore('/')
            imePkg.isNotEmpty() && pkg == imePkg
        } catch (_: Exception) {
            false
        }
    }

    override fun onInterrupt() {}
}
