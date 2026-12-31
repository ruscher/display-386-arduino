// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
/* Arduino virtual: roda o firmware de verdade (upson188.ino) ligado a um modelo eletrico da montagem.
   Cria uma porta serial de mentira (pty) e imprime o caminho dela. Comandos pela entrada padrao:
     tensao 3.3|5      alimentacao do display          resistor 0|330   em serie com cada barrinha
     turbo 0|1         chave do gabinete               repique MS       chave tremendo por MS milissegundos
     speaker 0|1|2     sem / preto no GND / preto no D10
     prova nada|energia|0..14     o que a ponta de prova (A0) esta tocando; tira os fios do display
     fios 0|1          fios das barrinhas ligados      reiniciar        como apertar o botao de reset
     travar            o programa para de dar voltas, ate o vigia agir
     usb MV            tensao da USB                   desligar         tira e poe a energia
     erro PINO 0|1|2   fio certo / no terra comum da placa (unido aos outros errados) / solto
     som ARQUIVO|som   grava (ou para de gravar) o sinal do speaker: um float por pulso de 62,5 kHz, de -1 a 1 (D9 - D10)
     espera SEG        com "--passo": avanca SEG segundos do relogio virtual e responde a hora dele em JSON: {"t"}
     medir             zera o pico e responde em JSON: {"pico_ma", "acima_ms" (mais longo acima de 40 mA), "eeprom" (bytes gravados), "barrinhas_ma", "speaker_ma", "t"}
   Normalmente anda junto com o relogio de verdade. Com "--passo" o tempo so anda quando pedem (espera, ou um comando
   pela serial), o mais depressa que o computador consegue e sempre igual.         */
#include <Arduino.h>
#include <EEPROM.h>
#include <avr/wdt.h>
#include <cmath>
#include <fcntl.h>
#include <poll.h>
#include <pty.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#include <csetjmp>
#include <iostream>

uint8_t PORTB, PORTC, PORTD, DDRB, DDRC, DDRD, TCCR2A, TCCR2B, TIMSK2, OCR2A, TCNT2, TCCR1A, TCCR1B, TIMSK1, TIFR1, WDTCSR;
uint16_t TCNT1, ICR1, OCR1A, OCR1B, usbVirtual = 5000;
SerialFalsa Serial; EepromFalsa EEPROM;
extern "C++" { void TIMER2_COMPA_vect(); void TIMER1_OVF_vect(); void WDT_vect(); }
jmp_buf inicio;
uint64_t chute = 0;                     // ultima vez que o vigia foi alimentado

// ------------------------------------------------------------------ montagem
double tensao = 3.3, resistor = 0; int speaker = 2, toca = -1; bool turboV = false, fios = true, provaMode = false;
uint64_t repiqueAte = 0; int erroFio[20] = {};
// fios embaralhados de proposito: so a calibracao pode descobrir (pino -> barrinha)
const int BARRINHA[20] = {-1, -1, 9, 3, 14, 0, 12, 7, 5, -1, -1, 11, 1, 13, 8, 2, 10, 6, 4, -1};
const double R_COMUM = 39, R_PINO = 25, VF = 1.9, R_LED = 8, ICC = 5.0;

uint64_t agora = 0;            // ciclos de 16 MHz
bool ints = true; uint64_t prox2 = 0, prox1 = 0, ini1 = 0;
double pico = 0, picoSom = 0, somaI[15] = {}, somaT = 0, somaSom = 0;
uint64_t acima = 0, acimaMax = 0;      // ciclos seguidos com algum pino acima de 40 mA: um pico de 2 us e um curto de 15 ms sao coisas diferentes

bool dir(int p) { return p < 8 ? DDRD >> p & 1 : p < 14 ? DDRB >> (p - 8) & 1 : DDRC >> (p - 14) & 1; }
bool sai(int p) { return p < 8 ? PORTD >> p & 1 : p < 14 ? PORTB >> (p - 8) & 1 : PORTC >> (p - 14) & 1; }
int barrinhaDe(int p) { return provaMode ? (p == 14 && toca >= 0 ? toca : -1) : fios && !erroFio[p] ? BARRINHA[p] : -1; }

