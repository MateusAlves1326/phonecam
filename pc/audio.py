"""Toca o audio do microfone do celular num cabo virtual, que os outros apps usam como microfone."""
import threading

RATE = 48000  # mono, 16 bits (o mesmo que o app envia)
CABLE = "CABLE Input"  # nome do dispositivo do VB-CABLE
MAX_BUFFER = RATE * 2 * 200 // 1000  # no maximo 200 ms guardados, para nao acumular atraso


class Speaker:
    def __init__(self, device=CABLE):
        self.buffer = bytearray()
        self.lock = threading.Lock()
        self.stream = None
        try:
            import sounddevice as sd

            found = next((i for i, d in enumerate(sd.query_devices())
                          if d["max_output_channels"] > 0 and device.lower() in d["name"].lower()),
                         None)
            if found is None:
                print(f"[mic] dispositivo '{device}' nao encontrado: audio do celular ignorado.")
                print("[mic] instale o VB-CABLE (https://vb-audio.com/Cable/) e reinicie o servidor")
                return
            self.stream = sd.RawOutputStream(RATE, device=found, channels=1, dtype="int16",
                                             callback=self._fill, latency="low")
            self.stream.start()
            print(f"[mic] audio do celular vai para: {sd.query_devices(found)['name']}")
        except Exception as e:  # sem a biblioteca ou dispositivo ocupado: segue so com video
            print(f"[mic] audio indisponivel: {e}")
            self.stream = None

    def close(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None

    def write(self, pcm):
        if self.stream is None:
            return
        with self.lock:
            self.buffer += pcm
            if len(self.buffer) > MAX_BUFFER:
                del self.buffer[:len(self.buffer) - MAX_BUFFER]

    def _fill(self, out, frames, time_info, status):
        size = len(out)
        with self.lock:
            chunk = bytes(self.buffer[:size])
            del self.buffer[:size]
        out[:] = chunk + bytes(size - len(chunk))  # completa com silencio
