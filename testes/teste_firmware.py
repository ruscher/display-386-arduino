#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Testa o programa do Arduino.

  teste_firmware.py              no Arduino virtual: não precisa da placa e confere também as correntes
  teste_firmware.py --placa      no Arduino de verdade. Antes, SOLTE os fios das barrinhas e pare o serviço
                                 (systemctl --user stop upson). Nada é gravado na EEPROM.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import serial

os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="upson-sem-config-")     # as músicas do projeto, não as do usuário

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "servico"))
import animacoes as an
import arduino_virtual
import musicas
from display import portas_possiveis

PLACA = "--placa" in sys.argv
v = None if PLACA else arduino_virtual.Virtual()
s = serial.Serial(portas_possiveis()[0] if PLACA else v.porta, 115200, timeout=2)
falhas = total = 0
PINOS = [*range(2, 9), *range(11, 19)]
SOM = {9, 10}         # o speaker: parado, os dois pinos ficam em 0 V
LIMITE = 40           # mA por pino, do manual do ATmega328P


def cmd(c):
    s.write((c + "\n").encode())
    return s.readline().decode(errors="replace").strip()


def confere(nome, cond, info=""):
    global falhas, total
    total += 1
    if not cond:
        falhas += 1
        print("FALHA", nome, info)


def campos(c):
    return dict(p.split("=") for p in cmd(c).split()[1:])


def alvo():
    return int(campos("G")["alvo"], 16)


def pinos():
    time.sleep(0.6)
    return dict(zip(range(2, 20), cmd("E").split()[1:]))


def acesos(medida, baixo=True):
    return {p for p, x in medida.items() if x != "-" and (int(x) > 1 if baixo else int(x) < 99)}


def espera(cond, seg):
    fim = time.time() + seg
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.05)
    return False


if v: v("reiniciar")
confere("partida", s.readline().startswith(b"OK UPSON188 4."))
config = cmd("Q")
for ruim in ("A 999", "A", "A x", "P 101", "P -1", "P 5 99", "N 200", "T 1", "T 20", "T 9", "T 10", "T 19", "M 0 9", "M 0 10",
             "M 0 19", "S 99", "U 2", "V 101", "O 2", "M 15 2", "M 0 1", "M 0 20", "B 0", "B 64", "C 2", "C 0", "Z 2", "R 2",
             "D 2", "K", "K 200", "K 40 2", "H", "X 8000", "X 1FFFF", "X zz", "F", "F 999", "Y 1", "Y 5 0", "Y 1 1 2", "J", "J 0 0", "J 10 1", "J 1 16", "J 1 2 3", "= 300 1", "= 300 1 3F", "= 300 1 3F8", "= 300 1 3FFF", "= 10 1 3F3F", "= 300 1 3g3F",
             "= 300 1 " + "3F" * 49, "! 1", "w", "x" * 180, "#", "# 2 003F00", "# 0 3F", "# 0 003F", "# 0 00803F", "# 0 " + "3F" * 33, "# 0 3g3F00",
             "B 5 9", "N 5 lixo", "A 3 2 7", "M 0 2 3", "V 50 1", "S 0 1", "R 1 1", "K 40 1 1", "P 5 1 1", "U 1 0", "Z 1 1"):   # nada pode sobrar
    confere("recusa " + ruim[:10], cmd(ruim).startswith("ERR"), ruim)
confere("config intacta", cmd("Q") == config)
for n in range(200):
    cmd(f"N {n}")
    confere(f"N {n}", alvo() == an.num(n)[0])
for i, nome in enumerate(an.NOMES):
    confere("A " + nome, cmd(f"A {i} 0") == "OK")
    e = campos("G")
    confere("quadro " + nome, e["anim"] == str(i) and int(e["alvo"], 16) == an.ANIMACOES[nome][1][int(e["quadro"])][0], e)

