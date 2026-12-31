package com.sinavhaftasi.lock.model

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

data class CampSnapshot(
    val campName: String = "Sınav Haftası",
    val pcIp: String = "",
    val pcPort: Int = 8765,
    val mode: String = "PRE_CAMP", // PRE_CAMP | STUDY | BREAK | FREE | CAMP_FINISHED
    val subMode: String = "COUNTDOWN",
    val statusLabel: String = "PC Eşleşmesi Bekleniyor",
    val selectedSubject: String = "Ders",
    val remainingSeconds: Int = 0,
    val lockedUntilEpochMs: Long = 0L,
    val campEndEpochMs: Long = 0L,
    val alarmActive: Boolean = false,
    val pcOnline: Boolean = false,
    val campFinished: Boolean = false,
    val currentForegroundPkg: String = ""
)

object CampStateStore {
    private const val PREFS_NAME = "sinav_haftasi_prefs"

    private val _state = MutableStateFlow(CampSnapshot())
    val state: StateFlow<CampSnapshot> = _state.asStateFlow()

    @Volatile
    var dialerPassUntilEpochMs: Long = 0L

    @Volatile
    var currentForegroundPackage: String = ""

    fun loadInitial(context: Context): CampSnapshot {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val savedCampEnd = prefs.getLong("camp_end_epoch_ms", 0L)
        val finishedByClock = savedCampEnd > 0L && System.currentTimeMillis() >= savedCampEnd
        val finished = prefs.getBoolean("camp_finished", false) || finishedByClock

        val snap = CampSnapshot(
            campName = prefs.getString("camp_name", "Sınav Haftası") ?: "Sınav Haftası",
            pcIp = prefs.getString("pc_ip", "") ?: "",
            pcPort = prefs.getInt("pc_port", 8765),
            mode = if (finished) "CAMP_FINISHED" else (prefs.getString("last_mode", "PRE_CAMP") ?: "PRE_CAMP"),
            subMode = prefs.getString("last_sub_mode", "COUNTDOWN") ?: "COUNTDOWN",
            statusLabel = prefs.getString("status_label", "PC Eşleşmesi Bekleniyor") ?: "",
            selectedSubject = prefs.getString("selected_subject", "Ders") ?: "Ders",
            remainingSeconds = prefs.getInt("remaining_seconds", 0),
            lockedUntilEpochMs = if (finished) 0L else prefs.getLong("locked_until_epoch_ms", 0L),
            campEndEpochMs = savedCampEnd,
            alarmActive = false,
            pcOnline = false,
            campFinished = finished
        )
        _state.value = snap
        return snap
    }

    fun savePairedPc(context: Context, ip: String, port: Int = 8765) {
        val cleanIp = ip.trim()
        if (cleanIp.isEmpty()) return
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString("pc_ip", cleanIp)
            .putInt("pc_port", port)
            .apply()
        _state.value = _state.value.copy(pcIp = cleanIp, pcPort = port)
    }

    fun updateFromServer(
        context: Context,
        ip: String,
        port: Int,
        campName: String,
        mode: String,
        subMode: String,
        statusLabel: String,
        selectedSubject: String,
        remainingSeconds: Int,
        blockEndEpochMs: Long,
        campEndEpochMs: Long,
        alarmActive: Boolean
    ) {
        val now = System.currentTimeMillis()
        // Kullanıcı PC'de yeni bir kamp başlattıysa (mode != CAMP_FINISHED) otomatik olarak yeni kampa uyum sağla!
        val finished = (mode == "CAMP_FINISHED") || (campEndEpochMs > 0L && now >= campEndEpochMs && mode == "CAMP_FINISHED")

        val effectiveLockedUntil = when {
            finished -> 0L
            mode == "STUDY" && blockEndEpochMs > now -> blockEndEpochMs
            mode == "STUDY" && remainingSeconds > 0 -> now + (remainingSeconds * 1000L)
            else -> 0L
        }

        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit()
            .putString("camp_name", campName)
            .putString("pc_ip", ip)
            .putInt("pc_port", port)
            .putString("last_mode", if (finished) "CAMP_FINISHED" else mode)
            .putString("last_sub_mode", subMode)
            .putString("status_label", statusLabel)
            .putString("selected_subject", selectedSubject)
            .putInt("remaining_seconds", remainingSeconds)
            .putLong("locked_until_epoch_ms", effectiveLockedUntil)
            .putLong("camp_end_epoch_ms", campEndEpochMs)
            .putBoolean("camp_finished", finished)
            .apply()

        _state.value = CampSnapshot(
            campName = campName,
            pcIp = ip,
            pcPort = port,
            mode = if (finished) "CAMP_FINISHED" else mode,
            subMode = subMode,
            statusLabel = statusLabel,
            selectedSubject = selectedSubject,
            remainingSeconds = remainingSeconds,
            lockedUntilEpochMs = effectiveLockedUntil,
            campEndEpochMs = campEndEpochMs,
            alarmActive = if (finished) false else alarmActive,
            pcOnline = true,
            campFinished = finished,
            currentForegroundPkg = currentForegroundPackage
        )
    }

    fun markOffline(context: Context) {
        val cur = _state.value
        val now = System.currentTimeMillis()
        if (cur.campEndEpochMs > 0L && now >= cur.campEndEpochMs) {
            markCampFinished(context)
            return
        }

        // Bağlantı Kopma Koruması: Wi-Fi kapatılsa bile son bilinen blok bitiş saatine kadar kilitli kalır!
        val stillLocked = cur.lockedUntilEpochMs > now
        val offlineRemSec = if (stillLocked) ((cur.lockedUntilEpochMs - now) / 1000L).toInt() else cur.remainingSeconds
        val effectiveMode = if (stillLocked) "STUDY" else if (cur.mode == "STUDY") "FREE" else cur.mode

        _state.value = cur.copy(
            mode = effectiveMode,
            remainingSeconds = offlineRemSec,
            pcOnline = false,
            alarmActive = false
        )
    }

    fun markCampFinished(context: Context) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putBoolean("camp_finished", true)
            .putString("last_mode", "CAMP_FINISHED")
            .putLong("locked_until_epoch_ms", 0L)
            .apply()

        _state.value = _state.value.copy(
            mode = "CAMP_FINISHED",
            lockedUntilEpochMs = 0L,
            alarmActive = false,
            campFinished = true
        )
    }

    fun isEffectiveStudyLockActive(context: Context): Boolean {
        val now = System.currentTimeMillis()
        val cur = _state.value
        if (cur.campFinished || cur.mode == "CAMP_FINISHED") {
            return false
        }
        if (cur.campEndEpochMs > 0L && now >= cur.campEndEpochMs) {
            markCampFinished(context)
            return false
        }
        if (cur.pcOnline && cur.mode == "STUDY") {
            return true
        }
        if (!cur.pcOnline && cur.lockedUntilEpochMs > now) {
            return true
        }
        return false
    }

    fun grantTemporaryDialerPass(durationMs: Long = 90_000L) {
        dialerPassUntilEpochMs = System.currentTimeMillis() + durationMs
    }

    fun isDialerPassActive(): Boolean {
        return System.currentTimeMillis() < dialerPassUntilEpochMs
    }
}
