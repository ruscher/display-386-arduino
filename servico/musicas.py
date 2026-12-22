#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Converte musicas.txt (RTTTL) em firmware/upson188/musicas.h (o do usuário, ~/.config/upson188/, se houver)."""
import math
import re
import sys
import zlib
from pathlib import Path

import caminhos

RAIZ = caminhos.RAIZ
EVENTOS = ("cpu_quente", "concluido", "rede_on", "ligar", "desligar", "email", "bateria_fraca")   # uma música cada um, ou nenhuma
EFEITOS = ("modem",)       # sons feitos pelo próprio Arduino, que vêm depois das músicas (o modem é a de número TOTAL_MUSICAS)
DURACAO_EFEITOS = {"modem": 8.8}       # segundos de cada som do próprio Arduino (o modem: MODEM_SOM no firmware)
MAX_MUSICAS = 250          # os números 253 a 255 o Arduino usa para o modem, os bipes e o silêncio
TOM = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11, "h": 11}
NOTA = re.compile(r"^(\d+)?([a-hp])(#)?(\.)?(\d)?(\.)?$")


def rtttl(linha):
    """Devolve (nome, [(nota MIDI ou 0 para pausa, duração em ms)])."""
    try:
        nome, padroes, notas = (p.strip() for p in linha.split(":", 2))
        p = {"d": 4, "o": 6, "b": 63} | {k.strip(): int(v) for k, v in (x.split("=") for x in padroes.lower().split(",") if x.strip())}
    except ValueError:
        raise ValueError(f"linha RTTTL inválida: {linha[:40]}") from None
    if p["b"] <= 0 or p["d"] <= 0:
        raise ValueError(f"{nome}: 'b' e 'd' precisam ser maiores que zero")
    saida = []
    for n in filter(None, (x.strip() for x in notas.lower().split(","))):
        m = NOTA.match(n)
        if not m:
            raise ValueError(f"{nome}: não entendi a nota '{n}'")
        ms = 240000 / p["b"] / (int(m[1] or 0) or p["d"]) * (1.5 if m[4] or m[6] else 1)
        tom = 0 if m[2] == "p" else 12 * (int(m[5] or p["o"]) + 1) + TOM[m[2]] + bool(m[3])
        if tom and not 48 <= tom <= 119:
            raise ValueError(f"{nome}: nota '{n}' fora do alcance (oitavas 3 a 8)")
        if not 8 <= ms <= 65535:
            raise ValueError(f"{nome}: a nota '{n}' ficou com {ms:.0f} ms; confira o andamento b={p['b']}")
        saida.append((tom, round(ms)))
    if not 0 < len(saida) < 256 or not any(tom for tom, _ in saida):
        raise ValueError(f"{nome}: precisa ter de 1 a 255 notas, e não só pausas")
    return nome, saida


def ler(caminho=None):
    """Lê o musicas.txt do usuário (ou o do projeto). Devolve ({nome: notas}, {'turbo_ligado': ([nomes], número), ..., 'concluido': nome ou None, ...}, volume)."""
    musicas, eventos, ajustes = {}, dict.fromkeys(EVENTOS), {"volume": 90, "oitava": "auto"}
    for linha in (caminho or caminhos.do_usuario("musicas.txt")).read_text().splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        m = re.match(r"^(turbo_(?:des)?ligado)\s*=\s*(\S.*?)\s+(\d+)$", linha)
        q = re.match(rf"^({'|'.join(EVENTOS)})\s*=\s*(\S+)$", linha)
        a = re.match(r"^(volume|oitava)\s*=\s*(auto|-?\d+)$", linha)
        if a:
            ajustes[a[1]] = a[2] if a[2] == "auto" else int(a[2])
        elif m:
            eventos[m[1]] = (m[2].replace(",", " ").split(), int(m[3]))
        elif q:
            eventos[q[1]] = q[2]
        else:
            nome, notas = rtttl(linha)
            if nome in EFEITOS:
                raise ValueError(f"musicas.txt: '{nome}' é um som do próprio Arduino; dê outro nome à sua música")
            musicas[nome] = notas
    if len(musicas) > MAX_MUSICAS:
        raise ValueError(f"musicas.txt: no máximo {MAX_MUSICAS} músicas")
    validos = (*musicas, *EFEITOS)
    for k in ("turbo_ligado", "turbo_desligado"):
        nomes, numero = eventos.get(k, ([], 0))
        if not nomes or any(n not in validos for n in nomes) or numero > 199:
            raise ValueError(f"musicas.txt: '{k}' precisa de músicas existentes e um número até 199")
    for k in EVENTOS:
        if eventos[k] not in (None, *validos):
            raise ValueError(f"musicas.txt: '{k}' usa uma música que não existe: {eventos[k]}")
    if ajustes["volume"] == "auto" or not 0 <= ajustes["volume"] <= 100:
        raise ValueError("musicas.txt: 'volume' deve ir de 0 a 100")
    return {n: transpoe(v, ajustes["oitava"]) for n, v in musicas.items()}, eventos, ajustes["volume"]


