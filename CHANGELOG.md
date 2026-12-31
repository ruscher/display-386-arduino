# Histórico de versões

As versões seguem o formato X.Y.Z: Z para correções, Y para novidades e X para mudanças que pedem montar ou configurar de novo. O programa do Arduino (firmware) tem numeração própria. Quando o serviço passa a pedir um firmware mais novo, `upson gravar` grava o que veio junto.

## 1.5.0 (31/12/2026)

O firmware continua o 4.7 (não precisa de `upson gravar`). Melhorias de Rafael Ruscher (rruscher@gmail.com).

- **Pacote pronto em cada release:** o `upson188-*.pkg.tar.zst` para o `sudo pacman -U`, sem compilar nada, com o `SHA256SUMS` para conferir.
- **Correção: o `makepkg -si` podia terminar sem instalar.** Os testes do pacote levavam mais de 6 minutos num computador lento. A senha do `sudo` vencia, o pedido novo aparecia sem ninguém por perto, e 5 minutos depois ele desistia: o pacote ficava pronto na pasta, e o `upson` não existia. Agora os testes rodam juntos.
- **Correção: o display ficava preso em "1UP" com o Big Remote Play aberto.** Ele está na categoria Jogos, mas é só quem abre os jogos, como a Steam, e fica aberto o tempo todo: a temperatura, o uso do processador e a música não apareciam mais.
- **Testes do firmware de 4 minutos para 4 segundos:** o Arduino virtual ganhou um relógio próprio, que anda na velocidade do computador. São as mesmas 614 conferências, e um computador ocupado não muda mais o resultado.
- Os testes não deixam mais pastas `upson-sem-config-*` em `/tmp`.
- **README:** instalação em 3 passos, dependências uma a uma, como atualizar e remover, o que fazer quando o `upson` não é encontrado, números do projeto e prints com a placa de verdade.

## 1.4.2 (22/12/2026)

Só correções; o firmware continua o 4.7 (não precisa de `upson gravar`). Achadas numa revisão independente do código da 1.4 e no registro do serviço.

- **Os testes do projeto não acusam mais A2 no seu display.** Eles abrem janelas de erro de verdade na sua sessão, e o serviço que estava rodando tocava os bipes do A2 a cada rodada (21 vezes em dois dias). Agora essas janelas levam "[teste do upson188]" no título, e o serviço de verdade não as conta.
- **A3 de teste em `/tmp` também ao vivo:** a mensagem do sistema chega cerca de 1 segundo antes do registro que diz de onde o programa rodava. Se o programa já tinha fechado, o A3 saía assim mesmo. Agora o diagnóstico espera esse registro por até 5 segundos antes de decidir.
- **Uso da CPU acima de 100%:** o contador de espera do disco do Linux pode voltar para trás, e o número passava de 100. O Arduino recusava, e o display ficava parado na tela anterior até o número baixar.
- **E-mail:** os lembretes da agenda do Evolution e as mensagens de apps de chat com "web" no nome (WebCord) não contam mais como e-mail novo.
- `upson cpu` com o detector do processador desligado mostrava a temperatura; agora mostra a animação da CPU.
- Uma música de aviso (e-mail, bateria) não passa mais por cima da de encerramento, nem no mesmo instante do "bYE".
- README: o print do "Turbo e música" com as 11 músicas, e o que não conta como A2 e A3.

## 1.4.1 (22/12/2026)

Só correções; o firmware continua o 4.7 (não precisa de `upson gravar`).

- **Menos A3 falso:** o diagnóstico lê as mensagens do sistema com a hora de cada uma, e o registro de cada travamento já diz de onde o programa rodava. Um teste compilado em `/tmp` que travou nos minutos antes de você entrar não acusa mais o A3, mesmo que o programa já tenha fechado. Conferido com os travamentos guardados neste computador: os testes em `/tmp` saem, os de verdade (VSCodium, yad, python) continuam.
- **Desligamento:** os 4 segundos que o desligamento espera pela música de encerramento contam desde o "bYE", e o "bYE" não é repetido.
- **Releases:** refazer a release de uma versão antiga não a marca mais como a mais recente; o texto de instalação não promete o AUR antes de o pacote estar lá.
- README e tutorial: o firmware mínimo é o 4.7.

## 1.4.0 (22/12/2026)