# ---- progresso: abre com a animação pedida, depois o número, que acompanha e pisca no 100
i = an.NOMES.index("copiando")
cmd("N"); cmd(f"P 40 {i}")
confere("progresso abre com a animação", campos("G")["anim"] == str(i) and alvo() in [m for m, _ in an.ANIMACOES["copiando"][1]])
confere("progresso chega a 40", espera(lambda: alvo() == an.num(40)[0], 3), alvo())
cmd(f"P 43 {i}")
confere("progresso acompanha", espera(lambda: alvo() == an.num(43)[0], 1), alvo())
confere("a animação volta de tempos em tempos", espera(lambda: alvo() not in (an.num(43)[0], 0), 7))
cmd(f"P 100 {i}")
vistos = set(); espera(lambda: vistos.add(alvo()) or False, 5)
confere("100 pisca", {an.num(100)[0], 0} <= vistos, vistos)

cmd("N"); cmd("P 30"); confere("a abertura padrão é a barra de um lado para o outro", campos("G")["anim"] == str(an.NOMES.index("pingue")))

# ---- música do PC: dança sozinha até chegarem as alturas
cmd("N 50"); cmd("Y 4 4 1"); confere("altura fora da música é ignorada", alvo() == an.num(50)[0] and campos("G")["modo"] == "3")
cmd("Y"); e = campos("G"); confere("música: dança sozinha", e["modo"] == "5" and e["anim"] == str(an.NOMES.index("equalizador")), e)
cmd("Y 4 0 1"); confere("música: alturas do PC", alvo() == 0x7F | 0x08 << 7 | 0x4000, hex(alvo()))
cmd("Y 0 2"); confere("música: sem pancada", alvo() == 0x08 | 0x5C << 7, hex(alvo()))
confere("música: sem novidades, volta a dançar sozinha", espera(lambda: alvo() != 0x08 | 0x5C << 7, 2) and campos("G")["modo"] == "5")

# ---- despedida: passa uma vez, apaga, e o silêncio do PC não traz o show
cmd("S 0"); confere("despedida", cmd(f"F {an.NOMES.index('bye')}") == "OK" and campos("U")["musica"] == "-1" and campos("G")["modo"] == "1")
confere("despedida: apaga no fim", espera(lambda: campos("G")["modo"] == "3" and alvo() == 0, an.duracao("bye") + 1), campos("G"))
time.sleep(16.5); confere("despedida: continua apagado", campos("G")["modo"] == "3" and alvo() == 0, campos("G"))
confere("despedida: o \"?\" não acorda", cmd("?").startswith("OK UPSON188") and campos("G")["modo"] == "3" and alvo() == 0, campos("G"))
cmd("N 7"); confere("despedida: um pedido novo acorda", alvo() == an.num(7)[0])
# o reboot deixa a placa no "Bye"; um serviço que recusa a versão gravada só sabe mandar "I" (existe desde o 4.2)
cmd(f"F {an.NOMES.index('bye')}"); espera(lambda: campos("G")["modo"] == "3" and alvo() == 0, an.duracao("bye") + 1)
confere("despedida: \"I\" volta ao show", cmd("I") == "OK" and campos("G")["modo"] == "0" and espera(lambda: alvo() != 0, 2), campos("G"))

# ---- temperatura
cmd("K 42")
confere("temperatura: °C", campos("G")["modo"] == "4" and espera(lambda: alvo() == an.txt("°C")[0], 3))
confere("temperatura: número", espera(lambda: alvo() == an.num(42)[0], 4), alvo())
cmd("K 43"); confere("temperatura muda sem recomeçar", espera(lambda: alvo() == an.num(43)[0], 0.5), alvo())
cmd("K 91 1"); vistos = set(); espera(lambda: vistos.add(alvo()) or False, 5)
confere("alerta pisca e mostra fogo", {an.num(91)[0], 0} <= vistos and len(vistos) > 6, vistos)

# ---- show de ocioso: variado, com a temperatura no meio, e sem repetir antes de passar por tudo
cmd("H 47"); cmd("I"); vistas, temperatura, fim = [], False, time.time() + 45
while time.time() < fim:
    e = campos("G"); a = an.NOMES[int(e["anim"])]
    if not vistas or vistas[-1] != a: vistas.append(a)
    temperatura |= e["alvo"] == f"{an.num(47)[0]:X}"; time.sleep(0.1)
