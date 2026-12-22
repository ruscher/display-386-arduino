#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Testa os diagnósticos com discos, sensores e mensagens do kernel de mentira. Não usa o Arduino nem estraga nada."""
import os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "servico"))
import animacoes as an
import diagnostico as d
REGISTRO = {}       # (pid, nome) -> a saída do journalctl; nada aqui depende dos travamentos deste computador
d.registro_do_travamento = lambda pid, nome: REGISTRO.get((str(pid), nome), "")

falhas = total = 0
def confere(nome, cond, info=""):
    global falhas, total
    total += 1; falhas += not cond
    print("ok   " if cond else "FALHA", nome, info if not cond else "")

AJUSTES = {"repetir_minutos": 30, "critica": 90, "disco_alerta": 90, "ignorar_servicos": ["nmb"]}
tmp = tempfile.TemporaryDirectory(); T = Path(tmp.name)
def escreve(caminho, texto): c = T / caminho; c.parent.mkdir(parents=True, exist_ok=True); c.write_text(str(texto))
def memoria(livre, troca): escreve("proc/meminfo", f"MemTotal: 1000 kB\nMemAvailable: {livre} kB\nSwapTotal: 1000 kB\nSwapFree: {troca} kB\nHugePages_Total: 0\n")
def nova(**a): return d.Saude({**AJUSTES, **a}, escutar=False, proc=T / "proc", hwmon=T / "hwmon", cpu=T / "cpu", blocos=T / "blocos")
nomes = lambda s: {x["nome"] for x in s.lista()}

# ---- códigos: únicos, contáveis, e todos cabem no display e no Arduino
confere("códigos únicos", len(d.POR_CODIGO) == len(d.CODIGOS))
confere("um bipe curto sozinho é só 'tudo certo'", (0, 1) not in map(d.bipes, d.CODIGOS))
confere("bipes iguais ao código", all(d.bipes(n) == (c.codigo[0] == "F", int(c.codigo[1])) for n, c in d.CODIGOS.items()))
for n, c in d.CODIGOS.items():
    confere(f"{c.codigo} cabe no letreiro", len(an.texto_livre(c.texto)) < an.LETRAS_MAX and all(x == " " or any(an.simbolo_livre(x)) for x in c.texto), c.texto)
confere("texto enorme é cortado", len(an.texto_livre("w" * 300)) == an.LETRAS_MAX)
confere("acentos e símbolos estranhos não quebram", an.texto_livre("ção") == an.texto_livre("cao") and an.texto_livre("\u65e5\U0001f600") == [0] * 5)

# ---- mensagens do kernel
escreve("disco/sda/removable", 0); escreve("disco/sda/sda2/partition", 2); escreve("disco/sdb/removable", 1); (T / "blocos").mkdir()
for n, para in (("sda", "sda"), ("sda2", "sda/sda2"), ("sdb", "sdb")): (T / "blocos" / n).symlink_to(T / "disco" / para)
for linha, esp, det in (
        ("I/O error, dev sda, sector 123456 op 0x0:(READ) flags 0x80700", "disco_defeito", "sda"), ("Buffer I/O error on dev sda2, logical block 5, async page read", "disco_defeito", "sda2"),
        ("critical medium error, dev sda, sector 99", "disco_defeito", "sda"), ("BTRFS error (device sda2): bdev /dev/sda2 errs: wr 0, rd 1", "disco_defeito", "sda2"),
        ("BTRFS critical (device sda2 state E): corrupt leaf", "disco_defeito", "sda2"), ("EXT4-fs error (device sda2): ext4_find_entry:1455", "disco_defeito", "sda2"),
        ("I/O error, dev sdb, sector 1", None, ""), ("I/O error, dev sdz, sector 1 (já foi tirado)", None, ""),
        ("mce: [Hardware Error]: Machine check events logged", "hardware", ""), ("CPU0: Core temperature is above threshold, cpu clock is throttled (total events = 1)", "temperatura_critica", ""),
        ("Out of memory: Killed process 4242 (firefox) total-vm:1kB", "sem_memoria", "firefox"), ("Memory cgroup out of memory: Killed process 1 (Web Content) total-vm", "sem_memoria", "Web Content"),
        ("usb 1-1.4: device not accepting address 9, error -71", "usb", "usb 1-1.4"), ("usb usb1-port4: unable to enumerate USB device", "usb", "usb1-port4"),
        ("gimp[3011]: segfault at 1 ip 00007f sp 00007f error 4 in libc.so.6", "programa", "gimp"), ("traps: Web Content[99] general protection fault ip:1 sp:2 error:0 in x", "programa", "Web Content"),
        ("Process 30815 (python3) of user 1000 dumped core.", "programa", "python3"),
        ("usb 1-1.2: USB disconnect, device number 3", None, ""), ("BTRFS info (device sda2): using crc32c", None, ""), ("ata2.00: failed to resume link (SControl 0)", None, ""),
        ("RAS: Correctable Errors collector initialized.", None, ""), ("#0  0x00007f14986baefa n/a (libc.so.6 + 0xbaefa)", None, ""), ("MCE: In-kernel MCE decoding enabled.", None, "")):
    s = nova(); s.linha_do_nucleo(linha); l = s.lista()
    confere(f"kernel: {linha[:48]}", (not l) if esp is None else (len(l) == 1 and l[0]["nome"] == esp and l[0]["detalhe"] == det), l)

