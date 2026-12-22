// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
/*
  Display UPSON 188 (gabinete 386/486) + Arduino Uno
  --------------------------------------------------
  Pinos:  barrinhas D2-D8, D11-D13 e A0-A4 (15 fios) | speaker D9 e D10 | botao turbo A5
  A ordem dos fios das barrinhas NAO importa: a calibracao descobre quem e quem e guarda na EEPROM.
  As duas metades do "1" dividem um fio: assim sobra o D10 e o speaker toca no volume maximo.

  Duas montagens, escolhidas com o comando R e gravadas com W:
    R 0  sem resistores: o display e alimentado pelo 3.3V. O resistor de 39 ohms da propria placa limita a
         corrente: (3,3 - 1,9 V) / (39 + 25 ohms do pino) = ~22 mA no pior caso (o limite do pino e 40 mA).
         Se o fio estiver no 5V, o programa percebe pela tensao nos pinos A0-A4 e nao aciona nada.
    R 1  com um resistor de 330 ohms por barrinha: o display e alimentado pelo 5V.

  Protocolo serial (115200, uma linha por comando, resposta "OK ..." ou "ERR ..."):
    ?            identifica: versao, calibrado e musicas= (a identidade da tabela de musicas gravada)
    A n [v]      animacao n, v vezes (0 = para sempre)
    I            show de ocioso
    P n [a]      progresso 0..100, intercalado com a animacao a
    K n [1]      temperatura da CPU, 0..199 (1 = alerta, piscando)
    H n          so informa a temperatura, para o show de ocioso mostrar de vez em quando
    N n          numero 0..199          N   apaga          X hhhh  mascara de barrinhas (hex)
    F n          despedida: animacao n uma vez e fica apagado ate o proximo pedido, mesmo sem o PC
    Y            musica do PC: barras dancando sozinhas ate chegar o som de verdade:
    Y e d [p]    altura das barras da esquerda e da direita, 0..4, e o "1" (pancada) aceso ou nao
    B n          brilho 1..63
    S n | S      toca a musica n | para (n = TOTAL_MUSICAS: o modem discado)     V n  volume 0..100 (padrao: musicas.txt)
    J l c        bipes de diagnostico: l longos (graves) e depois c curtos (agudos)
    = ms v HEX   letreiro livre: 2 a 48 algarismos, dois digitos hexa cada (bits a..g), ms por passo, v vezes (0 = sempre)
    # n HEX      guarda na EEPROM o nome n do sistema (0 = o nome, 1 = a base), 3 a NOME_MAX algarismos como no "=".
                 As animacoes o mostram onde o quadro tem a marca NOME_MARCA. "# n" sozinho apaga
    U            sensores: turbo, musica, speaker...      U 0|1  faz o mesmo que o botao turbo
  Montagem:
    R 0|1        sem / com resistores (acima)
    C 0|1        polaridade: 1 = anodo comum (padrao), 0 = catodo comum (so com resistores)
    D 1 | D 0    liga/desliga a ponta de prova em A0      D   o que ela esta tocando
    T p | T      acende so o pino p | termina
    M seg pino   liga a barrinha 0..14 ao pino (255 = nenhum)
    W            grava                  Z [1]  volta ao padrao (1 = apaga tambem o que esta gravado)
  Diagnostico:
    Q  configuracao      G  estado      E  % do tempo em nivel BAIXO de D2 a A5 (- = desligado)
    L            confere os fios: um grupo por pino, solto/puxado/acionado, e os pinos que estao unidos
    O 0|1        aciona as barrinhas sem calibrar (para testes)
    !            saude: segundos ligado, por que ligou (energia, reset ou travou), quantas vezes travou e onde, partidas,
                 tensao da USB agora e a menor desde a ultima pergunta      ! 9  trava de proposito, para testar o vigia (! 8: so o relogio)

  Vigia (watchdog): se o programa ficar 1 segundo sem dar uma volta completa, o proprio chip anota onde estava e
  reinicia. A anotacao fica em um pedaco da RAM que o reset nao apaga, e o PC a le com "!".
*/
#include <EEPROM.h>
#include <avr/wdt.h>
#include "animacoes.h"
#include "musicas.h"

#define VERSAO "4.7"
const uint8_t SEGMENTOS = 15, SEG_UM = 14;
const uint8_t SEM_PINO = 255;
const uint8_t PINO_MIN = 2, PINO_MAX = 19;        // D2..D13 e A0..A5 (D0/D1 sao da USB)
const uint8_t PINO_SOM = 9, PINO_PONTE = 10, PINO_TURBO = A5;     // nunca sao barrinhas
const uint8_t PINOS_PADRAO[SEGMENTOS] PROGMEM = {2, 3, 4, 5, 6, 7, 8, 11, 12, 13, A0, A1, A2, A3, A4};
const uint32_t SEM_PC_MS = 15000;                 // PC mudo por este tempo -> show de ocioso
const uint32_t PARTIDA_MS = 120000;               // tempo maximo esperando o PC ligar

enum Modo : uint8_t { SHOW, ANIMACAO, PROGRESSO, FIXO, TEMPERATURA, SOM, LETREIRO };

struct Config {
  uint16_t magico;
  uint8_t anodoComum;
  uint8_t resistores;
  uint8_t calibrado;
  uint8_t brilho;
  uint8_t pino[SEGMENTOS];
  uint8_t soma;
};
const uint16_t MAGICO = 0x5592;
Config cfg;

// ---------------------------------------------------------------- brilho (BAM de 7 bits, ~490 Hz)
const uint8_t BITS = 7, CHEIO = 127;
struct Portas { uint8_t b, c, d; };
Portas planos[2][BITS];
volatile uint8_t ativo = 0;        // conjunto que a interrupcao esta exibindo
volatile uint8_t pedido = 0;       // conjunto pronto para ser exibido
Portas usados = {0, 0, 0};         // bits de porta que sao nossos

void vigiaRelogio();
ISR(TIMER2_COMPA_vect) {
  static uint8_t bitAtual = 0;
  OCR2A = (uint8_t)((4 << bitAtual) - 1);         // 16us, 32us ... 1024us
  if (TCNT2 > OCR2A) TCNT2 = 0;                   // atendida com atraso: sem isto, o contador daria a volta inteira e piscaria
  const Portas& p = planos[ativo][bitAtual];
  PORTB = (PORTB & ~usados.b) | p.b;
  PORTC = (PORTC & ~usados.c) | p.c;
  PORTD = (PORTD & ~usados.d) | p.d;
  if (++bitAtual == BITS) { bitAtual = 0; ativo = pedido; vigiaRelogio(); }
}

// ---------------------------------------------------------------- vigia e caixa-preta
#ifdef __AVR__
#define SOBREVIVE __attribute__((section(".noinit")))      // o reset nao apaga
// Antes de tudo: um bootloader antigo pode entregar o chip com o vigia ainda ligado e curto.
void soltaVigia() __attribute__((naked, used, section(".init3")));
void soltaVigia() { MCUSR = 0; wdt_disable(); }
#else
#define SOBREVIVE
#endif
enum Etapa : uint8_t { E_INICIO, E_SERIAL, E_TURBO, E_MUSICA, E_SENSORES, E_ANIMACAO, E_DESENHO, E_RELOGIO };
struct Caixa { uint16_t magico; uint8_t travou, travadas, onde, comando; uint16_t partidas; };
Caixa caixa SOBREVIVE;
const uint16_t CAIXA_VALE = 0xCA1D;
volatile uint8_t etapa = E_INICIO, comandoAtual = 0;
enum Causa : uint8_t { ENERGIA, RESET, TRAVOU };
uint8_t causa = ENERGIA, travouOnde = 0, travouComando = 0;

void travou(uint8_t onde) {        // so de dentro de uma interrupcao
  caixa.travou = 1; caixa.onde = onde; caixa.comando = comandoAtual;
  if (caixa.travadas < 255) caixa.travadas++;
  wdt_enable(WDTO_15MS);
  for (;;) {}
}

ISR(WDT_vect) { travou(etapa); }   // 1 segundo sem voltar ao loop(): anota e reinicia

