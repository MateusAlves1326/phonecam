package com.example.phonecam

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.graphics.ImageFormat
import android.graphics.Rect
import android.graphics.YuvImage
import android.hardware.camera2.CaptureRequest
import android.net.wifi.WifiManager
import android.os.Binder
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.util.Range
import android.util.Size
import android.view.OrientationEventListener
import android.view.Surface
import androidx.camera.camera2.interop.Camera2Interop
import androidx.camera.camera2.interop.ExperimentalCamera2Interop
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleService
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.Executors
import java.util.concurrent.Semaphore

/**
 * Dono da camera e da transmissao. Como servico em primeiro plano, continua
 * funcionando com o app minimizado, fechado nos recentes ou com a tela apagada.
 */
class CameraService : LifecycleService() {

    inner class LocalBinder : Binder() {
        val service get() = this@CameraService
    }

    private val binder = LocalBinder()
    private val main = Handler(Looper.getMainLooper())
    private val analysisExecutor = Executors.newSingleThreadExecutor()
    // A compressao JPEG e a parte lenta: roda em paralelo, sem fila (frame extra e descartado).
    private val encoders = Executors.newFixedThreadPool(ENCODERS)
    private val freeEncoders = Semaphore(ENCODERS)
    private val buffers = ConcurrentLinkedQueue<ByteArray>() // evita alocar ~3 MB por frame
    private var frameNumber = 0L // usado so pela thread de analise
    private val prefs by lazy { getSharedPreferences("phonecam", MODE_PRIVATE) }

    @Volatile private var sender: FrameSender? = null
    private var imageAnalysis: ImageAnalysis? = null
    private var previewUseCase: Preview? = null
    private var surfaceProvider: Preview.SurfaceProvider? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var wifiLock: WifiManager.WifiLock? = null
    private var destroyed = false
    private var mic: MicCapture? = null
    var useMic = false
        private set
    @Volatile private var lastFrameAt = 0L

    // Se outro app tomar a camera, o CameraX pode desistir de reabrir: religa quando os frames param.
    private val watchdog = object : Runnable {
        override fun run() {
            if (SystemClock.elapsedRealtime() - lastFrameAt > NO_FRAMES_MS) bindCamera()
            main.postDelayed(this, NO_FRAMES_MS)
        }
    }

    val isStreaming get() = sender != null
    var status = "Parado"
        private set
    var useFrontCamera = false
        private set
    var canSwitchCamera = false
        private set

    /** Efeitos de fundo, na mesma ordem de MODES no servidor (pc/effects.py). */
    enum class Effect(val label: String) {
        NONE("Sem efeito"), BLUR("Desfocado"), DARK("Escuro"), GRAY("P&B"), IMAGE("Imagem")
    }

    @Volatile var effect = Effect.NONE
        private set

    /** Foto de fundo (JPEG) enviada ao PC quando a conexao abre ou quando muda. */
    @Volatile private var background: ByteArray? = null

    fun reloadBackground() {
        val file = File(filesDir, BACKGROUND_FILE)
        val bytes = if (file.exists()) file.readBytes() else null
        // so troca a referencia se o conteudo mudou, para nao reenviar a toa
        if (!bytes.contentEquals(background)) background = bytes
    }

    /** A tela registra aqui para se redesenhar quando algo muda. */
    var onChange: (() -> Unit)? = null

    enum class Orientation { AUTO, HORIZONTAL, VERTICAL }

    var orientation = Orientation.AUTO
        private set

    // Ultimas posicoes lidas do sensor; cada modo usa a que combina com ele.
    private var lastRotation = Surface.ROTATION_0
    private var lastLandscape = Surface.ROTATION_90
    private var lastPortrait = Surface.ROTATION_0