// Corrente em cada pino (mA): resolve a tensao do comum do display por bissecao.
void circuito(double* pino, double* seg) {
  for (int i = 0; i < 20; i++) pino[i] = 0;
  for (int i = 0; i < 15; i++) seg[i] = 0;
  auto corrente = [&](int p, double vc) {
    const int b = barrinhaDe(p);
    if (b < 0 || !dir(p) || sai(p)) return 0.0;      // em 5 V a barrinha fica reversa
    const double leds = b == 14 ? 2 : 1;             // o "1" sao dois LEDs no mesmo fio
    const double r = resistor ? (resistor + R_LED) / leds + R_PINO : R_LED / leds + R_PINO;
    return max(0.0, (vc - VF) / r);
  };
  double lo = 0, hi = tensao;
  for (int k = 0; k < 40; k++) {
    const double vc = (lo + hi) / 2; double s = 0;
    for (int p = 2; p < 20; p++) s += corrente(p, vc);
    if ((tensao - vc) / R_COMUM > s) lo = vc; else hi = vc;
  }
  for (int p = 2; p < 20; p++) { pino[p] = 1000 * corrente(p, lo); const int b = barrinhaDe(p); if (b >= 0) seg[b] = pino[p]; }
  if (provaMode && toca == -2 && dir(14) && !sai(14)) pino[14] = 1000 * tensao / R_PINO;      // curto!
}

void acumula(uint64_t ciclos) {
  if (!ciclos) return;
  static uint64_t chave = ~0ull; static double pino[20], seg[15]; static double ten = 0, res = -1; static int pr = -9; static bool fi, pm;
  const uint64_t c = (uint64_t)(PORTB & 0x3F) | (uint64_t)(PORTC & 0x3F) << 8 | (uint64_t)PORTD << 16 | (uint64_t)DDRB << 24 | (uint64_t)DDRC << 32 | (uint64_t)DDRD << 40;
  if (c != chave || ten != tensao || res != resistor || pr != toca || fi != fios || pm != provaMode) {
    chave = c; ten = tensao; res = resistor; pr = toca; fi = fios; pm = provaMode; circuito(pino, seg);
  }
  double maior = 0;
  for (double i : pino) maior = max(maior, i);
  pico = max(pico, maior);
  acima = maior > 40 ? acima + ciclos : 0;
  acimaMax = max(acimaMax, acima);
  for (int i = 0; i < 15; i++) somaI[i] += seg[i] * ciclos;
  // speaker: media dentro do pulso de 16 us, alisada pela bobina
  double som = 0;
  if (TCCR1A && ICR1) {
    const double r = speaker == 2 && (TCCR1A & _BV(COM1B1)) ? 16 + 2 * R_PINO : 16 + R_PINO;
    if (speaker) som = 1000 * ICC * max(OCR1A, OCR1B) / (ICR1 + 1.0) / r;
  } else if (speaker && (PORTB & 2) && (DDRB & 2)) som = 1000 * ICC / (16 + R_PINO);
  picoSom = max(picoSom, som); somaSom += som * ciclos; somaT += ciclos;
}

FILE* gravandoSom = nullptr; uint64_t proxSom = 0;
float sinalSom() {
  if (!(TCCR1A && ICR1) || !speaker) return 0;
  const float a = TCCR1A & _BV(COM1A1) ? OCR1A : 0, b = TCCR1A & _BV(COM1B1) ? OCR1B : 0;
  return (a - b) / (ICR1 + 1.0f);
}

void avancaTempo(uint64_t n) {
  const uint64_t fim = agora + n;
  while (agora < fim) {
    uint64_t passo = fim;
    if (gravandoSom) {
      while (proxSom <= agora) { const float x = sinalSom(); fwrite(&x, sizeof x, 1, gravandoSom); proxSom += 256; }
      passo = min(passo, proxSom);
    }
    const bool t2 = ints && TIMSK2, t1 = ints && TIMSK1;
    if (t2) passo = min(passo, max(prox2, agora));
    if (t1) { if (!prox1) { ini1 = agora; prox1 = agora + ICR1 + 1; } passo = min(passo, max(prox1, agora)); } else prox1 = 0;
    acumula(passo - agora); agora = passo;
    if (WDTCSR & _BV(WDIE) && agora - chute > 16000000ULL) { WDTCSR = 0; WDT_vect(); }
    if (t1 && agora >= prox1) { ini1 = prox1; prox1 += ICR1 + 1; TIMER1_OVF_vect(); }
    if (t2 && agora >= prox2) { const uint64_t antes = prox2 ? prox2 : agora; TIMER2_COMPA_vect(); prox2 = antes + (OCR2A + 1) * 64ULL; }
  }
}

