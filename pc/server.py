"""PhoneCam - servidor do PC.

Recebe frames JPEG do celular (TCP), e:
  1. serve um stream MJPEG em http://localhost:8080/video  (use como "Fonte de Midia" no OBS)
  2. opcionalmente expoe uma webcam virtual (--vcam) para Zoom, Discord, Meet etc.

Protocolo (celular -> PC), repetido por frame:
  uint32 big-endian  tamanho do JPEG
  uint16 big-endian  12 bits de baixo: rotacao em graus (0, 90, 180, 270)
                     4 bits de cima: efeito escolhido no app (0 = nenhuma escolha,
                     1 em diante = posicao em effects.MODES).
                     15 = o conteudo nao e video, e a foto de fundo escolhida no app
                     14 = o conteudo e audio do microfone (PCM 16 bits, mono, 48 kHz)
  bytes              JPEG
"""
import argparse
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

from audio import CABLE, Speaker
from effects import MODES, Effects

HEADER = struct.Struct(">IH")
BACKGROUND_IMAGE = 15
AUDIO = 14
MAX_FRAME = 8 * 1024 * 1024  # protecao contra lixo na rede

ROTATIONS = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}


class Latest:
    """Guarda o ultimo frame processado e avisa quem esta esperando por um novo."""

    def __init__(self):
        self.cond = threading.Condition()
        self.frame = None  # BGR ndarray
        self.jpeg = None   # bytes
        self.seq = 0
        self.connected = False

    def publish(self, frame, jpeg):
        with self.cond:
            self.frame, self.jpeg = frame, jpeg
            self.seq += 1
            self.cond.notify_all()

    def wait_new(self, last_seq, timeout=2.0):
        with self.cond:
            self.cond.wait_for(lambda: self.seq != last_seq, timeout)
            return self.seq, self.jpeg


state = Latest()
effects = Effects()


def fit(frame, w, h):
    """Redimensiona mantendo proporcao e preenche o resto com preto (letterbox)."""
    fh, fw = frame.shape[:2]
    if (fw, fh) == (w, h):
        return frame
    scale = min(w / fw, h / fh)
    nw, nh = int(fw * scale), int(fh * scale)
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((h, w, 3), np.uint8)
    x, y = (w - nw) // 2, (h - nh) // 2
    canvas[y:y + nh, x:x + nw] = resized
    return canvas


