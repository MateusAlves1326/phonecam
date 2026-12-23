"""Efeitos de fundo: recorta a pessoa com o PP-HumanSeg (OpenCV Zoo) e trata o resto."""

import os
import sys
import threading

import cv2
import numpy as np

# nome na linha de comando -> rotulo na pagina de controle
MODES = {
    "nenhum": "Sem efeito",
    "desfocar": "Fundo desfocado",
    "escurecer": "Fundo escuro",
    "cinza": "Fundo preto e branco",
    "imagem": "Imagem (escolhida no app)",
}

# empacotado (PyInstaller) os arquivos ficam em sys._MEIPASS
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(BASE, "models", "humanseg.onnx")


def _blur(img):
    # desfoca numa copia pequena: mesmo visual e muito mais rapido
    h, w = img.shape[:2]
    small = cv2.resize(img, (w // 8, h // 8), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 3)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def _dark(img):
    return cv2.convertScaleAbs(img, alpha=0.25)


def _gray(img):
    return cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)


def _cover(image, w, h):
    """Preenche w x h sem distorcer, cortando o que sobrar."""
    ih, iw = image.shape[:2]
    scale = max(w / iw, h / ih)
    nw, nh = max(w, round(iw * scale)), max(h, round(ih * scale))
    resized = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA)
    x, y = (nw - w) // 2, (nh - h) // 2
    return resized[y : y + h, x : x + w]


BACKGROUNDS = {"desfocar": _blur, "escurecer": _dark, "cinza": _gray}


class Effects:
    def __init__(self, mode="nenhum"):
        self.mode = mode
        self.lock = threading.Lock()  # a rede do OpenCV nao e thread-safe
        self.net = None
        self.previous = None  # mascara do frame anterior, para a borda nao tremer
        self.image = None  # foto de fundo enviada pelo app
        self.covered = None  # a mesma foto ja no tamanho do frame

    def set_image(self, jpeg):
        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if image is not None:
            self.image, self.covered = image, None

    def mask(self, img):
        """Mascara float32 (0 = fundo, 1 = pessoa) do tamanho do frame."""
        with self.lock:
            if self.net is None:
                self.net = cv2.dnn.readNet(MODEL)
            blob = cv2.dnn.blobFromImage(
                img, 1 / 127.5, (192, 192), (127.5, 127.5, 127.5), swapRB=True
            )
            self.net.setInput(blob)
            person = self.net.forward()[0, 1]
            if self.previous is not None:
                person = 0.7 * person + 0.3 * self.previous
            self.previous = person
        # aperta a transicao para reduzir o halo em volta da pessoa
        person = np.clip((person - 0.3) / 0.4, 0, 1).astype(np.float32)
        return cv2.resize(
            person, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR
        )

    def apply(self, img, mode):
        image = self.image
        if mode == "imagem" and image is not None:
            h, w = img.shape[:2]
            background = self.covered
            if background is None or background.shape[:2] != (h, w):
                background = self.covered = _cover(image, w, h)
        elif mode in BACKGROUNDS:
            background = BACKGROUNDS[mode](img)
        else:
            return img
        mask = self.mask(img)
        return cv2.blendLinear(img, background, mask, 1.0 - mask)
