<div align="center">

# Display UPSON 188 no Arduino Uno

**O display "turbo" dos gabinetes 386/486 de volta à vida, mostrando o que o seu Linux está fazendo.**

[![Testes](https://github.com/ruscher/display-386-arduino/actions/workflows/testes.yml/badge.svg)](https://github.com/ruscher/display-386-arduino/actions/workflows/testes.yml)
[![Licença: GPL-3.0](https://img.shields.io/badge/licen%C3%A7a-GPL--3.0-blue)](LICENSE)
[![Versão 1.5.0](https://img.shields.io/badge/vers%C3%A3o-1.5.0-0b6b45)](CHANGELOG.md)
[![Baixar o pacote](https://img.shields.io/badge/%F0%9F%93%A6%20baixar-pacote%20pronto-1793d1)](https://github.com/ruscher/display-386-arduino/releases/latest)
![Arduino Uno](https://img.shields.io/badge/Arduino-Uno%20R3-00979d?logo=arduino&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-X11%20e%20Wayland-fcc624?logo=linux&logoColor=black)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab?logo=python&logoColor=white)

<img src="docs/imagens/display.gif" alt="Animação do display de sete segmentos: HELLo passando, a barra de carregamento, ConCLUIdo, rEdE on, o nome do sistema, uma carinha rindo, fogos e bYE" width="430">
&nbsp;&nbsp;
<img src="images/display-frente.jpg" alt="A placa do display UPSON 188, tirada de um gabinete antigo" width="250">

</div>

Lembra do display de dois dígitos e meio que mostrava **66** ou **133** quando se apertava o botão turbo do gabinete? Este projeto tira os jumpers dele, liga cada barrinha a um pino de um **Arduino Uno** e faz o display reagir ao computador. Ele mostra "HELLo" ao ligar e "bYE" ao desligar, a barra e o percentual das tarefas, "ConCLUIdo" com o Tema da Vitória no speaker, barras dançando com a música, a temperatura do processador, jogos, filmes e avisos. Quando ninguém mexe no computador, faz um show de carinhas. Quando a rede volta, o speaker imita um **modem discado** conectando, como nos anos 90.

Também faz o **diagnóstico do computador** no estilo dos bipes das placas-mãe antigas. Cada problema (disco, memória, temperatura, serviço, rede, USB...) tem um código, que toca o mesmo número de bipes e passa o nome do problema no display. O **botão turbo** volta a funcionar: toca música e põe o computador no desempenho máximo ou normal.

Tudo vem com um **tutorial passo a passo** no navegador, com fotos da placa e os fios desenhados por cima, uma ponta de prova para achar os pinos, calibração com cliques e um simulador.

> [!TIP]
> **Com pressa?** Ligue o Arduino na USB e siga a [instalação em 3 passos](#-instalação). O pacote já vem pronto: não precisa compilar nada.

> [!NOTE]
> **Novidades da 1.5:** o pacote pronto para baixar em cada [release](https://github.com/ruscher/display-386-arduino/releases/latest), e o `makepkg -si`, que levava mais de 6 minutos num computador lento e podia terminar sem instalar, agora leva perto de 1. O firmware continua o 4.7: quem já o gravou não precisa regravar. Veja o [histórico de versões](CHANGELOG.md).

## 🗂 Sumário

- 📊 [Em números](#-em-números)
- ✨ [O que ele faz](#-o-que-ele-faz)
- 📸 [Prints](#-prints)
- 🧩 [Do que precisa](#-do-que-precisa)
- 📦 [Instalação](#-instalação)
- 🔧 [Tutorial de montagem](#-tutorial-de-montagem)
- 💻 [Uso pelo terminal](#-uso-pelo-terminal)
- 🎨 [Configuração](#-configuração)
- 🩺 [Diagnóstico: códigos e bipes](#-diagnóstico-códigos-e-bipes)
- 📐 [Dados técnicos](#-dados-técnicos)
- 🆘 [Problemas comuns](#-problemas-comuns)
- 🚧 [Limites](#-limites)
- 🧪 [Desenvolvimento](#-desenvolvimento)
- 🙌 [Créditos](#-créditos)
- 📄 [Licença](#-licença)
- 📜 [Histórico de versões](CHANGELOG.md)

## 📊 Em números

| | |
|---|---|
| 🎬 Animações | **59**, com 707 quadros |
| 🎵 Músicas | **11**, mais o modem discado sintetizado na hora |
| 🩺 Códigos de diagnóstico | **15** (7 falhas graves e 8 alertas), cada um com os seus bipes |
| 🔌 Fios das barrinhas | **15**, em qualquer ordem: a calibração descobre qual é qual |
| 🧠 Firmware | **4.7**: cerca de 22 KB dos 32 KB de flash e 606 bytes dos 2 KB de RAM do Uno |
| 🪶 Serviço | cerca de **32 MB** de memória, medidos em um Celeron 847 de 1,1 GHz |
| 🖥 Sessões | X11 e Wayland |
| 🧪 Testes automáticos | mais de **790** conferências a cada envio, 614 delas do firmware em um Arduino virtual |

## ✨ O que ele faz

O serviço `upson` inicia junto com a sessão e faz tudo sozinho. Funciona no X11 e no Wayland.

<p align="center">
<img src="docs/imagens/novidades-1.4.gif" alt="Animação das novidades da 1.4: °C e 47 graus, CPU e 23%, a temperatura de novo, o envelope com E-MAIL passando, e bAtErIA com a pilha esvaziando e 15%" width="430"><br>
<sub>Novidades da 1.4: temperatura e uso da CPU revezando, e-mail novo e bateria fraca. Feito com os mesmos quadros gravados no Arduino.</sub>
</p>

| No computador | No display |
|---|---|
| Você está usando o computador | A temperatura do processador (o termômetro sobe, "°C" e o número) e o uso dele ("CPU" e a porcentagem), revezando: 10 s de um, 5 s do outro |
| Você entra no computador | "HELLo" passa com uma **música de abertura** ([ouça](docs/sons/abertura.mp3)), no clima da do Windows XP, e a barra vai e volta enquanto o sistema carrega |
| Volta da suspensão | "HELLo" e a barra, sem música |
| Desliga ou reinicia | "bYE" passa duas vezes com a **música de encerramento** ([ouça](docs/sons/encerramento.mp3)), os olhos se fecham e o display apaga |
| Suspende | "bYE", sem música |
| Download, instalação, cópia, barra de progresso ou "aguarde" | A barra indo de um lado para o outro, alternando com o percentual quando ele é conhecido |
| A tarefa termina | "ConCLUIdo", uma carinha feliz e o **Tema da Vitória** no speaker. Download cancelado não comemora |
| Liga e está tudo em ordem | "TUDO OK" e um bipe curto, como nas placas-mãe antigas |
| Algum problema | Um código, o mesmo número de bipes e o nome do problema ([lista](#-diagnóstico-códigos-e-bipes)) |
| Processador a 80 °C ou mais | "WARNING TEMPERATURA ALTA" com Thriller; depois, fogo e a temperatura piscando |
| Música tocando | Barras que acompanham o som de verdade: canal esquerdo na dezena, direito na unidade, e o "1" nas batidas |
| Jogo aberto | "1UP" e uma partida de pingue-pongue |
| Vídeo em tela cheia | A contagem 3, 2, 1 dos filmes antigos e a película rodando, com brilho baixo |
| Microfone em uso | "no Ar". Enquanto isso, as músicas de aviso não tocam |
| A rede volta | "rEdE on" e, no speaker, o barulho de um **modem discado conectando** ([ouça](docs/sons/modem.mp3)) |
| **E-mail novo** (Thunderbird, Evolution, Geary, Gmail no navegador...) | O envelope chega, "E-MAIL" passa e ele fica aberto, com um "plim" no speaker ([ouça](docs/sons/carta.mp3)). Vários e-mails seguidos, uma festa só; num filme ou jogo, sem som |
| **Bateria fraca** (notebook) | "bAtErIA", a pilha esvaziando e piscando vazia, a porcentagem e um alerta no speaker ([ouça](docs/sons/bateria.mp3)): aos 15% e de novo aos 5%, só descarregando |
| Notificação, volume, USB, rede caiu, tela bloqueada | Um envelope, o número do volume ou "MUdo", "USb" chegando ou indo embora, "SEM rEdE", "bLoqUEAdo" |
| Hora cheia | O número da hora |
| Compilação ou processador acima de 90% | Um 8 correndo sem parar |
| **Botão turbo** | Desempenho máximo (133) ou normal (66), com música e barras dançando |
| 2 minutos sem mouse nem teclado | O show: carinhas, letreiros com o nome do sistema, cobrinha, fogos, roleta e, de vez em quando, a temperatura |
| 30 minutos sem mouse nem teclado | A carinha dorme, com brilho baixo, e diz "oi" quando você volta |

### O modem discado

Quando a rede volta, o display mostra "rEdE on" e o speaker imita a conexão de um modem de 56k dos anos 90, como os US Robotics Sportster, em cerca de 9 segundos:

1. o tom de linha;
2. a discagem;
3. o telefone chamando;
4. o apito de quem atende;
5. o "bidibidi" dos dois modems se apresentando;
6. os "bongs";
7. o chiado do treino.

Os tons são os de verdade (350 + 440 Hz, DTMF, 2100 Hz, FSK do V.21). O próprio Arduino sintetiza dois tons ao mesmo tempo e o chiado, com a mesma corrente de uma nota comum. [Ouça a prévia](docs/sons/modem.mp3), gravada do Arduino virtual dos testes.

Como o "rEdE on", o modem só toca se o display estiver livre: com uma tarefa ou outro aviso na tela, a volta da rede passa em silêncio. O "SEM rEdE" e o A7 da mesma queda não contam: saem da fila quando a rede volta.

Para não virar barulho, o modem também fica quieto:

- durante um filme ou um jogo, com a tela bloqueada e com a carinha dormindo;
- se já tocou nos últimos 5 minutos (Wi-Fi caindo e voltando). O "rEdE on" aparece do mesmo jeito.

Para tirar o som, apague a linha `rede_on` do `musicas.txt`. Para trocar, ponha outra música no lugar. O modem também toca com `upson tocar modem` e pode entrar na lista do turbo.

### Letreiros com o nome do sistema

Os letreiros do show trazem o nome do **seu** sistema, tirado do `/etc/os-release`: o `NAME` e o "based on ..." do `PRETTY_NAME` (no Big WindowMaker, "Big WindowMaker" e "BigLinux"). O Arduino os guarda e os mostra mesmo antes de o serviço subir.

Sem o serviço, o Arduino não fica parado: depois de 15 segundos sem notícias do computador, ele assume sozinho com o show de animações.

## 📸 Prints

<p align="center"><img src="docs/imagens/painel-ao-vivo.webp" alt="Página Diagnóstico com o Arduino conectado e calibrado: nenhum problema, processador a 55 °C, USB em 5,0 V e nunca travou" width="760"><br>
<sub>O painel conversando com a placa de verdade: problemas, temperatura e a saúde do Arduino.</sub></p>

O tutorial abre em http://localhost:8188 (ou com `upson painel`). Ele se adapta ao que você tem em mãos: protoboard grande ou mini, com ou sem resistores.

<table>
<tr>
<td width="50%"><img src="docs/imagens/tutorial-inicio.webp" alt="Página inicial do tutorial: o display animado e a escolha de protoboard e resistores"><br><sub><b>Montagem.</b> O display desenhado na tela e a escolha do material.</sub></td>
<td width="50%"><img src="docs/imagens/tutorial-placas.webp" alt="Fotos da placa do display e do Arduino com cada pino identificado"><br><sub><b>Conheça as placas.</b> Cada pino identificado nas fotos.</sub></td>
</tr>
<tr>
<td><img src="docs/imagens/tutorial-fios.webp" alt="Desenho dos 15 fios do Arduino, pela protoboard, até o display"><br><sub><b>Ligue os 15 fios.</b> Um fio por vez, ou todos de uma vez.</sub></td>
<td><img src="docs/imagens/tutorial-calibracao.webp" alt="Página de calibração com a conferência dos fios e o display clicável"><br><sub><b>Calibração.</b> Confere os fios ao vivo e descobre qual fio acende qual barrinha.</sub></td>
</tr>
<tr>
<td><img src="docs/imagens/tutorial-turbo.webp" alt="Painel ao vivo do botão turbo, speaker, música e desempenho"><br><sub><b>Turbo e música.</b> Painel ao vivo e as músicas do speaker, com o modem.</sub></td>
<td><img src="docs/imagens/tutorial-turbo-fios.webp" alt="Desenho da ligação da chave turbo ao A5 e ao GND"><br><sub><b>Botão turbo.</b> Dois fios, direto no Arduino.</sub></td>
</tr>
<tr>
<td><img src="docs/imagens/tutorial-diagnostico.webp" alt="Página de diagnóstico com os bipes, o estado do computador e o histórico"><br><sub><b>Diagnóstico.</b> Como ler os bipes e o que está acontecendo agora.</sub></td>
<td><img src="docs/imagens/tutorial-simulador.webp" alt="Simulador com o display desenhado e os botões das 59 animações"><br><sub><b>Simulador.</b> Todas as animações, antes de ligar um fio.</sub></td>
</tr>
</table>

## 🧩 Do que precisa

### Peças

| Quantidade | Peça | Para quê |
|---|---|---|
| 1 | Arduino Uno R3 (original ou clone CH340) e cabo USB | O cérebro |
| 1 | Placa do display UPSON 188 (ou outro "188" de gabinete), com a chave turbo e o speaker | O display |
| 1 | Protoboard de 830 furos, ou a mini de 170 | Une os fios do Arduino aos do display |
| 16 (+1) | Resistores de 330 Ω (laranja, laranja, marrom). **Opcionais** | Um por barrinha e um para a ponta de prova. Servem de 220 Ω a 1 kΩ, todos iguais |
| 19 | Fios macho–macho | 15 do Arduino à protoboard, 2 do speaker e 2 da chave |
| 17 | Fios macho–fêmea | Da protoboard aos pinos do display, e a energia dele |

> [!TIP]
> **Dá para montar sem resistores.** Com o display ligado no **3.3V**, e não no 5V, o resistor de 39 Ω que já existe na placa limita a corrente sozinho, e o brilho fica quase igual.

<table>
<tr>
<td><img src="images/display-verso.jpg" alt="Verso da placa do display, com os jumpers" width="200"></td>
<td><img src="images/arduino.jpg" alt="Arduino Uno em uma caixa de acrílico" width="200"></td>
<td><img src="images/protoboard-mini.jpg" alt="Protoboard mini de 170 furos" width="200"></td>
<td><img src="images/speaker.jpg" alt="Speaker do gabinete com o conector de 4 furos" width="200"></td>
</tr>
<tr>
<td align="center"><sub>Verso do display</sub></td>
<td align="center"><sub>Arduino Uno</sub></td>
<td align="center"><sub>Protoboard mini</sub></td>
<td align="center"><sub>Speaker do gabinete</sub></td>
</tr>
</table>

### Computador

- Linux com **systemd** e **Python 3.12** ou mais novo. Feito e testado no [BigLinux](https://www.biglinux.com.br) com o Big WindowMaker (X11 e Wayland/wlmaker); deve funcionar em outras distribuições.
- `python-pyserial` e `python-xlib`.
- Opcionais, um para cada recurso:
  - `python-gobject` e `at-spi2-core`: barras de progresso dentro das janelas;
  - `pactl`/`parec`, do PipeWire ou do PulseAudio: música, microfone e volume;
  - `power-profiles-daemon`: o botão turbo mudando o desempenho.

O pacote do Arch já traz tudo isso.

## 📦 Instalação

### 🚀 Pacote pronto (Arch, Manjaro, BigLinux)

O pacote `upson188` traz tudo: o serviço, o programa do Arduino já compilado e a regra do udev que libera a porta do Arduino para quem está na frente do computador. As dependências vêm junto, dos repositórios da distribuição.

**1. Baixe e instale**

```sh
curl -fLO https://github.com/ruscher/display-386-arduino/releases/download/v1.5.0/upson188-1.5.0-1-any.pkg.tar.zst
sudo pacman -U upson188-1.5.0-1-any.pkg.tar.zst
```

**2. Grave o Arduino**, com ele na USB (leva uns 10 segundos)

```sh
upson gravar
```

**3. Ligue o serviço**, que passa a iniciar junto com a sua sessão

```sh
systemctl --user enable --now upson
```

Confira com `upson status` e abra o tutorial com `upson painel`.

<p align="center"><img src="docs/imagens/terminal-status.webp" alt="Terminal com a resposta do upson status e do upson diagnostico: Arduino conectado, calibração feita, nenhum problema encontrado" width="760"><br>
<sub>Em um computador de verdade, com o display ligado.</sub></p>

> [!TIP]
> Cada [release](https://github.com/ruscher/display-386-arduino/releases) traz também o `SHA256SUMS`, para conferir o que baixou (`sha256sum -c --ignore-missing SHA256SUMS`), e o `.hex` do firmware, para gravar só com o `avrdude`.

### 🛠 Pelo PKGBUILD

O mesmo pacote, montado no seu computador. O `makepkg` instala o que falta para compilar e roda os testes:

```sh
git clone https://github.com/ruscher/display-386-arduino.git
cd display-386-arduino/pkgbuild
makepkg -si && upson gravar && systemctl --user enable --now upson
```

> [!IMPORTANT]
> O `makepkg -si` pode pedir a senha **duas vezes**: no começo, para as dependências, e no fim, para instalar. Se ninguém responder em 5 minutos, o `sudo` desiste, e o pacote fica pronto mas **não instalado**. Nesse caso, basta `makepkg -i`, na mesma pasta.

<details>
<summary><b>As dependências, uma a uma</b></summary>

| Pacote | Para quê |
|---|---|
| `python` (3.12+) | O serviço e o comando `upson` |
| `python-pyserial` | A conversa com o Arduino |
| `python-xlib` | Janelas, inatividade e tela cheia no X11 |
| `python-gobject`, `at-spi2-core` | Barras de progresso dentro das janelas |
| `libpulse` | `pactl` e `parec`: música, filmes, microfone e volume |
| `glib2` | O aviso na tela ao apertar o botão turbo |
| `systemd` | O serviço do usuário, desligar, suspender e o diagnóstico |
| `avrdude` | `upson gravar` |
| `xdg-utils` | `upson painel` |
| `bash` | O script de gravação |
| `power-profiles-daemon` (opcional) | O botão turbo mudando o desempenho |
| `avr-gcc`, `avr-libc` (opcionais) | Recompilar o firmware com outras músicas |
| `git`, `avr-gcc`, `avr-libc`, `gcc` | Só para montar o pacote e rodar os testes |

</details>

### 🔄 Atualizar e remover

| Para | Faça |
|---|---|
| Atualizar | Instale o pacote da versão nova do mesmo jeito (ou `git pull` e `makepkg -si`), depois `systemctl --user daemon-reload` e `systemctl --user restart upson`. Se o firmware mudou, `upson gravar` |
| Remover | `systemctl --user disable --now upson` e `sudo pacman -Rs upson188` |

Quando o pacote estiver publicado no AUR, bastará `yay -S upson188` (ou `paru -S upson188`), seguido dos passos 2 e 3.

### 🎵 Opções e músicas suas

O programa fica em `/usr/share/upson188`. Para mudar as opções ou as músicas, `upson config editar` copia o `config.toml` e o `musicas.txt` para `~/.config/upson188/`, e essas cópias passam a valer. Músicas novas precisam do `avr-gcc` e da `avr-libc`, para o `upson gravar` recompilar.

### 🐧 Na pasta do projeto (qualquer distribuição)

```sh
git clone https://github.com/ruscher/display-386-arduino.git
cd display-386-arduino
./instalar.sh
```

O `instalar.sh` não pede senha. Ele:

1. baixa o compilador do Arduino e as bibliotecas para dentro da pasta `ferramentas/`;
2. grava o Arduino, se ele estiver ligado na USB;
3. liga o serviço do usuário e cria o comando `upson` em `~/.local/bin`.

Se aparecer "Sem permissão" na porta do Arduino, rode o comando que ele mostrar e entre de novo na sessão. Para tirar tudo: `./instalar.sh --desinstalar`.

> [!NOTE]
> As duas formas não convivem: com o pacote instalado, o `instalar.sh` se recusa a rodar. Se você usava a pasta e passou para o pacote, rode antes `./instalar.sh --desinstalar`.

### ✅ Depois de instalar

1. Abra o tutorial: `upson painel` (ou http://localhost:8188).
2. Siga a montagem e a calibração.
3. Confira com `upson status`:

```text
Arduino:     conectado em /dev/ttyACM0
Calibração:  feita
Montagem:    sem resistores, display no 3.3V
Processador:  46 °C
Mostrando:   temperatura
Turbo:       ligado
Desempenho:  Máximo
Letreiros:   Big WindowMaker e BigLinux (do /etc/os-release)
Modo:        automático
```

Sem o serviço rodando, dá para abrir `tutorial/index.html` direto no navegador. Só a ponta de prova e a calibração não funcionam assim.

## 🔧 Tutorial de montagem

Este é o resumo do tutorial do navegador, que tem as fotos, os desenhos de cada fio e os botões que conversam com o Arduino. Siga os passos na ordem: cada um confere o anterior.

> [!IMPORTANT]
> **Monte sempre com o cabo USB desligado.** Segure a placa do display na posição dos desenhos: vista por trás, com a palavra UPSON embaixo e TENS à esquerda.

### 1. Grave o programa e separe o material

Com o Arduino na USB, rode `upson gravar` (ou `./gravar-arduino.sh`, na pasta do projeto). As páginas e o serviço precisam do programa do Arduino na versão 4.7 ou mais nova. Separe as [peças](#peças).

### 2. Conheça as placas

<img src="docs/imagens/tutorial-placas.webp" alt="Fotos com os pinos do display e do Arduino identificados" width="520" align="right">

Na placa do display, o conector do meio recebe a energia, e os jumpers das laterais (TENS e ONES) escolhem os números. De cima para baixo, o conector do meio tem:

- **L- e L+**: a luz do turbo (não usar);
- **T e N**: a chave turbo;
- **G**: terra;
- **5V**: energia.

No Arduino, conte os furos e não confie só no texto. Vistos de cima, os nomes impressos parecem deslocados em relação aos furos, porque o conector é alto. No lado esquerdo, de cima para baixo, vêm:

1. um furo sem nome;
2. IOREF;
3. RESET;
4. **3.3V**;
5. **5V**;
6. GND;
7. GND.

O **A5** é o último de baixo.

Na protoboard, os 5 furos de uma mesma fileira, de um lado do vão central, são ligados por dentro: A, B, C, D e E entre si, e F, G, H, I e J entre si.

<br clear="right">

### 3. Teste o display antes de mexer

Se o seu já acendeu 100 e 133 com a chave turbo, pule para o passo 4. Este teste usa o display do jeito original, com os jumpers no lugar.

1. Tire o cabo USB.
2. Ligue o 5V do Arduino ao pino 5V do display (fio vermelho).
3. Ligue um GND ao pino G vizinho (fio preto).
4. Confira os dois fios e recoloque o USB.
5. Encoste o pino N no outro G: deve aparecer um número. Faça o mesmo com o T: deve aparecer o número do "turbo".

> [!CAUTION]
> O 5V e o G são vizinhos. Se os fios se tocarem, a USB entra em curto.

### 4. Tire os jumpers e a chave

1. Desligue o USB e solte todos os fios do display, inclusive o conector da chave turbo (T, G e N).
2. Puxe os **15 jumpers** pretos para cima, com a unha ou uma pinça: 8 no lado TENS (contando o bloco do "1") e 7 no ONES. Guarde-os; a foto do tutorial serve para voltar ao original.
3. Ligue o fio vermelho do **3.3V do Arduino ao pino 5V do display**. O pino se chama 5V, mas vai receber 3.3V. Com resistores, é o 5V do Arduino.

> [!WARNING]
> Sem resistores, **nunca ligue o display no furo 5V**: a corrente passaria do limite dos pinos do Arduino. O programa mede a tensão e se recusa a acender se perceber o engano, mas confira antes de ligar o USB. O display não precisa de nenhum fio no GND.

### 5. Ligue o speaker e o botão turbo

São só quatro fios, sem protoboard.

| De | Vai no Arduino |
|---|---|
| Speaker, fio vermelho (primeiro furo do conector) | **D9** |
| Speaker, fio preto (último furo) | **D10** |
| Chave turbo, fio do meio (estava no G) | **GND** |
| Chave turbo, fio que estava no T | **A5** |
| Chave turbo, fio que estava no N | fica solto |

O speaker é uma bobina de cerca de 16 Ω. O programa manda só pulsos curtos, que mantêm a corrente média abaixo de 30 mA. Por isso ele vai **somente** em D9 e D10, os únicos pinos com essa proteção. A página **Turbo e música** tem um painel ao vivo para conferir na hora. Se o turbo aparecer ao contrário, passe o fio do A5 para o outro lado do conector, o do N.

O LED do turbo é opcional e **só com um resistor**; sem ele, o LED queima na hora.

### 6. Ache o pino de cada barrinha (só se precisar)

Não existe manual desta placa, por isso o tutorial tem uma **ponta de prova**: um fio no A0, com um resistor de 330 Ω, que você encosta em cada pino dos jumpers. O Arduino mede o pino antes de acender e não aciona se for um pino de energia. Quando uma barrinha acende, você clica no pino e na barrinha no desenho.

Na placa UPSON 188 os pinos já foram medidos:

- nas linhas 2, 6, 10 e 14, a barrinha está na coluna de fora;
- nas linhas 4, 8 e 12, na coluna de dentro;
- o "1" está no bloco extra de baixo (coluna 3, linha 15).

### 7. Ligue os 15 fios

<img src="docs/imagens/tutorial-fios.webp" alt="Os 15 fios do Arduino, pela protoboard, até o display" width="560">

Cada barrinha ocupa uma fileira da protoboard: o fio do Arduino entra no furo **A** e o do display sai do furo **E** da mesma fileira. Com resistores, o resistor atravessa o vão de D a G e o fio do display sai do J. Usamos uma fileira sim, outra não, para sobrar espaço para os dedos.

| Fio | Arduino | Entra no furo | Sai do furo | Pino do display |
|---:|---|---|---|---|
| 1 | D13 | a3 | e3 | TENS, coluna de fora, linha 2 |
| 2 | D12 | a5 | e5 | TENS, coluna de dentro, linha 4 |
| 3 | D11 | a7 | e7 | TENS, coluna de fora, linha 6 |
| 4 | D8 | a9 | e9 | TENS, coluna de dentro, linha 8 |
| 5 | D7 | a11 | e11 | TENS, coluna de fora, linha 10 |
| 6 | D6 | a13 | e13 | TENS, coluna de dentro, linha 12 |
| 7 | D5 | a15 | e15 | TENS, coluna de fora, linha 14 |
| 8 | D4 | a17 | e17 | ONES, coluna de fora, linha 2 |
| 9 | D3 | a19 | e19 | ONES, coluna de dentro, linha 4 |
| 10 | D2 | a21 | e21 | ONES, coluna de fora, linha 6 |
| 11 | A0 | a23 | e23 | ONES, coluna de dentro, linha 8 |
| 12 | A1 | a25 | e25 | ONES, coluna de fora, linha 10 |
| 13 | A2 | a27 | e27 | ONES, coluna de dentro, linha 12 |
| 14 | A3 | a29 | e29 | ONES, coluna de fora, linha 14 |
| 15 | A4 | a31 | e31 | TENS, coluna 3, linha 15 (o "1") |

**A ordem dos fios não importa**: a calibração descobre qual fio acende qual barrinha. As duas metades do "1" dividem um fio, e é por isso que sobra o D10 para o speaker. D0 e D1 ficam livres, porque são da USB.

### 8. Calibre

<img src="docs/imagens/tutorial-calibracao.webp" alt="Página de calibração" width="520" align="right">

Ligue o USB e abra **Calibração** no tutorial.

1. **Confira os fios.** O Arduino mede cada fio sozinho e mostra, ao vivo, quais chegaram a uma barrinha. Um fio no lugar errado fica vermelho; mude a ponta dele para o pino marcado com o mesmo nome no desenho e ele fica verde na hora.
2. **Diga qual barrinha acende.** O Arduino acende um fio por vez e você clica na barrinha que acendeu. Leva cerca de um minuto, e o resultado fica gravado no próprio Arduino.

Se uma barrinha não acender, "Nada acendeu" pula o fio. Se nenhuma acender, confira o fio vermelho.

<br clear="right">

### 9. Use

Pronto: o serviço `upson` já está rodando e o display reage ao computador ([o que ele mostra](#-o-que-ele-faz)). Para ver todas as animações: `upson demo`.

### 10. Entenda os bipes

Quando algo vai mal, o display mostra um código, toca o mesmo número de bipes e passa o nome do problema. A tabela está em [Diagnóstico](#-diagnóstico-códigos-e-bipes), e a página **Diagnóstico** do tutorial deixa ouvir cada um.

## 💻 Uso pelo terminal

| Comando | Para quê |
|---|---|
| `upson status` | O que está aparecendo e se o Arduino está ligado |
| `upson painel` | Abre o tutorial, a calibração e o simulador |
| `upson gravar` | Grava o programa no Arduino (`--compilar`: só compila; `--restaurar`: o programa original) |
| `upson config` | Mostra qual `config.toml` e qual `musicas.txt` estão valendo (`upson config editar` para mudar) |
| `upson diagnostico` | Confere o computador e o Arduino agora, e diz o que fazer |
| `upson codigos` | A tabela dos códigos e bipes |
| `upson testar A4` | Ensaia um código (ou `calor`, ou `todos`) |
| `upson silenciar` | Para os bipes e não repete os problemas de agora |
| `upson rodar COMANDO` | Anima enquanto o comando roda; no fim, "Concluído" com música, ou "Erro" |
| `upson progresso 45` | Mostra 45% (some após 2 minutos sem atualizar; no 100, comemora) |
| `upson concluir` / `upson falhou` | Comemora agora, ou mostra "Erro" com dois bipes |
| `upson temperatura` | Fica na temperatura do processador |
| `upson cpu` | Fica no uso do processador, em %, ao vivo |
| `upson numero 166` | Um número de 0 a 199 |
| `upson texto "ola mundo"` | Passa um texto qualquer |
| `upson tocar NOME` / `upson parar` | Toca uma música do `musicas.txt` (sem NOME, lista) |
| `upson volume 90` | Volume do speaker, de 0 a 100 |
| `upson brilho 30` | Brilho de 1 a 63, até reiniciar |
| `upson turbo ligado` | O mesmo que apertar o botão turbo |
| `upson lista` / `upson demo` | Nomes das animações / mostra todas, uma a uma |
| `upson NOME` | Fica nessa animação (hello, bye, pingue, carinha, roleta...) |
| `upson apagar` / `upson auto` | Apaga o display / volta ao modo automático |
| `upson versao` | Versão, créditos e o firmware que está no Arduino |

Nos seus scripts:

```sh
yay -Syu && upson concluir || upson falhou
upson rodar rsync -a --info=progress2 origem/ destino/
for i in $(seq 0 100); do upson progresso $i; sleep 0.1; done   # no 100, comemora sozinho
```

Na pasta do projeto há também `./corrigir-samba.sh`, que conserta o alerta A4 do `nmb` (Samba) quando a internet vem do celular (`--desfazer` volta atrás; pede a senha).

## 🎨 Configuração

`upson config editar` abre a pasta com os dois arquivos.

**`config.toml`** controla:

- o brilho (normal e dormindo) e os minutos até o show e até a carinha dormir;
- a porta do Arduino e a do painel;
- o alerta de temperatura;
- o botão turbo (perfis de energia e notificação);
- o diagnóstico: bipes, autoteste, intervalo de repetição, limites do disco, e serviços e programas a ignorar;
- **cada detector**, que pode ser desligado: barras de progresso, títulos de janelas, programas, downloads, jogos, música, filmes, microfone, volume, USB, rede, tela bloqueada, hora cheia, processador.

Depois de mudar: `systemctl --user restart upson`.

**`musicas.txt`** traz as músicas do speaker, no formato RTTTL dos toques de celular:

| Linha | Quando toca | Música |
|---|---|---|
| `turbo_ligado` | Turbo ligado (133) | Star Wars e Smooth Criminal, alternadas |
| `turbo_desligado` | Turbo desligado (66) | Walk of Life e Money for Nothing |
| `concluido` | Uma tarefa termina | Tema da Vitória |
| `cpu_quente` | Processador a 80 °C | Thriller |
| `rede_on` | A rede volta | `modem`: o modem discado, feito pelo próprio Arduino |
| `ligar` | Você entra no computador ("HELLo") | `abertura`, composta para o projeto no clima da do Windows XP |
| `desligar` | Desliga ou reinicia ("bYE") | `encerramento`, idem |
| `email` | Chega um e-mail | `carta`, um "plim" curto |
| `bateria_fraca` | Bateria do notebook a 15% e a 5% | `bateria`, um alerta |

Apague uma linha para ficar em silêncio. Depois de mudar: `upson gravar`. Até lá as músicas ficam caladas, e o `upson status` avisa: o Arduino informa quais músicas tem gravadas (desde o firmware 4.6), e sem isso tocaria a música errada.

Os desenhos ficam em `servico/animacoes.py`, na pasta do projeto, com funções como `letreiro("HELLo")`, `num(188)` e `q("abc", "def")`. Ele gera o código do Arduino e o simulador; depois, `./gravar-arduino.sh`.

## 🩺 Diagnóstico: códigos e bipes

Os alertas (**A**) tocam de 2 a 9 bipes curtos. As falhas graves (**F**) tocam um bipe longo e depois os curtos. O código fica no display enquanto os bipes tocam, e o nome do problema passa em seguida.

| Código | Bipes | Problema | O que fazer |
|---|---|---|---|
| `--` | 1 curto, ao ligar | Tudo certo ("TUDO OK") | Nada |
| **F1** | 1 longo + 1 curto | Temperatura crítica do processador | Feche os programas pesados; limpe o dissipador e confira a ventoinha e a pasta térmica |
| **F2** | 1 longo + 2 curtos | O disco deu erro de leitura ou gravação | Copie seus arquivos agora; `sudo smartctl -a /dev/sda` |
| **F3** | 1 longo + 3 curtos | O disco foi travado contra gravação | Copie seus arquivos e reinicie |
| **F4** | 1 longo + 4 curtos | Não há mais espaço no disco | Esvazie a lixeira; `sudo pacman -Sc` |
| **F5** | 1 longo + 5 curtos | A memória acabou e o Linux fechou um programa | Feche abas e programas |
| **F6** | 1 longo + 6 curtos | O processador ou a RAM acusou defeito físico | Reencaixe os pentes e teste com o memtest86+ |
| **F7** | 1 longo + 7 curtos | Uma ventoinha parou de girar | Veja se há algo preso nas pás ou se o fio soltou |
| **A2** | 2 curtos | Um programa mostrou uma janela de erro. As que os testes do projeto abrem, com "[teste do upson188]" no título, não contam | Leia a janela |
| **A3** | 3 curtos | Um programa travou e fechou sozinho. Não contam os que rodavam de `/tmp` (testes recém-compilados), as sondas do Firefox e os de `ignorar_programas` | `coredumpctl list` |
| **A4** | 4 curtos | Um serviço do sistema falhou | `systemctl status NOME`, ou ponha o nome em `ignorar_servicos` |
| **A5** | 5 curtos | A memória está quase no fim | Feche abas e programas |
| **A6** | 6 curtos | O disco está quase cheio | Apague o que não usa |
| **A7** | 7 curtos | A conexão com a rede caiu e não voltou em 30 segundos (antes disso, só o "SEM rEdE") | Confira o cabo, o Wi-Fi ou o roteador |
| **A8** | 8 curtos | Um aparelho USB não funcionou | Troque de porta ou de cabo |
| **A9** | 9 curtos | O Arduino travou ou a energia da USB oscilou, e ele se recuperou | Troque o cabo USB e confira os fios |

O diagnóstico só avisa, não conserta. Enquanto o problema continua, ele avisa de novo a cada 30 minutos (as falhas graves, a cada 10). `upson silenciar` cala os problemas de agora.

## 📐 Dados técnicos

### Ligações

| Arduino | Vai em |
|---|---|
| D2–D8, D11–D13, A0–A4 | As 15 barrinhas, em qualquer ordem. As duas metades do "1" dividem um fio |
| D9 e D10 | Speaker, em ponte (só neles, por causa do limite de corrente) |
| A5 e GND | Chave turbo (A5 com pull-up interno) |
| **3.3V** | Pino 5V do display, na montagem **sem resistores** |
| **5V** | Pino 5V do display, **só** com um resistor de 330 Ω por barrinha |
| D0 e D1 | Livres: são a serial da USB |

O display é de **anodo comum**: cada barrinha acende quando o pino do Arduino vai a nível baixo. O programa também aceita catodo comum, só com resistores.

### Correntes

- **Sem resistores:** quem limita a corrente é o resistor de 39 Ω da própria placa. Com 3,3 V, (3,3 − 1,9 V) ÷ (39 + 25 Ω do pino) ≈ **22 mA** no pior caso, em um pino que aguenta 40 mA. No 5V passaria do limite; o programa percebe pela tensão nos pinos A0–A4 e não acende nada.
- **Com resistores de 330 Ω** no 5V: menos de 10 mA por barrinha.
- **Speaker** (~16 Ω): pulsos curtos em ponte, D9 contra D10, com corrente média abaixo de 30 mA.

### Firmware (Arduino Uno, ATmega328P a 16 MHz)

| Item | Valor |
|---|---|
| Versão | 4.7 (`#define VERSAO` em `firmware/upson188/upson188.ino`). O serviço aceita do 4.7 em diante |
| Tamanho | cerca de 22 KB de 32 KB de flash (68%) e 606 bytes de 2 KB de RAM |
| Conteúdo | 59 animações, 707 quadros e 11 músicas, gerados de `servico/animacoes.py` e `musicas.txt`, e o modem discado |
| Brilho | BAM (modulação por código binário) de 7 bits a ~490 Hz no Timer2, 63 níveis, com transições suaves |
| Som | Timer1 em PWM rápido (62,5 kHz), D9 e D10 em ponte; afinação exata, volume de 0 a 100. Para o modem, um sintetizador de duas vozes, cada uma um tom ou um chiado (gerador pseudoaleatório de 16 bits) |
| Vigia | Watchdog de 1 s. Se o programa travar, o chip anota onde estava em RAM que o reset não apaga (`.noinit`), reinicia e volta à imagem certa |
| Sem o computador | Depois de 15 s sem notícias, assume sozinho com o show de animações |
| Ponta de prova | Mede a tensão do pino antes de acender: não aciona pinos de energia |

**EEPROM:**

| Endereço | Conteúdo |
|---|---|
| 0 | Configuração: número mágico `0x5592`, polaridade, montagem (com ou sem resistores), calibrado, brilho, o pino de cada uma das 15 barrinhas e uma soma de conferência |
| 64 | Nome do sistema: 1 byte de tamanho e até 32 algarismos (máscaras de 7 bits) |
| 97 | Base do sistema, no mesmo formato |

O Arduino só regrava os bytes que mudaram (`EEPROM.update`), para poupar a memória.

<details>
<summary><b>Protocolo serial</b> (115200 bauds, uma linha por comando, resposta <code>OK ...</code> ou <code>ERR ...</code>)</summary>

| Comando | Para quê |
|---|---|
| `?` | Identifica: `OK UPSON188 4.7 calibrado=1 musicas=23977` (a identidade da tabela de músicas gravada) |
| `A n [v]` | Animação n, v vezes (0 = para sempre) |
| `I` | Show de ocioso |
| `P n [a]` | Progresso 0..100, intercalado com a animação a |
| `K n [1]` | Temperatura 0..199 (1 = alerta, piscando) |
| `H n` | Só informa a temperatura, para o show mostrar de vez em quando (é também o sinal de vida) |
| `N n` / `N` / `X hhhh` | Número 0..199 / apaga / máscara das barrinhas em hexa |
| `F n` | Despedida: animação n uma vez e fica apagado até o próximo pedido |
| `Y` / `Y e d [p]` | Barras da música: sozinhas / altura esquerda e direita 0..4 e a batida |
| `B n` | Brilho 1..63 |
| `S n` / `S` / `V n` | Toca a música n (a última, depois das do `musicas.txt`, é o modem) / para / volume 0..100, que vale na hora |
| `J l c` | Bipes de diagnóstico: l longos e depois c curtos |
| `= ms v HEX` | Letreiro livre: 2 a 48 algarismos, ms por passo, v vezes |
| `# n HEX` / `# n` | Guarda / apaga o nome n do sistema (0 = nome, 1 = base) |
| `U` / `U 0\|1` | Sensores / faz o mesmo que o botão turbo |
| `R 0\|1`, `C 0\|1` | Montagem sem/com resistores; catodo/anodo comum |
| `D 1\|0`, `D` | Liga/desliga a ponta de prova em A0; o que ela está tocando |
| `T p` / `T` | Acende só o pino p / termina |
| `M seg pino` | Liga a barrinha 0..14 ao pino (255 = nenhum) |
| `W` / `Z [1]` | Grava na EEPROM / volta ao padrão (1 = apaga também o gravado) |
| `Q`, `G`, `E` | Configuração, estado, % do tempo em nível baixo de D2 a A5 |
| `L` | Confere os fios: solto, puxado, acionado e pinos unidos |
| `O 0\|1` | Aciona as barrinhas sem calibrar (testes) |
| `!` | Saúde: tempo ligado, por que reiniciou, travamentos e onde, tensão da USB |

</details>

### Serviço (computador)

| Item | Detalhe |
|---|---|
| Linguagem | Python 3.12+, sem dependências pesadas: `pyserial` e `python-xlib`; `python-gobject` para a acessibilidade (AT-SPI) |
| Execução | Serviço do usuário do systemd (`upson.service`), reiniciado se travar por 2 minutos |
| Painel | http://127.0.0.1:8188, só na própria máquina. `GET /api/estado` e `POST /api/acao` (com o cabeçalho `X-Upson`) |
| Arduino | Achado sozinho pelo USB (Arduino original, CH340, CP2102, FTDI). Reconecta se o cabo sair, repete as mensagens perdidas e só aceita o firmware 4.7 ou um 4.x mais novo. Outro aparelho na USB que não responde (impressora 3D, outro Arduino) é chamado uma vez só, porque abrir a porta o reinicia |
| Permissão | O pacote instala `70-upson188.rules` (udev, `uaccess`); na pasta, o `instalar.sh` diz o que fazer |
| O que observa | Janelas (X11 e wlmaker), barras de progresso (AT-SPI), processos, downloads, som (PipeWire/PulseAudio), notificações, USB, rede, energia (logind), temperatura e sensores (`/sys`), mensagens do kernel e serviços que falham |

## 🆘 Problemas comuns

<details>
<summary><b>Nada acende no teste do passo 3</b></summary>

Confira se o fio está no furo 5V (o quinto de cima para baixo do lado esquerdo) e não no 3.3V ou Vin. Se estiver certo, a placa pode ser do tipo contrário (catodo comum). Nesse caso são necessários os resistores: monte com eles e use "Nada acende em nenhum fio" na calibração.
</details>

<details>
<summary><b>"Display no 5V: passe para o 3.3V"</b></summary>

O Arduino mediu tensão demais para a montagem sem resistores e não acendeu nada. Mude o fio vermelho para o furo 3.3V, o quarto de cima para baixo. O display acende sozinho em seguida.
</details>

<details>
<summary><b>Uma barrinha não acende</b></summary>

Troque o fio dela por um que funciona. Se a falha mudar de lugar, é o fio; se continuar, a barrinha pode estar queimada. A calibração aceita pular. Em **Calibração**, "Conferir os fios" aponta o que está no lugar errado, e "Medir os pinos" mostra se o defeito está no fio ou no Arduino.
</details>

<details>
<summary><b>Aparecem desenhos sem sentido</b></summary>

Falta calibrar, ou algum fio mudou de lugar. Refaça a calibração.
</details>

<details>
<summary><b>"upson: comando não encontrado" depois do <code>makepkg -si</code></b></summary>

O pacote foi montado, mas não instalado: a última etapa pede a senha de novo, e o `sudo` desiste se ninguém responder em 5 minutos. Volte à pasta `pkgbuild` e rode `makepkg -i`, ou instale o [pacote pronto](#-instalação). Até a versão 1.4.2 os testes levavam mais de 6 minutos num computador lento, e era fácil perder essa pergunta.
</details>

<details>
<summary><b><code>upson gravar</code>: "Device or resource busy"</b></summary>

Outro programa está com a porta do Arduino. Quase sempre é o ModemManager: o Uno original se apresenta como modem USB, e o ModemManager o sonda por uns 25 segundos sempre que ele aparece. Desde a versão 1.3.1, o `upson gravar` espera e tenta de novo sozinho, e o pacote manda o ModemManager ignorar as placas Arduino. Se ainda acontecer, espere meio minuto e rode `upson gravar` outra vez.
</details>

<details>
<summary><b>"Arduino desconectado" ou "programa de outra versão"</b></summary>

Veja o motivo com `upson status`. Feche outros programas que usem a porta, como a Arduino IDE. Se for a versão, rode `upson gravar`; até lá, o display faz o show sozinho, sem as informações do computador. Com mais de uma placa na USB, diga qual em `porta` no `config.toml`. Se aparecer "Sem permissão", veja o que o `instalar.sh` mostrou, ou reconecte o cabo depois de instalar o pacote.
</details>

<details>
<summary><b>O display congela, pisca ou recomeça do nada</b></summary>

O Arduino e o serviço se recuperam sozinhos e anotam o motivo. Rode `upson diagnostico` (código A9) e veja `journalctl --user -u upson`. A página **Diagnóstico** explica cada motivo anotado.
</details>

<details>
<summary><b>O display anima, mas não reage ao computador</b></summary>

O serviço está parado e o Arduino assumiu sozinho. Rode `systemctl --user restart upson` e veja as mensagens com `journalctl --user -u upson -n 30`.
</details>

<details>
<summary><b>Alerta A4 por causa de um serviço que não uso</b></summary>

Ponha o nome dele em `ignorar_servicos`, no `config.toml`. Vale o nome do jeito que aparece no display ou no `systemctl` (ex.: `app-nm-applet@autostart`). O `nmb` do Samba com internet do celular tem um conserto próprio: `./corrigir-samba.sh`.
</details>

<details>
<summary><b>Mudei o <code>musicas.txt</code> e as músicas pararam de tocar</b></summary>

As músicas moram no Arduino: rode `upson gravar`. Até lá o serviço deixa o speaker quieto, porque a placa tocaria a música errada (o `upson status` mostra "Músicas: o musicas.txt mudou"). O volume é a exceção: vale ao reiniciar o serviço, sem gravar.
</details>

<details>
<summary><b>Dois usuários no mesmo computador</b></summary>

O display é um só, e o serviço de cada um quer a porta 8188 do painel. O segundo desiste na hora, com o aviso no `journalctl --user -u upson`. Se cada um quiser o seu, mude `porta_http` no `config.toml` de um deles; ainda assim, só um conversa com o Arduino por vez.
</details>

<details>
<summary><b>Quero o programa antigo do Arduino de volta</b></summary>

O original, um tocador de melodias, foi salvo em `backup/`. Rode `upson gravar --restaurar`.
</details>

## 🚧 Limites

- O diagnóstico só vê o que o Linux informa sem senha de administrador. Um disco que está piorando sem ainda dar erros só aparece com `sudo smartctl -a /dev/sda`. Ventoinhas só são vistas se a placa-mãe informar a rotação ao Linux.
- Um download cancelado não é comemorado, mas o serviço não sabe se um programa do terminal (wget, pacman...) terminou bem ou com erro. Para ter certeza, use `upson rodar COMANDO`.
- O "bYE" precisa de alguns segundos de energia na USB. Se a placa-mãe cortar antes, o letreiro para no meio.

## 🧪 Desenvolvimento

| Pasta ou arquivo | Conteúdo |
|---|---|
| `servico/animacoes.py` | **Os desenhos.** Gera o código do Arduino e o simulador |
| `servico/diagnostico.py` | **Os códigos e bipes**, e como cada problema é encontrado |
| `servico/detectores.py` | O que o serviço observa: janelas, processos, downloads, som... |
| `servico/desempenho.py` | O botão turbo e os perfis de energia |
| `servico/upsond.py` | O serviço: junta tudo, decide o que mostrar e serve o painel |
| `servico/sobre.py` | Versão e créditos |
| `firmware/upson188/` | Programa do Arduino (protocolo descrito no começo do arquivo) |
| `musicas.txt` | **As músicas** (RTTTL) |
| `config.toml` | As opções |
| `tutorial/` | Montagem, calibração, turbo, diagnóstico e simulador |
| `bin/upson` | O comando `upson` |
| `pkgbuild/` | O pacote do Arch (`makepkg -si`) |
| `Makefile`, `firmware/Makefile` | O que o pacote compila e instala; o firmware compila só com o `avr-gcc`, sem o arduino-cli |
| `testes/` | Os testes (abaixo) |
| `images/`, `docs/imagens/`, `docs/sons/` | Fotos usadas no tutorial; prints, animação e a prévia do modem deste README |
| `backup/` | Programa original do Arduino |
| `CHANGELOG.md` | O histórico de versões |

### Testes

Rode com `ferramentas/venv/bin/python testes/NOME`, ou `make -j6 -O check` para os que não precisam da sessão gráfica, todos ao mesmo tempo (menos de 1 minuto). Nenhum precisa do Arduino ligado.

| Teste | O que confere |
|---|---|
| `teste_firmware.py` | O programa do Arduino em um Arduino virtual (compilado com o g++), com as correntes em cada pino e o som do speaker gravado (o modem é conferido pela frequência). O Arduino virtual tem relógio próprio: minutos de animação passam em segundos, sempre com o mesmo resultado. Com `--placa`, roda no Arduino de verdade: leia antes o começo do arquivo |
| `teste_servico.py` | Serviço, calibração, comando `upson` e janelas, de ponta a ponta. Precisa da sessão gráfica |
| `teste_detectores.py` | Barras de progresso, janelas, erros, cópias, downloads, jogos, som, avisos, USB e rede. Precisa da sessão gráfica |
| `teste_desempenho.py` | O botão turbo e os perfis de energia, sem mudar o do computador |
| `teste_diagnostico.py` | Cada código, com discos, sensores e mensagens do kernel de mentira |
| `teste_reconexao.py` | Cabo USB arrancado, mensagem perdida ou atrasada, placa que reinicia ou trava |
| `teste_musicas.py` | O `musicas.txt`: RTTTL, os avisos, o modem e o `musicas.h` do firmware |
| `teste_versao.py` | A versão igual no `sobre.py`, no `Makefile` e no `PKGBUILD` |

A cada envio ao GitHub, a [CI](.github/workflows/testes.yml):

- compila o firmware e confere se os arquivos gerados estão em dia;
- roda os testes que não precisam de sessão gráfica;
- passa o `ruff` e o `shellcheck`;
- monta o pacote em um contêiner do Arch, com `namcap`, instalação e verificação do udev e do systemd.

### Nova versão

1. Mude a versão em `servico/sobre.py`, no `Makefile` (`VERSION`) e no `pkgbuild/PKGBUILD` (`pkgver`, com `pkgrel=1`), e nos links do pacote no `README.md`. O `teste_versao.py` confere.
2. Conte o que mudou no `CHANGELOG.md`.
3. Junte o PR na `main` e **só depois** crie a etiqueta `vX.Y.Z` sobre ela: o PKGBUILD baixa o código da etiqueta, e o GitHub monta a release sozinho (`.github/workflows/release.yml`), com o texto do CHANGELOG, o pacote pronto, o `.hex` do firmware e o `SHA256SUMS`. Antes de criar a etiqueta, `grep pkgver= pkgbuild/PKGBUILD` na `main` tem que mostrar a versão nova; etiqueta criada cedo demais aponta para o código antigo (apague com `git tag -d vX.Y.Z` e `git push origin :refs/tags/vX.Y.Z`).
4. Atualize o AUR: `pkgbuild/publicar-aur.sh` confere, mostra o que mudou e pergunta antes de enviar.

Mensagens do serviço: `journalctl --user -u upson -f`.

## 🙌 Créditos

| | |
|---|---|
| 👨‍💻 **Projeto, firmware, serviço e tutorial** | **Rafael Ruscher** ([rruscher@gmail.com](mailto:rruscher@gmail.com)) |
| 🚀 **Melhorias de 2026** | **Rafael Ruscher** ([rruscher@gmail.com](mailto:rruscher@gmail.com)): pacote do Arch, diagnóstico por bipes, modem discado, botão turbo, suporte ao Wayland, testes automáticos e releases |

Feito para o [BigLinux](https://www.biglinux.com.br) e o [Big WindowMaker](https://github.com/big-windowmaker).

- O núcleo Arduino AVR ([ArduinoCore-avr](https://github.com/arduino/ArduinoCore-avr), LGPL-2.1) é usado para compilar o firmware.
- As melodias do `musicas.txt` são transcrições em RTTTL de músicas conhecidas e pertencem aos seus autores.
- O barulho do modem é sintetizado pelo próprio Arduino, imitando os tons das normas de telefonia e de modems (DTMF, V.21, V.8); nenhuma gravação foi usada.
- Fotos das placas: do autor.

## 📄 Licença

[GPL-3.0-or-later](LICENSE). Você pode usar, estudar, mudar e distribuir, desde que as versões modificadas continuem livres. Copyright © 2026 Rafael Ruscher.