def nomes(musicas):
    """Os nomes na ordem dos números do Arduino: as músicas e, depois, os efeitos."""
    return [*musicas, *EFEITOS]


def transpoe(notas, oitava):
    """Muda de oitava. 'auto' aproxima a música de 2048 Hz (MIDI 96), a ressonância destes speakers."""
    sons = [(t, ms) for t, ms in notas if t]
    if oitava == "auto":
        media = sum(t * ms for t, ms in sons) / sum(ms for _, ms in sons)
        oitava = math.floor((96 - media) / 12 + 0.5)
    while sons and max(t for t, _ in sons) + 12 * oitava > 119:
        oitava -= 1
    while sons and min(t for t, _ in sons) + 12 * oitava < 48:
        oitava += 1
    return [(t + 12 * oitava if t else 0, ms) for t, ms in notas]


def identidade(musicas, eventos):
    """16 bits que mudam com as notas e as listas do turbo (o volume não conta: vai pela serial). O Arduino informa a da
    tabela gravada nele, e o serviço confere com a do musicas.txt: sem regravar, 'S n' tocaria a música errada."""
    dados = [list(musicas.values())] + [eventos[k] for k in ("turbo_ligado", "turbo_desligado")]
    return zlib.crc32(repr(dados).encode()) & 0xFFFF


def gerar_h():
    musicas, eventos, volume = ler()
    todos = nomes(musicas)
    # as notas vêm do musicas.txt de quem grava: a licença do projeto não cobre as melodias
    s = ["// GERADO por servico/musicas.py (projeto GPL-3.0-or-later, (C) 2026 Rafael Ruscher <rruscher@gmail.com>)",
         "// a partir do musicas.txt - edite ele. As melodias pertencem aos seus autores.", "#pragma once", "#include <avr/pgmspace.h>",
         "struct Nota { uint8_t tom; uint16_t ms; } __attribute__((packed));",
         "struct Musica { const Nota* notas; uint8_t total; };", ""]
    for i, n in enumerate(musicas):
        s += [f"const Nota N{i}[] PROGMEM = {{ // {n}", "  " + ", ".join(f"{{{t},{ms}}}" for t, ms in musicas[n]), "};"]
    s += ["const Musica MUSICAS[] PROGMEM = {"] + [f"  {{N{i}, {len(musicas[n])}}}, // {i} {n}" for i, n in enumerate(musicas)] + ["};",
          f"#define TOTAL_MUSICAS {len(musicas)}   // depois delas, os efeitos: {', '.join(f'{len(musicas) + i} {e}' for i, e in enumerate(EFEITOS))}",
          f"#define VOLUME_INICIAL {volume}", f"#define MUSICAS_ID {identidade(musicas, eventos)}   // muda com as notas e o turbo"]
    for k in ("turbo_ligado", "turbo_desligado"):
        lista, num = eventos[k]
        s += [f"const uint8_t {k.upper()}_MUSICAS[] PROGMEM = {{{', '.join(str(todos.index(n)) for n in lista)}}};", f"#define {k.upper()}_NUMERO {num}"]
    return "\n".join(s) + "\n"


if __name__ == "__main__":
    # musicas.py [SAIDA]: sem SAIDA, o do projeto. O pacote não muda /usr/share: recompila numa cópia
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "firmware/upson188/musicas.h"
    try:
        saida.write_text(gerar_h())
    except (OSError, ValueError) as e:
        sys.exit(str(e))
    print("músicas:", ", ".join(nomes(ler()[0])))
