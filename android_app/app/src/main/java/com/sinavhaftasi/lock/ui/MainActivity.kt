package com.sinavhaftasi.lock.ui

import android.Manifest
import android.accessibilityservice.AccessibilityServiceInfo
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.view.accessibility.AccessibilityManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import com.sinavhaftasi.lock.model.CampSnapshot
import com.sinavhaftasi.lock.model.CampStateStore
import com.sinavhaftasi.lock.receiver.CampDeviceAdminReceiver
import com.sinavhaftasi.lock.service.CampAccessibilityService
import com.sinavhaftasi.lock.service.CampMonitorService
import com.sinavhaftasi.lock.util.OemPermissionHelper

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        CampStateStore.loadInitial(this)
        handlePairingDeepLink(intent)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED
            ) {
                ActivityCompat.requestPermissions(
                    this,
                    arrayOf(Manifest.permission.POST_NOTIFICATIONS),
                    101
                )
            }
        }

        CampMonitorService.startServiceSafely(this)

        setContent {
            SinavHaftasiTheme {
                val snapshot by CampStateStore.state.collectAsState()
                var permTick by remember { mutableStateOf(0) }
                val lifecycleOwner = LocalLifecycleOwner.current

                DisposableEffect(lifecycleOwner) {
                    val obs = LifecycleEventObserver { _, event ->
                        if (event == Lifecycle.Event.ON_RESUME) permTick++
                    }
                    lifecycleOwner.lifecycle.addObserver(obs)
                    onDispose { lifecycleOwner.lifecycle.removeObserver(obs) }
                }

                val overlayOk = remember(permTick) { Settings.canDrawOverlays(this) }
                val accessOk = remember(permTick) { isAccessibilityEnabled(this) }
                val adminOk = remember(permTick) { isDeviceAdminEnabled(this) }
                val batteryOk = remember(permTick) { isIgnoringBatteryOpt(this) }

                MainScreen(
                    snapshot = snapshot,
                    deviceName = remember { OemPermissionHelper.detectedDeviceDisplayName() },
                    overlayGranted = overlayOk,
                    accessibilityGranted = accessOk,
                    deviceAdminGranted = adminOk,
                    batteryUnrestricted = batteryOk,
                    onRequestOverlay = { openOverlayPermission() },
                    onRequestAccessibility = { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) },
                    onRequestDeviceAdmin = { openDeviceAdminPrompt() },
                    onRequestBattery = { openBatteryUnrestrictedPrompt() },
                    onOpenOemAutostart = { OemPermissionHelper.openOemBackgroundSettings(this) },
                    onSaveManualIp = { ipInput ->
                        CampStateStore.savePairedPc(this, ipInput, 8765)
                        CampMonitorService.startServiceSafely(this, CampMonitorService.ACTION_FORCE_DISCOVER)
                    },
                    onAutoDiscover = {
                        CampMonitorService.startServiceSafely(this, CampMonitorService.ACTION_FORCE_DISCOVER)
                    },
                    onRemoveAdminAndUninstall = {
                        removeDeviceAdminAndPromptUninstall()
                        permTick++
                    }
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handlePairingDeepLink(intent)
    }

    private fun handlePairingDeepLink(intent: Intent?) {
        val data = intent?.data ?: return
        if (data.scheme == "sinavhaftasi" && data.host == "pair") {
            val ip = data.getQueryParameter("ip") ?: ""
            val port = data.getQueryParameter("port")?.toIntOrNull() ?: 8765
            if (ip.isNotBlank()) {
                CampStateStore.savePairedPc(this, ip, port)
                CampMonitorService.startServiceSafely(this)
            }
        }
    }

    private fun isAccessibilityEnabled(context: Context): Boolean {
        val am = context.getSystemService(Context.ACCESSIBILITY_SERVICE) as? AccessibilityManager
            ?: return false
        val enabledList = am.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)
        return enabledList.any {
            it.resolveInfo?.serviceInfo?.packageName == context.packageName &&
                it.resolveInfo?.serviceInfo?.name == CampAccessibilityService::class.java.name
        }
    }

    private fun isDeviceAdminEnabled(context: Context): Boolean {
        val dpm = context.getSystemService(Context.DEVICE_POLICY_SERVICE) as? DevicePolicyManager
            ?: return false
        return dpm.isAdminActive(ComponentName(context, CampDeviceAdminReceiver::class.java))
    }

    private fun isIgnoringBatteryOpt(context: Context): Boolean {
        val pm = context.getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return false
        return pm.isIgnoringBatteryOptimizations(context.packageName)
    }

    private fun openOverlayPermission() {
        startActivity(
            Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))
        )
    }

    private fun openDeviceAdminPrompt() {
        val comp = ComponentName(this, CampDeviceAdminReceiver::class.java)
        val intent = Intent(DevicePolicyManager.ACTION_ADD_DEVICE_ADMIN).apply {
            putExtra(DevicePolicyManager.EXTRA_DEVICE_ADMIN, comp)
            putExtra(
                DevicePolicyManager.EXTRA_ADD_EXPLANATION,
                "Odak blokları sırasında kilit uygulamasının kaldırılmasını önler."
            )
        }
        startActivity(intent)
    }

    private fun openBatteryUnrestrictedPrompt() {
        try {
            startActivity(
                Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS).apply {
                    data = Uri.parse("package:$packageName")
                }
            )
        } catch (_: Exception) {
            startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
    }

    private fun removeDeviceAdminAndPromptUninstall() {
        try {
            val dpm = getSystemService(Context.DEVICE_POLICY_SERVICE) as? DevicePolicyManager
            val comp = ComponentName(this, CampDeviceAdminReceiver::class.java)
            if (dpm != null && dpm.isAdminActive(comp)) {
                dpm.removeActiveAdmin(comp)
            }
        } catch (_: Exception) {}

        try {
            stopService(Intent(this, CampMonitorService::class.java))
        } catch (_: Exception) {}

        try {
            startActivity(
                Intent(Intent.ACTION_DELETE).apply { data = Uri.parse("package:$packageName") }
            )
        } catch (_: Exception) {
            startActivity(
                Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
                    data = Uri.parse("package:$packageName")
                }
            )
        }
    }
}

