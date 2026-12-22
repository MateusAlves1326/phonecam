# Como usar o PhoneCam

Transforme seu celular Android em webcam (e microfone) do PC.

## O que você precisa

- PC com Windows
- Celular com Android 7 ou mais novo
- PC e celular na mesma rede Wi-Fi (ou um cabo USB)
- Os dois arquivos da página [Releases](https://github.com/MateusAlves1326/phonecam/releases/latest): `PhoneCam.apk` (celular) e `PhoneCam.exe` (PC)

Não precisa de Python nem de Android Studio.

---

## Instalação (só na primeira vez)

**No celular:** abra o `.apk`, permita **instalar apps desconhecidos** e, ao abrir o app, conceda a **câmera** e as **notificações**.

**No PC:** coloque o `PhoneCam.exe` numa pasta e dê dois cliques. Na primeira vez o Windows pode avisar:

- **SmartScreen** ("O Windows protegeu o computador"): clique em **Mais informações > Executar assim mesmo**. O aviso aparece porque o programa não tem assinatura paga.
- **Firewall**: clique em **Permitir acesso** (marque redes privadas). Sem isso o celular não consegue conectar.

---

## Usar no dia a dia

**1.** No PC, abra o **PhoneCam.exe**. A janela mostra o endereço do PC, por exemplo `192.168.1.2`, e o aviso **Aguardando o celular**.

**2.** No app do celular, digite esse endereço no campo de IP, deixe a porta `5000` e toque em **Iniciar**.

**3.** O aviso da janela fica verde (**Celular conectado**). Clique em **Abrir prévia** para ver a imagem.

Para encerrar, toque em **Parar** no app e feche a janela do PhoneCam no PC.

### Pelo cabo USB

O cabo costuma ter menos atraso.

1. No celular, ligue a **Depuração USB** (**Configurações > Sobre o telefone**, toque 7 vezes em **Número da versão**; depois, em **Opções do desenvolvedor**, ligue **Depuração USB**) e conecte o cabo.
2. Na janela, clique em **Conectar por cabo USB**. Isso precisa do `adb` ([Platform-Tools](https://developer.android.com/tools/releases/platform-tools)): baixe o zip, extraia e deixe a pasta `platform-tools` ao lado do `PhoneCam.exe`.
3. No app, use o IP `127.0.0.1`.

Repita o passo 2 sempre que reconectar o cabo.

### Opções da janela

| Opção | O que faz |
|---|---|
| Horizontal / Vertical | Tamanho da imagem no PC (1920×1080 ou 1080×1920) |
| Espelhar a imagem | Inverte a imagem, como um espelho |
| Webcam virtual | Cria uma câmera para Zoom, Discord e Meet (veja abaixo) |
| Usar o microfone do celular | Manda o som do celular para o PC (veja **Microfone**) |

As escolhas ficam salvas. **Mostrar detalhes** exibe o registro do programa, útil se algo der errado.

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

Os **efeitos aparecem no vídeo do PC**, não na prévia do celular. Você também pode trocá-los pelo PC, no botão **Efeitos de fundo** da janela.

Depois de tocar em **Iniciar**, pode minimizar o app ou apagar a tela: a transmissão continua.

---

## Usar em outros programas

### OBS

1. Em **Fontes**, clique em `+` e escolha **Navegador**.
2. URL: `http://localhost:8080/`, largura `1920`, altura `1080`.

### Zoom, Discord, Meet (webcam virtual)

Instale o [OBS Studio](https://obsproject.com/), ligue **Webcam virtual** na janela do PhoneCam e escolha **OBS Virtual Camera** no Zoom, Discord ou Meet. Não use junto com o "Iniciar câmera virtual" do próprio OBS.

Se a opção aparecer cinza, esta versão do programa foi gerada sem a webcam virtual.

### Microfone

1. Instale o [VB-CABLE](https://vb-audio.com/Cable/) como administrador e reinicie o PC.
2. Abra o PhoneCam (a janela deve dizer que o VB-CABLE está instalado).
3. No app do celular, ligue **Usar o microfone do celular**.
4. No Zoom, Discord ou OBS, escolha **CABLE Output** como microfone.

---

## Problemas comuns

| Problema | O que fazer |
|---|---|
| App preso em "Conectando" | Confira se o PhoneCam está aberto no PC e se o IP do app é o da janela. No Wi-Fi, permita o PhoneCam no firewall. Pelo cabo, clique de novo em **Conectar por cabo USB**. |
| A janela diz que as portas estão em uso | O PhoneCam já está aberto (veja a barra de tarefas) ou o servidor antigo, o `server.py`, está rodando. Feche um deles. |
| Página não carrega | Use a porta **8080**. A porta 5000 é só para o celular. |
| Imagem parada ou preta | Feche outros apps que usam a câmera do celular e espere alguns segundos. |
| Imagem de lado | Toque no botão de orientação até **Auto**, ou escolha a posição em que o celular está. |
| Vídeo para com a tela apagada | Em **Configurações > Apps > PhoneCam > Bateria**, escolha **Sem restrições**. |
| Travando ou com atraso | Use o cabo USB e desligue os efeitos de fundo. |
| Faixas pretas no modo Vertical | Escolha **Vertical** na janela do PhoneCam. |
| Sem som | Veja se a janela diz que o VB-CABLE está instalado e se o microfone escolhido no Zoom/Discord é **CABLE Output**. |
| O antivírus bloqueou o `.exe` | Programas gerados com PyInstaller às vezes dão alarme falso. Se preferir, rode pelo código (abaixo). |

## Avançado: rodar pelo código

Em vez do `.exe`, instale o [Python](https://www.python.org/downloads/) e rode, na pasta do projeto:

```powershell
cd pc
pip install -r requirements.txt
python app.py        # a janela
python server.py     # só o servidor, sem janela (veja as opções no README)
```

O app do celular também pode ser compilado com o [Android Studio](https://developer.android.com/studio): **File > Open**, pasta `android`, **Run ▶**.

## Cuidados

- Transmitir gasta bateria e esquenta o celular: deixe-o no carregador.
- O servidor não tem senha. Use só em redes de confiança.
