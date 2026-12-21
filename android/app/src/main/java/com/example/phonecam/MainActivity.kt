package com.example.phonecam

import android.Manifest
import android.content.ComponentName
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageDecoder
import android.net.Uri
import android.content.res.ColorStateList
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.view.PreviewView
import com.google.android.material.materialswitch.MaterialSwitch
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import java.io.File

/** So a tela: a camera e a transmissao ficam no [CameraService]. */
class MainActivity : AppCompatActivity() {

    private lateinit var preview: PreviewView
    private lateinit var hostInput: EditText
    private lateinit var portInput: EditText
    private lateinit var toggle: Button
    private lateinit var switchCamera: Button
    private lateinit var orientation: Button
    private lateinit var effect: Button
    private lateinit var status: TextView

    private lateinit var pickImage: Button
    private lateinit var micSwitch: MaterialSwitch
    private val askMic = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (it) service?.setMic(true) else {
            micSwitch.isChecked = false
            Toast.makeText(this, "Permissao de microfone negada", Toast.LENGTH_LONG).show()
        }
    }
    private val gallery = registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) saveBackground(uri)
    }

    private var service: CameraService? = null
    private var bound = false
    private var visible = false

    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            val s = (binder as CameraService.LocalBinder).service
            service = s
            s.onChange = { render() }
            s.setPreview(preview.surfaceProvider)
            s.reloadBackground() // pode ter sido escolhida uma foto nova na galeria
            render()
        }

        override fun onServiceDisconnected(name: ComponentName) {
            service = null
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        preview = findViewById(R.id.preview)
        hostInput = findViewById(R.id.host)
        portInput = findViewById(R.id.port)
        toggle = findViewById(R.id.toggle)
        switchCamera = findViewById(R.id.switchCamera)
        status = findViewById(R.id.status)
        orientation = findViewById(R.id.orientation)
        orientation.setOnClickListener { service?.cycleOrientation() }
        micSwitch = findViewById(R.id.mic)
        micSwitch.setOnClickListener {
            when {
                !micSwitch.isChecked -> service?.setMic(false)
                granted(Manifest.permission.RECORD_AUDIO) -> service?.setMic(true)
                else -> askMic.launch(Manifest.permission.RECORD_AUDIO)
            }
        }
        effect = findViewById(R.id.effect)
        effect.setOnClickListener { service?.cycleEffect() }
        pickImage = findViewById(R.id.pickImage)
        pickImage.setOnClickListener { gallery.launch("image/*") }

        toggle.setOnClickListener {
            val s = service ?: return@setOnClickListener
            if (s.isStreaming) s.stopStreaming() else start()
        }
        switchCamera.setOnClickListener { service?.switchCamera() }

        if (!hasCameraPermission()) {
            val wanted = mutableListOf(Manifest.permission.CAMERA)
            if (Build.VERSION.SDK_INT >= 33) wanted += Manifest.permission.POST_NOTIFICATIONS
            ActivityCompat.requestPermissions(this, wanted.toTypedArray(), 1)
        } else if (Build.VERSION.SDK_INT >= 33 && !granted(Manifest.permission.POST_NOTIFICATIONS)) {
            ActivityCompat.requestPermissions(
                this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1
            )
        }
    }

    override fun onStart() {
        super.onStart()
        visible = true
        connect()
    }

    override fun onStop() {
        visible = false
        service?.let {
            it.onChange = null
            it.setPreview(null)
        }
        service = null
        if (bound) unbindService(connection)
        bound = false
        super.onStop()
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(code, perms, results)
        if (!hasCameraPermission()) status.text = "Permissao de camera negada"
        else if (visible) connect()
    }

    private fun granted(permission: String) =
        ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED

    /** Guarda uma copia reduzida da foto (no maximo ~1920 px) dentro do app. */
    private fun saveBackground(uri: Uri) {
        try {
            val bitmap = if (Build.VERSION.SDK_INT >= 28) {
                // ImageDecoder ja respeita a orientacao gravada na foto
                ImageDecoder.decodeBitmap(ImageDecoder.createSource(contentResolver, uri)) { d, info, _ ->
                    val largest = maxOf(info.size.width, info.size.height)
                    if (largest > 1920) {
                        d.setTargetSize(
                            info.size.width * 1920 / largest, info.size.height * 1920 / largest
                        )
                    }
                    d.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                }
            } else {
                val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                contentResolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, bounds) }
                val options = BitmapFactory.Options().apply {
                    inSampleSize = maxOf(1, maxOf(bounds.outWidth, bounds.outHeight) / 1920)
                }
                contentResolver.openInputStream(uri)!!.use { BitmapFactory.decodeStream(it, null, options)!! }
            }
            File(filesDir, CameraService.BACKGROUND_FILE).outputStream().use {
                bitmap.compress(Bitmap.CompressFormat.JPEG, 90, it)
            }
            service?.reloadBackground()
            Toast.makeText(this, "Foto de fundo definida", Toast.LENGTH_SHORT).show()
        } catch (e: Exception) {
            Toast.makeText(this, "Nao foi possivel abrir a foto", Toast.LENGTH_LONG).show()
        }
    }

    private fun color(id: Int) = ContextCompat.getColor(this, id)

    private fun hasCameraPermission() = granted(Manifest.permission.CAMERA)

    private fun connect() {
        if (bound || !hasCameraPermission()) return
        bound = bindService(Intent(this, CameraService::class.java), connection, BIND_AUTO_CREATE)
    }

    private fun start() {
        val intent = Intent(this, CameraService::class.java)
            .setAction(CameraService.ACTION_START)
            .putExtra(CameraService.EXTRA_HOST, hostInput.text.toString().trim())
            .putExtra(CameraService.EXTRA_PORT, portInput.text.toString().toIntOrNull() ?: 5000)
        ContextCompat.startForegroundService(this, intent)
    }

    private fun render() {
        val s = service ?: return
        toggle.text = if (s.isStreaming) "Parar" else "Iniciar"
        status.text = s.status
        status.setTextColor(
            color(
                when {
                    !s.isStreaming -> R.color.text_muted
                    s.status.startsWith("Transmitindo") -> R.color.status_ok
                    else -> R.color.status_wait
                }
            )
        )
        toggle.backgroundTintList =
            ColorStateList.valueOf(color(if (s.isStreaming) R.color.stop else R.color.accent))
        hostInput.isEnabled = !s.isStreaming
        portInput.isEnabled = !s.isStreaming
        micSwitch.isChecked = s.useMic && granted(Manifest.permission.RECORD_AUDIO)
        effect.isEnabled = true
        effect.text = s.effect.label
        pickImage.visibility =
            if (s.effect == CameraService.Effect.IMAGE) View.VISIBLE else View.GONE
        orientation.isEnabled = true
        orientation.text = when (s.orientation) {
            CameraService.Orientation.AUTO -> "Auto"
            CameraService.Orientation.HORIZONTAL -> "Horizontal"
            CameraService.Orientation.VERTICAL -> "Vertical"
        }
        switchCamera.isEnabled = s.canSwitchCamera
        switchCamera.text = if (s.useFrontCamera) "Frontal" else "Traseira"
    }
}