/* O vigia acima nao ve uma interrupcao disparando sem parar: o loop() ainda anda, 60 vezes mais devagar, mas o relogio
   do Arduino e a USB, de prioridade menor, ficam sem vez. A do brilho tem prioridade e passa aqui a cada 2 ms. */
void vigiaRelogio() {
  static uint8_t ultimo = 0, parado = 0;
  const uint8_t agora = millis();
  if (agora != ultimo) { ultimo = agora; parado = 0; }
  else if (++parado == 250) travou(E_RELOGIO);
}

void ligaVigia() {
  noInterrupts();
  wdt_reset();
  WDTCSR = _BV(WDCE) | _BV(WDE);
  WDTCSR = _BV(WDIE) | _BV(WDE) | _BV(WDP2) | _BV(WDP1);     // 1 s: primeiro a interrupcao, depois o reset
  interrupts();
}

void leCaixa() {
  if (caixa.magico != CAIXA_VALE) { memset(&caixa, 0, sizeof(caixa)); caixa.magico = CAIXA_VALE; causa = ENERGIA; }
  else causa = caixa.travou ? TRAVOU : RESET;
  travouOnde = caixa.onde; travouComando = caixa.comando;
  caixa.travou = 0;
  caixa.partidas++;                  // pelo vigia, pelo reset ou pela energia: o PC compara e descobre os reinicios que nao viu
}

// ---------------------------------------------------------------- pinos
bool pinoDeSegmento(long p) {
  return p >= PINO_MIN && p <= PINO_MAX && p != PINO_SOM && p != PINO_PONTE && p != PINO_TURBO;
}

void marca(Portas& p, uint8_t pino) {
  if (pino < 8) p.d |= 1 << pino;
  else if (pino < 14) p.b |= 1 << (pino - 8);
  else p.c |= 1 << (pino - 14);
}

bool quer = false;                 // as barrinhas devem ser acionadas (calibrado, ou comando O)
bool saidas = false;               // estao mesmo sendo acionadas
bool em5V = false;                 // recusado: montagem sem resistores com o display no 5V
uint8_t pinoTeste = 0;             // 0 = fora da calibracao
bool prova = false;                // ponta de prova em A0

// Define quais pinos sao saida; os demais ficam em alta impedancia.
void configuraPinos() {
  Portas u = {0, 0, 0};
  if (pinoTeste) marca(u, pinoTeste);
  else if (saidas) for (uint8_t s = 0; s < SEGMENTOS; s++) if (cfg.pino[s] != SEM_PINO) marca(u, cfg.pino[s]);
  noInterrupts();
  const Portas antes = usados;
  // solta os pinos que deixaram de ser usados
  DDRB &= ~(antes.b & ~u.b); PORTB &= ~(antes.b & ~u.b);
  DDRC &= ~(antes.c & ~u.c); PORTC &= ~(antes.c & ~u.c);
  DDRD &= ~(antes.d & ~u.d); PORTD &= ~(antes.d & ~u.d);
  const uint8_t apagado = cfg.anodoComum ? 0xFF : 0x00;
  PORTB = (PORTB & ~u.b) | (apagado & u.b); DDRB |= u.b;
  PORTC = (PORTC & ~u.c) | (apagado & u.c); DDRC |= u.c;
  PORTD = (PORTD & ~u.d) | (apagado & u.d); DDRD |= u.d;
  for (uint8_t i = 0; i < 2; i++) for (uint8_t b = 0; b < BITS; b++)
    planos[i][b] = {(uint8_t)(apagado & u.b), (uint8_t)(apagado & u.c), (uint8_t)(apagado & u.d)};
  usados = u;
  interrupts();
}

/* Tensao (mV) de um pino analogico solto. Descarrega o fio e espera: se houver uma barrinha ali, ela puxa o
   pino ate quase a alimentacao do display, menos ~1,5 V do LED. Nada ligado fica perto de zero. */
uint16_t tensaoSolta(uint8_t pino) {
  const uint8_t b = 1 << (pino - A0);
  noInterrupts();
  PORTC &= ~b; DDRC |= b;
  delayMicroseconds(2);
  DDRC &= ~b;
  interrupts();
  delayMicroseconds(300);
  analogRead(pino);
  uint16_t soma = 0;
  for (uint8_t i = 0; i < 4; i++) soma += analogRead(pino);
  return (uint32_t)soma * 5000 / 4092;
}

// Com 3,3 V as barrinhas deixam ~1,8 V nos pinos; com 5 V, ~3,5 V. So se mede com as barrinhas desligadas.
bool displayEm5V() {
  if (cfg.resistores) return false;               // com resistores, 5 V e o certo
  if (saidas) return em5V;                        // acesas, os pinos sao da interrupcao: a medida sairia errada
  uint8_t altos = 0;
  for (uint8_t p = A0; p <= A4; p++) if (tensaoSolta(p) > 2600) altos++;
  return altos >= 2;
}

void tentaLigar() {
  if (!quer || saidas || pinoTeste || prova) return;
  em5V = displayEm5V();
  if (em5V) return;
  saidas = true;
  configuraPinos();
}

void desliga() { saidas = false; configuraPinos(); }

/* Tensao da propria USB (mV), medida contra a referencia interna de 1,1 V. O valor absoluto varia ate 10% de um chip
   para outro; o que interessa e quanto ela CAI. */
uint16_t tensaoUsb() {
#ifdef __AVR__
  ADMUX = _BV(REFS0) | 0x0E;
  delayMicroseconds(1000);
  uint16_t l = 0;
  for (uint8_t i = 0; i < 2; i++) { ADCSRA |= _BV(ADSC); while (ADCSRA & _BV(ADSC)) {} l = ADC; }
  return l ? 1125300UL / l : 0;
#else
  return usbVirtual;
#endif
}
uint16_t usbMv = 0, usbMinMv = 65535;

// ---------------------------------------------------------------- imagem
const uint8_t DIGITO[10] PROGMEM = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};
const uint8_t SECO = 0, SUAVE = 1;                // 2 = rastro
uint16_t alvo = 0;                 // barrinhas que devem estar acesas
uint16_t nivel[SEGMENTOS];         // brilho atual 0..63, em ponto fixo 8.8
uint8_t transicao = SUAVE;

uint16_t mascaraNumero(uint8_t n) {
  uint16_t m = (uint16_t)pgm_read_byte(&DIGITO[n % 10]) << 7;
  if (n >= 10) m |= pgm_read_byte(&DIGITO[n / 10 % 10]);
  if (n >= 100) m |= 1 << SEG_UM;
  return m;
}

bool sobreposta(uint16_t& m, uint8_t& t);         // turbo e musica aparecem por cima (mais abaixo)

void desenha() {
  if (pedido != ativo) return;     // a interrupcao ainda nao pegou o quadro anterior
  uint8_t duty[PINO_MAX + 1] = {0};
  uint16_t total = 0;              // LEDs acesos ao mesmo tempo, em media (x127)
  uint16_t imagem = alvo;
  uint8_t ritmo = transicao;
  sobreposta(imagem, ritmo);
  for (uint8_t s = 0; s < SEGMENTOS; s++) {
    const uint16_t meta = (imagem >> s & 1) ? (uint16_t)cfg.brilho << 8 : 0;
    if (ritmo == SECO) nivel[s] = meta;
    else {
      const uint8_t desloca = (meta > nivel[s]) ? 1 : (ritmo == SUAVE ? 2 : 3);
      const uint16_t dif = meta > nivel[s] ? meta - nivel[s] : nivel[s] - meta;
      uint16_t passo = dif >> desloca;
      if (passo < 64) passo = min(dif, (uint16_t)64);
      if (meta > nivel[s]) nivel[s] += passo; else nivel[s] -= passo;
    }
    const uint16_t n = nivel[s] >> 6;             // 0..252
    uint8_t g = n * n / 500;                      // curva para o olho humano: 0..127
    if (n && !g) g = 1;
    const uint8_t p = cfg.pino[s];
    if (saidas && p != SEM_PINO && g > duty[p]) {
      total += (g - duty[p]) * (s == SEG_UM ? 2 : 1);
      duty[p] = g;
    }
  }
  /* O resistor unico da placa faz poucas barrinhas brilharem mais que muitas: compensa. Sem resistores por
     barrinha o efeito e enorme, entao a referencia sao 10 LEDs acesos (um "45"), e nao os 16. */
  const uint16_t serie = cfg.resistores ? 355 : 25, comum = 39;        // 330 + pino | so o pino
  const uint16_t num = serie + (uint32_t)comum * total / CHEIO;
  const uint16_t den = serie + comum * (cfg.resistores ? 16 : 10);
  // na calibracao: uma barrinha so, com metade da corrente se nao houver resistores
  if (pinoTeste) duty[pinoTeste] = cfg.resistores ? CHEIO : CHEIO / 2;

  const uint8_t prox = ativo ^ 1;
  Portas novo[BITS];
  memset(novo, 0, sizeof(novo));
  for (uint8_t p = PINO_MIN; p <= PINO_MAX; p++) {
    if (!duty[p]) continue;
    uint16_t d = duty[p];
    if (!pinoTeste) d = constrain((uint32_t)d * num / den, 1, CHEIO);
    for (uint8_t b = 0; b < BITS; b++) if (d >> b & 1) marca(novo[b], p);
  }
  for (uint8_t b = 0; b < BITS; b++) {
    if (cfg.anodoComum) { novo[b].b = ~novo[b].b; novo[b].c = ~novo[b].c; novo[b].d = ~novo[b].d; }
    planos[prox][b].b = novo[b].b & usados.b;
    planos[prox][b].c = novo[b].c & usados.c;
    planos[prox][b].d = novo[b].d & usados.d;
  }
  asm volatile("" ::: "memory");   // o quadro inteiro escrito antes de a interrupcao poder pega-lo
  pedido = prox;
}