for prog in ("gfxtest", "glxtest", "vulkantest"):      # sondas do Firefox: fecham sozinhas de propósito
    s = nova(); s.linha_do_nucleo(f"{prog}[77]: segfault at 0 ip 1 sp 2 error 4 in libGL.so"); confere(f"kernel: sonda {prog} não conta", not s.lista(), s.lista())
s = nova(ignorar_programas=["wlmaker_test"]); s.linha_do_nucleo("Process 9 (wlmaker_test) of user 1000 dumped core."); s.linha_do_nucleo("Process 10 (gimp) of user 1000 dumped core.")
confere("ignorar_programas: só o programa da lista fica de fora", [x["detalhe"] for x in s.lista()] == ["gimp"], s.lista())
# programa de teste compilado numa pasta temporária: quebrar faz parte do trabalho, não é problema do computador
(T / "proc/4242").mkdir(parents=True, exist_ok=True); (T / "proc/4242/exe").symlink_to("/tmp/obra/build/tests/wlmaker_test")
(T / "proc/4343").mkdir(parents=True, exist_ok=True); (T / "proc/4343/exe").symlink_to("/usr/bin/yad")
(T / "proc/4242/comm").write_text("wlmaker_test\n"); (T / "proc/4343/comm").write_text("yad\n")
s = nova(); s.linha_do_nucleo("wlmaker_test[4242]: segfault at 0 ip 0 sp 0 error 4 in wlmaker_test[1000+2000]")
confere("programa rodando de /tmp não conta", s.lista() == [], s.lista())
s.linha_do_nucleo("Process 4343 (yad) of user 1000 dumped core.")
confere("...o de /usr/bin, sim", [x["detalhe"] for x in s.lista()] == ["yad"], s.lista())
confere("executável de um processo que já sumiu e não está no registro: não se sabe", d.executavel(999999999, "x", T / "proc") == "")
# o processo já sumiu: vale o registro do systemd-coredump (falso aqui, para não depender deste computador)
REGISTRO.update({("5151", "bancada"): '{"COREDUMP_EXE": "/tmp/obra/bancada"}',
                 ("5252", "editor"): '{"COREDUMP_EXE": "/usr/bin/editor"}',
                 ("5353", "nome"): '{"COREDUMP_EXE": [47, 116, 109, 112, 47, 110, 255]}'})
s = nova(); s.linha_do_nucleo("bancada[5151]: segfault at 0 ip 0 sp 0 error 4 in bancada[1000+2000]")
confere("registro: travou de /tmp e já sumiu, não conta", s.lista() == [], s.lista())
s.linha_do_nucleo("Process 5252 (editor) of user 1000 dumped core.")
confere("registro: travou de /usr/bin e já sumiu, conta", [x["detalhe"] for x in s.lista()] == ["editor"], s.lista())
confere("registro: caminho que não é UTF-8 vem em bytes e é lido", d.executavel(5353, "nome", T / "proc").startswith("/tmp/"))
(T / "proc/5454").mkdir(parents=True, exist_ok=True); (T / "proc/5454/exe").symlink_to("/tmp/obra/x")
(T / "proc/5454/comm").write_bytes("abcdefghijklmn".encode() + "é".encode()[:1] + b"\n")
confere("nome cortado no meio de uma letra acentuada não derruba a leitura", d.executavel(5454, "abcdefghijklmné", T / "proc") == "")
# relendo as mensagens ao entrar: o número do gimp que travou já é de um teste em /tmp; o nome não bate, então conta
(T / "proc/4545").mkdir(parents=True, exist_ok=True); (T / "proc/4545/exe").symlink_to("/tmp/obra/teste"); (T / "proc/4545/comm").write_text("teste\n")
s = nova(); s.linha_do_nucleo("gimp[4545]: segfault at 0 ip 0 sp 0 error 4 in libgimp.so[1000+2000]")
confere("número reaproveitado por outro processo: o travamento antigo conta", [x["detalhe"] for x in s.lista()] == ["gimp"], s.lista())