semgraus = [x for x in vistas if x != "graus"]
confere("show varia e não repete", len(semgraus) >= 5 and len(set(semgraus)) == len(semgraus), vistas)
confere("show mostra a temperatura", temperatura and "graus" in vistas, vistas)
cmd(f"A {an.NOMES.index('janela')} 1"); confere("uma vez -> ocioso", espera(lambda: campos("G")["modo"] == "0", 1.5))
cmd("N 188"); time.sleep(17); confere("PC mudo -> ocioso", campos("G")["modo"] == "0")

# ---- nível elétrico de cada pino
cmd("Z"); cmd("N 188"); m = pinos()
confere("sem calibrar, nenhuma barrinha é acionada", all(x == "-" for p, x in m.items() if p not in SOM), m)
cmd("O 1")
for n in (0, 1, 8, 45, 100, 166, 188, 199):
    cmd(f"N {n}"); m = pinos()
    confere(f"pinos N {n}", acesos(m) == {PINOS[i] for i in range(15) if an.num(n)[0] >> i & 1} | SOM, m)
confere("speaker sempre em 0 V e A5 (turbo) nunca é saída", m[9] == m[10] == "100" and m[19] == "-", m)
cmd("N"); m = pinos(); confere("apagado", acesos(m) == SOM, m)
cmd("B 20"); cmd("N 188"); fraco = pinos(); cmd("B 63"); forte = pinos()
confere("brilho", int(fraco[2]) < int(forte[2]) / 4, (fraco, forte)); confere("brilho cheio", int(forte[2]) >= 95, forte)
cmd("R 1"); cmd("C 0"); cmd("N 1"); m = pinos(); confere("catodo comum", acesos(m, False) == {12, 13}, m); cmd("C 1"); cmd("R 0")
cmd("M 14 11"); cmd("M 0 255"); cmd("N 188"); m = pinos()
confere("fio compartilhado e barrinha ausente", m[2] == "-" and m[18] == "-" and int(m[11]) > 80, m)
cmd("T 5"); m = pinos(); confere("só o pino de teste", {p for p, x in m.items() if x != "-"} == {5, 9, 10}, m); cmd("T")
cmd("Z"); confere("padrão", cmd("Q").endswith("pinos=" + ",".join(map(str, PINOS))), cmd("Q"))

# ---- turbo e música
lista, turbo, _ = musicas.ler(); nomes = list(lista)
cmd("O 1"); cmd("N")
for liga in (1, 0):
    (nome, *_), numero = turbo["turbo_ligado" if liga else "turbo_desligado"]
    cmd(f"U {liga}"); time.sleep(0.2); e = campos("U")
    confere(f"turbo {liga} toca {nome}", e["turbo"] == str(liga) and e["musica"] == str(nomes.index(nome)), e)
    time.sleep(1.6); m = pinos()
    confere(f"turbo {liga} mostra {numero}", acesos(m) - {9, 10} == {PINOS[i] for i in range(15) if an.num(numero)[0] >> i & 1}, m)
for rodada in (1, 2, 3):       # o primeiro toque de cada lado já foi acima
    for liga in (1, 0):
        l = turbo["turbo_ligado" if liga else "turbo_desligado"][0]; cmd(f"U {liga}"); e = campos("U")
        confere(f"turbo {liga} alterna, toque {rodada + 1}", e["musica"] == str(nomes.index(l[rodada % len(l)])), e)
time.sleep(3.3); confere("número do turbo some", acesos(pinos()) <= {9, 10})
cmd("I"); m = pinos(); confere("durante a música, barras dançam", acesos(m) - {9, 10}, m)
for i, nome in enumerate(nomes):
    cmd(f"S {i}"); time.sleep(min(1.2, sum(ms for _, ms in lista[nome]) / 1500))
    confere("tocando " + nome, campos("U")["musica"] == str(i) and int(campos("U")["nota"]) > 0, campos("U"))