def recv_exact(conn, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("celular desconectou")
        buf += chunk
    return bytes(buf)


class Slot:
    """Guarda so o frame mais novo ainda nao processado, para o atraso nao acumular."""

    def __init__(self):
        self.cond = threading.Condition()
        self.item = None
        self.closed = False

    def put(self, item):
        with self.cond:
            self.item = item
            self.cond.notify()

    def take(self):
        with self.cond:
            self.cond.wait_for(lambda: self.item is not None or self.closed)
            item, self.item = self.item, None
            return item

    def close(self):
        with self.cond:
            self.closed = True
            self.cond.notify()


def process_frames(slot, args):
    while (item := slot.take()) is not None:
        rot, data = item
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue
        # frame ja no formato de saida: repassa o JPEG do celular sem recomprimir
        mode = effects.mode  # pode mudar pela pagina /painel a qualquer momento
        untouched = (mode == "nenhum" and rot not in ROTATIONS and not args.mirror
                     and img.shape[:2] == (args.height, args.width))
        if untouched:
            state.publish(img, data)
            continue
        if rot in ROTATIONS:
            img = cv2.rotate(img, ROTATIONS[rot])
        if args.mirror:
            img = cv2.flip(img, 1)
        img = effects.apply(img, mode)
        img = fit(img, args.width, args.height)
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            state.publish(img, jpg.tobytes())


def handle_phone(conn, addr, args, server):
    print(f"[cam] celular conectado: {addr[0]}")
    state.connected = True
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    slot = Slot()
    threading.Thread(target=process_frames, args=(slot, args), daemon=True).start()
    app_choice = 0
    try:
        while True:
            size, rot = HEADER.unpack(recv_exact(conn, HEADER.size))
            if size == 0 or size > MAX_FRAME:
                raise ValueError(f"tamanho de frame invalido: {size}")
            choice, rot = rot >> 12, rot & 0x0FFF
            data = recv_exact(conn, size)
            if choice == AUDIO:
                if server.speaker is not None:
                    server.speaker.write(data)
                continue
            if choice == BACKGROUND_IMAGE:
                effects.set_image(data)
                print("[fx] foto de fundo recebida")
                continue
            # so aplica quando muda no app, para o /painel tambem poder trocar
            if choice != app_choice and 1 <= choice <= len(MODES):
                app_choice = choice
                effects.mode = list(MODES)[choice - 1]
                print(f"[fx] app escolheu: {effects.mode}")
            slot.put((rot, data))
    except (ConnectionError, ValueError, OSError) as e:
        print(f"[cam] conexao encerrada: {e}")
    finally:
        slot.close()
        with server.lock:
            server.conns.discard(conn)
            state.connected = bool(server.conns)
        conn.close()


def close_quietly(conn):
    try:
        conn.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    conn.close()


def phone_listener(srv, args, server):
    print(f"[cam] aguardando celular na porta {args.port}")
    while not server.stop_event.is_set():
        try:
            conn, addr = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        # um celular por vez: a conexao nova assume e derruba a antiga
        with server.lock:
            for old in server.conns:
                close_quietly(old)
            server.conns = {conn}
        threading.Thread(target=handle_phone, args=(conn, addr, args, server),
                         daemon=True).start()
    srv.close()


PANEL = """<!doctype html><meta charset="utf-8"><title>PhoneCam</title>
<style>
body{margin:0 auto;max-width:720px;padding:24px;background:#0f1115;color:#f2f4f8;font:16px system-ui}
img{width:100%;border-radius:16px;background:#000}
a{display:inline-block;margin:12px 8px 0 0;padding:12px 18px;border-radius:12px;
  background:#1a1d24;color:inherit;text-decoration:none}
a.on{background:#4f8cff}
</style>
<h1>PhoneCam</h1><img src="/video"><div>{buttons}</div>"""


class MjpegHandler(BaseHTTPRequestHandler):
    stop_event = threading.Event()

    def log_message(self, *a):
        pass

    def send_html(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def panel(self):
        """Controle dos efeitos. So responde para o proprio PC."""
        if self.client_address[0] != "127.0.0.1":
            self.send_error(403)
            return
        mode = self.path.partition("?fundo=")[2]
        if mode in MODES:
            effects.mode = mode
        buttons = "".join(
            f'<a href="/painel?fundo={key}" class="{"on" if key == effects.mode else ""}">{label}</a>'
            for key, label in MODES.items())
        self.send_html(PANEL.replace("{buttons}", buttons).encode("utf-8"))

    def do_GET(self):
        if self.path.partition("?")[0] == "/painel":
            self.panel()
            return
        if self.path == "/":
            body = b'<html><body style="margin:0;background:#000"><img src="/video" style="width:100%"></body></html>'
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path != "/video":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        seq = -1
        try:
            while not self.stop_event.is_set():
                seq, jpg = state.wait_new(seq)
                if jpg is None:
                    continue
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n")
                self.wfile.write(f"Content-Length: {len(jpg)}\r\n\r\n".encode())
                self.wfile.write(jpg + b"\r\n")
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass


def virtual_camera(args, server):
    try:
        import pyvirtualcam

        kwargs = {"backend": args.backend} if args.backend else {}
        black = np.zeros((args.height, args.width, 3), np.uint8)
        with pyvirtualcam.Camera(args.width, args.height, args.fps,
                                 fmt=pyvirtualcam.PixelFormat.BGR, **kwargs) as cam:
            print(f"[vcam] webcam virtual ativa: {cam.device}")
            while not server.stop_event.is_set():
                frame = state.frame if state.frame is not None else black
                cam.send(frame)
                cam.sleep_until_next_frame()
    except Exception as e:  # sem OBS/UnityCapture instalado, ou sem a biblioteca
        print(f"[vcam] webcam virtual indisponivel: {e}")


class Server:
    """Servidor do PC: recebe o celular na porta TCP e serve o video em HTTP.

    start() levanta OSError se uma das portas ja estiver em uso; stop() desliga tudo."""

    def __init__(self, args):
        self.args = args
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.conns = set()
        self.speaker = None
        self.phone_srv = None
        self.httpd = None

    def start(self):
        a = self.args
        phone = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            phone.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            phone.bind(("0.0.0.0", a.port))
            phone.listen(5)
            phone.settimeout(0.5)
            MjpegHandler.stop_event = self.stop_event
            self.httpd = ThreadingHTTPServer(("0.0.0.0", a.http_port), MjpegHandler)
        except OSError:
            phone.close()
            raise
        self.httpd.daemon_threads = True
        self.phone_srv = phone
        state.frame = state.jpeg = None
        state.connected = False
        effects.mode = a.fundo
        if a.audio != "nao":
            self.speaker = Speaker(a.audio)
        print(f"[fx] efeitos em http://localhost:{a.http_port}/painel")
        print(f"[http] stream MJPEG em http://localhost:{a.http_port}/video")
        threading.Thread(target=phone_listener, args=(phone, a, self), daemon=True).start()
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        if a.vcam:
            threading.Thread(target=virtual_camera, args=(a, self), daemon=True).start()

    def stop(self):
        self.stop_event.set()
        with self.lock:
            for conn in self.conns:
                close_quietly(conn)
            self.conns = set()
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
        if self.speaker is not None:
            self.speaker.close()
        state.connected = False


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="PhoneCam - servidor do PC")
    p.add_argument("--port", type=int, default=5000, help="porta TCP do celular")
    p.add_argument("--http-port", type=int, default=8080, help="porta do stream MJPEG")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--mirror", action="store_true", help="espelhar imagem")
    p.add_argument("--vcam", action="store_true", help="criar webcam virtual (pyvirtualcam)")
    p.add_argument("--backend", default=None,
                   help="backend do pyvirtualcam: obs, unitycapture, v4l2loopback")
    p.add_argument("--fundo", choices=list(MODES), default="nenhum",
                   help="efeito de fundo inicial (troque ao vivo em /painel)")
    p.add_argument("--audio", default=CABLE,
                   help="saida para o microfone do celular (parte do nome); 'nao' desliga")
    return p.parse_args(argv)


def main():
    args = parse_args()
    server = Server(args)
    try:
        server.start()
    except OSError as e:
        raise SystemExit(f"nao foi possivel abrir as portas {args.port}/{args.http_port}: {e}")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nencerrando")
        server.stop()


if __name__ == "__main__":
    main()
