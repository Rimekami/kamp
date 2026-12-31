package com.sinavhaftasi.lock.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.Ringtone
import android.media.RingtoneManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import com.sinavhaftasi.lock.R
import com.sinavhaftasi.lock.model.CampStateStore
import com.sinavhaftasi.lock.network.DiscoveryAndApiClient
import com.sinavhaftasi.lock.receiver.CampDeviceAdminReceiver
import com.sinavhaftasi.lock.ui.MainActivity
import java.util.concurrent.Executors

/**
 * Sınav Haftası — Evrensel Arka Plan Servisi (Tüm Android Cihazlar: API 26–35+)
 */
class CampMonitorService : Service() {

    companion object {
        private const val CHANNEL_ID = "sinav_haftasi_monitor_channel"
        private const val NOTIF_ID = 202702
        const val ACTION_ENSURE_OVERLAY = "com.sinavhaftasi.lock.ACTION_ENSURE_OVERLAY"
        const val ACTION_FORCE_DISCOVER = "com.sinavhaftasi.lock.ACTION_FORCE_DISCOVER"

        fun startServiceSafely(context: Context, action: String? = null) {
            val intent = Intent(context, CampMonitorService::class.java).apply {
                if (action != null) this.action = action
            }
            try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    context.startForegroundService(intent)
                } else {
                    context.startService(intent)
                }
            } catch (_: Exception) {}
        }
    }

    private val mainHandler = Handler(Looper.getMainLooper())
    private val networkExecutor = Executors.newSingleThreadExecutor()

    @Volatile
    private var running = false
    private var consecutiveFailures = 0

    private var windowManager: WindowManager? = null
    private var fullOverlayView: View? = null
    private var callPillOverlayView: View? = null
    private var overlayBadgeText: TextView? = null
    private var overlayTimerText: TextView? = null
    private var overlaySubjectText: TextView? = null
    private var overlaySyncBadgeText: TextView? = null

    private var activeRingtone: Ringtone? = null
    private var alarmPlaying = false

    private val uiTickRunnable = object : Runnable {
        override fun run() {
            if (!running) return
            refreshOverlayAndAlarmOnMainThread()
            mainHandler.postDelayed(this, 1000L)
        }
    }

    override fun onCreate() {
        super.onCreate()
        CampStateStore.loadInitial(this)
        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        createNotificationChannel()
        startInForeground()

        running = true
        startNetworkLoop()
        mainHandler.post(uiTickRunnable)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_ENSURE_OVERLAY -> mainHandler.post { refreshOverlayAndAlarmOnMainThread() }
            ACTION_FORCE_DISCOVER -> networkExecutor.execute { tryUdpRediscovery() }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        mainHandler.removeCallbacksAndMessages(null)
        removeAllOverlays()
        stopPhoneAlarm()
        networkExecutor.shutdownNow()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun startNetworkLoop() {
        Thread({
            while (running) {
                try {
                    val cur = CampStateStore.state.value
                    var ip = cur.pcIp
                    var port = cur.pcPort

                    if (ip.isBlank() || consecutiveFailures >= 2) {
                        val found = DiscoveryAndApiClient.discoverPcViaUdp(this, timeoutMs = 2200)
                        if (found != null) {
                            ip = found.ip
                            port = found.apiPort
                            CampStateStore.savePairedPc(this, ip, port)
                            consecutiveFailures = 0
                        }
                    }

                    if (ip.isNotBlank()) {
                        val remote = DiscoveryAndApiClient.fetchStatusFromPc(ip, port)
                        if (remote != null) {
                            consecutiveFailures = 0
                            CampStateStore.updateFromServer(
                                context = this,
                                ip = ip,
                                port = port,
                                campName = remote.campName,
                                mode = remote.mode,
                                subMode = remote.subMode,
                                statusLabel = remote.statusLabel,
                                selectedSubject = remote.selectedSubject,
                                remainingSeconds = remote.remainingSeconds,
                                blockEndEpochMs = remote.blockEndEpochMs,
                                campEndEpochMs = remote.campEndEpochMs,
                                alarmActive = remote.alarmActive
                            )
                            if (remote.mode == "CAMP_FINISHED") {
                                revokeDeviceAdminOnCampFinish()
                            }
                        } else {
                            consecutiveFailures++
                            CampStateStore.markOffline(this)
                        }
                    } else {
                        CampStateStore.markOffline(this)
                    }
                } catch (_: InterruptedException) {
                    break
                } catch (_: Exception) {
                    CampStateStore.markOffline(this)
                }

                try {
                    Thread.sleep(3000L)
                } catch (_: InterruptedException) {
                    break
                }
            }
        }, "SinavHaftasiPollThread").apply {
            isDaemon = true
            start()
        }
    }

    private fun tryUdpRediscovery() {
        val found = DiscoveryAndApiClient.discoverPcViaUdp(this, timeoutMs = 2500)
        if (found != null) {
            CampStateStore.savePairedPc(this, found.ip, found.apiPort)
            val remote = DiscoveryAndApiClient.fetchStatusFromPc(found.ip, found.apiPort)
            if (remote != null) {
                CampStateStore.updateFromServer(
                    context = this,
                    ip = found.ip,
                    port = found.apiPort,
                    campName = remote.campName,
                    mode = remote.mode,
                    subMode = remote.subMode,
                    statusLabel = remote.statusLabel,
                    selectedSubject = remote.selectedSubject,
                    remainingSeconds = remote.remainingSeconds,
                    blockEndEpochMs = remote.blockEndEpochMs,
                    campEndEpochMs = remote.campEndEpochMs,
                    alarmActive = remote.alarmActive
                )
            }
        }
    }

    private fun isPhoneCallOrDialerActive(): Boolean {
        val am = getSystemService(Context.AUDIO_SERVICE) as? AudioManager
        val audioMode = am?.mode ?: AudioManager.MODE_NORMAL
        if (
            audioMode == AudioManager.MODE_RINGTONE ||
            audioMode == AudioManager.MODE_IN_CALL ||
            audioMode == AudioManager.MODE_IN_COMMUNICATION
        ) {
            return true
        }

        val fg = CampStateStore.currentForegroundPackage
        if (CampAccessibilityService.isAlwaysAllowedCallPackage(this, fg)) {
            return true
        }
        if (CampStateStore.isDialerPassActive() && CampAccessibilityService.isDialerOrContactsPackage(this, fg)) {
            return true
        }
        return false
    }

    private fun refreshOverlayAndAlarmOnMainThread() {
        val snap = CampStateStore.state.value

        if (snap.alarmActive && !snap.campFinished) {
            startPhoneAlarmIfNeeded()
        } else if (alarmPlaying) {
            stopPhoneAlarm()
        }

        val shouldLock = CampStateStore.isEffectiveStudyLockActive(this)
        if (!shouldLock || !Settings.canDrawOverlays(this)) {
            removeAllOverlays()
            return
        }

        if (isPhoneCallOrDialerActive()) {
            removeFullOverlay()
            showCallPillOverlayIfNeeded()
            return
        }

        removeCallPillOverlay()
        showOrUpdateFullOverlay(
            campName = snap.campName,
            subject = snap.selectedSubject,
            pcOnline = snap.pcOnline,
            lockedUntilMs = snap.lockedUntilEpochMs,
            serverRemSec = snap.remainingSeconds
        )
    }

    private fun showOrUpdateFullOverlay(
        campName: String,
        subject: String,
        pcOnline: Boolean,
        lockedUntilMs: Long,
        serverRemSec: Int
    ) {
        val wm = windowManager ?: return
        if (fullOverlayView == null) {
            val root = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER
                setBackgroundColor(Color.parseColor("#0D0E11"))
                setPadding(dp(28), dp(40), dp(28), dp(40))
            }

            val card = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                gravity = Gravity.CENTER_HORIZONTAL
                background = GradientDrawable().apply {
                    setColor(Color.parseColor("#16181E"))
                    setStroke(dp(1), Color.parseColor("#252830"))
                    cornerRadius = dp(16).toFloat()
                }
                setPadding(dp(24), dp(32), dp(24), dp(32))
            }

            val badge = TextView(this).apply {
                text = "SINAV HAFTASI • DERİN ODAK MODU"
                setTextColor(Color.parseColor("#2E8B57"))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                typeface = Typeface.DEFAULT_BOLD
                gravity = Gravity.CENTER
            }
            overlayBadgeText = badge

            val timerTv = TextView(this).apply {
                text = "90:00"
                setTextColor(Color.parseColor("#E4E6EB"))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 52f)
                typeface = Typeface.MONOSPACE
                gravity = Gravity.CENTER
                setPadding(0, dp(16), 0, dp(8))
            }
            overlayTimerText = timerTv

            val subjTv = TextView(this).apply {
                text = "Ders: $subject"
                setTextColor(Color.parseColor("#E4E6EB"))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
                typeface = Typeface.DEFAULT_BOLD
                gravity = Gravity.CENTER
                setPadding(dp(16), dp(8), dp(16), dp(8))
                background = GradientDrawable().apply {
                    setColor(Color.parseColor("#14291F"))
                    setStroke(dp(1), Color.parseColor("#2E8B57"))
                    cornerRadius = dp(20).toFloat()
                }
            }
            overlaySubjectText = subjTv

            val syncTv = TextView(this).apply {
                text = "PC ile Senkron"
                setTextColor(Color.parseColor("#8B90A0"))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                gravity = Gravity.CENTER
                setPadding(0, dp(14), 0, dp(24))
            }
            overlaySyncBadgeText = syncTv

            val dialBtn = Button(this).apply {
                text = "TELEFON / ARAMA YAP"
                isAllCaps = false
                setTextColor(Color.parseColor("#E4E6EB"))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
                typeface = Typeface.DEFAULT_BOLD
                background = GradientDrawable().apply {
                    setColor(Color.parseColor("#1D212B"))
                    setStroke(dp(1), Color.parseColor("#2E8B57"))
                    cornerRadius = dp(10).toFloat()
                }
                setPadding(dp(22), dp(14), dp(22), dp(14))
                setOnClickListener { openSystemDialerSafely() }
            }

            card.addView(badge)
            card.addView(timerTv)
            card.addView(subjTv)
            card.addView(syncTv)
            card.addView(dialBtn)
            root.addView(
                card,
                LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                )
            )

            val lpType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            } else {
                @Suppress("DEPRECATION")
                WindowManager.LayoutParams.TYPE_PHONE
            }

            @Suppress("DEPRECATION")
            val params = WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.MATCH_PARENT,
                lpType,
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
                    WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or
                    WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
                PixelFormat.OPAQUE
            ).apply {
                gravity = Gravity.CENTER
            }

            try {
                wm.addView(root, params)
                fullOverlayView = root
            } catch (_: Exception) {}
        }

        val now = System.currentTimeMillis()
        val displaySec = if (pcOnline) {
            serverRemSec
        } else if (lockedUntilMs > now) {
            ((lockedUntilMs - now) / 1000L).toInt()
        } else {
            serverRemSec
        }

        overlayBadgeText?.text = "${campName.uppercase()} • ODAK MODU"
        overlayTimerText?.text = formatSeconds(displaySec)
        overlaySubjectText?.text = "Ders: $subject"
        overlaySyncBadgeText?.text = if (pcOnline) {
            "PC ile Canlı Senkron • Mola veya Acil Jokerde Otomatik Açılır"
        } else {
            "BAĞLANTI KOPMA KORUMASI AKTİF • Blok Bitişine Kadar Kilitli"
        }
        overlaySyncBadgeText?.setTextColor(
            Color.parseColor(if (pcOnline) "#8B90A0" else "#D48806")
        )
    }

    private fun showCallPillOverlayIfNeeded() {
        val wm = windowManager ?: return
        if (callPillOverlayView != null) return

        val pill = TextView(this).apply {
            text = "Sınav Haftası: Arama Modu Aktif (Görüşme bitince kilit dönecek)"
            setTextColor(Color.parseColor("#E4E6EB"))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            typeface = Typeface.DEFAULT_BOLD
            setPadding(dp(14), dp(8), dp(14), dp(8))
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#16181E"))
                setStroke(dp(1), Color.parseColor("#2E8B57"))
                cornerRadius = dp(18).toFloat()
            }
        }

        val lpType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            lpType,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
            y = dp(36)
        }

        try {
            wm.addView(pill, params)
            callPillOverlayView = pill
        } catch (_: Exception) {}
    }

    private fun openSystemDialerSafely() {
        CampStateStore.grantTemporaryDialerPass(90_000L)
        removeFullOverlay()
        showCallPillOverlayIfNeeded()
        try {
            startActivity(Intent(Intent.ACTION_DIAL).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Exception) {}
    }

    private fun removeFullOverlay() {
        val v = fullOverlayView ?: return
        try {
            windowManager?.removeView(v)
        } catch (_: Exception) {}
        fullOverlayView = null
        overlayBadgeText = null
        overlayTimerText = null
        overlaySubjectText = null
        overlaySyncBadgeText = null
    }

    private fun removeCallPillOverlay() {
        val v = callPillOverlayView ?: return
        try {
            windowManager?.removeView(v)
        } catch (_: Exception) {}
        callPillOverlayView = null
    }

    private fun removeAllOverlays() {
        removeFullOverlay()
        removeCallPillOverlay()
    }

    private fun startPhoneAlarmIfNeeded() {
        val am = getSystemService(Context.AUDIO_SERVICE) as? AudioManager
        if (am != null) {
            try {
                val maxVol = am.getStreamMaxVolume(AudioManager.STREAM_ALARM)
                am.setStreamVolume(AudioManager.STREAM_ALARM, maxVol, 0)
            } catch (_: Exception) {}
        }

        if (!alarmPlaying) {
            alarmPlaying = true
            try {
                val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
                    ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
                val rt = RingtoneManager.getRingtone(applicationContext, uri)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
                    rt.audioAttributes = AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ALARM)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                        .build()
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    rt.isLooping = true
                }
                rt.play()
                activeRingtone = rt
            } catch (_: Exception) {}
        } else if (activeRingtone?.isPlaying == false) {
            try {
                activeRingtone?.play()
            } catch (_: Exception) {}
        }

        try {
            @Suppress("DEPRECATION")
            val vib = getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
            if (vib != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                vib.vibrate(VibrationEffect.createOneShot(500L, VibrationEffect.DEFAULT_AMPLITUDE))
            }
        } catch (_: Exception) {}
    }

    private fun stopPhoneAlarm() {
        alarmPlaying = false
        try {
            activeRingtone?.stop()
        } catch (_: Exception) {}
        activeRingtone = null
    }

    private fun revokeDeviceAdminOnCampFinish() {
        try {
            val dpm = getSystemService(Context.DEVICE_POLICY_SERVICE) as? DevicePolicyManager
            val adminComp = ComponentName(this, CampDeviceAdminReceiver::class.java)
            if (dpm != null && dpm.isAdminActive(adminComp)) {
                dpm.removeActiveAdmin(adminComp)
            }
        } catch (_: Exception) {}
    }

    private fun formatSeconds(sec: Int): String {
        val s = sec.coerceAtLeast(0)
        val hrs = s / 3600
        val mins = (s % 3600) / 60
        val rem = s % 60
        return if (hrs > 0) String.format("%02d:%02d:%02d", hrs, mins, rem)
        else String.format("%02d:%02d", mins, rem)
    }

    private fun dp(value: Int): Int {
        return TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP,
            value.toFloat(),
            resources.displayMetrics
        ).toInt()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Sınav Haftası Odak & Kilit Servisi",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Masaüstü senkron ve çoklu cihaz odak kilidi"
                setShowBadge(false)
            }
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.createNotificationChannel(channel)
        }
    }

    private fun startInForeground() {
        val openIntent = Intent(this, MainActivity::class.java)
        val pi = PendingIntent.getActivity(
            this,
            0,
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }

        val notif = builder
            .setContentTitle("Sınav Haftası — Odak Kalkanı")
            .setContentText("Çoklu cihaz odak senkronu aktif")
            .setSmallIcon(R.drawable.ic_camp_shield)
            .setContentIntent(pi)
            .setOngoing(true)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIF_ID, notif)
        }
    }
}
