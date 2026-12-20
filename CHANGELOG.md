# Histórico de versões

As versões seguem o formato X.Y.Z: Z para correções, Y para novidades e X para mudanças que pedem montar ou configurar de novo. O programa do Arduino (firmware) tem numeração própria. Quando o serviço passa a pedir um firmware mais novo, `upson gravar` grava o que veio junto.

## 1.2.2 (20/12/2026)

- README com a animação do "rEdE on" e o print novo da página **Turbo e música**, com o botão do modem.
- Este histórico de versões.
- A página **Turbo e música** fala do modem já na abertura.
- Os arquivos gerados (`animacoes.h`, `musicas.h` e `animacoes.js`) trazem a licença e o autor, como os outros. No `musicas.h`, com o aviso de que as melodias pertencem aos seus autores.
- Firmware: continua o 4.5.

## 1.2.1 (20/12/2026)

- **Correção:** desligar e religar a rede dava o alerta A7, e o modem não tocava na volta. O alerta ainda estava na fila e barrava o "rEdE on". Agora a queda mostra o "SEM rEdE" na hora, e o A7 só vem se a rede não voltar em 30 segundos. Quando ela volta, o "SEM rEdE" e o A7 daquela queda saem da tela.
- Firmware: continua o 4.5.

## 1.2.0 (20/12/2026)

- **O modem discado:** quando a rede volta, o speaker toca a conexão de um modem dos anos 90. São cerca de 9 segundos: tom de linha, discagem, chamando, o apito de 2100 Hz, a negociação, os "bongs" e o chiado. O próprio Arduino sintetiza os sons. [Ouça](https://github.com/ruscher/display-386-arduino/blob/main/docs/sons/modem.mp3).
- **Correção:** com um firmware antigo na placa, o display podia ficar apagado depois de um reboot. Agora o serviço o põe no show sozinho até `upson gravar`.
- Arduino virtual dos testes grava o som do speaker; novo `teste_musicas.py`.
- `upson diagnostico` diz "nunca travou" em vez de um código.
- Firmware 4.5.

## 1.1.0 (19/12/2026)

- README novo, com prints, animação, dados técnicos e o tutorial completo.
- Créditos e licença em todos os arquivos; `upson versao`.
- Firmware 4.4.

## 1.0.0 (19/12/2026)

- Primeira versão empacotada para Arch, Manjaro e BigLinux (`pkgbuild/`).
- Letreiros com o nome do sistema, tirado do `/etc/os-release`.
- Tema da Vitória mais curto, só a fanfarra do começo.
- Firmware 4.4.

## Antes do pacote (até 18/12/2026)

- Firmware 4.2: acabou o travamento durante as músicas (o registrador do som era escrito fora de hora e podia parar o relógio do Arduino).
- Firmware 4.3: conferência dos fios ao vivo, ponta de prova mais segura e comandos conferidos.
- Diagnóstico por bipes, botão turbo mudando o desempenho do computador, tutorial no navegador com calibração e simulador.