# ---- memória: três leituras ruins seguidas, e só passa quando melhora de verdade
s = nova(); memoria(500, 900); s.verificar(); confere("memória boa", "memoria" not in nomes(s))
memoria(80, 50); s.verificar(); s.verificar(); confere("memória: um pico não conta", "memoria" not in nomes(s)); s.verificar(); confere("memória cheia", "memoria" in nomes(s))
memoria(110, 50); s.verificar(); confere("memória: continua até folgar", "memoria" in nomes(s)); memoria(300, 50); s.verificar(); confere("memória: passou", "memoria" not in nomes(s))
memoria(80, 900); [s.verificar() for _ in range(4)]; confere("pouca memória, mas com troca sobrando, não alerta", "memoria" not in nomes(s)); memoria(500, 900)

# ---- discos
class Disco:
    f_blocks, f_bfree, f_bavail, f_frsize, f_flag = 1000, 500, 500, 1 << 20, 0
real = os.statvfs
def disco(livre, flag=0, blocos=100000):
    x = Disco(); x.f_blocks, x.f_bfree, x.f_bavail, x.f_flag = blocos, livre, livre, flag; os.statvfs = lambda p: x; s.verificar(); os.statvfs = real; return nomes(s) & {"disco_cheio", "disco_quase", "disco_protegido"}
for livre, flag, esp in ((50000, 0, set()), (8000, 0, {"disco_quase"}), (1000, 0, {"disco_cheio"}), (50000, 0, set()), (50000, os.ST_RDONLY, {"disco_protegido"}), (50000, 0, set())):
    confere(f"disco com {livre / 1000:.0f}% livre{', só leitura' if flag else ''}", (r := disco(livre, flag)) == esp, r)
confere("o disco de verdade é lido", (s.verificar() or True) and "disco_protegido" not in nomes(s), s.lista())

# ---- ventoinha, calor e freada do processador
escreve("cpu/cpu0/thermal_throttle/package_throttle_count", 7); s = nova()
s.PASTAS, s.servicos_em = (), float("inf")      # só ventoinha e calor: o disco e os serviços deste computador não entram
escreve("hwmon/hwmon0/fan1_input", 1200); escreve("hwmon/hwmon0/fan2_input", 0); [s.verificar() for _ in range(4)]; confere("conector de ventoinha vazio não conta", "ventoinha" not in nomes(s))
escreve("hwmon/hwmon0/fan1_input", 0); [s.verificar() for _ in range(3)]; confere("ventoinha parada", s.lista()[0]["nome"] == "ventoinha" and s.lista()[0]["detalhe"] == "fan1", s.lista())
escreve("hwmon/hwmon0/fan1_input", 900); s.verificar(); confere("ventoinha voltou", not nomes(s))
[s.temperatura(g) for g in (92, 92)]; confere("calor: um pico não conta", not nomes(s)); s.temperatura(92); confere("temperatura crítica", nomes(s) == {"temperatura_critica"})
s.temperatura(87); confere("calor: espera esfriar 5 graus", nomes(s) == {"temperatura_critica"}); s.temperatura(84); confere("calor: passou", not nomes(s))
s.verificar(); confere("freadas antigas não contam", not nomes(s))
escreve("cpu/cpu0/thermal_throttle/package_throttle_count", 8); s.verificar(); confere("processador freou por calor", nomes(s) == {"temperatura_critica"})
s.temperatura(40); confere("...e o aviso não some na leitura seguinte", nomes(s) == {"temperatura_critica"})

# ---- serviços
saida = ["nmb.service loaded failed failed X\n"]; d._roda = lambda *c: "timeout\n" if "show" in c else "" if "--user" in c else saida[0]
s = nova(); s._servicos(); confere("serviço ignorado", not nomes(s)); saida[0] += "cups.service loaded failed failed X\n"; s.servicos_em = 0; s._servicos(); confere("serviço falhou", s.lista()[0]["detalhe"] == "cups")
f = s.fazer("servico", "cups"); confere("...com o motivo e o nome de verdade", "O cups demorou demais" in f and "systemctl status cups." in f and '"cups" em ignorar_servicos' in f and "NOME" not in f, f)
confere("...sem o nome, o conselho geral", s.fazer("servico", "outro") == d.CODIGOS["servico"].fazer and s.fazer("rede") == d.CODIGOS["rede"].fazer)
s.novidades(); saida[0] += "sshd.service loaded failed failed X\n"; s.servicos_em = 0; s._servicos(); confere("mais um serviço: avisa de novo", s.novidades() == [("servico", "cups, sshd")])
saida[0] = ""; s.servicos_em = 0; s._servicos(); confere("serviço voltou", not nomes(s) and not s.falhas)
d._roda = lambda *c: "exit-code\n" if "show" in c else "meu.service loaded failed failed X\n" if "--user" in c else ""
s = nova(); s._servicos(); f = s.fazer("servico", "meu"); confere("serviço do usuário: comando com --user", "O meu terminou com erro" in f and "systemctl --user status meu." in f, f)
# o systemd escreve o "-" do nome como \x2d: aparece legível, ignorar aceita os dois jeitos, e o comando usa o nome dele, entre aspas
d._roda = lambda *c: "exit-code\n" if "show" in c else "app-nm\\x2dapplet@autostart.service loaded failed failed X\napp-picom@autostart.service loaded failed failed X\n" if "--user" in c else ""
s = nova(); s._servicos(); f = s.fazer("servico", "app-nm-applet@autostart")
confere("nome escapado do systemd fica legível", s.lista()[0]["detalhe"] == "app-nm-applet@autostart, app-picom@autostart" and "systemctl --user status 'app-nm\\x2dapplet@autostart'." in f, (s.lista(), f))
s.a["ignorar_servicos"] = ["app-nm-applet@autostart", "app-picom@autostart.service"]; s.servicos_em = 0; s._servicos(); confere("...e ignorar aceita o nome legível", not nomes(s), s.lista())
s.a["ignorar_servicos"] = ["app-nm\\x2dapplet@autostart"]; s.servicos_em = 0; s._servicos(); confere("...ou o escapado", s.lista()[0]["detalhe"] == "app-picom@autostart", s.lista())