    // A imagem acompanha como o celular esta sendo segurado (dentro do modo escolhido).
    private val orientationListener by lazy {
        object : OrientationEventListener(this) {
            override fun onOrientationChanged(degrees: Int) {
                if (degrees == ORIENTATION_UNKNOWN) return
                lastRotation = when (degrees) {
                    in 45 until 135 -> Surface.ROTATION_270
                    in 135 until 225 -> Surface.ROTATION_180
                    in 225 until 315 -> Surface.ROTATION_90
                    else -> Surface.ROTATION_0
                }
                if (lastRotation == Surface.ROTATION_90 || lastRotation == Surface.ROTATION_270) {
                    lastLandscape = lastRotation
                } else {
                    lastPortrait = lastRotation
                }
                applyRotation()
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        useFrontCamera = prefs.getBoolean("front", false)
        useMic = prefs.getBoolean("mic", false)
        orientation = Orientation.values()[prefs.getInt("orientation", 0)]
        effect = Effect.values()[prefs.getInt("effect", 0)]
        reloadBackground()
        orientationListener.enable()
        bindCamera()
        main.postDelayed(watchdog, NO_FRAMES_MS)
    }

    override fun onBind(intent: Intent): IBinder {
        super.onBind(intent)
        return binder
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        when (intent?.action) {
            ACTION_START -> startStreaming(
                intent.getStringExtra(EXTRA_HOST).orEmpty(),
                intent.getIntExtra(EXTRA_PORT, 5000),
            )
            ACTION_STOP -> stopStreaming()
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        destroyed = true
        main.removeCallbacks(watchdog)
        orientationListener.disable()
        sender?.shutdown()
        sender = null
        updateMic()
        releaseLocks()
        analysisExecutor.shutdown()
        encoders.shutdown()
        super.onDestroy()
    }

    fun setPreview(provider: Preview.SurfaceProvider?) {
        surfaceProvider = provider
        previewUseCase?.setSurfaceProvider(provider)
    }

    fun switchCamera() {
        useFrontCamera = !useFrontCamera
        prefs.edit().putBoolean("front", useFrontCamera).apply()
        bindCamera() // a transmissao continua; so a camera e trocada
    }

    fun cycleOrientation() {
        val modes = Orientation.values()
        orientation = modes[(orientation.ordinal + 1) % modes.size]
        prefs.edit().putInt("orientation", orientation.ordinal).apply()
        applyRotation()
        onChange?.invoke()
    }

    fun cycleEffect() {
        val effects = Effect.values()
        effect = effects[(effect.ordinal + 1) % effects.size]
        prefs.edit().putInt("effect", effect.ordinal).apply()
        onChange?.invoke()
    }

    private fun applyRotation() {
        imageAnalysis?.targetRotation = when (orientation) {
            Orientation.AUTO -> lastRotation
            Orientation.HORIZONTAL -> lastLandscape
            Orientation.VERTICAL -> lastPortrait
        }
    }

    fun setMic(on: Boolean) {
        useMic = on
        prefs.edit().putBoolean("mic", on).apply()
        if (isStreaming) {
            goForeground() // o tipo "microfone" precisa estar declarado antes de gravar
            updateMic()
        }
        onChange?.invoke()
    }

    private fun micAllowed() = ContextCompat.checkSelfPermission(
        this, Manifest.permission.RECORD_AUDIO
    ) == PackageManager.PERMISSION_GRANTED

    /** Liga ou desliga a gravacao conforme a transmissao e a escolha do usuario. */
    private fun updateMic() {
        val wanted = sender != null && useMic && micAllowed()
        if (wanted && mic == null) {
            mic = MicCapture { sender?.submitAudio(it) }.also { it.start() }
        } else if (!wanted) {
            mic?.shutdown()
            mic = null
        }
    }

    private fun goForeground() {
        var types = 0
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            types = ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA
            if (useMic && micAllowed()) types = types or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
        }
        ServiceCompat.startForeground(this, NOTIFICATION_ID, buildNotification(), types)
    }

    private fun startStreaming(host: String, port: Int) {
        goForeground()
        sender?.shutdown()
        acquireLocks()
        lateinit var created: FrameSender
        created = FrameSender(host, port, { background }) { msg ->
            // ignora avisos atrasados de uma transmissao ja encerrada
            main.post { if (sender === created) update(msg) }
        }
        sender = created
        created.start()
        updateMic()
        update("Conectando a $host:$port...")
    }

    fun stopStreaming() {
        sender?.shutdown()
        sender = null
        updateMic()
        releaseLocks()
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf() // se a tela estiver aberta, o servico vive ate ela fechar
        update("Parado")
    }

    private fun update(message: String) {
        status = message
        onChange?.invoke()
    }

    private fun buildNotification(): Notification {
        val manager = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL, "Transmissao", NotificationManager.IMPORTANCE_LOW)
            )
        }
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE
        )
        val stop = PendingIntent.getService(
            this, 1, Intent(this, CameraService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.presence_video_online)
            .setContentTitle("PhoneCam")
            .setContentText(
                if (useMic && micAllowed()) "Camera e microfone ligados, transmitindo para o PC"
                else "Camera ligada, transmitindo para o PC"
            )
            .setContentIntent(open)
            .addAction(0, "Parar", stop)
            .setOngoing(true)
            .build()
    }

    /** Mantem CPU e Wi-Fi acordados com a tela apagada. */
    @Suppress("DEPRECATION")
    private fun acquireLocks() {
        if (wakeLock == null) {
            wakeLock = (getSystemService(Context.POWER_SERVICE) as PowerManager)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "phonecam:stream")
                .apply { acquire() }
        }
        if (wifiLock == null) {
            wifiLock = (applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager)
                .createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "phonecam:stream")
                .apply { acquire() }
        }
    }

    private fun releaseLocks() {
        wakeLock?.release()
        wakeLock = null
        wifiLock?.release()
        wifiLock = null
    }

    @androidx.annotation.OptIn(markerClass = [ExperimentalCamera2Interop::class])
    private fun bindCamera() {
        lastFrameAt = SystemClock.elapsedRealtime() // prazo para a camera comecar a entregar
        val providerFuture = ProcessCameraProvider.getInstance(this)
        providerFuture.addListener({
            if (destroyed) return@addListener
            val provider = providerFuture.get()

            val preview = Preview.Builder().build()
            preview.setSurfaceProvider(surfaceProvider)
            previewUseCase = preview

            val resolution = ResolutionSelector.Builder()
                .setAspectRatioStrategy(AspectRatioStrategy.RATIO_16_9_FALLBACK_AUTO_STRATEGY)
                .setResolutionStrategy(
                    ResolutionStrategy(
                        Size(1920, 1080),
                        ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER,
                    )
                )
                .build()
            val builder = ImageAnalysis.Builder()
                .setResolutionSelector(resolution)
                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
            Camera2Interop.Extender(builder).setCaptureRequestOption(
                CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, Range(30, 30)
            )
            val analysis = builder.build()
            imageAnalysis = analysis
            applyRotation()

            analysis.setAnalyzer(analysisExecutor) { image ->
                lastFrameAt = SystemClock.elapsedRealtime()
                val s = sender
                if (s != null && freeEncoders.tryAcquire()) {
                    var queued = false
                    try {
                        val size = image.width * image.height * 3 / 2
                        val nv21 = buffers.poll()?.takeIf { it.size == size } ?: ByteArray(size)
                        image.copyToNv21(nv21)
                        val w = image.width
                        val h = image.height
                        // 4 bits de cima: efeito escolhido (1 em diante); resto: rotacao
                        val rotation = image.imageInfo.rotationDegrees or ((effect.ordinal + 1) shl 12)
                        val number = ++frameNumber
                        encoders.execute {
                            try {
                                s.submit(compress(nv21, w, h, JPEG_QUALITY), rotation, number)
                            } finally {
                                buffers.offer(nv21)
                                freeEncoders.release()
                            }
                        }
                        queued = true
                    } catch (_: Exception) { /* frame ruim, ignora */ }
                    if (!queued) freeEncoders.release()
                }
                image.close()
            }

            val hasFront = provider.hasCamera(CameraSelector.DEFAULT_FRONT_CAMERA)
            val hasBack = provider.hasCamera(CameraSelector.DEFAULT_BACK_CAMERA)
            if (!hasBack) useFrontCamera = true
            if (!hasFront) useFrontCamera = false
            canSwitchCamera = hasFront && hasBack

            provider.unbindAll()
            provider.bindToLifecycle(
                this,
                if (useFrontCamera) CameraSelector.DEFAULT_FRONT_CAMERA
                else CameraSelector.DEFAULT_BACK_CAMERA,
                preview,
                analysis,
            )
            onChange?.invoke()
        }, ContextCompat.getMainExecutor(this))
    }

    companion object {
        const val BACKGROUND_FILE = "fundo.jpg"
        const val ACTION_START = "com.example.phonecam.START"
        const val ACTION_STOP = "com.example.phonecam.STOP"
        const val EXTRA_HOST = "host"
        const val EXTRA_PORT = "port"
        private const val CHANNEL = "stream"
        private const val NOTIFICATION_ID = 1
        private const val ENCODERS = 2
        private const val NO_FRAMES_MS = 4000L
        private const val JPEG_QUALITY = 85
    }
}