// ---------------------------------------------------------------- animacoes
Modo modo = ANIMACAO;
uint8_t anim = ANIM_HELLO, quadro = 0, vezes = 1;
bool partida = true;               // ligou agora e o PC ainda nao falou nada: "Hello" e a barra de carregando
bool adeus = false;                // o PC avisou que vai desligar: nada de show de ocioso
uint32_t fimQuadro = 0, ultimoComando = 0;
const uint8_t VU[5] PROGMEM = {0x08, 0x1C, 0x5C, 0x7E, 0x7F};   // barras enchendo um algarismo
uint32_t somEm = 0;                // quando chegou a ultima altura das barras (0 = nenhuma ainda)

// texto do letreiro: o livre (comando "=") ou um nome do sistema; um byte por algarismo
const uint8_t LETRAS_MAX = 48;
uint8_t texto[LETRAS_MAX], letras = 0, letra = 0;
uint16_t letraMs = 300;
bool noNome = false;               // passando um nome do sistema no meio da animacao
bool carregaNome(uint8_t n);
void mostraLetra();

void mostraQuadro() {
  Animacao a;
  memcpy_P(&a, &ANIMACOES[anim], sizeof(a));
  Quadro q;
  memcpy_P(&q, &a.quadros[quadro], sizeof(q));
  if (q.mascara & NOME_MARCA) {     // aqui entra um nome do sistema: o ms do quadro e o de cada passo do letreiro
    noNome = carregaNome(q.mascara & 1);
    if (noNome) { letraMs = q.ms; mostraLetra(); return; }
    q.mascara = 0; q.ms = 0;        // o PC ainda nao mandou este nome: pula o quadro
  }
  alvo = q.mascara;
  transicao = a.transicao;
  fimQuadro = millis() + q.ms;
}

void comecaAnimacao(uint8_t n, uint8_t v) {
  anim = n; vezes = v; quadro = 0; noNome = false;
  mostraQuadro();
}

// Passa ao proximo quadro na hora certa. Devolve true quando a ultima repeticao terminou.
bool passoAnimacao(uint32_t t) {
  if ((int32_t)(t - fimQuadro) < 0) return false;
  if (noNome) {
    if (++letra < letras - 1) { mostraLetra(); return false; }
    noNome = false;
  }
  if (++quadro >= pgm_read_byte(&ANIMACOES[anim].total)) {
    quadro = 0;
    if (vezes && --vezes == 0) return true;
  }
  mostraQuadro();
  return false;
}

// ---- show de ocioso: todas as animacoes em ordem sorteada, com a temperatura a cada quatro
uint32_t jaPassou = 0;             // um bit por item de OCIOSO
uint8_t itemShow = 255, contaShow = 0, faseTemp = 0;      // faseTemp: 1 = termometro, 2 = numero
uint8_t tempPc = 0;
uint32_t tempEm = 0;
bool temTemp = false;

static_assert(TOTAL_OCIOSO >= 2 && TOTAL_OCIOSO <= 32, "o show precisa de 2 a 32 itens (um bit de jaPassou cada)");
uint8_t tamanhoNome(uint8_t n);
// false se a animacao mostra um nome do sistema que o PC ainda nao mandou (o show a pula)
bool animacaoPronta(uint8_t a) {
  Animacao an;
  memcpy_P(&an, &ANIMACOES[a], sizeof(an));
  for (uint8_t i = 0; i < an.total; i++) {
    const uint16_t m = pgm_read_word(&an.quadros[i].mascara);
    if (m & NOME_MARCA && !tamanhoNome(m & 1)) return false;
  }
  return true;
}
void proximoDoShow() {
  faseTemp = 0;
  if (temTemp && ++contaShow >= 4) {
    contaShow = 0; faseTemp = 1;
    comecaAnimacao(ANIM_GRAUS, 1);
    return;
  }
  const uint32_t TODOS = 0xFFFFFFFFUL >> (32 - TOTAL_OCIOSO);
  uint8_t novo;
  for (;;) {
    if (jaPassou == TODOS) jaPassou = 0;
    novo = random(TOTAL_OCIOSO);
    if (jaPassou >> novo & 1 || novo == itemShow) continue;
    jaPassou |= 1UL << novo;
    if (animacaoPronta(pgm_read_byte(&OCIOSO[novo].anim))) break;
  }
  itemShow = novo;
  comecaAnimacao(pgm_read_byte(&OCIOSO[novo].anim), pgm_read_byte(&OCIOSO[novo].vezes));
}

void entraShow() { modo = SHOW; proximoDoShow(); }

// ---- numeros vivos (progresso e temperatura): uma animacao de abertura, o numero, e de novo
uint8_t numAlvo = 0, numAtual = 0, numAnim = 0, numVezes = 1;
bool numAbertura = false, numPisca = false;
uint32_t proximaAbertura = 0, ultimoPasso = 0;

void mostraNumero(Modo m, uint8_t valor, uint8_t a, uint8_t v, bool pisca) {
  numAlvo = valor;
  if (modo == m && numAnim == a && numPisca == pisca) return;      // so mudou o valor
  if (modo != m) numAtual = 0;                                     // sobe contando desde o zero
  modo = m; numAnim = a; numVezes = v; numPisca = pisca; numAbertura = true;
  comecaAnimacao(a, v);
}

void avancaNumero(uint32_t t) {
  if (numAbertura) {
    if (!passoAnimacao(t)) return;
    numAbertura = false;
    proximaAbertura = t + (numPisca ? 3000 : modo == PROGRESSO ? 5000 : 15000);
  }
  if (numAtual != numAlvo) {
    const uint8_t falta = numAtual < numAlvo ? numAlvo - numAtual : numAtual - numAlvo;
    if (t - ultimoPasso >= (falta > 10 ? 12u : 40u)) { ultimoPasso = t; numAtual += numAtual < numAlvo ? 1 : -1; }
  } else if (!(modo == PROGRESSO && numAlvo == 100) && (int32_t)(t - proximaAbertura) >= 0) {
    numAbertura = true;
    comecaAnimacao(numAnim, numVezes);
    return;
  }
  transicao = SUAVE;
  const bool pisca = numPisca || (modo == PROGRESSO && numAtual == 100);
  alvo = pisca && t % 600 > 450 ? 0 : mascaraNumero(numAtual);
}

// ---- letreiro livre: o texto vem pronto do PC, um byte por algarismo

void mostraLetra() {
  alvo = texto[letra] | (uint16_t)texto[letra + 1] << 7;
  transicao = SUAVE;
  fimQuadro = millis() + letraMs;
}