uint64_t ligou = 0;            // o relogio recomeca do zero no reset
uint32_t millis() { return (agora - ligou) / 16000; }
uint32_t micros() { return (agora - ligou) / 16; }
void delayMicroseconds(unsigned us) { avancaTempo(us * 16ULL); }
void wdt_reset() { chute = agora; }
void wdt_enable(int) { longjmp(inicio, 2); }
void noInterrupts() { ints = false; } void interrupts() { ints = true; }
bool turboFechado() { if (agora < repiqueAte) return (agora / 16000 / 3) & 1; return turboV; }

double tensaoPino(int p) {
  if (p == 9 && (TCCR1A & _BV(COM1A1))) return (agora - ini1) % (ICR1 + 1u) < OCR1A ? 5 : 0;
  if (p == 10 && (TCCR1A & _BV(COM1B1))) return (agora - ini1) % (ICR1 + 1u) < OCR1B ? 5 : 0;
  if (dir(p)) return sai(p) ? 5 : 0;
  if (p == 19) return turboFechado() ? 0 : sai(p) ? 5 : 2.4;
  if (p == 10 && speaker == 2 && dir(9)) return tensaoPino(9);
  if (p == 9 && speaker == 1) return 0;
  if (provaMode && p == 14 && toca == -2) return tensao;
  if (erroFio[p] == 1) for (int q = 2; q < 20; q++) if (q != p && erroFio[q] == 1 && dir(q)) return sai(q) ? 5 : 0;
  if (barrinhaDe(p) >= 0 && !sai(p)) return tensao - 1.5;
  return sai(p) ? 5 : 0.05;
}
uint8_t lePorta(char q) {
  avancaTempo(160);
  uint8_t v = 0; const int base = q == 'D' ? 0 : q == 'B' ? 8 : 14;
  for (int i = 0; i < (q == 'D' ? 8 : 6); i++) if (tensaoPino(base + i) > 2.8) v |= 1 << i;
  return v;
}
int digitalRead(uint8_t p) { return tensaoPino(p) > 2.8; }
int analogRead(uint8_t p) {
  avancaTempo(1664); double t = tensaoPino(p);
  if (dir(p) && !sai(p)) { double i[20], s[15]; circuito(i, s); t = i[p] * R_PINO / 1000; }      // queda no proprio pino
  return min(1023, int(t / ICC * 1023) + rand() % 3);
}
void pinMode(uint8_t p, uint8_t m) {
  uint8_t &d = p < 8 ? DDRD : p < 14 ? DDRB : DDRC, &o = p < 8 ? PORTD : p < 14 ? PORTB : PORTC; const int b = p < 8 ? p : p < 14 ? p - 8 : p - 14;
  if (m == OUTPUT) d |= 1 << b; else { d &= ~(1 << b); if (m == INPUT_PULLUP) o |= 1 << b; else o &= ~(1 << b); }
}
void digitalWrite(uint8_t p, uint8_t v) {
  uint8_t &o = p < 8 ? PORTD : p < 14 ? PORTB : PORTC; const int b = p < 8 ? p : p < 14 ? p - 8 : p - 14;
  if (v) o |= 1 << b; else o &= ~(1 << b);
}
long random(long n) { return rand() % n; } void randomSeed(unsigned long s) { srand(s); }

int mestre = -1, escravo = -1; std::string chegou;
bool passo = false, esperando = false; uint64_t ate = 0;      // --passo: ate onde o relogio virtual pode andar
int SerialFalsa::available() { return chegou.size(); }
int SerialFalsa::read() { const uint8_t c = chegou[0]; chegou.erase(0, 1); return c; }
void SerialFalsa::escreve(const std::string& s) { if (write(mestre, s.data(), s.size()) < 0) {} }

#include "upson188.ino"

