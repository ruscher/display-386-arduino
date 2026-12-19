// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
// Arduino de mentira: compila o upson188.ino de verdade no PC. Veja virtual.cpp.
#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <string>
using std::min; using std::max;
#define constrain(x, a, b) ((x) < (a) ? (a) : (x) > (b) ? (b) : (x))
#define _BV(b) (1 << (b))
#define F(s) (reinterpret_cast<const __FlashStringHelper*>(s))
class __FlashStringHelper;
enum { LOW, HIGH }; enum { INPUT, OUTPUT, INPUT_PULLUP };
enum { A0 = 14, A1, A2, A3, A4, A5 };
enum { PB1 = 1, PB2 = 2, PC0 = 0 };
enum { WGM21 = 1, CS22 = 2, OCIE2A = 1, COM1A1 = 7, COM1B1 = 5, WGM11 = 1, WGM13 = 4, WGM12 = 3, CS10 = 0, TOV1 = 0, TOIE1 = 0 };
extern uint8_t PORTB, PORTC, PORTD, DDRB, DDRC, DDRD, TCCR2A, TCCR2B, TIMSK2, OCR2A, TCNT2, TCCR1A, TCCR1B, TIMSK1, TIFR1;
extern uint16_t TCNT1, ICR1, OCR1A, OCR1B;
extern uint16_t usbVirtual;            // mV que a "USB" fornece
uint8_t lePorta(char);
#define PINB lePorta('B')
#define PINC lePorta('C')
#define PIND lePorta('D')
#define ISR(v) void v()
uint32_t millis(); uint32_t micros();
void delayMicroseconds(unsigned); void noInterrupts(); void interrupts();
void pinMode(uint8_t, uint8_t); void digitalWrite(uint8_t, uint8_t); int digitalRead(uint8_t); int analogRead(uint8_t);
long random(long); void randomSeed(unsigned long);
enum { HEX = 16 };
struct SerialFalsa {
  void begin(long) {} void flush() {} int available(); int read(); void escreve(const std::string&);
  void print(const __FlashStringHelper* s) { escreve(reinterpret_cast<const char*>(s)); }
  void print(const char* s) { escreve(s); } void print(char c) { escreve(std::string(1, c)); }
  void print(long v, int base = 10) { char b[40]; snprintf(b, sizeof b, base == 16 ? "%lX" : "%ld", v); escreve(b); }
  void print(int v, int base = 10) { print((long)v, base); }
  void print(unsigned long v, int base = 10) { print((long)v, base); }
  void print(unsigned v, int base = 10) { print((long)v, base); }
  template <class T> void println(T v) { print(v); escreve("\r\n"); }
  template <class T> void println(T v, int base) { print((long)v, base); escreve("\r\n"); }
  void println() { escreve("\r\n"); }
};
extern SerialFalsa Serial;
