#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""O musicas.txt: RTTTL, os avisos, o modem (som do próprio Arduino) e o musicas.h que vai para o firmware."""
import os
import sys
import tempfile
from pathlib import Path

SEM_CONFIG = tempfile.TemporaryDirectory(prefix="upson-sem-config-")
os.environ["XDG_CONFIG_HOME"] = SEM_CONFIG.name      # nunca o musicas.txt do usuário
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "servico"))
import musicas  # noqa: E402

falhas = total = 0


def confere(nome, ok, extra=""):
    global falhas, total
    total += 1
    print(("ok   " if ok else "FALHA") + " " + nome + ("" if ok else f"  {extra}"))
    falhas += not ok


def erro(texto):
    """A mensagem de erro de um musicas.txt com este texto, ou "" se ele for aceito."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(texto)
    try:
        musicas.ler(Path(f.name))
        return ""
    except ValueError as e:
        return str(e)
    finally:
        os.unlink(f.name)


BASE = "a:d=4,o=5,b=120:c,e,g\nb:d=8,o=6,b=200:c,p,d\nturbo_ligado = a 133\nturbo_desligado = b 66\n"

# ---- RTTTL
nome, notas = musicas.rtttl("x:d=4,o=5,b=120:c,8e#,4p,2g.,c6")
confere("notas e durações", nome == "x" and notas == [(72, 500), (77, 250), (0, 500), (79, 1500), (84, 500)], notas)
confere("nota fora do alcance", "fora do alcance" in erro("x:d=4,o=5,b=120:c9\n" + BASE))
confere("nota que não existe", "não entendi" in erro("x:d=4,o=5,b=120:k\n" + BASE))
confere("só pausas", "só pausas" in erro("x:d=4,o=5,b=120:p,p\n" + BASE))

# ---- o arquivo do projeto
lidas, eventos, volume = musicas.ler(RAIZ / "musicas.txt")
confere("o musicas.txt do projeto é válido", lidas and 0 <= volume <= 100)
confere("a rede voltou: o modem", eventos["rede_on"] == "modem", eventos)
confere("o modem vem depois das músicas", musicas.nomes(lidas) == [*lidas, "modem"], musicas.nomes(lidas))
confere("o modem não é RTTTL nem muda de oitava", "modem" not in lidas)

# ---- os avisos e o modem
confere("arquivo mínimo aceito", erro(BASE) == "")
confere("rede_on com o modem", erro(BASE + "rede_on = modem\n") == "")
confere("rede_on com uma música", erro(BASE + "rede_on = a\n") == "")
confere("rede_on com uma que não existe", "rede_on" in erro(BASE + "rede_on = zzz\n"))
confere("o modem também no turbo", erro(BASE.replace("= a 133", "= a modem 133")) == "")
confere("ninguém usa o nome do modem", "do próprio Arduino" in erro(BASE + "modem:d=4,o=5,b=120:c\n"))
with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
    f.write(BASE)
_, ev, _ = musicas.ler(Path(f.name)); os.unlink(f.name)
confere("sem a linha rede_on, a rede volta em silêncio", ev["rede_on"] is None, ev)

# ---- o musicas.h
h = musicas.gerar_h()
n = len(lidas)
confere("TOTAL_MUSICAS não conta o modem", f"#define TOTAL_MUSICAS {n} " in h, h[-400:])
confere("cada música tem a sua tabela, o modem não", h.count("const Nota N") == n and "modem" not in h.split("#define TOTAL_MUSICAS")[0], h[:200])

# ---- a identidade: o serviço confere com a da placa antes de mandar 'S n'
def ident(texto):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(texto)
    try:
        m, e, _ = musicas.ler(Path(f.name))
        return musicas.identidade(m, e)
    finally:
        os.unlink(f.name)


base = ident(BASE)
confere("identidade: o volume não conta (vai pela serial)", ident("volume = 40\n" + BASE) == base)
confere("identidade: muda com uma nota", ident(BASE.replace("c,e,g", "c,e,a")) != base)
confere("identidade: muda com a ordem das músicas", ident("b:d=8,o=6,b=200:c,p,d\na:d=4,o=5,b=120:c,e,g\nturbo_ligado = a 133\nturbo_desligado = b 66\n") != base)
confere("identidade: muda com o turbo", ident(BASE.replace("a 133", "b 133")) != base)
confere("identidade: cabe em 16 bits", 0 <= base < 65536)
lidas_h, ev_h, _ = musicas.ler()
confere("o musicas.h leva a identidade", f"#define MUSICAS_ID {musicas.identidade(lidas_h, ev_h)} " in h, h[-300:])

print(f"\n{total - falhas}/{total} testes passaram")
sys.exit(falhas > 0)