// ---- nomes do sistema (do os-release do PC), guardados na EEPROM: o show os mostra mesmo antes de o PC falar
const uint16_t END_NOMES = 64;                    // depois da Config
static_assert(sizeof(Config) <= END_NOMES, "a Config invadiria os nomes");
static_assert(NOME_MAX <= LETRAS_MAX, "um nome precisa caber no texto do letreiro");
static_assert(END_NOMES + 2 * (NOME_MAX + 1) <= E2END + 1, "os nomes nao cabem na EEPROM");
uint16_t endNome(uint8_t n) { return END_NOMES + n * (NOME_MAX + 1); }      // tamanho, depois os algarismos

uint8_t tamanhoNome(uint8_t n) {                  // 0 = nenhum (a EEPROM apagada tem 0xFF)
  const uint8_t t = EEPROM.read(endNome(n));
  return t >= 3 && t <= NOME_MAX ? t : 0;
}

bool carregaNome(uint8_t n) {
  const uint8_t t = tamanhoNome(n);
  if (!t) return false;
  for (uint8_t i = 0; i < t; i++) {
    const uint8_t v = EEPROM.read(endNome(n) + 1 + i);
    if (v > 0x7F) return false;
    texto[i] = v;
  }
  letras = t; letra = 0;
  return true;
}

void avancaLetreiro(uint32_t t) {
  if ((int32_t)(t - fimQuadro) < 0) return;
  if (++letra >= letras - 1) {
    letra = 0;
    if (vezes && --vezes == 0) { entraShow(); return; }
  }
  mostraLetra();
}

void avanca(uint32_t t) {
  if (pinoTeste || prova || modo == FIXO) return;
  if (modo == PROGRESSO || modo == TEMPERATURA) { avancaNumero(t); return; }
  if (modo == LETREIRO) { avancaLetreiro(t); return; }
  if (faseTemp == 2 && modo == SHOW) {
    if ((int32_t)(t - fimQuadro) >= 0) proximoDoShow();
    return;
  }
  if (modo == SOM && somEm) {
    if ((int32_t)(t - somEm) < 1000) return;                       // as barras vem do PC (somEm pode estar 1 ms a frente)
    somEm = 0;
  }
  if (!passoAnimacao(t)) return;
  if (adeus) { modo = FIXO; alvo = 0; }
  else if (partida) comecaAnimacao(ANIM_PINGUE, 0);
  else if (modo == SHOW && faseTemp == 1) {
    faseTemp = 2; alvo = mascaraNumero(tempPc); fimQuadro = t + 3000;
  } else entraShow();
}

// ---------------------------------------------------------------- speaker
/* O speaker de PC e uma bobina de ~16 ohms: ligado direto em um pino, 5 V dariam correntes muito acima do
   limite de 40 mA. Sem resistor, limitamos por software: em vez de 5 V continuos, o meio-ciclo alto de cada
   nota e feito de pulsos de ~62 kHz com no maximo 22% ligados (media de ~27 mA), alisados pela bobina.
   Ponte: com o fio preto em D10 (em vez do GND), D9 e D10 se alternam empurrando e puxando a bobina. O som
   dobra de amplitude com a mesma corrente por pino: 35% sobre 16 + 2x25 ohms da media de ~27 mA. */
const uint8_t DUTY_MAX = 22, DUTY_PONTE = 35;     // %: nao aumente sem um transistor
bool emPonte = false;
uint8_t volume = VOLUME_INICIAL;   // 0 a 100% de DUTY_MAX
const uint8_t SEM_MUSICA = 255, BIPES = 254;      // BIPES: os codigos de diagnostico, gerados na hora
uint8_t longos = 0, curtos = 0;
// meio periodo, em ciclos de 16 MHz, das notas da oitava 3 (MIDI 48 a 59)
const uint16_t MEIO_PERIODO[12] PROGMEM = {61156, 57724, 54484, 51426, 48540, 45815, 43244, 40817, 38526, 36364, 34323, 32396};
volatile uint8_t ciclosMeio = 1, ciclosFaltam = 1;
volatile uint16_t dutyAtual = 0;
volatile bool meioAlto = false;
uint8_t musica = SEM_MUSICA, nota = 0;
uint8_t tomAtual = 0;
uint16_t topo = 255, durNota = 0;
uint32_t inicioNota = 0;

/* Sintese, para o modem: duas vozes de onda quadrada somadas a cada pulso (62,5 kHz). Cada voz e um tom (fase que
   avanca incA/incB por pulso: 1 Hz = 65536 / 62500) ou chiado (um gerador pseudoaleatorio que sorteia um bit a cada
   ruidoPasso pulsos: quanto menor o passo, mais agudo o chiado). Na soma, as duas em cima dao o pulso inteiro, uma so
   da meio (na ponte, nada), e as duas embaixo dao zero (na ponte, o pulso inteiro ao contrario). Nunca passa da
   corrente de uma nota comum. */
volatile bool sintese = false;
volatile uint16_t incA = 0, incB = 0, faseA = 0, dutyMeio = 0;
volatile uint8_t ruidoPasso = 0;

ISR(TIMER1_OVF_vect) {
  if (sintese) {
    static uint16_t faseB = 0, sorteio = 0xACE1;
    static uint8_t ruidoConta = 1;
    uint8_t a;
    if (ruidoPasso) {
      if (!--ruidoConta) {
        ruidoConta = ruidoPasso;
        sorteio = (sorteio >> 1) ^ (-(sorteio & 1) & 0xB400u);   // LFSR de 16 bits: so repete depois de 65535 bits
      }
      a = sorteio & 1;
    } else {
      faseA += incA;
      a = faseA >> 15;
    }
    uint8_t s = a;
    if (incB) { faseB += incB; s += faseB >> 15; } else s += a;
    if (emPonte) { OCR1A = s == 2 ? dutyAtual : 0; OCR1B = s == 0 ? dutyAtual : 0; }
    else OCR1A = s == 2 ? dutyAtual : s ? dutyMeio : 0;
    return;
  }
  if (--ciclosFaltam) return;
  ciclosFaltam = ciclosMeio;
  meioAlto = !meioAlto;
  OCR1A = meioAlto ? dutyAtual : 0;
  if (emPonte) OCR1B = meioAlto ? 0 : dutyAtual;
}

/* Fio preto em D10? Com D9 em 0 V, a bobina puxa o pull-up de D10 para zero. So se mede em silencio, com a bobina ja
   sem corrente: por isso uma vez no comeco de cada musica, e nao a cada nota. */
bool temPonte() {
  if (tomAtual) return emPonte;
  DDRB &= ~_BV(PB2); PORTB |= _BV(PB2);
  delayMicroseconds(60);
  emPonte = !(PINB & _BV(PB2));
  PORTB &= ~_BV(PB2); DDRB |= _BV(PB2);
  return emPonte;
}

/* D9 e D10 ficam os dois em 0 V, e nunca soltos: a corrente que ainda corre na bobina se apaga girando entre eles.
   Soltar o D10 nessa hora empurraria essa corrente para dentro do chip, pela protecao do pino, a cada nota. */
void silencio() {
  TIMSK1 = 0; TCCR1A = 0; TCCR1B = 0;
  sintese = false;
  PORTB &= ~_BV(PB1); PORTB &= ~_BV(PB2);
  DDRB |= _BV(PB1); DDRB |= _BV(PB2);
  tomAtual = 0;
}

void ligaTimer1(uint8_t tom);

void tocaTom(uint8_t tom) {
  silencio();
  if (!tom) return;
  const uint16_t meio = pgm_read_word(&MEIO_PERIODO[(tom - 48) % 12]) >> ((tom - 48) / 12);
  const uint8_t n = (meio + 128) / 256;      // numero inteiro de pulsos: afinacao exata, sem chiado
  topo = meio / n - 1;
  ciclosMeio = ciclosFaltam = n;
  meioAlto = false;
  ligaTimer1(tom);
}

// A largura dos pulsos para o topo e o volume de agora
void calculaDuty() {
  dutyAtual = (uint32_t)topo * (emPonte ? DUTY_PONTE : DUTY_MAX) * volume / 10000;
  dutyMeio = dutyAtual / 2;
}

