"""PhoneCam - programa do PC com janela.

Abre o servidor sozinho e mostra o endereço para digitar no app do celular.
Para usar sem janela (linha de comando), rode server.py.
"""
import ctypes
import importlib.util
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

import server as srv
from effects import BASE

PORT = int(os.environ.get("PHONECAM_PORT", 5000))
HTTP_PORT = int(os.environ.get("PHONECAM_HTTP_PORT", 8080))
VERSION = "0.3"

BG = "#0f1115"
CARD = "#1a1d24"
TEXT = "#f2f4f8"
MUTED = "#8b93a3"
BLUE = "#4f8cff"
GREEN = "#3ddc84"
YELLOW = "#f5b83d"
RED = "#ff6b6b"

CONFIG = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "PhoneCam", "config.json")
DEFAULTS = {"vertical": False, "mirror": False, "vcam": False, "mic": True}


class LogWriter:
    """Troca o print() por uma fila, porque o programa empacotado nao tem terminal."""

    def __init__(self, q):
        self.q = q

    def write(self, text):
        if text:
            self.q.put(text)

    def flush(self):
        pass

    def isatty(self):
        return False


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return {**DEFAULTS, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
    except OSError:
        pass


def local_ip():
    """IP do PC na rede local (o da conexao que sai para a internet/roteador)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # UDP: nao envia nada
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def find_adb():
    candidates = [
        shutil.which("adb"),
        os.path.join(os.path.dirname(sys.executable), "platform-tools", "adb.exe"),
        os.path.join(os.path.dirname(sys.executable), "adb.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk", "platform-tools", "adb.exe"),
    ]
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def cable_installed():
    try:
        import sounddevice as sd

        return any(d["max_output_channels"] > 0 and "cable input" in d["name"].lower()
                   for d in sd.query_devices())
    except Exception:
        return False


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"PhoneCam {VERSION}")
        self.configure(bg=BG)
        self.resizable(False, False)
        try:
            self.icon = tk.PhotoImage(file=os.path.join(BASE, "icon", "phonecam.png"))
            self.iconphoto(True, self.icon)
        except tk.TclError:
            pass
        self.cfg = load_config()
        self.log_queue = queue.Queue()
        sys.stdout = sys.stderr = LogWriter(self.log_queue)
        self.server = None
        self.last_seq = 0
        self.last_time = time.time()
        self.ip = local_ip()
        self.has_vcam = importlib.util.find_spec("pyvirtualcam") is not None

        self.v_vertical = tk.BooleanVar(value=self.cfg["vertical"])
        self.v_mirror = tk.BooleanVar(value=self.cfg["mirror"])
        self.v_vcam = tk.BooleanVar(value=self.cfg["vcam"] and self.has_vcam)
        self.v_mic = tk.BooleanVar(value=self.cfg["mic"])
        self.build()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(200, self.start_server)
        self.after(500, self.tick)

    # ---------- interface ----------
    def build(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCheckbutton", background=CARD, foreground=TEXT, font=("Segoe UI", 10),
                        focuscolor=CARD)
        style.configure("TRadiobutton", background=CARD, foreground=TEXT, font=("Segoe UI", 10),
                        focuscolor=CARD)
        style.map("TCheckbutton", background=[("active", CARD)], foreground=[("disabled", MUTED)])
        style.map("TRadiobutton", background=[("active", CARD)])

        outer = tk.Frame(self, bg=BG, padx=20, pady=18)
        outer.pack()

        tk.Label(outer, text="PhoneCam", bg=BG, fg=TEXT, font=("Segoe UI", 20, "bold")).pack(anchor="w")
        self.status = tk.Label(outer, text="", bg=BG, fg=MUTED, font=("Segoe UI", 11, "bold"))
        self.status.pack(anchor="w", pady=(2, 12))

        # endereço para o app
        card = self.card(outer)
        tk.Label(card, text="No app do celular, digite:", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 10)).pack(anchor="w")
        row = tk.Frame(card, bg=CARD)
        row.pack(anchor="w", fill="x", pady=(2, 0))
        ip_text = self.ip or "sem rede"
        tk.Label(row, text=ip_text, bg=CARD, fg=TEXT, font=("Consolas", 26, "bold")).pack(side="left")
        if self.ip:
            self.button(row, "Copiar", lambda: self.copy(self.ip)).pack(side="right")
        tk.Label(card, text=f"Porta {PORT}  ·  celular e PC precisam estar no mesmo Wi-Fi",
                 bg=CARD, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w")
        self.usb_hint = tk.Label(card, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 9),
                                 wraplength=400, justify="left")
        usb = tk.Frame(card, bg=CARD)
        usb.pack(anchor="w", fill="x", pady=(10, 0))
        self.button(usb, "Conectar por cabo USB", self.usb_connect, flat=True).pack(side="left")
        tk.Label(usb, text="(use o IP 127.0.0.1 no app)", bg=CARD, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left", padx=8)

        # usar a imagem
        card = self.card(outer)
        tk.Label(card, text="Ver e usar a imagem", bg=CARD, fg=TEXT,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        row = tk.Frame(card, bg=CARD)
        row.pack(anchor="w", pady=(8, 0))
        self.button(row, "Abrir prévia", lambda: webbrowser.open(f"http://localhost:{HTTP_PORT}/")
                    ).pack(side="left")
        self.button(row, "Efeitos de fundo", lambda: webbrowser.open(f"http://localhost:{HTTP_PORT}/painel"),
                    flat=True).pack(side="left", padx=8)
        row = tk.Frame(card, bg=CARD)
        row.pack(anchor="w", fill="x", pady=(10, 0))
        self.obs_text = tk.Label(row, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 9), justify="left")
        self.obs_text.pack(side="left")
        self.button(row, "Copiar link do OBS", lambda: self.copy(f"http://localhost:{HTTP_PORT}/"),
                    flat=True).pack(side="right")

        # opções
        card = self.card(outer)
        tk.Label(card, text="Opções", bg=CARD, fg=TEXT, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        row = tk.Frame(card, bg=CARD)
        row.pack(anchor="w", pady=(6, 0))
        ttk.Radiobutton(row, text="Horizontal (1920×1080)", variable=self.v_vertical, value=False,
                        command=self.options_changed).pack(side="left")
        ttk.Radiobutton(row, text="Vertical (1080×1920)", variable=self.v_vertical, value=True,
                        command=self.options_changed).pack(side="left", padx=12)
        ttk.Checkbutton(card, text="Espelhar a imagem", variable=self.v_mirror,
                        command=self.options_changed).pack(anchor="w", pady=(6, 0))

        vcam = ttk.Checkbutton(card, text="Webcam virtual (Zoom, Discord, Meet)", variable=self.v_vcam,
                               command=self.options_changed)
        vcam.pack(anchor="w", pady=(6, 0))
        if self.has_vcam:
            hint = "Precisa do OBS Studio instalado. No programa, escolha “OBS Virtual Camera”."
        else:
            vcam.state(["disabled"])
            hint = "Indisponível nesta versão do programa."
        tk.Label(card, text=hint, bg=CARD, fg=MUTED, font=("Segoe UI", 9), wraplength=400,
                 justify="left").pack(anchor="w", padx=22)

        ttk.Checkbutton(card, text="Usar o microfone do celular", variable=self.v_mic,
                        command=self.options_changed).pack(anchor="w", pady=(6, 0))
        row = tk.Frame(card, bg=CARD)
        row.pack(anchor="w", fill="x", padx=22)
        self.cable_text = tk.Label(row, text="", bg=CARD, fg=MUTED, font=("Segoe UI", 9),
                                   wraplength=300, justify="left")
        self.cable_text.pack(side="left")
        self.cable_button = self.button(row, "Baixar VB-CABLE",
                                        lambda: webbrowser.open("https://vb-audio.com/Cable/"), flat=True)
        self.refresh_cable()

        # detalhes
        self.log_visible = False
        self.log_toggle = self.button(outer, "Mostrar detalhes", self.toggle_log, flat=True, bg=BG)
        self.log_toggle.pack(anchor="w", pady=(4, 0))
        self.log = tk.Text(outer, height=8, width=58, bg=CARD, fg=MUTED, relief="flat",
                           font=("Consolas", 9), state="disabled", wrap="word")

    def card(self, parent):
        frame = tk.Frame(parent, bg=CARD, padx=16, pady=14, width=440)
        frame.pack(fill="x", pady=(0, 10))
        return frame

    def button(self, parent, text, command, flat=False, bg=CARD):
        bg, fg = (bg, BLUE) if flat else (BLUE, "#ffffff")
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, relief="flat", bd=0,
                         activebackground=bg, activeforeground=fg, cursor="hand2",
                         font=("Segoe UI", 10, "bold"), padx=12 if not flat else 0, pady=6)

    def copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)

    def toggle_log(self):
        self.log_visible = not self.log_visible
        if self.log_visible:
            self.log.pack(pady=(6, 0))
            self.log_toggle.config(text="Esconder detalhes")
        else:
            self.log.pack_forget()
            self.log_toggle.config(text="Mostrar detalhes")

    def refresh_cable(self):
        if cable_installed():
            self.cable_text.config(text="VB-CABLE instalado. No Zoom/Discord/OBS, escolha "
                                        "“CABLE Output” como microfone.")
            self.cable_button.pack_forget()
        else:
            self.cable_text.config(text="Precisa do VB-CABLE (grátis). Instale como administrador "
                                        "e reinicie o PC.")
            self.cable_button.pack(side="right")

    # ---------- servidor ----------
    def make_args(self):
        vertical = self.v_vertical.get()
        argv = ["--port", str(PORT), "--http-port", str(HTTP_PORT),
                "--width", "1080" if vertical else "1920",
                "--height", "1920" if vertical else "1080"]
        if self.v_mirror.get():
            argv.append("--mirror")
        if self.v_vcam.get() and self.has_vcam:
            argv.append("--vcam")
        if not self.v_mic.get():
            argv += ["--audio", "nao"]
        return srv.parse_args(argv)

    def start_server(self):
        args = self.make_args()
        self.obs_text.config(text=f"No OBS: fonte Navegador, http://localhost:{HTTP_PORT}/\n"
                                  f"largura {args.width}, altura {args.height}")
        server = srv.Server(args)
        try:
            server.start()
        except OSError as e:
            self.server = None
            print(f"[erro] portas {PORT}/{HTTP_PORT} ocupadas: {e}")
            return
        self.server = server

    def stop_server(self):
        if self.server is not None:
            self.server.stop()
            self.server = None

    def options_changed(self):
        save_config({"vertical": self.v_vertical.get(), "mirror": self.v_mirror.get(),
                     "vcam": self.v_vcam.get(), "mic": self.v_mic.get()})
        self.stop_server()
        self.start_server()

    def usb_message(self, color, text):
        self.usb_hint.config(fg=color, text=text)
        self.usb_hint.pack(anchor="w", pady=(6, 0))

    def usb_connect(self):
        adb = find_adb()
        if adb is None:
            self.usb_message(YELLOW, "O adb não foi encontrado. Baixe o Android SDK Platform-Tools e deixe a pasta "
                                     "platform-tools ao lado deste programa, ou use o Wi-Fi.")
            return
        try:
            out = subprocess.run([adb, "reverse", f"tcp:{PORT}", f"tcp:{PORT}"], capture_output=True,
                                 text=True, timeout=15, creationflags=0x08000000)  # sem janela
        except (OSError, subprocess.TimeoutExpired) as e:
            self.usb_message(RED, f"Falhou: {e}")
            return
        if out.returncode == 0:
            self.usb_message(GREEN, "Pronto. No app, use o IP 127.0.0.1 e toque em Iniciar.")
        else:
            msg = (out.stderr or out.stdout).strip().splitlines()
            self.usb_message(RED, "Não deu: " + (msg[-1] if msg else "celular não encontrado")
                             + ". Ligue a depuração USB e aceite o aviso no celular.")

    # ---------- atualização periódica ----------
    def tick(self):
        while True:
            try:
                text = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.log.config(state="normal")
            self.log.insert("end", text)
            self.log.see("end")
            self.log.config(state="disabled")

        now = time.time()
        fps = (srv.state.seq - self.last_seq) / max(now - self.last_time, 0.001)
        self.last_seq, self.last_time = srv.state.seq, now
        if self.server is None:
            self.status.config(fg=RED, text=f"● Portas {PORT}/{HTTP_PORT} em uso. O PhoneCam já está aberto?")
        elif srv.state.connected:
            self.status.config(fg=GREEN, text=f"● Celular conectado  ·  {fps:.0f} FPS")
        else:
            self.status.config(fg=YELLOW, text="● Aguardando o celular...")
        self.after(1000, self.tick)

    def on_close(self):
        self.stop_server()
        self.destroy()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texto nitido em telas com zoom
    except (AttributeError, OSError):
        pass
    App().mainloop()


if __name__ == "__main__":
    main()
