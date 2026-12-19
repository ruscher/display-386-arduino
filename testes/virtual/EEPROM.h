// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
#pragma once
#include <cstring>
#define E2END 1023
struct EepromFalsa {
  unsigned char m[E2END + 1]; unsigned long gravacoes = 0;      // gravacoes: bytes escritos (a EEPROM real gasta)
  EepromFalsa() { memset(m, 0xFF, sizeof m); }
  template <class T> void get(int e, T& v) { memcpy((void*)&v, m + e, sizeof v); }
  template <class T> void put(int e, const T& v) { memcpy(m + e, (const void*)&v, sizeof v); gravacoes += sizeof v; }
  unsigned char read(int e) { return m[e]; }
  void update(int e, unsigned char v) { if (m[e] != v) { m[e] = v; gravacoes++; } }
};
extern EepromFalsa EEPROM;