- **Firmware 4.7**, com três animações novas. Depois de atualizar, rode `upson gravar`: o serviço não aceita mais o 4.6.
- **Música de abertura e de encerramento**, compostas para o projeto no clima das do Windows XP (só parecidas, não são as dele). A de abertura toca com o "HELLo" quando você entra no computador. A de encerramento toca com o "bYE" ao desligar ou reiniciar, e o desligamento espera por ela, no máximo 4 segundos. Na suspensão e na volta dela, sem música. Ouça a [abertura](https://github.com/ruscher/display-386-arduino/blob/main/docs/sons/abertura.mp3) e o [encerramento](https://github.com/ruscher/display-386-arduino/blob/main/docs/sons/encerramento.mp3), gravados do Arduino virtual.
- **Uso do processador:** em uso, o display reveza a temperatura (10 s) e o uso do processador (5 s): "CPU" passa e aparece a porcentagem. Também há o `upson cpu`. Desligue com `mostrar_cpu = false`, em `[temperatura]`.
- **E-mail novo:** a notificação do Thunderbird, Evolution, Geary e outros, ou do Gmail e do Outlook no navegador, mostra o envelope com "E-MAIL" passando e toca um "plim". Vários e-mails seguidos, uma festa só; num filme ou jogo, sem som. Desligue com `email = false`.
- **Bateria fraca (notebook):** "bAtErIA", a pilha esvaziando, a porcentagem e um alerta no speaker, aos 15% e de novo aos 5%, só descarregando. Toca até no meio de um filme. As baterias de mouse e teclado sem fio não contam. Ajuste com `bateria_fraca` e `bateria_critica`.
- **Menos alarme falso:** um programa que trava rodando de uma pasta temporária (`/tmp`) é um teste recém-compilado, e não gera mais o A3.
- Releases no GitHub com o `.hex` pronto, e o `pkgbuild/publicar-aur.sh` para publicar o pacote no AUR.
- README com uma animação das novidades, feita com os mesmos quadros gravados no Arduino.

## 1.3.1 (21/12/2026)

- **Correção:** o `upson gravar` podia falhar com "Device or resource busy" logo depois de instalar o pacote ou de ligar a placa. O ModemManager achava que o Uno original era um modem e prendia a porta por uns 25 segundos, mandando comandos AT para ele. Agora:
  - a regra do udev manda o ModemManager ignorar as placas Arduino (os clones com CH340, CP2102 ou FTDI ele já não sondava);
  - a instalação do pacote relê as regras do udev antes de avisar as portas;
  - se a porta estiver ocupada, o `upson gravar` espera e tenta de novo, até 3 vezes.
- O firmware compilado pelo pacote (avr-gcc 16) foi gravado e conferido na placa real.
- Firmware: continua o 4.6.

## 1.3.0 (21/12/2026)

- **Firmware 4.6.** O 4.5 continua aceito, mas vale gravar com `upson gravar`.
  - O Arduino informa quais músicas tem gravadas. Se o `musicas.txt` mudou e ninguém regravou, o serviço deixa o speaker quieto e avisa no `upson status`, em vez de tocar a música errada (ou outra no lugar do modem).
  - Volume novo (`upson volume`) vale na hora, até no meio do modem.
- **O modem com bom senso:** não toca durante um filme ou um jogo, com a tela bloqueada, com a carinha dormindo, nem mais de uma vez a cada 5 minutos. O "rEdE on" aparece do mesmo jeito.
- **Outros aparelhos na USB:** uma impressora 3D ou outro Arduino que não responde era aberto (e reiniciado) a cada poucos segundos enquanto o display estava desligado. Agora é chamado uma vez só, e de novo quando volta à USB.
- **Robustez:**
  - uma resposta estragada da placa não atrapalha mais a reconexão;
  - o `config.toml` sem permissão de leitura não derruba mais o serviço;
  - sem inotify livre, os downloads continuam sendo vistos, do começo à comemoração do fim;
  - uma disputa rara entre threads ao terminar uma tarefa foi corrigida.
- **Dois usuários:** se a porta do painel já é de outra sessão, o serviço desiste na hora, com aviso, em vez de reiniciar a cada 5 segundos. O `upson` valida a `porta_http` como o serviço.
- Revisão completa do firmware e do serviço; testes novos para cada correção.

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
