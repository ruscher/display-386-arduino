#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""A versão é a mesma em todo lugar, e o firmware do projeto é um que o serviço aceita."""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "servico"))
import sobre  # noqa: E402

falhas = 0


def confere(nome, ok, extra=""):
    global falhas
    print(("ok   " if ok else "FALHA") + " " + nome + ("" if ok else f"  {extra}"))
    falhas += not ok


def acha(arquivo, padrao):
    m = re.search(padrao, (RAIZ / arquivo).read_text(), re.M)
    return m and m.group(1)


confere("Makefile", acha("Makefile", r"^VERSION\s*=\s*(\S+)") == sobre.VERSAO, acha("Makefile", r"^VERSION\s*=\s*(\S+)"))
confere("PKGBUILD", acha("pkgbuild/PKGBUILD", r"^pkgver=(\S+)") == sobre.VERSAO, acha("pkgbuild/PKGBUILD", r"^pkgver=(\S+)"))
leiame = (RAIZ / "README.md").read_text()
confere("README: os links do pacote", set(re.findall(r"(?:download/v|upson188-)(\d+\.\d+\.\d+)", leiame)) == {sobre.VERSAO}, sobre.VERSAO)
confere("versão no formato X.Y.Z", re.fullmatch(r"\d+\.\d+\.\d+", sobre.VERSAO) is not None, sobre.VERSAO)
ino = acha("firmware/upson188/upson188.ino", r'^#define VERSAO "([^"]+)"')
# sobre.FIRMWARE é o mínimo que o serviço aceita (mesma versão principal, secundária igual ou maior)
v = tuple(int(x) for x in ino.split("."))
confere("firmware do projeto é um que o serviço aceita", v[0] == sobre.FIRMWARE[0] and v[1] >= sobre.FIRMWARE[1], (ino, sobre.FIRMWARE))
confere("firmware que vem junto é o do .ino", sobre.FIRMWARE_JUNTO == ino, (sobre.FIRMWARE_JUNTO, ino))
# a regra do udev libera as mesmas placas que o serviço procura; o ModemManager ignora as Arduino (ttyACM)
import display  # noqa: E402
regras = {linha.strip() for linha in (RAIZ / "servico/70-upson188.rules").read_text().splitlines()
          if linha.strip() and not linha.lstrip().startswith("#")}         # só as regras ativas, não os comentários
confere("udev: as placas do serviço têm acesso", all(f'ATTRS{{idVendor}}=="{v:04x}", TAG+="uaccess"' in regras for v in display.USB_CONHECIDOS), regras)
confere("udev: o ModemManager ignora as Arduino", all(f'ATTRS{{idVendor}}=="{v}", ENV{{ID_MM_DEVICE_IGNORE}}="1"' in regras for v in ("2341", "2a03")), regras)
confere("créditos", sobre.AUTOR in sobre.texto() and sobre.EMAIL in sobre.texto())

print(f"\n{'Tudo certo' if not falhas else f'{falhas} falha(s)'}")
sys.exit(falhas > 0)
