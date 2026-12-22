#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Simula defeitos na USB com uma placa de mentira: cabo arrancado, comando perdido, placa que reinicia ou trava."""
import os, pty, sys, threading, time, tty
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "servico"))
from display import Display, firmware_serve

PERDER = []          # o que fazer com os próximos comandos: "perde", "reinicia", "atrasa", "trava" ou
                     # "gravador": reiniciou e o comando caiu no optiboot, que espera mais 20 bytes
recebidos, travada = [], threading.Event()
partidas, engolir = [1], [0]      # quantas vezes "ligou"; bytes que o gravador de programas ainda espera
VERSAO = [b"4.9"]                 # o que a placa diz que tem gravado
LINK = f"/tmp/upson-teste-{os.getpid()}"
def placa():
    m, e = pty.openpty(); tty.setraw(e)
    if os.path.islink(LINK): os.unlink(LINK)
    os.symlink(os.ttyname(e), LINK)
    def responde():
        buf = b""
        try:
            while True:
                lido = os.read(m, 100)
                if engolir[0]:
                    n = min(engolir[0], len(lido)); engolir[0] -= n; lido = lido[n:]
                    if not engolir[0]: partidas[0] += 1; os.write(m, b"OK UPSON188 4.9\r\n")
                buf += lido
                while b"\n" in buf:
                    l, buf = buf.split(b"\n", 1)
                    if not l or travada.is_set(): continue
                    if l == b"?": os.write(m, b"OK UPSON188 " + VERSAO[0] + b" calibrado=1\r\n"); continue
                    if l == b"!": os.write(m, b"OK ligado=9 causa=reset travadas=0 onde=0 comando=0 usb=5000 usbmin=5000 partidas=%d\r\n" % partidas[0]); continue
                    recebidos.append(l.decode())
                    defeito = PERDER.pop(0) if PERDER else ""
                    if defeito == "reinicia": os.write(m, b"OK UPSON188 4.9\r\n"); continue
                    if defeito == "gravador": engolir[0] = 20; buf = b""; break
                    if defeito == "trava": travada.set(); continue
                    if defeito == "atrasa": time.sleep(1.3)
                    if defeito != "perde": os.write(m, b"OK\r\n")
        except OSError: pass
    threading.Thread(target=responde, daemon=True).start()
    return m, e