// Comum as notas e a sintese: o topo ja esta escolhido
void ligaTimer1(uint8_t tom) {
  calculaDuty();
  /* PWM rapido, com o topo em ICR1. Primeiro o modo, com o relogio parado; so depois o ICR1. Fora deste modo, o ICR1 e o
     registrador de captura do pino D8, que aqui e uma barrinha: se ela apagasse entre o ICR1 e o modo, o chip trocava o topo
     por zero, e a interrupcao disparava sem parar ate um reset. Acontecia em 1 a cada 2 mil notas. */
  TCCR1A = _BV(WGM11); TCCR1B = _BV(WGM13) | _BV(WGM12);
  TCNT1 = 0; ICR1 = topo; OCR1A = 0; OCR1B = 0;
  TIFR1 = _BV(TOV1); TIMSK1 = _BV(TOIE1);
  TCCR1A = _BV(COM1A1) | (emPonte ? _BV(COM1B1) : 0) | _BV(WGM11);
  TCCR1B = _BV(WGM13) | _BV(WGM12) | _BV(CS10);
  tomAtual = tom;
}

// ---------------------------------------------------------------- o modem discado (efeito, tocado como a ultima musica)
/* Imita a conexao de um modem de 56k dos anos 90 (como os US Robotics Sportster), encurtada para ~9 s: tom de linha,
   discagem, chamando, o apito de 2100 Hz de quem atende, o "bidibidi" do V.8, os "bongs" da sondagem da linha e o chiado
   do treino. Os tons sao os de verdade: 350+440 Hz de linha, DTMF, 440+480 Hz chamando, 2100 Hz e o FSK do V.21. */
const uint8_t MODEM = TOTAL_MUSICAS;
enum : uint8_t { T_PAUSA, T_TOM, T_RUIDO, T_FSK, T_ATENDE };
struct Trecho { uint16_t ms, a, b; uint8_t tipo; } __attribute__((packed));
#define DTMF(baixo, alto) {75, baixo, alto, T_TOM}, {55, 0, 0, T_PAUSA}
const Trecho MODEM_SOM[] PROGMEM = {
  {700, 350, 440, T_TOM},                         // tom de linha
  DTMF(770, 1336), DTMF(770, 1336), DTMF(770, 1336), DTMF(697, 1336),   // 5 5 5 2
  DTMF(697, 1477), DTMF(770, 1477), DTMF(852, 1336),                    // 3 6 8
  {300, 0, 0, T_PAUSA},
  {1000, 440, 480, T_TOM},                        // chamando
  {350, 0, 0, T_PAUSA},
  {1300, 2100, 0, T_ATENDE},                      // atendeu: 2100 Hz, com a fase virando a cada 450 ms
  {80, 0, 0, T_PAUSA},
  {650, 980, 1650, T_FSK},                        // V.8: os dois lados falando ao mesmo tempo, 300 bits/s
  {150, 0, 0, T_PAUSA},
  {220, 1200, 2400, T_TOM},                       // "bong" da sondagem da linha
  {60, 0, 0, T_PAUSA},
  {220, 1000, 1800, T_TOM},                       // e o outro
  {300, 3, 0, T_RUIDO},                           // "pshh"
  {350, 980, 1650, T_FSK},
  {1200, 5, 0, T_RUIDO},                          // o treino: "kshhhh"...
  {1000, 9, 0, T_RUIDO},                          // ...que muda de timbre, e conectou
};
#undef DTMF
const uint8_t MODEM_TRECHOS = sizeof(MODEM_SOM) / sizeof(Trecho);
uint8_t trechoTipo = T_PAUSA, trechoPasso = 0;
uint16_t trechoA = 0, trechoB = 0;

uint16_t passoDe(uint16_t hz) { return (uint32_t)hz * 65536UL / 62500UL; }

// Muda o que a sintese toca; se ja estava tocando, emenda sem parar o timer (sem estalo entre os trechos)
void sintetiza(uint16_t a, uint16_t b, uint8_t passo) {
  if (!a && !passo) { silencio(); return; }
  const uint16_t ia = passo ? 0 : passoDe(a), ib = passoDe(b);
  if (sintese) {
    noInterrupts(); incA = ia; incB = ib; ruidoPasso = passo; interrupts();
    return;
  }
  silencio();
  topo = 255;                                     // 62,5 kHz, os mesmos pulsos das notas
  incA = ia; incB = ib; ruidoPasso = passo; faseA = 0;
  sintese = true;
  ligaTimer1(1);
}

void comecaTrecho() {
  if (nota >= MODEM_TRECHOS) { silencio(); musica = SEM_MUSICA; return; }
  Trecho x;
  memcpy_P(&x, &MODEM_SOM[nota], sizeof(x));
  inicioNota = millis(); durNota = x.ms;
  trechoTipo = x.tipo; trechoA = x.a; trechoB = x.b; trechoPasso = 0;
  if (x.tipo == T_PAUSA) silencio();
  else if (x.tipo == T_RUIDO) sintetiza(0, x.b, x.a);
  else sintetiza(x.a, x.b, 0);
}

// Durante o trecho: o FSK sorteia um bit a cada 3 ms em cada lado; o apito de quem atende vira a fase a cada 450 ms
void modemTique(uint16_t t) {
  static uint8_t sorte = 0x5A;
  if (trechoTipo == T_FSK && t / 3 != trechoPasso) {
    trechoPasso = t / 3;
    sorte ^= sorte << 3; sorte ^= sorte >> 5; sorte ^= sorte << 1;
    sintetiza(trechoA + (sorte & 1 ? 200 : 0), trechoB + (sorte & 2 ? 200 : 0), 0);
  } else if (trechoTipo == T_ATENDE && t / 450 != trechoPasso) {
    trechoPasso = t / 450;
    noInterrupts(); faseA ^= 0x8000; interrupts();
  }
}

void comecaNota() {
  if (musica == MODEM) { comecaTrecho(); return; }
  if (musica == BIPES) {                                      // nota par = som, impar = pausa
    if (nota >= 2 * (longos + curtos)) { silencio(); musica = SEM_MUSICA; return; }
    const bool longo = nota / 2 < longos, pausa = nota & 1;
    inicioNota = millis(); durNota = longo ? (pausa ? 350 : 800) : (pausa ? 190 : 170);
    tocaTom(pausa ? 0 : longo ? 86 : 96);
    return;
  }
  Musica m;
  memcpy_P(&m, &MUSICAS[musica], sizeof(m));
  if (nota >= m.total) { silencio(); musica = SEM_MUSICA; return; }
  Nota n;
  memcpy_P(&n, &m.notas[nota], sizeof(n));
  inicioNota = millis(); durNota = n.ms;
  tocaTom(n.tom);
}

void tocaMusica(uint8_t n) {
  silencio();
  musica = n; nota = 0;
  if (n == SEM_MUSICA) return;
  delayMicroseconds(300);                                     // a bobina perde a corrente antes da medida
  temPonte();
  comecaNota();
}

void avancaMusica() {
  if (musica == SEM_MUSICA) return;
  const uint16_t t = millis() - inicioNota;
  if (t >= durNota) { nota++; comecaNota(); return; }
  if (musica == MODEM) { modemTique(t); return; }          // sem respiro: os trechos emendam
  if (!tomAtual) return;
  if (t > durNota - durNota / 8) silencio();                  // respiro entre as notas
}

// Bobina ligada entre D9 e GND puxa o pull-up para zero.
uint8_t temSpeaker() {
  if (tomAtual) return 2;          // tocando: nao da para medir agora
  if (temPonte()) return 1;
  DDRB &= ~_BV(PB1); PORTB |= _BV(PB1);
  delayMicroseconds(60);
  const bool sim = !(PINB & _BV(PB1));
  PORTB &= ~_BV(PB1); DDRB |= _BV(PB1);
  return sim;
}

// ---------------------------------------------------------------- botao turbo
/* A chave do gabinete fecha A5 com o GND quando o turbo esta acionado. Com o pull-up interno, 0 = ligado.
   A5 nunca e saida, entao nenhum erro aqui pode por a placa em curto. */
const uint16_t TURBO_MS = 3200, TURBO_CONTA_MS = 900;
bool turbo = false, turboNaTela = false;
uint32_t inicioTurbo = 0;

