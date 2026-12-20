package com.pocketmic.app

import android.content.Context
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper

/** A selectable microphone input on this phone (`key == ""` means Automatic / system default). */
data class MicInputOption(
    val key: String,
    val label: String,
    val device: AudioDeviceInfo? = null,
)

/**
 * Enumerates available microphone inputs (built-in, wired headset, USB-C, Bluetooth) and watches
 * for hot-plug changes on the main thread.
 */
class MicDeviceMonitor(
    context: Context,
    private val defaultLabel: String,
    private val onChange: (List<MicInputOption>) -> Unit,
) {
    private val audioManager = context.applicationContext.getSystemService(AudioManager::class.java)
    private var registered = false

    private val callback = object : AudioDeviceCallback() {
        override fun onAudioDevicesAdded(addedDevices: Array<out AudioDeviceInfo>) = report()
        override fun onAudioDevicesRemoved(removedDevices: Array<out AudioDeviceInfo>) = report()
    }

    fun start() {
        if (registered || audioManager == null) return
        audioManager.registerAudioDeviceCallback(callback, Handler(Looper.getMainLooper()))
        registered = true
        report()
    }

    fun stop() {
        if (!registered || audioManager == null) return
        audioManager.unregisterAudioDeviceCallback(callback)
        registered = false
    }

    fun currentOptions(): List<MicInputOption> = buildOptions(audioManager, defaultLabel)

    private fun report() = onChange(currentOptions())

    companion object {
        private val SUPPORTED_TYPES = setOf(
            AudioDeviceInfo.TYPE_BUILTIN_MIC,
            AudioDeviceInfo.TYPE_WIRED_HEADSET,
            AudioDeviceInfo.TYPE_USB_DEVICE,
            AudioDeviceInfo.TYPE_USB_HEADSET,
            AudioDeviceInfo.TYPE_BLUETOOTH_SCO,
            AudioDeviceInfo.TYPE_LINE_ANALOG,
            AudioDeviceInfo.TYPE_AUX_LINE,
            // API 31+ Bluetooth LE Audio headset (26)
            26,
        )

        fun keyFor(device: AudioDeviceInfo): String {
            val address = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) device.address else ""
            val product = device.productName?.toString()?.trim().orEmpty()
            return "${device.type}:$address:$product"
        }

        fun findByKey(context: Context, key: String): AudioDeviceInfo? {
            if (key.isBlank()) return null
            val am = context.applicationContext.getSystemService(AudioManager::class.java) ?: return null
            return am.getDevices(AudioManager.GET_DEVICES_INPUTS)
                .firstOrNull { it.type in SUPPORTED_TYPES && keyFor(it) == key }
        }

        fun buildOptions(audioManager: AudioManager?, defaultLabel: String): List<MicInputOption> {
            val options = mutableListOf(MicInputOption(key = "", label = defaultLabel, device = null))
            val inputs = audioManager?.getDevices(AudioManager.GET_DEVICES_INPUTS)
                ?.filter { it.type in SUPPORTED_TYPES }
                ?: return options

            val seenKeys = HashSet<String>()
            val builtInCount = inputs.count { it.type == AudioDeviceInfo.TYPE_BUILTIN_MIC }
            var builtInIndex = 0
            for (device in inputs) {
                val key = keyFor(device)
                if (!seenKeys.add(key)) continue
                val label = labelFor(device, builtInCount, if (device.type == AudioDeviceInfo.TYPE_BUILTIN_MIC) ++builtInIndex else 0)
                options += MicInputOption(key = key, label = label, device = device)
            }
            return options
        }

        private fun labelFor(device: AudioDeviceInfo, builtInCount: Int, builtInIndex: Int): String {
            val product = device.productName?.toString()?.trim().orEmpty()
            val address = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) device.address.trim() else ""
            return when (device.type) {
                AudioDeviceInfo.TYPE_BUILTIN_MIC -> when {
                    builtInCount <= 1 -> "Built-in mic"
                    address.isNotEmpty() -> "Built-in mic ($address)"
                    else -> "Built-in mic #$builtInIndex"
                }
                AudioDeviceInfo.TYPE_WIRED_HEADSET ->
                    if (product.isNotEmpty()) "Wired headset ($product)" else "Wired headset"
                AudioDeviceInfo.TYPE_USB_DEVICE, AudioDeviceInfo.TYPE_USB_HEADSET ->
                    if (product.isNotEmpty()) "USB mic ($product)" else "USB microphone"
                AudioDeviceInfo.TYPE_BLUETOOTH_SCO, 26 ->
                    if (product.isNotEmpty()) "Bluetooth ($product)" else "Bluetooth mic"
                AudioDeviceInfo.TYPE_LINE_ANALOG, AudioDeviceInfo.TYPE_AUX_LINE ->
                    if (product.isNotEmpty()) "Line-in ($product)" else "Line-in"
                else -> product.ifEmpty { "Microphone" }
            }
        }
    }
}