/** YUV_420_888 -> NV21, respeitando rowStride/pixelStride dos planos. */
private fun ImageProxy.copyToNv21(nv21: ByteArray) {
    val w = width
    val h = height

    val yPlane = planes[0]
    val yBuf = yPlane.buffer
    var pos = 0
    for (row in 0 until h) {
        yBuf.position(row * yPlane.rowStride)
        yBuf.get(nv21, pos, w)
        pos += w
    }

    val uPlane = planes[1]
    val vPlane = planes[2]
    val uBuf = uPlane.buffer
    val vBuf = vPlane.buffer
    // Na maioria dos aparelhos os planos V e U ja estao intercalados na memoria (NV21):
    // ai da para copiar a linha inteira de uma vez, muito mais rapido que byte a byte.
    val interleaved = uPlane.pixelStride == 2 && vPlane.pixelStride == 2 &&
        (0 until minOf(w / 2 - 1, 64)).all { vBuf.get(it * 2 + 1) == uBuf.get(it * 2) }
    if (interleaved) {
        for (row in 0 until h / 2) {
            vBuf.position(row * vPlane.rowStride)
            vBuf.get(nv21, pos, w - 1)
            pos += w - 1
            // o ultimo U da linha fica fora do trecho copiado do plano V
            nv21[pos++] = uBuf.get(row * uPlane.rowStride + w - 2)
        }
    } else {
        for (row in 0 until h / 2) {
            for (col in 0 until w / 2) {
                nv21[pos++] = vBuf.get(row * vPlane.rowStride + col * vPlane.pixelStride)
                nv21[pos++] = uBuf.get(row * uPlane.rowStride + col * uPlane.pixelStride)
            }
        }
    }
}

private fun compress(nv21: ByteArray, w: Int, h: Int, quality: Int): ByteArray {
    val out = ByteArrayOutputStream()
    YuvImage(nv21, ImageFormat.NV21, w, h, null).compressToJpeg(Rect(0, 0, w, h), quality, out)
    return out.toByteArray()
}