void comando(const std::string& l) {
  char c[32] = "", v[256] = ""; sscanf(l.c_str(), "%31s %255s", c, v); const std::string k = c;
  if (k == "tensao") tensao = atof(v);
  else if (k == "resistor") resistor = atof(v);
  else if (k == "turbo") turboV = atoi(v);
  else if (k == "repique") repiqueAte = agora + atoi(v) * 16000ULL;
  else if (k == "speaker") speaker = atoi(v);
  else if (k == "fios") { fios = atoi(v); provaMode = false; }
  else if (k == "erro") { int p = 0, e = 0; sscanf(l.c_str(), "%*s %d %d", &p, &e); if (p >= 0 && p < 20) erroFio[p] = e; }
  else if (k == "prova") { provaMode = true; toca = v[0] == 'n' ? -1 : v[0] == 'e' ? -2 : atoi(v); }
  else if (k == "travar") { printf("ok\n"); fflush(stdout); for (;;) avancaTempo(1600); }
  else if (k == "usb") usbVirtual = atoi(v);
  else if (k == "som") {
    if (gravandoSom) fclose(gravandoSom);
    gravandoSom = v[0] ? fopen(v, "wb") : nullptr; proxSom = agora;
  }
  else if (k == "espera") { ate = agora + uint64_t(max(0.0, atof(v)) * 16e6); esperando = true; return; }
  else if (k == "reiniciar") longjmp(inicio, 1);
  else if (k == "desligar") { memset((void*)&caixa, 0x5A, sizeof caixa); longjmp(inicio, 1); }
  else if (k == "medir") {
    printf("{\"pico_ma\": %.1f, \"acima_ms\": %.3f, \"speaker_ma\": %.1f, \"t\": %.3f, \"eeprom\": %lu, \"barrinhas_ma\": [", pico, acimaMax / 16000.0, picoSom, agora / 16e6, EEPROM.gravacoes);
    for (int i = 0; i < 15; i++) printf("%s%.2f", i ? ", " : "", somaT ? somaI[i] / somaT : 0);
    printf("]}\n"); fflush(stdout);
    pico = picoSom = somaT = somaSom = 0; acimaMax = 0; for (double& x : somaI) x = 0;
    return;
  }
  printf("ok\n"); fflush(stdout);
}

int main(int argc, char** argv) {
  passo = argc > 1 && std::string(argv[1]) == "--passo";
  char nome[128]; termios tio; cfmakeraw(&tio); tio.c_cflag |= CS8 | CREAD; tio.c_cc[VMIN] = 1;
  if (openpty(&mestre, &escravo, nome, &tio, nullptr)) { perror("openpty"); return 1; }
  fcntl(mestre, F_SETFL, O_NONBLOCK);
  printf("%s\n", nome); fflush(stdout);
  timespec t0; clock_gettime(CLOCK_MONOTONIC, &t0);
  std::string ent;
  if (const int motivo = setjmp(inicio)) {     // so a EEPROM e a caixa-preta sobrevivem
    ints = true; WDTCSR = 0; usbMinMv = 65535; tam = 0; estourou = false; chegou.clear(); letras = 0; etapa = E_INICIO;
    PORTB = PORTC = PORTD = DDRB = DDRC = DDRD = TIMSK1 = TIMSK2 = TCCR1A = 0; usados = {0, 0, 0}; ativo = pedido = 0;
    quer = saidas = em5V = prova = turboNaTela = temTemp = false; provaMode = false; toca = -1; pinoTeste = 0; musica = SEM_MUSICA; tomAtual = 0; sintese = false;
    modo = ANIMACAO; alvo = 0; ligou = agora; ultimoComando = somEm = 0; partida = true; adeus = false; faseTemp = 0; memset(nivel, 0, sizeof nivel);
    if (motivo == 1) { printf("ok\n"); fflush(stdout); }      // reiniciado por um comando, e nao pelo vigia
  }
  setup();
  for (;;) {
    if (passo && agora >= ate) {
      if (esperando) { esperando = false; printf("{\"t\": %.6f}\n", agora / 16e6); fflush(stdout); }
      pollfd f[2] = {{0, POLLIN, 0}, {mestre, POLLIN, 0}}; poll(f, 2, -1);
    }
    char b[256]; ssize_t n = read(mestre, b, sizeof b);
    if (n > 0) { chegou.append(b, n); ate = max(ate, agora + 80000); }      // 5 ms para ler e responder
    pollfd f{0, POLLIN, 0};
    if (poll(&f, 1, 0) > 0) {
      n = read(0, b, sizeof b); if (n <= 0) return 0;      // quem nos abriu terminou
      ent.append(b, n);
      for (size_t i; (i = ent.find('\n')) != std::string::npos;) { const std::string l = ent.substr(0, i); ent.erase(0, i + 1); comando(l); }
    }
    if (passo && agora >= ate) continue;
    for (int i = 0; i < 10; i++) { loop(); avancaTempo(1600); }        // ~100 us por volta
    if (passo) continue;
    timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    const double real = (t.tv_sec - t0.tv_sec) + (t.tv_nsec - t0.tv_nsec) / 1e9, adiante = agora / 16e6 - real;
    if (adiante > 0.001) usleep(adiante * 1e6);
  }
}
