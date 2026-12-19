// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
// O vigia (watchdog) de mentira: avancaTempo(), em virtual.cpp, dispara a interrupcao; wdt_enable() dentro dela reinicia.
#pragma once
#include <cstdint>
enum { WDTO_15MS }; enum { WDP1 = 1, WDP2 = 2, WDE = 3, WDCE = 4, WDIE = 6 };
extern uint8_t WDTCSR;
void wdt_reset(); void wdt_enable(int);