void aconteceuTurbo(bool ligado) {
  turbo = ligado;
  turboNaTela = true;
  inicioTurbo = millis();
  // cada posicao da chave tem a sua lista, e avanca uma musica por toque
  static uint8_t vezLigado = 0, vezDesligado = 0;
  uint8_t& vez = ligado ? vezLigado : vezDesligado;
  const uint8_t total = ligado ? sizeof(TURBO_LIGADO_MUSICAS) : sizeof(TURBO_DESLIGADO_MUSICAS);
  tocaMusica(pgm_read_byte(&(ligado ? TURBO_LIGADO_MUSICAS : TURBO_DESLIGADO_MUSICAS)[vez]));
  if (++vez >= total) vez = 0;
}

// Uma leitura por ms. So muda depois de 30 leituras concordando no saldo: ignora repique e ruido do fio.
void leTurbo(uint32_t t) {
  static uint32_t ultima = 0;
  static uint8_t saldo = 15;
  static bool primeira = true;
  if (t == ultima) return;
  ultima = t;
  if (digitalRead(PINO_TURBO) == LOW) { if (saldo < 30) saldo++; } else if (saldo) saldo--;
  if (saldo != 0 && saldo != 30) return;
  const bool l = saldo == 30;
  if (primeira) { primeira = false; turbo = l; return; }      // ao ligar o Arduino, nao toca nada
  static bool botao = false, sei = false;
  if (!sei) { sei = true; botao = turbo; }
  if (l != botao) { botao = l; aconteceuTurbo(l); }
}

// O que aparece por cima da imagem normal: numero do turbo e, durante a musica, barras dancando.
bool sobreposta(uint16_t& m, uint8_t& r) {
  if (pinoTeste || prova) return false;
  if (turboNaTela) {
    const uint32_t t = millis() - inicioTurbo;
    if (t < TURBO_MS) {
      const int16_t para = turbo ? TURBO_LIGADO_NUMERO : TURBO_DESLIGADO_NUMERO;
      const int16_t de = turbo ? TURBO_DESLIGADO_NUMERO : TURBO_LIGADO_NUMERO;
      r = SECO;
      if (t < TURBO_CONTA_MS) m = mascaraNumero(de + (int32_t)(para - de) * (int32_t)t / TURBO_CONTA_MS);
      else m = t < TURBO_CONTA_MS + 900 && (t - TURBO_CONTA_MS) % 300 > 200 ? 0 : mascaraNumero(para);
      return true;
    }
    turboNaTela = false;
  }
  if (musica < BIPES && (modo == SHOW || modo == SOM || (modo == TEMPERATURA && !numPisca))) {     // no alerta, o fogo continua
    r = SUAVE;
    // no modem o "tom" e sempre o mesmo: as barras andam com o tempo
    const uint8_t v = musica == MODEM ? nota * 7 + (uint8_t)(millis() >> 7) : tomAtual;
    const uint8_t a = tomAtual ? v % 5 : 0, b = tomAtual ? (v * 3 + nota) % 5 : 0;
    m = pgm_read_byte(&VU[a]) | (uint16_t)pgm_read_byte(&VU[b]) << 7;
    return true;
  }
  return false;
}

// ---------------------------------------------------------------- ponta de prova (A0)
/* Para achar as barrinhas na placa. Antes de puxar corrente, mede: se o pino tocado for a propria alimentacao,
   nao aciona, porque seria um curto. Mede de novo a cada 2 ms: se a ponta escorregar de uma barrinha para a
   alimentacao, o curto dura no maximo ~1 ms (com 15 ms, eram 130 mA por tempo demais para um pino de 40). */
enum : uint8_t { PROVA_NADA, PROVA_BARRINHA, PROVA_ENERGIA };
uint8_t provaToca = PROVA_NADA;
uint16_t provaMv = 0;

void avancaProva(uint32_t t) {
  static uint32_t ultima = 0;
  if (!prova || t - ultima < 2) return;
  ultima = t;
  provaMv = tensaoSolta(A0);
  provaToca = provaMv < 1000 ? PROVA_NADA : provaMv > (cfg.resistores ? 4200 : 2600) ? PROVA_ENERGIA : PROVA_BARRINHA;
  if (provaToca == PROVA_BARRINHA) DDRC |= _BV(PC0);          // 0 V: a barrinha acende
}

// ---------------------------------------------------------------- configuracao
uint8_t somaConfig(const Config& c) {
  const uint8_t* p = (const uint8_t*)&c;
  uint8_t s = 0xA5;
  for (uint8_t i = 0; i < offsetof(Config, soma); i++) s = (s << 1 | s >> 7) ^ p[i];
  return s;
}

void configPadrao() {
  cfg.magico = MAGICO;
  cfg.anodoComum = 1;
  cfg.resistores = 0;              // a opcao que protege mais
  cfg.calibrado = 0;
  cfg.brilho = 63;
  for (uint8_t s = 0; s < SEGMENTOS; s++) cfg.pino[s] = pgm_read_byte(&PINOS_PADRAO[s]);
}

void carregaConfig() {
  EEPROM.get(0, cfg);
  bool ok = cfg.magico == MAGICO && cfg.soma == somaConfig(cfg) && cfg.brilho >= 1 && cfg.brilho <= 63
            && (cfg.anodoComum || cfg.resistores);
  for (uint8_t s = 0; ok && s < SEGMENTOS; s++)
    ok = cfg.pino[s] == SEM_PINO || pinoDeSegmento(cfg.pino[s]);
  if (!ok) configPadrao();
  quer = cfg.calibrado;
}

// ---------------------------------------------------------------- serial
char linha[2 * LETRAS_MAX + 16];
uint8_t tam = 0;
bool estourou = false;

// Le um inteiro decimal em [minimo, maximo]; avanca p.
bool leInt(char*& p, long minimo, long maximo, long& v) {
  char* fim;
  v = strtol(p, &fim, 10);
  if (fim == p || (*fim && *fim != ' ') || v < minimo || v > maximo) return false;
  p = fim;
  return true;
}

// Sobrou algo depois dos argumentos? ("B 5 9" e "N 5 lixo" sao erros, e nao "B 5" e "N 5")
bool sobra(const char* p) { while (*p == ' ') p++; return *p; }

// Algarismos do letreiro em hexa (dois digitos cada, bits a..g) ate o fim da linha; n = quantos (0 = nenhum)
bool leAlgarismos(char*& p, uint8_t* destino, uint8_t maximo, uint8_t& n) {
  n = 0;
  while (*p == ' ') p++;
  for (; *p; p += 2) {
    uint8_t v = 0;
    for (uint8_t i = 0; i < 2; i++) {
      const char c = p[i];                                  // no fim de um numero impar de digitos, p[1] e o zero final
      if (c >= '0' && c <= '9') v = v << 4 | (c - '0');
      else if (c >= 'A' && c <= 'F') v = v << 4 | (c - 'A' + 10);
      else return false;
    }
    if (v > 0x7F || n >= maximo) return false;
    destino[n++] = v;
  }
  return true;
}

void ok() { Serial.println(F("OK")); }
void erro() { Serial.println(F("ERR argumento")); }
void erro5V() { Serial.println(F("ERR display no 5V: passe o fio vermelho para o 3.3V")); }

void saiDoTeste() {
  adeus = false;                   // um pedido novo acorda o display
  if (!pinoTeste && !prova) return;
  if (prova) DDRC &= ~_BV(PC0);
  pinoTeste = 0; prova = false; provaToca = PROVA_NADA;
  configuraPinos();
  tentaLigar();
}

// Le os pinos de verdade (registradores PINx) por ~60 ms: serve para testes e diagnostico.
void medePinos() {
  const uint16_t AMOSTRAS = 2000;
  uint16_t baixo[PINO_MAX + 1] = {0};
  for (uint16_t i = 0; i < AMOSTRAS; i++) {
    const uint8_t d = PIND, b = PINB, c = PINC;
    for (uint8_t p = PINO_MIN; p <= PINO_MAX; p++) {
      const bool alto = p < 8 ? d >> p & 1 : p < 14 ? b >> (p - 8) & 1 : c >> (p - 14) & 1;
      if (!alto) baixo[p]++;
    }
  }
  Serial.print(F("OK"));
  for (uint8_t p = PINO_MIN; p <= PINO_MAX; p++) {
    Serial.print(' ');
    const bool saida = p < 8 ? DDRD >> p & 1 : p < 14 ? DDRB >> (p - 8) & 1 : DDRC >> (p - 14) & 1;
    if (saida) Serial.print((uint16_t)((uint32_t)baixo[p] * 100 / AMOSTRAS)); else Serial.print('-');
  }
  Serial.println();
}

