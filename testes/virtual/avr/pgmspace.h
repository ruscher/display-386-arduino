// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
#pragma once
#define PROGMEM
#define pgm_read_byte(p) (*(const uint8_t*)(p))
#define pgm_read_word(p) (*(const uint16_t*)(p))
#define memcpy_P memcpy
