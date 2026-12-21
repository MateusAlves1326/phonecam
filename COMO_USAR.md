# Como usar o PhoneCam

Transforme seu celular Android em webcam (e microfone) do PC.

## O que você precisa

- PC com Windows e [Python](https://www.python.org/downloads/) instalado
- Celular com Android 7 ou mais novo
- [Android Studio](https://developer.android.com/studio), apenas se quiser compilar o app
- Os arquivos deste projeto (no GitHub: **Code > Download ZIP**)
- Cabo USB (recomendado) ou PC e celular na mesma rede Wi-Fi

---

## Instalação (só na primeira vez)

### 1. Preparar o PC

Abra o PowerShell na pasta do projeto e rode:

```powershell
cd pc
pip install -r requirements.txt
```

### 2. Liberar a depuração USB no celular

1. Em **Configurações > Sobre o telefone**, toque 7 vezes em **Número da versão**.
2. Em **Opções do desenvolvedor**, ligue **Depuração USB**.
3. Conecte o cabo e aceite o aviso **Permitir depuração USB** no celular.

### 3. Instalar o app

**Pelo APK (mais fácil):** baixe o arquivo em [Releases](https://github.com/MateusAlves1326/phonecam/releases/latest), abra no celular, permita **instalar apps desconhecidos** e conceda a **câmera** e as **notificações**. Para o cabo USB você ainda precisa do `adb`, que vem no [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools).

**Ou pelo Android Studio:**

1. No Android Studio, use **File > Open** e escolha a pasta `android`.
2. Espere o Gradle terminar de sincronizar.
3. Selecione seu celular na lista do topo e clique em **Run ▶**.
4. No celular, permita a **câmera** e as **notificações**.

---

## Usar no dia a dia

### Pelo cabo USB

**1.** No PC, inicie o servidor e deixe a janela aberta:

```powershell
cd pc
python server.py
```

**2.** Em outro PowerShell, ligue o túnel pelo cabo:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" reverse tcp:5000 tcp:5000
```

Repita este comando sempre que reconectar o cabo.

**3.** No app, deixe o IP `127.0.0.1` e a porta `5000`, e toque em **Iniciar**.

**4.** No PC, abra http://localhost:8080/ para ver a imagem.

### Pelo Wi-Fi

1. Inicie o servidor (`python server.py`). Se o Windows perguntar sobre o firewall, permita em redes privadas.
2. Descubra o IP do PC com `ipconfig` (linha **Endereço IPv4**).
3. No app, digite esse IP e toque em **Iniciar**.

Não precisa do comando `adb`. Pelo cabo a imagem costuma ter menos atraso.

### Para encerrar

Toque em **Parar** no app ou na notificação. No PC, aperte **Ctrl+C** no servidor.

---

## Botões do app

| Onde | Botão | O que faz |
|---|---|---|
| Sobre a imagem, em cima à direita | Efeito | Sem efeito, Desfocado, Escuro, P&B ou Imagem |
| Sobre a imagem, em cima à esquerda | Escolher foto | Foto de fundo (aparece com o efeito **Imagem**) |
| Sobre a imagem, embaixo à esquerda | Orientação | Auto, Horizontal ou Vertical |
| Sobre a imagem, embaixo à direita | Câmera | Traseira ou Frontal |
| Abaixo dos campos | Usar o microfone do celular | Liga ou desliga o áudio |

A cor do aviso no topo mostra a situação: cinza (parado), amarelo (conectando) e verde (transmitindo).

Os **efeitos aparecem no vídeo do PC**, não na prévia do celular. Você também pode trocá-los pelo PC em http://localhost:8080/painel.

Depois de tocar em **Iniciar**, pode minimizar o app ou apagar a tela: a transmissão continua.

---

## Usar em outros programas

### OBS

1. Em **Fontes**, clique em `+` e escolha **Navegador**.
2. URL: `http://localhost:8080/`, largura `1920`, altura `1080`.

### Zoom, Discord, Meet (webcam virtual)

Escolha **uma** das opções:

- **Com o OBS instalado:** rode `python server.py --vcam` e selecione **OBS Virtual Camera** no programa. Não use junto com o "Iniciar câmera virtual" do próprio OBS.
- **Com o Unity Capture:** instale o [Unity Capture](https://github.com/schellingb/UnityCapture), rode `python server.py --vcam --backend unitycapture` e selecione **Unity Video Capture**.

> A webcam virtual não instala no Python 3.15. Se você usa essa versão, crie um ambiente com o Python 3.14:
>
> ```powershell
> cd pc
> py -3.14 -m venv .venv
> .\.venv\Scripts\pip install -r requirements.txt
> .\.venv\Scripts\python server.py --vcam
> ```

### Microfone

1. Instale o [VB-CABLE](https://vb-audio.com/Cable/) como administrador e reinicie o PC.
2. Inicie o servidor. Deve aparecer `[mic] audio do celular vai para: CABLE Input`.
3. No app, ligue **Usar o microfone do celular**.
4. No Zoom, Discord ou OBS, escolha **CABLE Output** como microfone.

---

## Problemas comuns

| Problema | O que fazer |
|---|---|
| App preso em "Conectando" | Confira se o servidor está aberto. Pelo cabo, repita o comando `adb reverse`. |
| Página não carrega | Use a porta **8080**. A porta 5000 é só para o celular. |
| Imagem parada ou preta | Feche outros apps que usam a câmera do celular e espere alguns segundos. |
| Imagem de lado | Toque no botão de orientação até **Auto**, ou escolha a posição em que o celular está. |
| Vídeo para com a tela apagada | Em **Configurações > Apps > PhoneCam > Bateria**, escolha **Sem restrições**. |
| Travando ou com atraso | Use o cabo USB e desligue os efeitos de fundo. |
| Faixas pretas no modo Vertical | Rode `python server.py --width 1080 --height 1920`. |
| Sem som | Veja se o servidor mostrou a linha `[mic]` e se o microfone escolhido é **CABLE Output**. |
| Mudou o código e nada acontece | Reinicie o servidor e reinstale o app. |

## Cuidados

- Transmitir gasta bateria e esquenta o celular: deixe-o no carregador.
- O servidor não tem senha. Use só em redes de confiança.
