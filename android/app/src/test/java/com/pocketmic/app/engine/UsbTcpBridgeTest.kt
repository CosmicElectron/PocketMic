package com.pocketmic.app.engine

import com.pocketmic.app.protocol.Accept
import com.pocketmic.app.protocol.Announce
import com.pocketmic.app.protocol.Audio
import com.pocketmic.app.protocol.Bye
import com.pocketmic.app.protocol.Connect
import com.pocketmic.app.protocol.Discover
import com.pocketmic.app.protocol.Keepalive
import com.pocketmic.app.protocol.Message
import com.pocketmic.app.protocol.Protocol
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.DataInputStream
import java.net.InetAddress
import java.net.Socket

class UsbTcpBridgeTest {
    private class ManualSource : AudioSource {
        @Volatile var sink: AudioSink? = null
        override fun start(sink: AudioSink) { this.sink = sink }
        override fun stop() { sink = null }
        fun pushFrame() {
            val frame = ShortArray(Protocol.FRAME_SAMPLES) { 1000 }
            sink?.onFrame(frame)
        }
    }

    private fun writeFrame(socket: Socket, msg: Message) {
        val data = msg.encode()
        val out = socket.getOutputStream()
        out.write(data.size and 0xFF)
        out.write((data.size ushr 8) and 0xFF)
        out.write(data)
        out.flush()
    }

    private fun readFrame(input: DataInputStream): Message? {
        val lo = input.readUnsignedByte()
        val hi = input.readUnsignedByte()
        val len = lo or (hi shl 8)
        val buf = ByteArray(len)
        input.readFully(buf)
        return Protocol.decode(buf, 0, len)
    }

    @Test
    fun loopbackUsbBridgeHandlesDiscoverConnectAudioKeepaliveAndBye() {
        val source = ManualSource()
        val engine = StreamEngine(
            EngineConfig(
                phoneId = 0x12345678L,
                phoneName = "USB Pixel",
                port = 0,
                bindAddress = InetAddress.getLoopbackAddress(),
                enableUsbBridge = true,
            ),
            source,
        )
        engine.start()
        try {
            val deadline = System.currentTimeMillis() + 5_000
            while (engine.snapshot().usbPort == 0 && System.currentTimeMillis() < deadline) {
                Thread.sleep(10)
            }
            val usbPort = engine.snapshot().usbPort
            assertTrue("usbPort should be bound", usbPort > 0)

            Socket(InetAddress.getLoopbackAddress(), usbPort).use { sock ->
                sock.soTimeout = 3_000
                val input = DataInputStream(sock.getInputStream())

                writeFrame(sock, Discover(pcId = 0x11223344L, pcName = "Desk"))
                val announce = readFrame(input) as Announce
                assertEquals("USB Pixel", announce.phoneName)
                assertEquals(Protocol.PhoneState.READY, announce.state)

                writeFrame(sock, Connect(sessionId = 0xDEADBEEFL, pcId = 0x11223344L, pcName = "Desk"))
                val accept = readFrame(input) as Accept
                assertEquals(0xDEADBEEFL, accept.sessionId)
                assertEquals(Protocol.FRAME_SAMPLES, accept.frameSamples)

                val streamingSnap = engine.snapshot()
                assertEquals(EngineState.STREAMING, streamingSnap.state)
                assertTrue(streamingSnap.overUsb)
                assertEquals("USB", streamingSnap.pcAddress)

                source.pushFrame()
                val audio = readFrame(input) as Audio
                assertEquals(0xDEADBEEFL, audio.sessionId)
                assertEquals(0L, audio.seq)
                assertEquals(Protocol.FRAME_SAMPLES, audio.samples.size)

                writeFrame(sock, Keepalive(0xDEADBEEFL, highestSeq = 0L, lossPermille = 0, bufferMs = 40))
                val waitKeepalive = System.currentTimeMillis() + 2_000
                while (engine.snapshot().bufferMs == null && System.currentTimeMillis() < waitKeepalive) {
                    Thread.sleep(10)
                }
                assertEquals(40, engine.snapshot().bufferMs)

                writeFrame(sock, Bye(0xDEADBEEFL))
                val waitBye = System.currentTimeMillis() + 2_000
                while (engine.snapshot().state == EngineState.STREAMING && System.currentTimeMillis() < waitBye) {
                    Thread.sleep(10)
                }
                assertEquals(EngineState.WAITING, engine.snapshot().state)
                assertFalse(engine.snapshot().overUsb)
            }
        } finally {
            engine.stop()
        }
    }
}
