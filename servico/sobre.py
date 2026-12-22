# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Versão e créditos do projeto. A versão é a mesma do Makefile e do PKGBUILD (o make check confere)."""

VERSAO = "1.4.1"
AUTOR = "Rafael Ruscher"
EMAIL = "rruscher@gmail.com"
SITE = "https://github.com/ruscher/display-386-arduino"
LICENCA = "GPL-3.0-or-later"
FIRMWARE = (4, 7)       # o serviço precisa deste firmware ou de um 4.x mais novo (o 4.7 trouxe as animações cpu, email e bateria)
FIRMWARE_JUNTO = "4.7"  # o que vem junto e o upson gravar grava (o VERSAO do .ino; o teste_versao confere)


def texto():
    return (f"UPSON 188 {VERSAO} (firmware {FIRMWARE_JUNTO}; aceita a partir do {FIRMWARE[0]}.{FIRMWARE[1]})\n"
            f"Feito por {AUTOR} <{EMAIL}>\n{SITE}\nLicença {LICENCA}: software livre, sem garantia.")