i = nomes.index("moneyfornothing"); dur = sum(ms for _, ms in lista["moneyfornothing"]) / 1000
cmd(f"S {i}"); time.sleep(dur - 0.5); confere("ainda tocando", campos("U")["musica"] != "-1"); time.sleep(0.9)
confere("termina sozinha", campos("U")["musica"] == "-1")
confere("silêncio = 0 V", cmd("E").split()[1:][7] == "100")

# ---- a identidade da tabela de músicas: o serviço confere com a do musicas.txt antes de mandar 'S n'
confere("? informa a identidade das músicas gravadas", f" musicas={musicas.identidade(lista, turbo)}" in cmd("?"), cmd("?"))

# ---- o modem discado: o som do próprio Arduino, logo depois das músicas
MODEM = len(nomes)
confere("modem: o número logo depois das músicas", cmd(f"S {MODEM}") == "OK" and campos("U")["musica"] == str(MODEM), campos("U"))
confere("...e depois dele, nada", cmd(f"S {MODEM + 1}").startswith("ERR"))
inicio, trechos = time.time(), set()
while (e := campos("U"))["musica"] == str(MODEM) and time.time() - inicio < 12:
    trechos.add(int(e["nota"])); time.sleep(0.1)
dur = time.time() - inicio
confere("modem: cerca de 9 s, trecho por trecho, e para sozinho", 8 < dur < 10 and len(trechos) > 15 and campos("U")["musica"] == "-1", (dur, sorted(trechos)))
confere("modem: depois, silêncio em 0 V", cmd("E").split()[1:][7:9] == ["100", "100"])
cmd(f"S {MODEM}"); time.sleep(0.5); cmd("S"); confere("modem: S sozinho cala", campos("U")["musica"] == "-1" and cmd("E").split()[1:][7:9] == ["100", "100"])

# ---- bipes de diagnóstico: um longo e três curtos
cmd("N 5"); inicio = time.time(); confere("bipes", cmd("J 1 3") == "OK" and campos("U")["musica"] == "254" and alvo() == an.num(5)[0])
sons, ultima = [], None
while (e := campos("U"))["musica"] == "254" and time.time() - inicio < 6:
    if e["nota"] != ultima: ultima = e["nota"]; sons.append((int(ultima), time.time()))
dur = [round(b[1] - a[1], 1) for a, b in zip(sons, sons[1:])]
confere("um bipe longo e três curtos", len(sons) == 8 and dur[0] >= 0.7 and max(dur[2], dur[4], dur[6]) <= 0.3, (sons, dur))
confere("depois dos bipes, silêncio em 0 V", cmd("E").split()[1:][7:9] == ["100", "100"])

# ---- letreiro livre
msg = [an.simbolo_livre(c)[0] for c in " Oi  "]
confere("letreiro", cmd("= 100 2 " + "".join(f"{x:02X}" for x in msg)) == "OK" and campos("G")["modo"] == "6")
vistos = []; espera(lambda: (not vistos or vistos[-1] != alvo()) and vistos.append(alvo()) or campos("G")["modo"] != "6", 2)
passos = [a | b << 7 for a, b in zip(msg, msg[1:])]
confere("letreiro passa duas vezes e termina", [x for x in vistos if x in passos][:8] == passos * 2 and campos("G")["modo"] == "0", ([hex(x) for x in vistos], [hex(x) for x in passos]))
confere("letreiro do tamanho máximo", cmd("= 60 0 " + "7F" * 48) == "OK" and alvo() == 0x3FFF)

