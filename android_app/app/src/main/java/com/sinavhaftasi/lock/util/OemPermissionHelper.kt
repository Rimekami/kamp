package com.sinavhaftasi.lock.util

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings

/**
 * Tüm Android markalarıyla (Samsung One UI, Xiaomi HyperOS/MIUI, OPPO/Realme/OnePlus ColorOS/OxygenOS,
 * Vivo/iQOO FuntouchOS, Huawei/Honor MagicOS/EMUI, Asus, Google Pixel, Motorola, Nothing vb.)
 * uyumlu marka algılayıcı ve arka plan koruma yönlendiricisi.
 */
object OemPermissionHelper {

    fun detectedDeviceDisplayName(): String {
        val brand = (Build.BRAND ?: Build.MANUFACTURER ?: "Android").trim()
        val model = (Build.MODEL ?: "Telefon").trim()
        val capBrand = brand.replaceFirstChar { if (it.isLowerCase()) it.titlecase() else it.toString() }
        return if (model.startsWith(capBrand, ignoreCase = true)) model else "$capBrand $model"
    }

    fun getAccessibilityGuidanceForDevice(): String {
        val sdk = Build.VERSION.SDK_INT
        val mfg = (Build.MANUFACTURER ?: "").lowercase()
        return if (sdk >= 33) {
            if (mfg.contains("samsung")) {
                "One UI 'Kısıtlanmış Ayar' uyarısı verirse: Ayarlar → Uygulamalar → Sınav Haftası → sağ üst (⋮) → 'Kısıtlanmış ayarlara izin ver' seçeneğine dokunun."
            } else if (mfg.contains("xiaomi") || mfg.contains("redmi") || mfg.contains("poco")) {
                "HyperOS / MIUI 'Kısıtlanmış Ayar' uyarısı verirse: Uygulama Bilgileri → sağ üst (⋮) → 'Kısıtlanmış ayarlara izin ver' seçeneğine dokunun."
            } else {
                "Android 13+ 'Kısıtlanmış Ayar' uyarısı verirse: Uygulama Bilgileri → sağ üst (⋮) → 'Kısıtlanmış ayarlara izin ver' seçeneğini açın."
            }
        } else {
            "Erişilebilirlik listesinden 'Sınav Haftası Odak Kilidi' servisini etkinleştirin."
        }
    }

    fun getBackgroundStepTitleAndHint(): Pair<String, String> {
        val mfg = (Build.MANUFACTURER ?: "").lowercase()
        return when {
            mfg.contains("xiaomi") || mfg.contains("redmi") || mfg.contains("poco") -> Pair(
                "5. HyperOS / MIUI Otomatik Başlatma",
                "Açılan ekrandan 'Sınav Haftası' otomatik başlatma anahtarını açın."
            )
            mfg.contains("samsung") -> Pair(
                "5. Samsung One UI Arka Plan Koruması",
                "Uygulama Bilgileri → Pil → 'Kısıtlanmamış (Unrestricted)' seçeneğini işaretleyin."
            )
            mfg.contains("oppo") || mfg.contains("realme") || mfg.contains("oneplus") -> Pair(
                "5. ColorOS / OxygenOS Otomatik Başlatma",
                "Pil / Uygulama Yönetimi altından 'Arka Planda Çalışmaya / Otomatik Başlatmaya İzin Ver' seçeneğini açın."
            )
            mfg.contains("vivo") || mfg.contains("iqoo") -> Pair(
                "5. Vivo Arka Plan Başlatma İzni",
                "Arka planda yüksek güç tüketimi / otomatik başlatma iznini etkinleştirin."
            )
            mfg.contains("huawei") || mfg.contains("honor") -> Pair(
                "5. EMUI / MagicOS Uygulama Başlatma",
                "'Otomatik Yönet' anahtarını kapatıp Otomatik Başlatma + Arka Planda Çalıştırma kutularını açın."
            )
            else -> Pair(
                "5. Arka Plan Kısıtlaması Kontrolü",
                "Uygulama Bilgileri → Pil kullanımını 'Kısıtlanmamış' olarak doğrulayın."
            )
        }
    }

    fun openOemBackgroundSettings(context: Context) {
        val pkg = context.packageName
        val candidates = listOf(
            // Xiaomi / Redmi / POCO (HyperOS & MIUI)
            Intent("miui.intent.action.OP_AUTO_START").addCategory(Intent.CATEGORY_DEFAULT),
            Intent().setComponent(
                ComponentName(
                    "com.miui.securitycenter",
                    "com.miui.permcenter.autostart.AutoStartManagementActivity"
                )
            ),
            // OPPO / Realme / OnePlus (ColorOS & OxygenOS)
            Intent().setComponent(
                ComponentName(
                    "com.coloros.safecenter",
                    "com.coloros.safecenter.permission.startup.StartupAppListActivity"
                )
            ),
            Intent().setComponent(
                ComponentName(
                    "com.oplus.safecenter",
                    "com.oplus.safecenter.permission.startup.StartupAppListActivity"
                )
            ),
            Intent().setComponent(
                ComponentName(
                    "com.oneplus.security",
                    "com.oneplus.security.chainlaunch.view.ChainLaunchAppListActivity"
                )
            ),
            // Vivo / iQOO
            Intent().setComponent(
                ComponentName(
                    "com.vivo.permissionmanager",
                    "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"
                )
            ),
            Intent().setComponent(
                ComponentName(
                    "com.iqoo.secure",
                    "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity"
                )
            ),
            // Huawei / Honor
            Intent().setComponent(
                ComponentName(
                    "com.huawei.systemmanager",
                    "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"
                )
            ),
            Intent().setComponent(
                ComponentName(
                    "com.hihonor.systemmanager",
                    "com.hihonor.systemmanager.startupmgr.ui.StartupNormalAppListActivity"
                )
            ),
            // ASUS
            Intent().setComponent(
                ComponentName(
                    "com.asus.mobilemanager",
                    "com.asus.mobilemanager.autostart.AutoStartActivity"
                )
            ),
            // Evrensel Standart Android (Samsung, Pixel, Motorola, Nothing ve tüm diğer cihazlar)
            Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
                data = Uri.parse("package:$pkg")
            }
        )

        for (intent in candidates) {
            try {
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
                return
            } catch (_: Exception) {}
        }
    }
}