msgs = []
d = Display(LINK, msgs.append)
try:
    m, e = placa()
    assert d.comando("N 1") == "OK", msgs
    # um comando perdido é repetido, sem reconectar nem reiniciar
    recebidos.clear(); PERDER[:] = ["perde"]
    assert d.comando("N 11") == "OK" and recebidos == ["N 11"] * 2 and d.perdidas == 1 and d.conexoes == 1 and not d.reinicios, (recebidos, msgs)
    # resposta atrasada (computador muito ocupado): também segue em frente, e a próxima resposta é a certa
    PERDER[:] = ["atrasa"]; assert d.comando("N 12") == "OK" and d.comando("?").startswith("OK UPSON188") and d.comando("N 13") == "OK" and d.conexoes == 1, msgs
    # a placa reiniciou: percebe, repete e avisa que é preciso mandar a imagem de novo
    recebidos.clear(); PERDER[:] = ["reinicia"]
    assert d.comando("N 14") == "OK" and recebidos == ["N 14"] * 2 and d.conexoes == 2 and d.reinicios == 1, (recebidos, msgs)
    os.write(m, b"OK UPSON188 4.9\r\n"); time.sleep(.1); assert d.comando("N 15") == "OK" and d.reinicios == 2 and d.conexoes == 3, msgs
    # o comando caiu no gravador de programas: volta em menos de 2 s, sem apertar o reset
    PERDER[:] = ["gravador"]; t0 = time.time(); assert d.comando("B 63") == "OK" and time.time() - t0 < 2 and d.reinicios == 3 and d.conexoes == 4, (time.time() - t0, msgs)
    assert not any("parou de responder" in x for x in msgs), msgs
    # ficou muda, e o reset resolveu: conta se ela tinha reiniciado antes
    for extra, diz in ((1, "não tinha reiniciado"), (3, "reiniciado sozinha (2x)"), (-3, "sem energia")):
        def solta(_=None, n=extra): partidas[0] += n; travada.clear()
        d._aperta_reset = solta; d.saude(); PERDER[:] = ["trava"]; assert d.comando("N 20") == "OK" and diz in msgs[-1], (extra, msgs)
    del d._aperta_reset; base = d.conexoes
    # o som não espera nem insiste
    PERDER[:] = ["perde"]; n = d.perdidas; assert d.comando("Y 1 1 0", repetir=False) is None and d.perdidas == n and d.conectado
    # ...nem quando a placa reinicia bem na hora: a música de encerramento não pode ir duas vezes
    recebidos.clear(); PERDER[:] = ["reinicia"]; r = d.reinicios
    assert d.comando("S 3", repetir=False) is None and recebidos == ["S 3"] and d.reinicios == r + 1, (recebidos, msgs)
    base = d.conexoes
    # travada de vez: tenta, reinicia e, sem resultado, solta a porta
    PERDER[:] = ["trava"]; t0 = time.time(); assert d.comando("N 16") is None and not d.conectado and time.time() - t0 < 12, msgs
    travada.clear(); time.sleep(3.1); assert d.comando("N 17") == "OK" and d.conexoes == base + 1, msgs
    os.close(e); os.close(m); time.sleep(0.2)
    assert d.comando("N 2") is None and not d.conectado, "deveria notar a queda"
    assert d.comando("N 3") is None, "sem placa não pode travar"
    m, e = placa(); time.sleep(3.2)
    assert d.comando("N 4") == "OK" and d.conexoes == base + 2, msgs
    # o painel não espera para sempre quando outro comando segura a placa
    segura, solta = threading.Event(), threading.Event()
    def ocupa():
        with d.trava: segura.set(); solta.wait(10)
    threading.Thread(target=ocupa, daemon=True).start(); segura.wait(5); t0 = time.time()
    try: assert d.sensores(espera=0.3) is None and d.comando("N 6", espera=0.3) is None and time.time() - t0 < 1.5
    finally: solta.set()
    time.sleep(.1)
    assert d.comando("N 7", espera=0.3) == "OK", msgs
    # o cabo arrancado de verdade gera termios.error, que não é OSError
    import termios
    def arrancado(*_): raise termios.error(5, "Input/output error")
    d.serial.write = arrancado
    assert d.comando("N 5") is None and not d.conectado
    # firmware antigo, recusado: a placa pode estar no "Bye" do reboot, escura. Um "I" a põe no show sozinha, uma vez só,
    # e só se a versão entender o "I" (4.2 em diante)
    import sobre
    def tenta(versao):
        VERSAO[0] = versao.encode(); recebidos.clear(); d.proxima_tentativa = 0
        return d.conectar(), list(recebidos)
    velha = f"4.{sobre.FIRMWARE[1] - 1}"
    assert tenta(velha) == (False, ["I"]) and f"outra versão ({velha})" in d.ultimo_erro, msgs
    assert tenta(velha) == (False, []), "o show recomeçaria a cada minuto"
    for v in ("4.1", "3.9", "5.0", "x"):
        assert tenta(v) == (False, []), v
    assert tenta("4.9") == (True, []) and d.comando("N 8") == "OK", msgs
    # a identidade das músicas gravadas vem na resposta ao "?" (o firmware 4.5 não manda)
    from display import identidade_das_musicas
    assert [identidade_das_musicas(r) for r in ("OK UPSON188 4.6 calibrado=1 musicas=33447", "OK UPSON188 4.5 calibrado=1",
                                                  "OK UPSON188 4.6 calibrado=1 musicas=x")] == [33447, None, None]
    assert d.musicas_id is None
    # outro aparelho na USB (impressora 3D, outro Arduino) que não responde: abrir a porta o reinicia, então é chamado
    # uma vez só, e de novo depois de sair e voltar à USB (o /dev é recriado)
    import display as modulo
    MUDO = f"/tmp/upson-mudo-{os.getpid()}"
    def mudo():
        mm, ee = pty.openpty(); tty.setraw(ee)
        if os.path.islink(MUDO): os.unlink(MUDO)
        os.symlink(os.ttyname(ee), MUDO); return mm, ee
    def ouviu(mm):
        n = 0
        os.set_blocking(mm, False)
        try:
            while True: n += len(os.read(mm, 4096))
        except (BlockingIOError, OSError): return n
    original = modulo.portas_possiveis
    modulo.portas_possiveis = lambda serie=None: [MUDO]
    try:
        mm, ee = mudo(); outro = Display(None, msgs.append); apertos = []; outro._aperta_reset = lambda: apertos.append(1)
        assert not outro.conectar() and ouviu(mm) > 0 and apertos == [1], msgs
        outro.proxima_tentativa = 0
        assert not outro.conectar() and ouviu(mm) == 0 and apertos == [1], "chamou de novo o aparelho que não é o display"
        assert "nenhuma placa respondeu" in outro.ultimo_erro, outro.ultimo_erro
        mm2, ee2 = mudo(); outro.proxima_tentativa = 0          # saiu e voltou à USB
        assert not outro.conectar() and ouviu(mm2) > 0 and apertos == [1, 1], "religado, devia ser chamado de novo"
        for f in (mm, ee, mm2, ee2): os.close(f)
    finally:
        modulo.portas_possiveis = original
        if os.path.islink(MUDO): os.unlink(MUDO)
    # versões do firmware: a principal igual e a secundária no mínimo a que o serviço pede (sobre.FIRMWARE)
    p, q = sobre.FIRMWARE
    servem = (f"{p}.{q}", f"{p}.{q + 4}", f"{p}.{q + 10}")
    nao = (f"{p}.{q - 1}", f"{p - 1}.9", f"{p + 1}.0", "?", str(p))
    assert [firmware_serve(v) for v in servem + nao] == [True] * 3 + [False] * 5
    print("reconexão ok:", *msgs, sep="\n  ")
finally:
    os.unlink(LINK)
