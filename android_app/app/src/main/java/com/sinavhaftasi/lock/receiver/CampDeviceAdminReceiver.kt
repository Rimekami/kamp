package com.sinavhaftasi.lock.receiver

import android.app.admin.DeviceAdminReceiver
import android.content.Context
import android.content.Intent
import com.sinavhaftasi.lock.model.CampStateStore

class CampDeviceAdminReceiver : DeviceAdminReceiver() {
    override fun onDisableRequested(context: Context, intent: Intent): CharSequence {
        return if (CampStateStore.isEffectiveStudyLockActive(context)) {
            "SINAV HAFTASI DERS MODU AKTİF! Aktif odak bloğu bitmeden Cihaz Yöneticisi koruması kapatılamaz."
        } else {
            "Sınav Haftası koruma yöneticisi devre dışı bırakılıyor."
        }
    }
}