# ---- Arduino
placa = lambda **k: {"ligado": 100, "causa": "reset", "travadas": 0, "onde": "música", "comando": "S", "usb": 5000, "usb_min": 5000, "reinicios": 0, **k}
s = nova(); s.arduino(placa(travadas=3)); confere("travamento antigo não conta", not nomes(s)); s.arduino(placa(travadas=4, ligado=2)); confere("travou agora", s.lista()[0]["detalhe"] == "travou em: música, comando S", s.lista())
s = nova(); s.arduino(placa()); s.arduino(placa(ligado=2)); confere("cabo recolocado é normal", not nomes(s)); s.arduino(placa(ligado=1, reinicios=1)); confere("reiniciou no meio do uso", "reiniciou" in s.lista()[0]["detalhe"])
s = nova(); s.arduino(placa(reinicios=1)); confere("reiniciou antes da primeira leitura: conta", nomes(s) == {"arduino"})
s = nova(); s.arduino(placa(reinicios=1, travadas=1, causa="travou")); confere("travou antes da primeira leitura: conta", "travou em" in s.lista()[0]["detalhe"])
s = nova(); s.arduino(placa()); s.arduino(placa(usb_min=4700)); confere("oscilação pequena é normal", not nomes(s)); s.arduino(placa(usb_min=4300)); confere("energia da USB caiu", "4.3 V" in s.lista()[0]["detalhe"], s.lista()); s.arduino(None); confere("placa sem resposta não quebra", s.placa["usb_min"] == 4300)

# ---- quando avisar
relogio = [1000.0]; d.time = type("T", (), {"monotonic": staticmethod(lambda: relogio[0]), "time": time.time})
s = nova(); s.marcar("rede"); s.marcar("disco_cheio", "x"); confere("graves primeiro", [n for n, _ in s.novidades()] == ["disco_cheio", "rede"]); confere("não repete logo", s.novidades() == [])
relogio[0] += 601; confere("grave repete em um terço do tempo", [n for n, _ in s.novidades()] == ["disco_cheio"]); relogio[0] += 1200; confere("os dois repetem", len(s.novidades()) == 2)
confere("calar", s.calar() == 2); relogio[0] += 9999; confere("calado não repete", s.novidades() == []); s.limpar("rede"); s.marcar("rede"); confere("passou e voltou: avisa", s.novidades() == [("rede", "")])
s.marcar("programa", "gimp", 600); s.novidades(); s.marcar("programa", "gimp", 600); confere("o mesmo tombo não conta duas vezes", s.novidades() == []); relogio[0] += 61; s.marcar("programa", "vlc", 600); confere("outro programa: avisa", s.novidades() == [("programa", "vlc")])
s.marcar("programa", "mpv", 600); confere("outro logo em seguida: espera um minuto...", s.novidades() == [] and s.historico[0]["detalhe"] == "mpv"); relogio[0] += 61; confere("...mas não é esquecido", s.novidades() == [("programa", "mpv")])
relogio[0] += 601; s.novidades(); confere("acontecimento sai da lista depois de 10 minutos", "programa" not in nomes(s)); confere("e fica no histórico", any(h["detalhe"] == "gimp" for h in s.historico))
n = len(s.historico); s.repetir(); confere("pedir de novo anuncia, mas não duplica o histórico", s.novidades() and len(s.historico) == n)
s = nova(repetir_minutos=0); s.marcar("rede"); s.novidades(); relogio[0] += 1e6; confere("repetir_minutos = 0: uma vez só", s.novidades() == [])
tmp.cleanup()
print(f"{total - falhas}/{total} testes passaram"); sys.exit(bool(falhas))
