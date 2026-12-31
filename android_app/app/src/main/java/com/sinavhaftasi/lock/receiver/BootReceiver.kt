package com.sinavhaftasi.lock.receiver

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.sinavhaftasi.lock.model.CampStateStore
import com.sinavhaftasi.lock.service.CampMonitorService

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val snap = CampStateStore.loadInitial(context)
        if (!snap.campFinished) {
            CampMonitorService.startServiceSafely(context, CampMonitorService.ACTION_ENSURE_OVERLAY)
        }
    }
}
