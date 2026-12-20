# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
#
# Display UPSON 188 + Arduino Uno: o que o pacote upson188 instala.
#
#   make NUCLEO=/caminho/do/ArduinoCore-avr    compila o programa do Arduino (firmware/build/upson188.hex)
#   make check                                 testes (os mesmos da CI)
#   make install DESTDIR=...                   instala
#
# Sem o pacote, ./instalar.sh instala tudo dentro desta pasta (sem sudo).

VERSION    = 1.2.2
PREFIX    ?= /usr
BINDIR     = $(PREFIX)/bin
DATADIR    = $(PREFIX)/share
PKGDATADIR = $(DATADIR)/upson188
DOCDIR     = $(DATADIR)/doc/upson188
USERUNITDIR ?= /usr/lib/systemd/user
UDEVDIR    ?= /usr/lib/udev
PYTHON     ?= /usr/bin/python3
NUCLEO     ?= $(error diga onde está o núcleo Arduino AVR: make NUCLEO=/caminho/do/ArduinoCore-avr)

INSTALL      = install
INSTALL_BIN  = $(INSTALL) -Dm755
INSTALL_DATA = $(INSTALL) -Dm644
HEX          = firmware/build/upson188.hex

.PHONY: all check install clean

all: $(HEX)

$(HEX): firmware/Makefile firmware/upson188/upson188.ino firmware/upson188/animacoes.h firmware/upson188/musicas.h
	$(MAKE) -C firmware CORE="$(abspath $(NUCLEO))"

check:
	cd testes && $(PYTHON) teste_versao.py && $(PYTHON) teste_musicas.py && $(PYTHON) teste_diagnostico.py && $(PYTHON) teste_desempenho.py && \
		$(PYTHON) teste_reconexao.py && $(PYTHON) teste_firmware.py

install: $(HEX)
	for f in servico/*.py; do $(INSTALL_DATA) $$f $(DESTDIR)$(PKGDATADIR)/$$f || exit 1; done
	for f in tutorial/* images/* backup/*; do $(INSTALL_DATA) $$f $(DESTDIR)$(PKGDATADIR)/$$f || exit 1; done
	$(INSTALL_DATA) config.toml $(DESTDIR)$(PKGDATADIR)/config.toml
	$(INSTALL_DATA) musicas.txt $(DESTDIR)$(PKGDATADIR)/musicas.txt
	$(INSTALL_BIN) bin/upson $(DESTDIR)$(PKGDATADIR)/bin/upson
	$(INSTALL_BIN) gravar-arduino.sh $(DESTDIR)$(PKGDATADIR)/gravar-arduino.sh
	# o programa do Arduino pronto, e o que é preciso para recompilá-lo com outras músicas
	$(INSTALL_DATA) $(HEX) $(DESTDIR)$(PKGDATADIR)/firmware/upson188.hex
	$(INSTALL_DATA) firmware/Makefile $(DESTDIR)$(PKGDATADIR)/firmware/Makefile
	for f in firmware/upson188/*; do $(INSTALL_DATA) $$f $(DESTDIR)$(PKGDATADIR)/$$f || exit 1; done
	cd "$(NUCLEO)" && for f in cores/arduino/* variants/standard/* libraries/EEPROM/src/*; do \
		$(INSTALL_DATA) $$f $(DESTDIR)$(PKGDATADIR)/firmware/nucleo/$$f || exit 1; done
	$(INSTALL) -d $(DESTDIR)$(BINDIR)
	ln -sf ../share/upson188/bin/upson $(DESTDIR)$(BINDIR)/upson
	sed -e 's|@PYTHON@|$(PYTHON)|' -e 's|@RAIZ@|$(PKGDATADIR)|' servico/upson.service.modelo > upson.service
	$(INSTALL_DATA) upson.service $(DESTDIR)$(USERUNITDIR)/upson.service
	rm -f upson.service
	$(INSTALL_DATA) servico/70-upson188.rules $(DESTDIR)$(UDEVDIR)/rules.d/70-upson188.rules
	$(INSTALL_DATA) README.md $(DESTDIR)$(DOCDIR)/README.md
	$(INSTALL_DATA) CHANGELOG.md $(DESTDIR)$(DOCDIR)/CHANGELOG.md
	# no pacote, o interpretador pelo caminho (o "env" é para a pasta do projeto, em qualquer distribuição)
	sed -i -e '1s|^#!/usr/bin/env python3$$|#!$(PYTHON)|' -e '1s|^#!/usr/bin/env bash$$|#!/usr/bin/bash|' \
		$(DESTDIR)$(PKGDATADIR)/bin/upson $(DESTDIR)$(PKGDATADIR)/gravar-arduino.sh $(DESTDIR)$(PKGDATADIR)/servico/*.py
	$(PYTHON) -m compileall -q -d $(PKGDATADIR)/servico $(DESTDIR)$(PKGDATADIR)/servico

clean:
	$(MAKE) -C firmware clean