@Composable
private fun MainScreen(
    snapshot: CampSnapshot,
    deviceName: String,
    overlayGranted: Boolean,
    accessibilityGranted: Boolean,
    deviceAdminGranted: Boolean,
    batteryUnrestricted: Boolean,
    onRequestOverlay: () -> Unit,
    onRequestAccessibility: () -> Unit,
    onRequestDeviceAdmin: () -> Unit,
    onRequestBattery: () -> Unit,
    onOpenOemAutostart: () -> Unit,
    onSaveManualIp: (String) -> Unit,
    onAutoDiscover: () -> Unit,
    onRemoveAdminAndUninstall: () -> Unit
) {
    var manualIp by remember(snapshot.pcIp) { mutableStateOf(snapshot.pcIp) }
    val scroll = rememberScrollState()
    val (bgStepTitle, bgStepHint) = remember { OemPermissionHelper.getBackgroundStepTitleAndHint() }
    val accessGuidance = remember { OemPermissionHelper.getAccessibilityGuidanceForDevice() }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(CampColors.BgMain)
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(scroll)
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            CardSurface {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = snapshot.campName.uppercase(),
                            color = CampColors.TextPrimary,
                            fontSize = 18.sp,
                            fontWeight = FontWeight.ExtraBold
                        )
                        Text(
                            text = "Algılanan Cihaz: $deviceName (Evrensel Uyum)",
                            color = CampColors.TextSecondary,
                            fontSize = 12.sp
                        )
                    }
                    ModeBadge(mode = snapshot.mode)
                }

                Spacer(modifier = Modifier.height(12.dp))

                Text(
                    text = formatClock(snapshot.remainingSeconds),
                    color = CampColors.TextPrimary,
                    fontSize = 36.sp,
                    fontWeight = FontWeight.ExtraBold,
                    fontFamily = FontFamily.Monospace
                )
                Text(
                    text = "Seçili Ders: ${snapshot.selectedSubject}",
                    color = CampColors.Emerald,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Bold
                )
                Text(
                    text = if (snapshot.pcOnline) {
                        "PC Bağlı (${snapshot.pcIp}:${snapshot.pcPort}) • 3 sn Canlı Senkron"
                    } else if (snapshot.pcIp.isNotBlank()) {
                        "Son PC: ${snapshot.pcIp} • UDP 8766 ile aranıyor..."
                    } else {
                        "UDP Port 8766 üzerinden PC otomatik aranıyor..."
                    },
                    color = if (snapshot.pcOnline) CampColors.Emerald else CampColors.TextSecondary,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(top = 4.dp)
                )
            }

            if (snapshot.campFinished || snapshot.mode == "CAMP_FINISHED") {
                CardSurface(borderColor = CampColors.Emerald) {
                    Text(
                        text = "${snapshot.campName} Tamamlandı!",
                        color = CampColors.Emerald,
                        fontSize = 18.sp,
                        fontWeight = FontWeight.ExtraBold
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "Telefon kilidi açıldı ve Cihaz Yöneticisi serbest bırakıldı. Masaüstünden yeni bir kamp planladığınızda uygulama otomatik uyum sağlar; dilerseniz aşağıdaki butonla kaldırabilirsiniz.",
                        color = CampColors.TextSecondary,
                        fontSize = 13.sp
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    Button(
                        onClick = onRemoveAdminAndUninstall,
                        colors = ButtonDefaults.buttonColors(containerColor = CampColors.Emerald),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text("Device Admin Yetkisini Kaldır & Uygulamayı Sil", fontWeight = FontWeight.Bold)
                    }
                }
            }

            CardSurface {
                Text(
                    text = "Bilgisayar Eşleşmesi (UDP 8766 Otomatik Keşif)",
                    color = CampColors.TextPrimary,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Bold
                )
                Text(
                    text = "Aynı Wi-Fi ağındayken bilgisayar IP'si değişse bile otomatik bulunur. Dilerseniz masaüstündeki IP adresini manuel de girebilirsiniz.",
                    color = CampColors.TextSecondary,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(top = 4.dp, bottom = 10.dp)
                )

                OutlinedTextField(
                    value = manualIp,
                    onValueChange = { manualIp = it },
                    label = { Text("Masaüstü PC IP Adresi (örn: 192.168.1.40)") },
                    singleLine = true,
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = CampColors.Emerald,
                        unfocusedBorderColor = CampColors.Border,
                        focusedTextColor = CampColors.TextPrimary,
                        unfocusedTextColor = CampColors.TextPrimary
                    ),
                    modifier = Modifier.fillMaxWidth()
                )

                Spacer(modifier = Modifier.height(10.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Button(
                        onClick = onAutoDiscover,
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF212531)),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("UDP ile Otomatik Bul", color = CampColors.TextPrimary, fontSize = 12.sp)
                    }
                    Button(
                        onClick = { onSaveManualIp(manualIp) },
                        colors = ButtonDefaults.buttonColors(containerColor = CampColors.Emerald),
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("IP Kaydet & Bağlan", color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }

            CardSurface {
                Text(
                    text = "Cihaz Kurulum Kontrol Listesi ($deviceName)",
                    color = CampColors.TextPrimary,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Bold
                )
                Text(
                    text = "Kesintisiz ders kilidi için aşağıdaki adımları bir kez tamamlayın:",
                    color = CampColors.TextSecondary,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(top = 4.dp, bottom = 10.dp)
                )

                ChecklistItem(
                    step = "1. Üstte Gösterme İzni (Tam Ekran Kilit)",
                    subtitle = "STUDY modunda mat siyah sayaç ekranını açar.",
                    granted = overlayGranted,
                    actionLabel = if (overlayGranted) "Aktif" else "İzin Ver",
                    onClick = onRequestOverlay
                )

                ChecklistItem(
                    step = "2. Erişilebilirlik Servisi (Uygulama & Ayarlar Kilidi)",
                    subtitle = accessGuidance,
                    granted = accessibilityGranted,
                    actionLabel = if (accessibilityGranted) "Aktif" else "Aç",
                    onClick = onRequestAccessibility
                )

                ChecklistItem(
                    step = "3. Cihaz Yöneticisi (Silinme Koruması)",
                    subtitle = "Ders sırasında uygulamanın silinmesini önler (kamp bitişinde otomatik kalkar).",
                    granted = deviceAdminGranted,
                    actionLabel = if (deviceAdminGranted) "Aktif" else "Etkinleştir",
                    onClick = onRequestDeviceAdmin
                )

                ChecklistItem(
                    step = "4. Pil Kısıtlamasını Kaldır ('Kısıtlama Yok')",
                    subtitle = "Arka plan servisinin uyutulmasını engeller.",
                    granted = batteryUnrestricted,
                    actionLabel = if (batteryUnrestricted) "Aktif" else "Kısıtlamayı Kaldır",
                    onClick = onRequestBattery
                )

                ChecklistItem(
                    step = bgStepTitle,
                    subtitle = bgStepHint,
                    granted = null,
                    actionLabel = "Ayarları Aç",
                    onClick = onOpenOemAutostart
                )
            }
        }
    }
}

