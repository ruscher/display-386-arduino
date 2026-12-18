# Display UPSON 188 + Arduino Uno + Big WindowMaker

Display "turbo" de gabinete 386/486 mostrando o que o computador está fazendo: "Hello" ao ligar e "Bye" ao desligar, a barra que vai e volta e o percentual das tarefas, "Concluído" com o Tema da Vitória quando elas terminam, barras dançando com a música, jogos, avisos, a temperatura do processador, e um show de carinhas quando ninguém mexe. O botão turbo toca música no speaker e põe o computador no desempenho máximo ou normal. Funciona nas sessões X11 e Wayland.

Também faz o **diagnóstico do computador**, no estilo dos bipes das placas-mãe antigas: temperatura alta toca música e passa "WARNING TEMPERATURA ALTA"; disco, memória, serviços, programas que fecham, rede e USB têm cada um o seu código, com o mesmo número de bipes, e o nome do problema passa no display. Rode `upson diagnostico`, ou veja a página Diagnóstico do tutorial.

**Comece aqui:** http://localhost:8188 (ou `upson painel`). Tem a montagem passo a passo, a calibração, o turbo com música e o simulador.
Fio com defeito? Em Calibração, "Conferir os fios" mede cada um ao vivo e aponta o que está no lugar errado.
Sem o serviço rodando, abra `tutorial/index.html` direto no navegador (só a ponta de prova e a calibração não funcionam assim).

| Comando | Para quê |
|---|---|
| `./instalar.sh` | Instala tudo nesta pasta, grava o Arduino e liga o serviço. Rode de novo se mudar a pasta de lugar |
| `./instalar.sh --desinstalar` | Remove o serviço e o comando `upson` |
| `./gravar-arduino.sh` | Grava de novo, depois de mudar animações ou músicas |
| `./gravar-arduino.sh --compilar` | Só confere se compila, sem o Arduino ligado |
| `./gravar-arduino.sh --restaurar` | Devolve o programa que estava no Arduino (tocador de melodias) |
| `./corrigir-samba.sh` | Conserta o alerta A4 do `nmb` (Samba) quando a internet vem do celular; `--desfazer` volta atrás. Pede a senha |
| `upson diagnostico` | Confere o computador e o Arduino agora, e diz o que fazer |
| `upson --help` | Controle pelo terminal |

| Pasta | Conteúdo |
|---|---|
| `servico/animacoes.py` | **Os desenhos.** Gera o código do Arduino e o simulador |
| `servico/diagnostico.py` | **Os códigos e bipes**, e como cada problema é encontrado |
| `servico/desempenho.py` | O botão turbo e os perfis de energia do sistema |
| `servico/` | Serviço que observa o computador e fala com o Arduino |
| `firmware/upson188/` | Programa do Arduino (protocolo descrito no começo do arquivo) |
| `musicas.txt` | **As músicas** (RTTTL): do botão turbo, de tarefa concluída e do processador quente |
| `tutorial/` | Páginas de montagem, calibração e simulador |
| `config.toml` | Brilho, tempos, alerta de temperatura e o que detectar (cada reação pode ser desligada) |
| `testes/` | Veja abaixo |
| `ferramentas/` | Compilador e bibliotecas (baixados pelo `instalar.sh`) |
| `backup/` | Programa original do Arduino |

## Ligações

| Arduino | Vai em |
|---|---|
| D2–D8, D11–D13, A0–A4 | 15 barrinhas, em qualquer ordem. As duas metades do "1" dividem um fio |
| D9 e D10 | Speaker (só neles, por causa do limite de corrente) |
| A5 e GND | Chave turbo |
| **3.3V** | Pino 5V do display, na montagem **sem resistores** |
| **5V** | Pino 5V do display, **só** com um resistor de 330 Ω por barrinha |

Sem resistores individuais, quem limita a corrente é o resistor de 39 Ω da própria placa: com 3,3 V, cerca de 20 mA no pior caso, em um pino que aguenta 40. No 5V passaria do limite; o programa mede a tensão e não acende nada nesse caso.

## Se travar

O Arduino tem um vigia (watchdog): parado por 1 segundo, ele anota onde estava, reinicia e volta à imagem certa. O serviço repete as mensagens que se perdem na USB, e o systemd o reinicia se ele congelar por 2 minutos. O motivo aparece em `upson diagnostico` (código A9) e em `journalctl --user -u upson`.

## Limites

- O diagnóstico só avisa, não conserta. Ele vê o que o Linux informa sem senha de administrador: um disco que está piorando sem ainda dar erros só aparece com `sudo smartctl -a /dev/sda`. Ventoinhas só são vistas se a placa-mãe informar a rotação ao Linux.

- Um download cancelado não é comemorado, mas o serviço não sabe se um programa do terminal (wget, pacman...) terminou bem ou com erro. Para ter certeza, use `upson rodar COMANDO`.
- O "Bye" precisa de alguns segundos de energia na USB. Se a placa-mãe cortar antes, o letreiro para no meio.

## Testes

Rode com `ferramentas/venv/bin/python testes/NOME`. Nenhum precisa do Arduino ligado.

| Teste | O que confere |
|---|---|
| `teste_firmware.py` | O programa do Arduino em um Arduino virtual, com as correntes em cada pino. Com `--placa`, roda no Arduino de verdade: leia antes o começo do arquivo |
| `teste_servico.py` | Serviço, calibração, comando `upson` e janelas, de ponta a ponta, sem mexer no serviço instalado |
| `teste_detectores.py` | Barras de progresso, janelas, erros, cópias, downloads, jogos, som, avisos, USB e rede |
| `teste_desempenho.py` | O botão turbo e os perfis de energia, sem mudar o do computador |
| `teste_diagnostico.py` | Cada código, com discos, sensores e mensagens do kernel de mentira |
| `teste_reconexao.py` | Cabo USB arrancado, mensagem perdida ou atrasada, placa que reinicia ou trava |

Mensagens do serviço: `journalctl --user -u upson -f`