/* Confere cada fio de barrinha sem precisar olhar para o display. Para cada pino, tres leituras:
     solto     descarregado e solto: uma barrinha (anodo comum) o puxa para cima; sem fio, fica em zero
     puxado    com o pull-up interno: em zero, o fio esta no GND
     acionado  em 0 V, com a barrinha acesa por um instante: perto de zero se ha resistor
   A0 a A4 respondem em mV; os digitais, so 0 ou 1. No fim, os grupos de pinos unidos entre si. */
void confereFios() {
  desliga();                       // antes de medir: aceso, A0-A4 sao da interrupcao do brilho e leriam 5 V
  if (displayEm5V()) { em5V = true; return erro5V(); }
  Serial.print(F("OK"));
  for (uint8_t p = PINO_MIN; p <= A4; p++) {
    if (!pinoDeSegmento(p)) continue;
    const bool analogico = p >= A0;
    uint16_t v[3];
    digitalWrite(p, LOW); pinMode(p, OUTPUT); delayMicroseconds(5); pinMode(p, INPUT); delayMicroseconds(300);
    v[0] = analogico ? tensaoSolta(p) : digitalRead(p);
    pinMode(p, INPUT_PULLUP); delayMicroseconds(100);
    v[1] = analogico ? (uint32_t)analogRead(p) * 5000 / 1023 : digitalRead(p);
    digitalWrite(p, LOW); pinMode(p, OUTPUT); delayMicroseconds(5);
    v[2] = digitalRead(p);             // direto na energia: solta logo, e um curto
    if (!v[2] && analogico) v[2] = (uint32_t)analogRead(p) * 5000 / 1023;
    else if (analogico) v[2] = 5000;
    pinMode(p, INPUT);
    Serial.print(' '); Serial.print(p); Serial.print(':');
    for (uint8_t i = 0; i < 3; i++) { if (i) Serial.print('/'); Serial.print(v[i]); }
  }
  // todos com pull-up e um em 0 V: quem cair junto esta unido a ele
  uint32_t vistos = 0;
  for (uint8_t p = PINO_MIN; p <= A4; p++) if (pinoDeSegmento(p)) pinMode(p, INPUT_PULLUP);
  for (uint8_t p = PINO_MIN; p <= A4; p++) {
    if (!pinoDeSegmento(p) || vistos >> p & 1) continue;
    digitalWrite(p, LOW); pinMode(p, OUTPUT); delayMicroseconds(5);
    bool grupo = false;
    if (!digitalRead(p)) {
      delayMicroseconds(100);
      for (uint8_t q = p + 1; q <= A4; q++) {
        if (!pinoDeSegmento(q) || digitalRead(q)) continue;
        if (!grupo) { Serial.print(F(" unidos:")); Serial.print(p); grupo = true; }
        Serial.print('/'); Serial.print(q); vistos |= 1UL << q;
      }
    }
    pinMode(p, INPUT_PULLUP);
  }
  for (uint8_t p = PINO_MIN; p <= A4; p++) if (pinoDeSegmento(p)) pinMode(p, INPUT);
  Serial.println();
  configuraPinos(); tentaLigar();
}

void campo(const __FlashStringHelper* nome, long v) { Serial.print(nome); Serial.print(v); }

