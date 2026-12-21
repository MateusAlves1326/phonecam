package com.example.phonecam

import java.io.BufferedOutputStream
import java.net.InetSocketAddress
import java.net.Socket
import java.nio.ByteBuffer
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit

/** Envia JPEGs ao PC. Mantem so os frames mais recentes para nao acumular atraso. */
class FrameSender(
    private val host: String,
    private val port: Int,
    private val background: () -> ByteArray?,
    private val onStatus: (String) -> Unit,
) : Thread("frame-sender") {

    private companion object {
        const val BACKGROUND_IMAGE = 15 shl 12
        const val AUDIO = 14 shl 12
    }

    private class Frame(val jpeg: ByteArray, val rotation: Int)

    private val queue = ArrayBlockingQueue<Frame>(1) // so o mais novo: fila = atraso
    @Volatile private var running = true

    private var lastNumber = 0L
    private val audio = ArrayBlockingQueue<ByteArray>(25) // ~0,5 s; cheio = descarta o antigo

    fun submitAudio(pcm: ByteArray) {
        if (!audio.offer(pcm)) {
            audio.poll()
            audio.offer(pcm)
        }
    }

    @Synchronized
    fun submit(jpeg: ByteArray, rotation: Int, number: Long) {
        if (number < lastNumber) return // um frame mais novo ja ficou pronto antes
        lastNumber = number
        if (!queue.offer(Frame(jpeg, rotation))) {
            queue.poll() // descarta o mais antigo
            queue.offer(Frame(jpeg, rotation))
        }
    }

    fun shutdown() {
        running = false
        interrupt()
    }

    override fun run() {
        while (running) {
            try {
                onStatus("Conectando a $host:$port...")
                Socket().use { socket ->
                    socket.tcpNoDelay = true
                    socket.connect(InetSocketAddress(host, port), 3000)
                    onStatus("Transmitindo para $host:$port")
                    val out = BufferedOutputStream(socket.getOutputStream(), 64 * 1024)
                    queue.clear()
                    audio.clear()
                    var sentBackground: ByteArray? = null // reenvia a cada conexao
                    while (running) {
                        val image = background()
                        if (image != null && image !== sentBackground) {
                            val header = ByteBuffer.allocate(6)
                                .putInt(image.size)
                                .putShort(BACKGROUND_IMAGE.toShort())
                            out.write(header.array())
                            out.write(image)
                            sentBackground = image
                        }
                        while (true) {
                            val pcm = audio.poll() ?: break
                            val header = ByteBuffer.allocate(6)
                                .putInt(pcm.size)
                                .putShort(AUDIO.toShort())
                            out.write(header.array())
                            out.write(pcm)
                        }
                        out.flush()
                        // espera curta: o audio continua saindo mesmo se o video parar
                        val f = queue.poll(10, TimeUnit.MILLISECONDS) ?: continue
                        val header = ByteBuffer.allocate(6)
                            .putInt(f.jpeg.size)
                            .putShort(f.rotation.toShort())
                        out.write(header.array())
                        out.write(f.jpeg)
                        out.flush()
                    }
                }
            } catch (e: InterruptedException) {
                return
            } catch (e: Exception) {
                if (!running) return
                onStatus("Sem conexao (${e.message}). Tentando de novo...")
                try { sleep(1500) } catch (_: InterruptedException) { return }
            }
        }
    }
}