# ---- vigia: trava de propósito; ele reinicia, anota onde foi e não perde a calibração
e = campos("!"); travadas = int(e["travadas"]); confere("saúde", 3500 < int(e["usb"]) < 5600 and int(e["usbmin"]) <= int(e["usb"]) + 60, e)
confere("trava de propósito", cmd("! 9") == "OK"); inicio = time.time()
s.timeout = 4; l = s.readline().decode(errors="replace").strip(); s.timeout = 2
confere("o vigia reinicia em menos de 3 s", l.startswith("OK UPSON188 4.") and time.time() - inicio < 3, (l, time.time() - inicio))
e = campos("!"); confere("e sabe contar o que houve", e["causa"] == "travou" and int(e["travadas"]) == travadas + 1 and e["onde"] == "1" and e["comando"] == str(ord("!")) and int(e["ligado"]) < 3, e)
confere("depois de travar, não passa Hello", campos("G")["anim"] != "0")

if v:     # ------------------------------------------------ circuito, só no Arduino virtual
    def medir(seg=0.6):
        time.sleep(0.15); v("medir"); time.sleep(seg); return v("medir")

    # saúde: botão de reset, energia cortada e tensão da USB caindo
    v("reiniciar"); s.readline(); e = campos("!"); confere("reset não é travamento", e["causa"] == "reset"); n = int(e["partidas"])
    v("reiniciar"); s.readline(); confere("cada partida é contada", int(campos("!")["partidas"]) == n + 1)
    v("desligar"); s.readline(); e = campos("!"); confere("energia cortada zera a conta", e["causa"] == "energia" and e["travadas"] == "0" and e["partidas"] == "1", e)
    v("usb 4200"); time.sleep(1.2); v("usb 5000"); time.sleep(1.2); e = campos("!"); confere("queda de tensão na USB fica anotada", e["usb"] == "5000" and e["usbmin"] == "4200", e)
    confere("...e só conta uma vez", campos("!")["usbmin"] == "5000")

    v("turbo 1"); confere("botão liga", espera(lambda: campos("U")["turbo"] == "1", 1)); time.sleep(0.1)
    cmd("S"); v("repique 400"); time.sleep(0.6)
    confere("repique com a chave ligada é ignorado", campos("U")["musica"] == "-1" and campos("U")["turbo"] == "1", campos("U"))
    v("turbo 0"); confere("botão desliga", espera(lambda: campos("U")["turbo"] == "0", 1)); cmd("S"); time.sleep(3.3)

    for modo, (volts, ohms) in {"sem resistores": (3.3, 0), "com resistores": (5, 330)}.items():
        cmd("Z"); v("fios 1"); v(f"tensao {volts}"); v(f"resistor {ohms}"); cmd(f"R {int(ohms > 0)}")
        fios = arduino_virtual.FIOS
        for p in PINOS:                                  # a calibração: um fio por vez
            confere("T", cmd(f"T {p}") == "OK"); m = medir(0.12)
            confere(f"{modo}: fio {p}", [i for i, x in enumerate(m["barrinhas_ma"]) if x > 0.1] == [fios[p]] and m["pico_ma"] < LIMITE, m)
        cmd("T")
        for p, b in fios.items(): cmd(f"M {b} {p}")
        confere("aciona", cmd("O 1") == "OK")
        pior, medias = 0, []
        for n in (1, 7, 42, 45, 100, 133, 188):
            cmd(f"N {n}"); time.sleep(0.2); m = medir(); pior = max(pior, m["pico_ma"])
            certas = {i for i, x in enumerate(m["barrinhas_ma"]) if x > 0.05}
            confere(f"{modo}: {n} acende as barrinhas certas", certas == {i for i in range(15) if an.num(n)[0] >> i & 1}, m)
            medias += [x for x in m["barrinhas_ma"][:14] if x > 0.05]
        cmd("A 1 0"); pior = max(pior, medir(2)["pico_ma"])
        print(f"{modo}: pico de {pior:.1f} mA por pino (limite {LIMITE}); médias de {min(medias):.1f} a {max(medias):.1f} mA por barrinha")
        confere(f"{modo}: corrente segura", pior < LIMITE * 0.75, pior)
        confere(f"{modo}: visível e parelho", min(medias) > 1.5 and max(medias) / min(medias) < 2.2, (min(medias), max(medias)))

    # sem resistores e com o fio no 5V: tem de recusar, e voltar sozinho quando o fio for corrigido
    cmd("Z"); v("resistor 0"); v("tensao 5"); v("medir")
    confere("5V sem resistores: calibração recusada", "3.3V" in cmd("T 5"))
    cmd("R 1"); confere("com resistores o aviso some", campos("U")["em5v"] == "0"); cmd("R 0")
    cmd("T 5"); v("tensao 3.3"); confere("aviso some ao corrigir o fio", espera(lambda: campos("U")["em5v"] == "0", 2.5)); v("tensao 5")
    confere("5V sem resistores: não aciona", "3.3V" in cmd("O 1") and campos("U")["em5v"] == "1"); m = medir()
    confere("5V sem resistores: sem corrente", max(m["barrinhas_ma"]) < 0.05, m)
    v("tensao 3.3"); confere("fio corrigido: volta sozinho", espera(lambda: campos("U")["saidas"] == "1", 2.5), campos("U"))

    # conferência dos fios (comando L), com o serviço interpretando
    from display import Display
    class Leitor(Display):
        def comando(self, texto): return cmd(texto)
    d = Leitor()
    for com_r, volts in ((0, "3.3"), (1, "5")):
        cmd("Z"); v("resistor 330" if com_r else "resistor 0"); v(f"tensao {volts}"); cmd(f"R {com_r}"); v("medir")
        f = d.fios(bool(com_r)); m = v("medir")
        confere(f"fios certos, R {com_r}", f == {p: "barrinha" if com_r or p >= 14 else "incerto" for p in PINOS}, f)
        confere("conferir fios: corrente segura", m["pico_ma"] < LIMITE, m)
        for p in (3, 6, 8, 12, 14, 16, 18): v(f"erro {p} 1")          # o engano real de 16/12: terra comum da placa
        v("erro 2 2"); f = d.fios(bool(com_r))
        confere(f"fios errados, R {com_r}", f == {p: "comum" if p in (3, 6, 8, 12, 14, 16, 18) else "barrinha" if p >= 14 or com_r and p != 2
            else "solto" if com_r else "incerto" for p in PINOS}, f)
        for p in PINOS: v(f"erro {p} 0")
    v("resistor 0"); cmd("R 1"); confere("acusa a falta de resistor", set(p for p, e in d.fios().items() if e == "sem_resistor") == {14, 15, 16, 17, 18}, d.fios())
    cmd("R 0"); confere("L recusa 5V sem resistores", "3.3V" in str(d.fios()))
    # com o display aceso, A0 a A4 são da interrupção do brilho: o L não pode medi-los acesos nem deixá-los soltos
    v("tensao 3.3"); cmd("O 1"); cmd("N 1"); time.sleep(0.2); d.fios(); u, e = campos("U"), cmd("E").split()[1:]
    confere("conferir fios devolve a imagem", u["saidas"] == "1" and u["em5v"] == "0" and "-" not in e[12:17], (u, e)); cmd("O 0")

    # ponta de prova
    cmd("Z"); v("prova nada"); cmd("D 1"); time.sleep(0.2); confere("prova: nada", campos("D")["toca"] == "0", campos("D"))
    for b in (0, 8, 14):
        v(f"prova {b}"); m = medir(0.3)
        confere(f"prova: barrinha {b}", campos("D")["toca"] == "1" and m["barrinhas_ma"][b] > 5 and m["pico_ma"] < LIMITE, m)
    v("prova nada"); time.sleep(0.1); v("prova energia"); time.sleep(0.1); m = medir(0.5)
    confere("prova no 3,3 V: não faz curto", campos("D")["toca"] == "2" and cmd("E").split()[1:][12] == "-", campos("D"))
    # a ponta escorrega de uma barrinha acesa para o 3,3 V: o curto tem de acabar em menos de 2 ms (antes durava até 15)
    v("prova 3"); time.sleep(0.2); v("medir"); v("prova energia"); time.sleep(0.3); m = v("medir")
    confere("prova: escorregou da barrinha para o 3,3 V, curto breve", m["acima_ms"] < 2, m)
    cmd("D 0"); v("fios 1")

    # speaker: ponte (D10) e GND
    for ligacao, ponte in ((2, "1"), (1, "0"), (0, "0")):
        cmd("S"); v(f"speaker {ligacao}"); e = campos("U")
        confere(f"speaker {ligacao} reconhecido", e["speaker"] == str(int(ligacao > 0)) and e["ponte"] == ponte, e)
        cmd("O 1"); cmd("N 188"); cmd("S 0"); m = medir(2)
        confere(f"speaker {ligacao}: corrente segura com o display aceso", m["speaker_ma"] < 30 and m["pico_ma"] < LIMITE, m)
        if ligacao: confere("o speaker recebe energia", m["speaker_ma"] > 20, m)
    v("speaker 2"); cmd("S")

    # o modem, gravado do pino: corrente de nota comum, e os tons certos (o apito de quem atende é 2100 Hz)
    import array
    with tempfile.TemporaryDirectory() as pasta:
        arq = f"{pasta}/modem.f32"
        cmd("O 1"); cmd("N 188"); v("medir"); v(f"som {arq}"); cmd(f"S {MODEM}"); time.sleep(9.5); v("som"); m = v("medir")
        confere("modem: corrente segura com o display aceso", m["speaker_ma"] < 30 and m["pico_ma"] < LIMITE, m)
        x = array.array("f"); x.frombytes(Path(arq).read_bytes())
    ini = next(i for i, a in enumerate(x) if a)
    fim = len(x) - next(i for i, a in enumerate(reversed(x)) if a)
    confere("modem: 8,8 s do primeiro ao último som", abs((fim - ini) / 62500 - 8.79) < 0.05, (fim - ini) / 62500)
    def freq(de, ate):          # subidas por segundo, num pedaço de um tom só
        a = x[ini + int(de * 62500):ini + int(ate * 62500)]
        return sum(1 for u, w in zip(a, a[1:]) if u <= 0 < w) / (ate - de)
    f = freq(3.40, 3.70); confere("modem: o apito de quem atende, 2100 Hz", abs(f - 2100) < 25, f)
    def trocas(de, ate):        # quantos tamanhos diferentes de pulso: tom tem poucos, chiado tem muitos
        a, n, tam = x[ini + int(de * 62500):ini + int(ate * 62500)], 0, set()
        for u, w in zip(a, a[1:]):
            n += 1
            if (u > 0) != (w > 0): tam.add(n); n = 0
        return len(tam)
    confere("modem: o fim é chiado, e não tom", trocas(7.0, 7.5) >= 8 and trocas(3.4, 3.9) <= 4, (trocas(7.0, 7.5), trocas(3.4, 3.9)))
    # o volume muda na hora, mesmo com os trechos do modem emendados sem pausa: de 5,72 s ao fim (8,79 s) o timer não
    # para (bong, pshh, FSK, kshhh, kshhh), então só o 'V' pode baixar o som ali. Com o 'V' que só guardava o valor, não baixava
    with tempfile.TemporaryDirectory() as pasta:
        arq = f"{pasta}/volume.f32"
        v(f"som {arq}"); cmd(f"S {MODEM}"); time.sleep(6.5); cmd("V 0"); time.sleep(3); v("som"); cmd("V 100")
        y = array.array("f"); y.frombytes(Path(arq).read_bytes())
    ini = next(i for i, a in enumerate(y) if a)
    def forca(de, ate):
        a = y[ini + int(de * 62500):ini + int(ate * 62500)]
        return sum(abs(u) for u in a) / max(1, len(a))
    confere("V 0 no meio do modem cala na hora", forca(5.85, 6.35) > 0.01 and forca(6.9, 8.6) < forca(5.85, 6.35) / 50,
            (forca(5.85, 6.35), forca(6.9, 8.6)))
    cmd("O 0"); cmd("N")

    # ligar: "Hello" e depois a barra de carregando, até o PC falar. Olha o display, porque perguntar já seria falar
    v("fios 1"); v("tensao 3.3"); v("resistor 0"); cmd("Z")
    for p, b in arduino_virtual.FIOS.items(): cmd(f"M {b} {p}")
    cmd("W"); v("reiniciar"); vistos = []; fim = time.time() + an.duracao("hello") + 14
    while time.time() < fim:
        v("medir"); time.sleep(0.07); m = v("medir")["barrinhas_ma"]
        vistos.append((time.time() - fim + an.duracao("hello") + 14, sum(1 << i for i, x in enumerate(m) if x > 1)))
    inicio = {x for t, x in vistos if t < 3}; depois = {x for t, x in vistos if t > an.duracao("hello") + 0.5}
    confere("ao ligar passa Hello", {an.txt("LL")[0], an.txt("Lo")[0]} <= inicio, [hex(x) for x in inicio])
    confere("depois, a barra vai e volta até o PC falar", {0x30, 0x06, 0x300} <= depois and not depois & {an.txt("LL")[0]}
            and all(not x & ~(0x4000 | 0x30 | 0x06 | 0x1800 | 0x300) for x in depois), [hex(x) for x in depois])
    s.reset_input_buffer(); confere("...e obedece ao primeiro comando", cmd("N 5") == "OK" and alvo() == an.num(5)[0])

    # nomes do sistema (os-release): na EEPROM, passam como letreiro no meio da animação e sobrevivem ao reset
    SISTEMA, BASE = an.NOMES.index("sistema"), an.NOMES.index("base")
    nome = an.nome_livre("Big WindowMaker"); passos = [a | b << 7 for a, b in zip(nome, nome[1:]) if a | b]      # o apagado também é de outros quadros
    def letreiro_do_sistema():
        cmd(f"A {SISTEMA} 1"); vistos = []
        espera(lambda: (not vistos or vistos[-1] != alvo()) and vistos.append(alvo()) and False, 3.4)
        return [x for x in vistos if x in passos]
    confere("guarda os nomes", cmd("# 0 " + "".join(f"{x:02X}" for x in nome)) == "OK" and cmd("# 1") == "OK")
    antes = v("medir")["eeprom"]; cmd("# 0 " + "".join(f"{x:02X}" for x in nome)); cmd("# 1")
    confere("o mesmo nome de novo não regrava a EEPROM", v("medir")["eeprom"] == antes, (antes, v("medir")["eeprom"]))
    confere("o nome passa depois da janela abrindo", letreiro_do_sistema()[:6] == passos[:6], [hex(x) for x in letreiro_do_sistema()])
    v("reiniciar"); time.sleep(0.5); s.reset_input_buffer()
    confere("o nome sobrevive ao reset", letreiro_do_sistema()[:6] == passos[:6])
    cmd(f"A {BASE} 1"); time.sleep(0.25)
    confere("sem o nome da base, a animação o pula", alvo() == an.FELIZ[0], hex(alvo()))
    confere("# n sozinho apaga", cmd("# 0") == "OK" and not letreiro_do_sistema())
    cmd("I"); time.sleep(4); confere("show sem nenhum nome continua andando", cmd("?").startswith("OK UPSON188") and campos("G")["modo"] == "0")

    # EEPROM: calibrado uma vez, acende sozinho depois de desligar e ligar
    for p, b in arduino_virtual.FIOS.items(): cmd(f"M {b} {p}")
    confere("grava", cmd("W") == "OK"); antes = cmd("Q"); v("reiniciar"); time.sleep(0.5); s.reset_input_buffer()
    confere("a calibração sobrevive ao reset", cmd("Q") == antes and "calibrado=1" in antes and campos("U")["saidas"] == "1", cmd("Q"))
    cmd("Z 1"); v("reiniciar"); time.sleep(0.5); s.reset_input_buffer(); confere("Z 1 apaga", "calibrado=0" in cmd("Q"), cmd("Q"))
    v.fechar()
else:
    cmd("S"); cmd("Z"); s.dtr = False; time.sleep(0.2); s.dtr = True     # reinicia: volta a valer o que está gravado

print(f"{total - falhas}/{total} testes passaram")
sys.exit(bool(falhas))