void executa() {
  char* p = linha + 1;
  long a, b = 0;
  switch (linha[0]) {
    case '?':
      campo(F("OK UPSON188 " VERSAO " calibrado="), cfg.calibrado); campo(F(" musicas="), MUSICAS_ID); Serial.println();
      break;
    case 'A':
      if (!leInt(p, 0, TOTAL_ANIMACOES - 1, a) || (*p && !leInt(p, 0, 255, b)) || sobra(p)) return erro();
      saiDoTeste(); modo = ANIMACAO; comecaAnimacao(a, b); ok();
      break;
    case 'I': saiDoTeste(); entraShow(); ok(); break;
    case 'F':
      if (!leInt(p, 0, TOTAL_ANIMACOES - 1, a) || sobra(p)) return erro();
      saiDoTeste(); tocaMusica(SEM_MUSICA);
      modo = ANIMACAO; comecaAnimacao(a, 1); adeus = true; ok();
      break;
    case 'Y': {
      if (!*p) { saiDoTeste(); modo = SOM; somEm = 0; comecaAnimacao(ANIM_EQUALIZADOR, 0); ok(); break; }
      long c = 0;
      if (!leInt(p, 0, 4, a) || !leInt(p, 0, 4, b) || (*p && !leInt(p, 0, 1, c)) || sobra(p)) return erro();
      if (modo == SOM && !pinoTeste && !prova) {                   // atrasada, depois de outro pedido: ignora
        alvo = pgm_read_byte(&VU[a]) | (uint16_t)pgm_read_byte(&VU[b]) << 7 | (uint16_t)c << SEG_UM;
        transicao = SUAVE; somEm = millis() | 1;
      }
      ok();
      break;
    }
    case 'P':
      b = ANIM_PINGUE;
      if (!leInt(p, 0, 100, a) || (*p && !leInt(p, 0, TOTAL_ANIMACOES - 1, b)) || sobra(p)) return erro();
      saiDoTeste(); mostraNumero(PROGRESSO, a, b, b == ANIM_PINGUE ? 3 : 1, false); ok();
      break;
    case 'K':
    case 'H':
      if (!leInt(p, 0, 199, a) || (*p && !leInt(p, 0, 1, b)) || sobra(p)) return erro();
      tempPc = a; tempEm = millis(); temTemp = true;
      if (linha[0] == 'K') { saiDoTeste(); mostraNumero(TEMPERATURA, a, b ? ANIM_QUENTE : ANIM_GRAUS, b ? 2 : 1, b); }
      ok();
      break;
    case 'N':
      if (!*p) a = -1;
      else if (!leInt(p, 0, 199, a) || sobra(p)) return erro();
      saiDoTeste(); modo = FIXO; transicao = SUAVE; alvo = a < 0 ? 0 : mascaraNumero(a); ok();
      break;
    case 'X': {
      char* fim;
      const unsigned long m = strtoul(p, &fim, 16);
      if (fim == p || *fim || m >> SEGMENTOS) return erro();
      saiDoTeste(); modo = FIXO; transicao = SUAVE; alvo = m; ok();
      break;
    }
    case 'B':
      if (!leInt(p, 1, 63, a) || sobra(p)) return erro();
      cfg.brilho = a; ok();
      break;
    case 'R':
      if (!leInt(p, 0, 1, a) || sobra(p)) return erro();
      if (cfg.resistores != a) {
        saiDoTeste(); desliga();
        cfg.resistores = a; if (!a) cfg.anodoComum = 1;
        em5V = false;
        tentaLigar();
      }
      ok();
      break;
    case 'C':
      if (!leInt(p, 0, 1, a) || sobra(p)) return erro();
      if (!a && !cfg.resistores) { Serial.println(F("ERR catodo comum so com resistores")); return; }
      cfg.anodoComum = a; configuraPinos(); ok();
      break;
    case 'D':
      if (*p) {
        if (!leInt(p, 0, 1, a) || sobra(p)) return erro();
        saiDoTeste();
        if (a) { desliga(); modo = FIXO; alvo = 0; prova = true; }
        ok();
        break;
      }
      campo(F("OK prova="), prova); campo(F(" toca="), provaToca); campo(F(" mv="), provaMv); Serial.println();
      break;
    case 'T':
      if (!*p) { saiDoTeste(); modo = FIXO; alvo = 0; ok(); break; }
      if (!leInt(p, PINO_MIN, PINO_MAX, a) || !pinoDeSegmento(a) || sobra(p)) return erro();
      if (prova) DDRC &= ~_BV(PC0);
      prova = false; pinoTeste = 0; desliga();
      if ((em5V = displayEm5V())) return erro5V();
      modo = FIXO; alvo = 0; pinoTeste = a; configuraPinos(); ok();
      break;
    case 'M':
      if (!leInt(p, 0, SEGMENTOS - 1, a) || !leInt(p, PINO_MIN, 255, b) || sobra(p)) return erro();
      if (b != SEM_PINO && !pinoDeSegmento(b)) return erro();
      cfg.pino[a] = b;
      if (!pinoTeste) configuraPinos();
      ok();
      break;
    case 'W':
      cfg.magico = MAGICO; cfg.calibrado = 1; cfg.soma = somaConfig(cfg);
      EEPROM.put(0, cfg);
      quer = true; saiDoTeste(); tentaLigar();
      if (em5V) return erro5V();
      ok();
      break;
    case 'Z':
      if ((*p && !leInt(p, 0, 1, b)) || sobra(p)) return erro();
      if (b) EEPROM.put(0, (uint16_t)0xFFFF);
      quer = false; em5V = false; saiDoTeste(); desliga(); configPadrao(); configuraPinos(); ok();
      break;
    case 'Q':
      campo(F("OK anodo="), cfg.anodoComum); campo(F(" resistores="), cfg.resistores);
      campo(F(" calibrado="), cfg.calibrado); campo(F(" brilho="), cfg.brilho);
      Serial.print(F(" pinos="));
      for (uint8_t s = 0; s < SEGMENTOS; s++) { if (s) Serial.print(','); Serial.print(cfg.pino[s]); }
      Serial.println();
      break;
    case 'G':
      campo(F("OK modo="), modo); campo(F(" anim="), anim); campo(F(" quadro="), quadro);
      campo(F(" teste="), pinoTeste); Serial.print(F(" alvo=")); Serial.println(alvo, HEX);
      break;
    case 'E': medePinos(); break;
    case 'L': saiDoTeste(); confereFios(); break;
    case 'O':
      if (!leInt(p, 0, 1, a) || sobra(p)) return erro();
      quer = a;
      if (!a) { em5V = false; desliga(); } else tentaLigar();
      if (em5V) return erro5V();
      ok();
      break;
    case 'S':
      if (!*p) tocaMusica(SEM_MUSICA);
      else if (!leInt(p, 0, MODEM, a) || sobra(p)) return erro();      // a ultima e o modem
      else tocaMusica(a);
      ok();
      break;
    case 'J':
      if (!leInt(p, 0, 9, a) || !leInt(p, 0, 15, b) || sobra(p) || !(a + b)) return erro();
      longos = a; curtos = b; tocaMusica(BIPES); ok();
      break;
    case '=': {
      uint8_t novo[LETRAS_MAX], n;
      if (!leInt(p, 60, 5000, a) || !leInt(p, 0, 255, b) || !leAlgarismos(p, novo, LETRAS_MAX, n) || n < 2) return erro();
      saiDoTeste();
      memcpy(texto, novo, n); letras = n; letra = 0; letraMs = a; vezes = b; noNome = false;
      modo = LETREIRO; mostraLetra(); ok();
      break;
    }
    case '#': {
      uint8_t novo[NOME_MAX], n;
      if (!leInt(p, 0, 1, a) || !leAlgarismos(p, novo, NOME_MAX, n) || n == 1 || n == 2) return erro();
      const uint16_t e = endNome(a);
      for (uint8_t i = 0; i < n; i++) EEPROM.update(e + 1 + i, novo[i]);     // update: so grava o que mudou
      EEPROM.update(e, n);                                                     // o tamanho por ultimo
      ok();
      break;
    }
    case '!':
      if (*p) {
        if (!leInt(p, 8, 9, a) || sobra(p)) return erro();
        ok(); Serial.flush();
#ifdef __AVR__
        if (a == 8) { TIMSK0 = 0; break; }                      // para so o relogio interno
#endif
        for (;;) delayMicroseconds(100);                      // o vigia tem de nos tirar daqui
      }
      campo(F("OK ligado="), millis() / 1000);
      Serial.print(F(" causa=")); Serial.print(causa == TRAVOU ? F("travou") : causa == RESET ? F("reset") : F("energia"));
      campo(F(" travadas="), caixa.travadas); campo(F(" onde="), travouOnde); campo(F(" comando="), travouComando);
      campo(F(" usb="), usbMv); campo(F(" usbmin="), usbMinMv);
      campo(F(" partidas="), caixa.partidas); Serial.println();
      usbMinMv = usbMv;
      break;
    case 'V':
      if (!leInt(p, 0, 100, a) || sobra(p)) return erro();
      volume = a;
      if (tomAtual) { noInterrupts(); calculaDuty(); interrupts(); }   // vale ja, no meio da nota ou do modem
      ok();
      break;
    case 'U':
      if (*p) { if (!leInt(p, 0, 1, a) || sobra(p)) return erro(); aconteceuTurbo(a); ok(); break; }
      campo(F("OK turbo="), turbo);
      campo(F(" musica="), musica == SEM_MUSICA ? -1 : musica); campo(F(" nota="), nota);
      campo(F(" speaker="), temSpeaker()); campo(F(" ponte="), temPonte());
      campo(F(" saidas="), saidas); campo(F(" em5v="), em5V); Serial.println();
      break;
    default: Serial.println(F("ERR comando"));
  }
}

void leSerial() {
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') {
      if (tam < sizeof(linha) - 1) linha[tam++] = c; else estourou = true;
      continue;
    }
    linha[tam] = 0;
    if (estourou) Serial.println(F("ERR linha longa"));
    else if (tam) {
      if (!ultimoComando) randomSeed(micros());   // o instante do primeiro comando e imprevisivel
      partida = false;
      comandoAtual = linha[0];
      executa();
      comandoAtual = 0;
      ultimoComando = millis();
    }
    tam = 0; estourou = false;
  }
}

void setup() {
  leCaixa();
  silencio();                           // speaker parado em 0 V desde o inicio
  pinMode(PINO_TURBO, INPUT_PULLUP);
  carregaConfig();
  configuraPinos();
  Serial.begin(115200);
  uint32_t semente = micros();          // ruido do conversor, para o show nao comecar sempre igual
  for (uint8_t i = 0; i < 32; i++) semente = (semente << 1 | semente >> 31) ^ analogRead(A0 + i % 6);
  randomSeed(semente);
  tentaLigar();

  noInterrupts();
  TCCR2A = _BV(WGM21);                  // CTC
  TCCR2B = _BV(CS22);                   // 16 MHz / 64 = 4 us
  TCNT2 = 0; OCR2A = 7;
  TIMSK2 = _BV(OCIE2A);
  interrupts();

  usbMv = usbMinMv = tensaoUsb();
  Serial.println(F("OK UPSON188 " VERSAO));
  if (causa == TRAVOU) { partida = false; entraShow(); }      // um tropeco no meio do uso: sem "Hello", e o PC repoe a imagem
  else comecaAnimacao(ANIM_HELLO, 1);
  ligaVigia();
}

void loop() {
  static uint32_t ultimoDesenho = 0, ultimaTentativa = 0;
  wdt_reset();
  etapa = E_SERIAL; leSerial();
  const uint32_t t = millis();
  etapa = E_TURBO; leTurbo(t);
  etapa = E_MUSICA; avancaMusica();
  etapa = E_SENSORES;
  if (temTemp && t - tempEm > 30000) temTemp = false;         // temperatura velha nao vale mais
  if (t - ultimaTentativa > 1000) {                           // se o fio saiu do 5V, o aviso some e o display acende
    ultimaTentativa = t;
    if (!prova) { usbMv = tensaoUsb(); usbMinMv = min(usbMinMv, usbMv); }
    if (em5V && !pinoTeste && !prova) em5V = displayEm5V();
    if (!em5V) tentaLigar();                                  // (que mede de novo: a serial so guarda 64 bytes)
  }
  if (partida && t > PARTIDA_MS) partida = false;
  if (t - ultimoComando > SEM_PC_MS && modo != SHOW && !partida && !adeus && !((modo == ANIMACAO || modo == LETREIRO) && vezes)) {
    saiDoTeste();
    entraShow();
    ultimoComando = t;
  }
  avancaProva(t);
  etapa = E_ANIMACAO; avanca(t);
  etapa = E_DESENHO; if (t - ultimoDesenho >= 8) { ultimoDesenho = t; desenha(); }
}
