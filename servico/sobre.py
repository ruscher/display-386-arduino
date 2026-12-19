# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Versão e créditos do projeto. A versão é a mesma do Makefile e do PKGBUILD (o make check confere)."""

VERSAO = "1.1.0"
AUTOR = "Rafael Ruscher"
EMAIL = "rruscher@gmail.com"
SITE = "https://github.com/ruscher/display-386-arduino"
LICENCA = "GPL-3.0-or-later"
FIRMWARE = (4, 4)       # o serviço precisa deste firmware ou de um 4.x mais novo (o 4.4 trouxe os letreiros do sistema)


def texto():
    return (f"UPSON 188 {VERSAO} (firmware {FIRMWARE[0]}.{FIRMWARE[1]})\n"
            f"Feito por {AUTOR} <{EMAIL}>\n{SITE}\nLicença {LICENCA}: software livre, sem garantia.")
