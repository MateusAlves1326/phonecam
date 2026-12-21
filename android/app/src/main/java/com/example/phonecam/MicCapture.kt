package com.example.phonecam

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder

/** Grava o microfone (48 kHz, mono, 16 bits) e entrega blocos de 20 ms. */
class MicCapture(private val onAudio: (ByteArray) -> Unit) : Thread("mic-capture") {
    @Volatile private var running = true

    fun shutdown() {
        running = false
    }

    @SuppressLint("MissingPermission") // o servico so cria esta classe com a permissao concedida
    override fun run() {
        val minimum = AudioRecord.getMinBufferSize(
            RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
        )
        val record = try {
            AudioRecord(
                MediaRecorder.AudioSource.VOICE_COMMUNICATION, // reduz eco e ruido
                RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                maxOf(minimum, CHUNK * 4),
            )
        } catch (_: Exception) {
            return
        }
        try {
            record.startRecording()
            val chunk = ByteArray(CHUNK)
            while (running) {
                val read = record.read(chunk, 0, chunk.size)
                if (read <= 0) break
                onAudio(chunk.copyOf(read))
            }
        } catch (_: Exception) { /* microfone indisponivel: segue so com video */
        } finally {
            record.release()
        }
    }

    private companion object {
        const val RATE = 48000
        const val CHUNK = RATE / 50 * 2
    }
}