@Composable
private fun CardSurface(
    borderColor: Color = CampColors.Border,
    content: @Composable () -> Unit
) {
    Surface(
        color = CampColors.BgCard,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, borderColor),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            content()
        }
    }
}

@Composable
private fun ModeBadge(mode: String) {
    val bg = when (mode) {
        "STUDY", "CAMP_FINISHED" -> CampColors.Emerald
        "BREAK" -> CampColors.Amber
        else -> CampColors.Border
    }
    Surface(color = bg, shape = RoundedCornerShape(6.dp)) {
        Text(
            text = mode,
            color = Color.White,
            fontSize = 11.sp,
            fontWeight = FontWeight.ExtraBold,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
        )
    }
}

@Composable
private fun ChecklistItem(
    step: String,
    subtitle: String,
    granted: Boolean?,
    actionLabel: String,
    onClick: () -> Unit
) {
    val statusColor = when (granted) {
        true -> CampColors.Emerald
        false -> CampColors.Crimson
        null -> CampColors.Amber
    }
    Surface(
        color = CampColors.BgMain,
        shape = RoundedCornerShape(9.dp),
        border = BorderStroke(1.dp, CampColors.Border),
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 5.dp)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(text = step, color = CampColors.TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                Text(text = subtitle, color = CampColors.TextSecondary, fontSize = 11.sp, modifier = Modifier.padding(top = 2.dp))
            }
            Spacer(modifier = Modifier.width(8.dp))
            Button(
                onClick = onClick,
                colors = ButtonDefaults.buttonColors(containerColor = statusColor)
            ) {
                Text(text = actionLabel, color = Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }
    }
}

private fun formatClock(sec: Int): String {
    val s = sec.coerceAtLeast(0)
    val h = s / 3600
    val m = (s % 3600) / 60
    val r = s % 60
    return if (h > 0) String.format("%02d:%02d:%02d", h, m, r)
    else String.format("%02d:%02d", m, r)
}
