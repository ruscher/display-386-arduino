# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
#
# Compila o programa do Arduino Uno sem o arduino-cli: só o avr-gcc, a avr-libc
# e o núcleo Arduino AVR (https://github.com/arduino/ArduinoCore-avr), com as
# mesmas opções do platform.txt dele. É o que o pacote usa.
#
#   make CORE=/caminho/do/ArduinoCore-avr          -> build/upson188.hex
#   make CORE=... SKETCH=outra/pasta BUILD=outra/saida
#
# SKETCH: a pasta com upson188.ino, animacoes.h e musicas.h.

CORE   ?= $(error diga onde está o núcleo: make CORE=/caminho/do/ArduinoCore-avr)
SKETCH ?= upson188
BUILD  ?= build

CC      = avr-gcc
CXX     = avr-g++
AR      = avr-gcc-ar
OBJCOPY = avr-objcopy
SIZE    = avr-size

# arduino:avr:uno (boards.txt): ATmega328P a 16 MHz; ARDUINO=10607 é o que o arduino-cli passa
PLACA    = -mmcu=atmega328p -DF_CPU=16000000L -DARDUINO=10607 -DARDUINO_AVR_UNO -DARDUINO_ARCH_AVR
INCLUDES = -I$(CORE)/cores/arduino -I$(CORE)/variants/standard -I$(CORE)/libraries/EEPROM/src
CFLAGS_  = -c -g -Os -w -std=gnu11 -ffunction-sections -fdata-sections -MMD -flto -fno-fat-lto-objects
CXXFLAGS_ = -c -g -Os -w -std=gnu++11 -fpermissive -fno-exceptions -ffunction-sections -fdata-sections \
            -fno-threadsafe-statics -Wno-error=narrowing -MMD -flto
SFLAGS_  = -c -g -x assembler-with-cpp -flto -MMD
LDFLAGS_ = -w -Os -g -flto -fuse-linker-plugin -Wl,--gc-sections
# o programa é nosso: avisos ligados, como o "--warnings all" dos testes
AVISOS   = -Wall -Wextra

FLASH_MAX = 32256    # 32 KiB menos o bootloader
RAM_MAX   = 2048

NUCLEO_C   = $(wildcard $(CORE)/cores/arduino/*.c)
NUCLEO_CXX = $(wildcard $(CORE)/cores/arduino/*.cpp)
NUCLEO_S   = $(wildcard $(CORE)/cores/arduino/*.S)
NUCLEO_O   = $(patsubst $(CORE)/cores/arduino/%,$(BUILD)/nucleo/%.o,$(NUCLEO_C) $(NUCLEO_CXX) $(NUCLEO_S))

.PHONY: all clean
.DELETE_ON_ERROR:

all: $(BUILD)/upson188.hex

$(BUILD)/nucleo/%.c.o: $(CORE)/cores/arduino/%.c
	@mkdir -p $(@D)
	$(CC) $(CFLAGS_) $(PLACA) $(INCLUDES) $< -o $@

$(BUILD)/nucleo/%.cpp.o: $(CORE)/cores/arduino/%.cpp
	@mkdir -p $(@D)
	$(CXX) $(CXXFLAGS_) $(PLACA) $(INCLUDES) $< -o $@

$(BUILD)/nucleo/%.S.o: $(CORE)/cores/arduino/%.S
	@mkdir -p $(@D)
	$(CC) $(SFLAGS_) $(PLACA) $(INCLUDES) $< -o $@

$(BUILD)/nucleo.a: $(NUCLEO_O)
	rm -f $@
	$(AR) rcs $@ $^

# o .ino é C++ comum: o programa já declara tudo antes de usar, e o Arduino.h entra pelo -include
$(BUILD)/upson188.o: $(SKETCH)/upson188.ino $(SKETCH)/animacoes.h $(SKETCH)/musicas.h
	@mkdir -p $(@D)
	$(CXX) $(CXXFLAGS_) $(AVISOS) $(PLACA) $(INCLUDES) -I$(SKETCH) -x c++ -include Arduino.h $< -o $@

$(BUILD)/upson188.elf: $(BUILD)/upson188.o $(BUILD)/nucleo.a
	$(CC) $(LDFLAGS_) $(PLACA) -o $@ $^ -lm

$(BUILD)/upson188.hex: $(BUILD)/upson188.elf
	$(OBJCOPY) -O ihex -R .eeprom $< $@
	@$(SIZE) -A $< | awk -v fmax=$(FLASH_MAX) -v rmax=$(RAM_MAX) ' \
		$$1 == ".text" || $$1 == ".data" { flash += $$2 } $$1 == ".data" || $$1 == ".bss" || $$1 == ".noinit" { ram += $$2 } \
		END { printf "Programa: %d de %d bytes; variáveis: %d de %d bytes\n", flash, fmax, ram, rmax; \
		      if (flash > fmax || ram > rmax) { print "não cabe no Arduino Uno" > "/dev/stderr"; exit 1 } }'

-include $(wildcard $(BUILD)/*.d $(BUILD)/nucleo/*.d)

clean:
	rm -rf $(BUILD)
