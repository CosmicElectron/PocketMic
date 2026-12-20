package com.pocketmic.app.engine

import com.pocketmic.app.protocol.Protocol
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.DataInputStream
import java.io.EOFException
import java.io.IOException
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketAddress
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Loopback-only framed TCP server (127.0.0.1:<port>) for USB connections via `adb forward`.
 *
 * Each PocketMic Protocol v1 datagram is prefixed with a 2-byte little-endian unsigned length.
 * Binding strictly to loopback ensures the TCP socket is never reachable over Wi-Fi.
 * Outgoing frames go through a small bounded queue so a stalled USB link never blocks audio capture.
 */
class UsbTcpBridge(
    private val port: Int,
    private val onPacket: (data: ByteArray, length: Int, client: UsbTcpClient) -> Unit,
    private val onDisconnect: (client: UsbTcpClient) -> Unit,
) {
    private val closed = AtomicBoolean(false)
    private var server: ServerSocket? = null
    private var acceptThread: Thread? = null
    @Volatile private var activeClient: UsbTcpClient? = null

    val localPort: Int
        get() = server?.localPort ?: 0

    /** Opens the loopback server socket. Throws IOException if binding fails. */
    fun start() {
        val sock = ServerSocket().apply {
            reuseAddress = true
            bind(InetSocketAddress(InetAddress.getLoopbackAddress(), port), 2)
        }
        server = sock
        acceptThread = Thread({ acceptLoop(sock) }, "PocketMic-usb-accept").apply {
            isDaemon = true
            start()
        }
    }

    fun close() {
        if (!closed.compareAndSet(false, true)) return
        activeClient?.close()
        activeClient = null
        try {
            server?.close()
        } catch (_: IOException) {
        }
        server = null
        acceptThread?.join(500)
        acceptThread = null
    }

    private fun acceptLoop(sock: ServerSocket) {
        while (!closed.get()) {
            val accepted = try {
                sock.accept()
            } catch (_: IOException) {
                break
            }
            try {
                accepted.tcpNoDelay = true
            } catch (_: IOException) {
            }
            val client = UsbTcpClient(accepted)
            activeClient?.close()
            activeClient = client
            client.start(onPacket, onDisconnect)
        }
    }
}

/** One active loopback TCP connection carrying length-prefixed Protocol v1 packets. */
class UsbTcpClient(private val socket: Socket) {
    val remoteAddress: SocketAddress = socket.remoteSocketAddress
        ?: InetSocketAddress(InetAddress.getLoopbackAddress(), 0)

    private val closed = AtomicBoolean(false)
    private val sendQueue = ArrayBlockingQueue<ByteArray>(SEND_QUEUE_CAPACITY)
    private var readerThread: Thread? = null
    private var writerThread: Thread? = null

    val isClosed: Boolean get() = closed.get()

    internal fun start(
        onPacket: (ByteArray, Int, UsbTcpClient) -> Unit,
        onDisconnect: (UsbTcpClient) -> Unit,
    ) {
        writerThread = Thread({ writeLoop() }, "PocketMic-usb-tx").apply {
            isDaemon = true
            start()
        }
        readerThread = Thread({ readLoop(onPacket, onDisconnect) }, "PocketMic-usb-rx").apply {
            isDaemon = true
            start()
        }
    }

    /** Non-blocking enqueue for outgoing Protocol v1 bytes. Returns false if dropped or closed. */
    fun send(data: ByteArray, length: Int): Boolean {
        if (closed.get() || length <= 0 || length > 0xFFFF) return false
        val framed = ByteArray(length + 2)
        framed[0] = (length and 0xFF).toByte()
        framed[1] = ((length ushr 8) and 0xFF).toByte()
        System.arraycopy(data, 0, framed, 2, length)
        return sendQueue.offer(framed)
    }

    fun close() {
        if (!closed.compareAndSet(false, true)) return
        sendQueue.clear()
        try {
            socket.close()
        } catch (_: IOException) {
        }
    }

    private fun writeLoop() {
        try {
            val out = BufferedOutputStream(socket.getOutputStream(), 8192)
            while (!closed.get()) {
                val frame = sendQueue.poll(100, TimeUnit.MILLISECONDS) ?: continue
                out.write(frame)
                // Flush immediately once the queue is momentarily drained for low latency.
                if (sendQueue.isEmpty()) out.flush()
            }
        } catch (_: IOException) {
            close()
        } catch (_: InterruptedException) {
            close()
        }
    }

    private fun readLoop(
        onPacket: (ByteArray, Int, UsbTcpClient) -> Unit,
        onDisconnect: (UsbTcpClient) -> Unit,
    ) {
        val lenBuf = ByteArray(2)
        val payload = ByteArray(Protocol.MAX_DATAGRAM_SIZE)
        try {
            val input = DataInputStream(BufferedInputStream(socket.getInputStream(), 8192))
            while (!closed.get()) {
                input.readFully(lenBuf)
                val frameLen = (lenBuf[0].toInt() and 0xFF) or ((lenBuf[1].toInt() and 0xFF) shl 8)
                if (frameLen == 0 || frameLen > payload.size) break
                input.readFully(payload, 0, frameLen)
                onPacket(payload, frameLen, this)
            }
        } catch (_: EOFException) {
            // Normal peer disconnect.
        } catch (_: IOException) {
            // Closed or reset.
        } finally {
            close()
            onDisconnect(this)
        }
    }

    private companion object {
        const val SEND_QUEUE_CAPACITY = 16
    }
}
