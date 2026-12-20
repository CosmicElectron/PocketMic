package com.pocketmic.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Handler
import android.os.Looper
import java.net.Inet4Address
import java.net.NetworkInterface
import java.net.SocketException

/** A local IPv4 address on which PCs can reach PocketMic (Wi-Fi, USB tethering, or hotspot). */
data class LocalEndpoint(val kind: String, val ip: String)

/**
 * Tracks this phone's reachable local IPv4 addresses across Wi-Fi, USB tethering, and mobile
 * hotspot, reporting updates on the main thread.
 */
class WifiAddressMonitor(
    context: Context,
    private val onChange: (List<LocalEndpoint>) -> Unit,
) {
    private val connectivity = context.applicationContext.getSystemService(ConnectivityManager::class.java)
    private val wifiAddresses = LinkedHashMap<Network, String?>()
    private val ethernetAddresses = LinkedHashMap<Network, String?>()
    private var registered = false

    private val wifiCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onLinkPropertiesChanged(network: Network, linkProperties: LinkProperties) {
            wifiAddresses[network] = ipv4Of(linkProperties)
            report()
        }

        override fun onLost(network: Network) {
            wifiAddresses.remove(network)
            report()
        }
    }

    private val ethernetCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onLinkPropertiesChanged(network: Network, linkProperties: LinkProperties) {
            ethernetAddresses[network] = ipv4Of(linkProperties)
            report()
        }

        override fun onLost(network: Network) {
            ethernetAddresses.remove(network)
            report()
        }
    }

    fun start() {
        if (registered || connectivity == null) return
        val handler = Handler(Looper.getMainLooper())
        connectivity.activeNetwork?.let { network ->
            val caps = connectivity.getNetworkCapabilities(network)
            val props = connectivity.getLinkProperties(network)
            if (caps != null && props != null && !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) {
                if (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) {
                    wifiAddresses[network] = ipv4Of(props)
                } else if (caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) {
                    ethernetAddresses[network] = ipv4Of(props)
                }
            }
        }
        connectivity.registerNetworkCallback(
            NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(),
            wifiCallback,
            handler,
        )
        connectivity.registerNetworkCallback(
            NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_ETHERNET).build(),
            ethernetCallback,
            handler,
        )
        registered = true
        report()
    }

    fun refresh() {
        if (registered) report()
    }

    fun stop() {
        if (!registered) return
        connectivity?.unregisterNetworkCallback(wifiCallback)
        connectivity?.unregisterNetworkCallback(ethernetCallback)
        registered = false
        wifiAddresses.clear()
        ethernetAddresses.clear()
    }

    private fun report() {
        val result = mutableListOf<LocalEndpoint>()
        val seen = HashSet<String>()
        for (ip in wifiAddresses.values.filterNotNull()) {
            if (seen.add(ip)) result += LocalEndpoint("Wi-Fi", ip)
        }
        for (ip in ethernetAddresses.values.filterNotNull()) {
            if (seen.add(ip)) result += LocalEndpoint("USB", ip)
        }
        // Also pick up USB tethering (rndis/ncm/usb) and Wi-Fi hotspot (ap/swlan) interfaces that
        // Android does not expose as ConnectivityManager client networks.
        for (ep in scanTetherInterfaces()) {
            if (seen.add(ep.ip)) result += ep
        }
        onChange(result)
    }

    private fun scanTetherInterfaces(): List<LocalEndpoint> {
        val found = mutableListOf<LocalEndpoint>()
        val ifaces = try {
            NetworkInterface.getNetworkInterfaces()
        } catch (_: SocketException) {
            return found
        } ?: return found
        while (ifaces.hasMoreElements()) {
            val iface = ifaces.nextElement()
            val up = try {
                iface.isUp && !iface.isLoopback
            } catch (_: SocketException) {
                false
            }
            if (!up) continue
            val name = iface.name.orEmpty().lowercase()
            val kind = when {
                name.startsWith("rndis") || name.startsWith("ncm") || name.startsWith("usb") -> "USB"
                name.startsWith("ap") || name.startsWith("swlan") -> "Hotspot"
                else -> continue
            }
            val addrs = iface.inetAddresses
            while (addrs.hasMoreElements()) {
                val addr = addrs.nextElement()
                if (addr is Inet4Address && !addr.isLoopbackAddress && !addr.isLinkLocalAddress) {
                    addr.hostAddress?.let { found += LocalEndpoint(kind, it) }
                }
            }
        }
        return found
    }

    private fun ipv4Of(properties: LinkProperties): String? =
        properties.linkAddresses
            .map { it.address }
            .firstOrNull { it is Inet4Address && !it.isLoopbackAddress }
            ?.hostAddress
}
