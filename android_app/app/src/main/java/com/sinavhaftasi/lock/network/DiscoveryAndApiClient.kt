package com.sinavhaftasi.lock.network

import android.content.Context
import android.net.wifi.WifiManager
import com.sinavhaftasi.lock.util.OemPermissionHelper
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.URL
import java.net.URLEncoder

data class DiscoveredPc(
    val ip: String,
    val apiPort: Int
)

data class RemoteCampStatus(
    val campName: String,
    val mode: String,
    val subMode: String,
    val statusLabel: String,
    val selectedSubject: String,
    val remainingSeconds: Int,
    val blockEndEpochMs: Long,
    val campEndEpochMs: Long,
    val alarmActive: Boolean
)

object DiscoveryAndApiClient {
    private const val UDP_PORT = 8766
    private const val DISCOVERY_MAGIC = "SINAV_HAFTASI_BEACON_V1"
    private const val DISCOVERY_PROBE = "SINAV_HAFTASI_DISCOVER"

    fun discoverPcViaUdp(context: Context, timeoutMs: Int = 2600): DiscoveredPc? {
        val wifi = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
        val multicastLock = wifi?.createMulticastLock("SinavHaftasiUdpLock")?.apply {
            setReferenceCounted(false)
            try {
                acquire()
            } catch (_: Exception) {}
        }

        var socket: DatagramSocket? = null
        try {
            socket = DatagramSocket(null).apply {
                reuseAddress = true
                broadcast = true
                soTimeout = timeoutMs
                bind(InetSocketAddress(UDP_PORT))
            }

            val probeBytes = DISCOVERY_PROBE.toByteArray(Charsets.UTF_8)
            for (targetAddr in buildBroadcastTargets(wifi)) {
                try {
                    val pkt = DatagramPacket(
                        probeBytes,
                        probeBytes.size,
                        InetAddress.getByName(targetAddr),
                        UDP_PORT
                    )
                    socket.send(pkt)
                } catch (_: Exception) {}
            }

            val buf = ByteArray(2048)
            val deadline = System.currentTimeMillis() + timeoutMs
            while (System.currentTimeMillis() < deadline) {
                val recv = DatagramPacket(buf, buf.size)
                socket.receive(recv)
                val text = String(recv.data, 0, recv.length, Charsets.UTF_8).trim()
                if (text.contains(DISCOVERY_MAGIC)) {
                    val json = JSONObject(text)
                    val port = json.optInt("api_port", 8765)
                    val senderIp = recv.address?.hostAddress ?: ""
                    if (senderIp.isNotEmpty() && !senderIp.startsWith("127.")) {
                        return DiscoveredPc(ip = senderIp, apiPort = port)
                    }
                    val ipsArr = json.optJSONArray("ips")
                    if (ipsArr != null && ipsArr.length() > 0) {
                        return DiscoveredPc(ip = ipsArr.getString(0), apiPort = port)
                    }
                }
            }
        } catch (_: Exception) {
        } finally {
            try {
                socket?.close()
            } catch (_: Exception) {}
            try {
                if (multicastLock?.isHeld == true) multicastLock.release()
            } catch (_: Exception) {}
        }
        return null
    }

    @Suppress("DEPRECATION")
    private fun buildBroadcastTargets(wifi: WifiManager?): List<String> {
        val targets = mutableSetOf("255.255.255.255")
        try {
            val dhcp = wifi?.dhcpInfo
            if (dhcp != null && dhcp.ipAddress != 0 && dhcp.netmask != 0) {
                val bcast = (dhcp.ipAddress and dhcp.netmask) or dhcp.netmask.inv()
                val ipStr = String.format(
                    "%d.%d.%d.%d",
                    bcast and 0xff,
                    (bcast shr 8) and 0xff,
                    (bcast shr 16) and 0xff,
                    (bcast shr 24) and 0xff
                )
                targets.add(ipStr)
            }
        } catch (_: Exception) {}
        return targets.toList()
    }

    fun fetchStatusFromPc(ip: String, port: Int = 8765): RemoteCampStatus? {
        if (ip.isBlank()) return null
        var conn: HttpURLConnection? = null
        return try {
            val encodedModel = URLEncoder.encode(OemPermissionHelper.detectedDeviceDisplayName(), "UTF-8")
            val endpoint = URL("http://$ip:$port/status?source=android&device_model=$encodedModel")
            conn = (endpoint.openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 2000
                readTimeout = 2000
                useCaches = false
                setRequestProperty("X-Device-Source", "android")
            }
            if (conn.responseCode != 200) return null
            val body = BufferedReader(InputStreamReader(conn.inputStream, Charsets.UTF_8)).use {
                it.readText()
            }
            val json = JSONObject(body)
            RemoteCampStatus(
                campName = json.optString("camp_name", "Sınav Haftası"),
                mode = json.optString("mode", "PRE_CAMP"),
                subMode = json.optString("sub_mode", ""),
                statusLabel = json.optString("status_label", ""),
                selectedSubject = json.optString("selected_subject", "Ders"),
                remainingSeconds = json.optInt("remaining_seconds", 0),
                blockEndEpochMs = json.optLong("block_end_epoch_ms", 0L),
                campEndEpochMs = json.optLong("camp_end_epoch_ms", 0L),
                alarmActive = json.optBoolean("alarm_active", false)
            )
        } catch (_: Exception) {
            null
        } finally {
            try {
                conn?.disconnect()
            } catch (_: Exception) {}
        }
    }
}
