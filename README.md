<p align="center"><img src="docs/icon.png" width="96" alt="Ícone do PhoneCam"></p>

# PhoneCam

Usa a câmera e o microfone de um celular Android como webcam no PC (Windows), por cabo USB ou Wi-Fi.

**Baixe o app do celular (`.apk`) e o programa do PC (`PhoneCam.exe`) em [Releases](https://github.com/MateusAlves1326/phonecam/releases/latest) e siga o [COMO_USAR.md](COMO_USAR.md).**

## Recursos

- Vídeo em 1080p, até 30 FPS
- Câmera traseira ou frontal
- Orientação automática, horizontal ou vertical
- Efeitos de fundo: desfocado, escuro, preto e branco ou uma foto da galeria
- Microfone do celular
- Continua transmitindo com o app fechado ou a tela apagada
- Saída para OBS, navegador e webcam virtual

## Como funciona

```
Celular (Kotlin/CameraX)                PhoneCam.exe / server.py (PC)
  vídeo JPEG + áudio PCM  --TCP 5000-->  efeitos  --+--> http://localhost:8080/        (navegador, OBS)
                                                    +--> http://localhost:8080/video   (stream MJPEG)
                                                    +--> webcam virtual (--vcam)       (Zoom, Discord, Meet)
                                         áudio    ----> VB-CABLE                       (microfone virtual)
```

O celular captura e comprime. O servidor faz o recorte de pessoa e os efeitos.

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `pc/app.py` | Programa do PC com janela (abre o servidor, mostra o IP, opções) |
| `pc/icon/make_icons.py` | Desenha e gera os ícones do app e do programa do PC |
| `pc/build_exe.ps1` | Gera o `dist\PhoneCam.exe` com o PyInstaller |
| `pc/server.py` | Recebe do celular, serve o stream, o painel e a webcam virtual (também roda sozinho, pela linha de comando) |
| `pc/effects.py` | Efeitos de fundo |
| `pc/audio.py` | Saída do microfone |
| `pc/models/humanseg.onnx` | Modelo PP-HumanSeg (OpenCV Zoo, Apache 2.0) |
| `android/.../CameraService.kt` | Câmera e transmissão (serviço em primeiro plano) |
| `android/.../MainActivity.kt` | Tela do app |
| `android/.../FrameSender.kt` | Conexão com o PC |
| `android/.../MicCapture.kt` | Gravação do microfone |

## Opções do servidor

Na janela do `PhoneCam.exe` ficam as principais (orientação, espelhar, webcam virtual, microfone). As demais valem para `python server.py`:

| Opção | Padrão | Função |
|---|---|---|
| `--port` | 5000 | Porta que o celular usa |
| `--http-port` | 8080 | Porta do stream e do painel |
| `--width`, `--height` | 1920, 1080 | Tamanho da saída |
| `--mirror` | desligado | Espelha a imagem |
| `--fundo` | `nenhum` | `nenhum`, `desfocar`, `escurecer`, `cinza` ou `imagem` |
| `--audio` | `CABLE Input` | Parte do nome da saída de áudio; `nao` desliga |
| `--vcam` | desligado | Cria a webcam virtual |
| `--backend` | automático | `obs` ou `unitycapture` |
| `--fps` | 30 | FPS da webcam virtual |

## Protocolo

Cada mensagem do celular para o PC:

| Campo | Tamanho | Conteúdo |
|---|---|---|
| tamanho | `uint32` big-endian | bytes do conteúdo (máximo 8 MB) |
| tipo | `uint16` big-endian | 4 bits de cima: código; 12 bits de baixo: rotação |
| conteúdo | `tamanho` bytes | ver o código |

| Código | Conteúdo |
|---|---|
| 0 | Frame JPEG |
| 1 a 5 | Frame JPEG + efeito escolhido no app |
| 14 | Áudio PCM 16 bits, mono, 48 kHz |
| 15 | Foto de fundo (JPEG) |

## Gerar o PhoneCam.exe

```powershell
cd pc
.\build_exe.ps1
```

Cria `dist\PhoneCam.exe` (um arquivo só, com Python, OpenCV e o modelo dentro). Como não é assinado, o Windows pode mostrar o aviso do SmartScreen na primeira vez. O script usa um ambiente `pc\.venv` com o Python 3.14 (o `pyvirtualcam`, da webcam virtual, ainda não existe para o 3.15) e o cria sozinho na primeira vez.

## Gerar o APK

```powershell
cd android
.\gradlew assembleRelease
```

A assinatura usa `%USERPROFILE%\.phonecam\keystore.properties` (`storeFile`, `storePassword`, `keyAlias`, `keyPassword`). Sem esse arquivo o APK release sai sem assinatura; para testes use `assembleDebug`.

## Segurança

O servidor não tem senha. Enquanto ele roda, qualquer aparelho na mesma rede pode ver o vídeo (porta 8080) ou enviar conteúdo (porta 5000). Use em redes de confiança. O painel `/painel` só responde ao próprio PC.

## Próximos passos

- Descoberta automática do PC
- Flash, foco e resolução no app
- H.264 no lugar de JPEG
- Sincronia entre áudio e vídeo
- Senha de acesso

## Licença

[MIT](LICENSE). O modelo `pc/models/humanseg.onnx` vem do OpenCV Zoo e segue a licença Apache 2.0.

Contribuições: pull requests só de colaboradores autorizados. Para sugerir algo, abra uma issue.
