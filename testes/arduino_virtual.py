# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Compila e controla o Arduino virtual (testes/virtual): o firmware de verdade, sem precisar da placa."""
import json
import select
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "servico"))
# a montagem simulada: pino -> barrinha (igual a BARRINHA em virtual.cpp)
FIOS = {2: 9, 3: 3, 4: 14, 5: 0, 6: 12, 7: 7, 8: 5, 11: 11, 12: 1, 13: 13, 14: 8, 15: 2, 16: 10, 17: 6, 18: 4}


class Virtual:
    """passo=True: o relógio é o do Arduino virtual, e só anda com dorme() ou um comando pela serial. Um minuto dele leva
    um ou dois segundos, e um computador lento ou ocupado não muda o resultado."""

    def __init__(self, passo=False):
        self.tmp = tempfile.TemporaryDirectory()
        exe = Path(self.tmp.name) / "virtual"
        subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wno-unused-parameter", "-I", RAIZ / "testes/virtual",
                        "-I", RAIZ / "firmware/upson188", RAIZ / "testes/virtual/virtual.cpp", "-o", exe, "-lutil"], check=True)
        self.p = subprocess.Popen([exe, *["--passo"] * passo], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.porta = self.p.stdout.readline().strip()

    def __call__(self, texto):
        self.p.stdin.write(texto + "\n")
        self.p.stdin.flush()
        if not select.select([self.p.stdout], [], [], 60)[0]:
            self.fechar()                     # travado, ele seguraria a saída de quem chamou o teste
            raise TimeoutError(f"o Arduino virtual parou de responder: {texto}")
        r = self.p.stdout.readline().strip()
        return json.loads(r) if r.startswith("{") else r

    def dorme(self, segundos):
        self(f"espera {segundos}")

    def hora(self):
        return self("espera 0")["t"]

    def fechar(self):
        self.p.kill()
        self.p.wait()
        self.tmp.cleanup()


if __name__ == "__main__":
    v = Virtual()
    print(f"Arduino virtual em {v.porta}. Comandos no começo de testes/virtual/virtual.cpp; Ctrl+D encerra.", flush=True)
    for linha in sys.stdin:
        print(v(linha.strip()), flush=True)
    v.fechar()
