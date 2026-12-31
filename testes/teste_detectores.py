#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Testa os detectores com programas de verdade (abre janelas do zenity/yad por alguns segundos)."""
import os, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "servico"))
import detectores as d

os.environ.pop("NO_AT_BRIDGE", None)
os.environ["UPSON_VE_TESTES"] = "1"     # as janelas daqui levam a marca de teste: o serviço da sua sessão não as acusa
falhas = total = 0
def confere(nome, cond, info=""):
    global falhas, total
    total += 1; falhas += not cond
    print("ok   " if cond else "FALHA", nome, info)

for t, esp in [("Copiando 45%", ("copiando", 45)), ("12.5% - foo", (None, 12)), ("foto.png", None),
               ("150% zoom", None), ("Aguarde... 10 %", ("aguardando", 10))]:
    confere(f"título {t!r}", d.analisa_titulo(t) == esp, d.analisa_titulo(t))

p = d.Processos(); p.ler(); t = time.time()
for _ in range(5): p.ler()
confere("varredura rápida de processos", (time.time() - t) / 5 < 0.05, f"{(time.time() - t) * 200:.1f} ms")

barras, jan = d.BarrasDeProgresso(), d.Janelas()
jan.ler(); time.sleep(0.5)

def olha(seg):
    """Faz o papel do serviço por alguns segundos e devolve tudo o que foi visto."""
    global erro
    vistos, nova, erro = [], False, False
    fim = time.time() + seg
    while time.time() < fim:
        jan.ler(); nova |= jan.nova; erro |= jan.erro
        barras.interessar(*jan.interessantes())
        r = barras.ler()
        if r and (not vistos or vistos[-1] != r): vistos.append(r)
        time.sleep(0.25)
    return vistos, nova

for prog, estado in ((["zenity", "--progress", "--title=Instalando pacote"], "instalando"),
                     (["yad", "--progress", "--title=Teste simples"], "progresso")):
    z = subprocess.Popen(prog, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    z.stdin.write("5\n"); z.stdin.flush()
    vistos, nova = olha(6)
    ate = time.time() + 20      # a primeira janela do zenity pode demorar a abrir (disco frio, máquina ocupada)
    while not vistos and time.time() < ate:
        v, n = olha(1); vistos += v; nova |= n
    confere("barra não é janela de erro", not erro and barras.acontecimentos()[0] == 0)
    for n in range(10, 80, 10):
        z.stdin.write(f"{n}\n"); z.stdin.flush(); vistos += olha(1)[0]
    confere("barra do " + prog[0], any(v[0] == estado and (v[1] or 0) >= 60 for v in vistos), vistos)
    confere("janela nova do " + prog[0], nova)
    for n in (90, 100): z.stdin.write(f"{n}\n"); z.stdin.flush(); olha(1)
    confere("percebe os 100%", barras.acontecimentos()[1] == 1)
    z.kill(); z.wait(); olha(2)
    confere("barra some ao fechar", barras.ler() is None, barras.ler())
z = subprocess.Popen(["zenity", "--progress", "--pulsate", "--title=Aguarde"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
v, ate = [], time.time() + 20      # a janela leva de 3 a 5 s para aparecer com a máquina ocupada
while ("aguardando", None) not in v and time.time() < ate: v += olha(1)[0]
confere("barra de vai-e-vem", ("aguardando", None) in v, v); z.kill(); z.wait()

# janelas de erro, pelo título ou pelo texto de dentro; uma pergunta comum não é erro
M = d.MARCA_DE_TESTE
for args, esp in ((["--error", f"--title=Erro {M}", "--text=Não deu"], True), (["--info", f"--title=Aviso {M}", "--text=A gravação falhou no meio"], True),
                  (["--question", f"--title=Pergunta {M}", "--text=Salvar o arquivo?"], False)):
    z = subprocess.Popen(["zenity", *args], stderr=subprocess.DEVNULL); viu, ate = False, time.time() + (15 if esp else 8)
    while not viu and time.time() < ate: olha(1); viu = erro or bool(barras.acontecimentos()[0])
    confere(f"janela de erro {args[:2]} -> {esp}", viu == esp); z.kill(); z.wait(); olha(1)
for t, esp in (("Erro ao abrir o arquivo", 1), ("Falha na gravação", 1), ("Nenhum erro encontrado", 0), ("Operation failed", 1), ("Terror na floresta", 0), ("0 errors", 0)):
    confere(f"texto de erro {t!r}", bool(d.ERRO.search(t)) == bool(esp))
# o serviço da sua sessão (sem UPSON_VE_TESTES) não acusa as janelas de erro dos testes
del os.environ["UPSON_VE_TESTES"]
try:
    confere("marca de teste: o serviço de verdade ignora", d.de_teste(f"Erro {M}") and not d.de_teste("Erro ao salvar"))
    z = subprocess.Popen(["zenity", "--error", f"--title=Erro {M}", "--text=Falhou de propósito"], stderr=subprocess.DEVNULL); viu, ate = False, time.time() + 8
    while not viu and time.time() < ate: olha(1); viu = erro or bool(barras.acontecimentos()[0])
    confere("janela de erro dos testes não acusa A2 no serviço de verdade", not viu); z.kill(); z.wait(); olha(1)
finally:
    os.environ["UPSON_VE_TESTES"] = "1"
confere("marca de teste: o serviço dos testes vê", not d.de_teste(f"Erro {M}"))
confere("título de página não é erro", d.TITULO_LIVRE.search("firefox") and not d.TITULO_LIVRE.search("zenity"))

with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
    f = Path(tmp) / "grande"
    with open(f, "wb") as h: h.truncate(400 * 1024 * 1024)
    r = os.open(f, os.O_RDONLY)
    c = subprocess.Popen(["dd", f"if={f}", "of=/dev/stdout", "bs=1M"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    c.stdout.read(200 * 1024 * 1024); time.sleep(0.2)
    v = p.ler(); c.stdout.close(); c.wait(); os.close(r)
    confere("cópia com percentual real", v and v[0] == "copiando" and 45 <= v[1] <= 55, v)

    dl = d.Downloads([tmp]); dl.ler()
    q = Path(tmp) / "x.iso.part"; q.write_bytes(b"1"); dl.ler(); q.write_bytes(b"123")
    confere("download crescendo", dl.ler() == ("baixando", None) and not dl.concluidos)
    q.rename(Path(tmp) / "x.iso"); r = dl.ler(); confere("download terminou", r is None and dl.concluidos == 1, (r, dl.concluidos))
    q.write_bytes(b"1"); dl.ler(); q.write_bytes(b"12"); dl.ler(); q.unlink(); r = dl.ler(); time.sleep(.6); n = dl.concluidos; dl.ler()
    confere("download cancelado não comemora", r is None and n == dl.concluidos == 0)
    q.write_bytes(b"1"); q.rename(Path(tmp) / "pequeno.txt"); dl.ler(); confere("download de menos de 1 segundo também conta", dl.concluidos == 1)
    (Path(tmp) / "a").write_bytes(b"1"); (Path(tmp) / "a").rename(Path(tmp) / "b"); dl.ler(); time.sleep(.6); dl.ler(); confere("renomear um arquivo comum não conta", dl.concluidos == 0)
    fora = Path(tmp) / "outra"; fora.mkdir(); g = open(fora / "y.zip.crdownload", "wb"); dl.ver_extras = 0
    dl.ler([os.getpid()]); g.write(b"1"); g.flush(); dl.ler([os.getpid()]); g.write(b"1"); g.flush(); r = dl.ler([os.getpid()]); g.close()
    (fora / "y.zip.crdownload").rename(fora / "y.zip"); dl.ler(); confere("download em outra pasta (Salvar como)", r == ("baixando", None) and dl.concluidos == 1, (r, dl.concluidos))

    # sem inotify (o Linux negou mais um): as pastas ainda são varridas e o fim é o parcial que some deixando o final
    def nega():
        raise OSError(24, "Too many open files")
    sem = Path(tmp) / "sem-inotify"; sem.mkdir(); vigia_de_verdade, d.Vigia = d.Vigia, nega
    try:
        sv = d.Downloads([sem])
    finally:
        d.Vigia = vigia_de_verdade
    sv.ler()
    confere("sem inotify a pasta continua vigiada", isinstance(sv.vigia, d.SemVigia) and os.path.realpath(sem) in sv.vigiadas, sv.vigiadas)
    q = sem / "z.iso.part"; q.write_bytes(b"1"); sv.ler(); q.write_bytes(b"123")
    confere("sem inotify: download crescendo", sv.ler() == ("baixando", None) and not sv.concluidos)
    q.rename(sem / "z.iso"); r = sv.ler(); confere("sem inotify: download terminou", r is None and sv.concluidos == 1, (r, sv.concluidos))
    q = sem / "w.iso.part"; q.write_bytes(b"1"); sv.ler(); q.unlink(); sv.ler(); confere("sem inotify: cancelado não comemora", sv.concluidos == 0)

    # jogos: os do menu, os do Steam; a loja aberta não é jogo
    dorme = Path(tmp) / "jogo-teste"; dorme.write_text("#!/bin/sh\nsleep 30\n"); dorme.chmod(0o755); k = subprocess.Popen([dorme]); time.sleep(2.2)
    x = d.Processos(jogos={"jogo-teste"}); x.ler(); confere("jogo aberto", x.jogando)
    d._Cache.ate = {}; x = d.Processos(); x.ler(); confere("detecção de jogos desligada", not x.jogando); d._Cache.ate = {}
    k.kill(); k.wait()
with tempfile.TemporaryDirectory() as menu:
    os.mkdir(f"{menu}/applications")
    for prog in ("steam", "lutris", "big-remote-play", "jogo-teste"):
        Path(f"{menu}/applications/{prog}.desktop").write_text(f"[Desktop Entry]\nExec={prog} %U\nCategories=Game;\n")
    antes = os.environ.get("XDG_DATA_DIRS"); os.environ["XDG_DATA_DIRS"] = menu
    achados = d.jogos_instalados() & {"steam", "lutris", "big-remote-play", "jogo-teste"}
    if antes is None: del os.environ["XDG_DATA_DIRS"]
    else: os.environ["XDG_DATA_DIRS"] = antes
confere("loja e lançador não são jogo", achados == {"jogo-teste"}, achados)
d._Cache.ate = {}

# ---- sinais do sistema
import json, sinais as S
def aviso(titulo, corpo="", troca=0, app="app", **dicas): return json.dumps({"member": "Notify", "payload": {"data": [app, troca, "", titulo, corpo, [], {k.replace("_", "-"): {"data": v} for k, v in dicas.items()}, -1]}})
for a, esp in ((aviso("Download concluído", "foto.png"), "concluido"), (aviso("Oi", "tudo bem?"), "mensagem"), (aviso("Erro ao montar"), "erro"),
               (aviso("Disco", "a leitura falhou", urgency=2), "erro"), (aviso("Volume", value=40), None), (aviso("Faixa", troca=7), None), ("lixo", None), ("[]", None)):
    confere(f"aviso -> {esp}", S.Avisos.tipo(a) == esp, S.Avisos.tipo(a))
for a, esp, como in ((aviso("Ana Souza", "Reunião amanhã", app="Thunderbird"), "email", "Thunderbird"),
                    (aviso("Ana Souza", "Proposta", desktop_entry="org.gnome.Geary"), "email", "desktop-entry do Geary"),
                    (aviso("Novo e-mail", "Ana: proposta", app="Firefox"), "email", "Gmail no navegador"),
                    (aviso("Ana", "tudo bem?", app="Telegram"), "mensagem", "conversa não é e-mail"),
                    (aviso("Ana", "manda por e-mail", app="Telegram"), "mensagem", "falar de e-mail numa conversa não é e-mail"),
                    (aviso("Erro ao enviar", "sem conexão", app="Thunderbird"), "erro", "erro do Thunderbird é erro"),
                    (aviso("Ana Souza", "Proposta", app="Evolution", desktop_entry="org.gnome.Evolution"), "email", "Evolution"),
                    (aviso("Reunião às 15h", "Sala 2", app="Evolution Reminders", desktop_entry="org.gnome.Evolution-alarm-notify"), "mensagem", "lembrete da agenda do Evolution não é e-mail"),
                    (aviso("Ana", "me manda o gmail", app="WebCord"), "mensagem", "conversa num app de chat com 'web' no nome não é e-mail"),
                    (aviso("Novo e-mail", "Ana: proposta", app="Web", desktop_entry="org.gnome.Epiphany"), "email", "Gmail no GNOME Web"),
                    (aviso("Gmail", "Ana: proposta", app="Chromium"), "email", "Gmail no Chromium")):
    confere(f"aviso -> {esp} ({como})", S.Avisos.tipo(a) == esp, S.Avisos.tipo(a))
# uso do processador: o contador de espera do disco (iowait) pode voltar para trás, e o número não passa de 100
leituras = iter([(1000, 100), (2000, 100), (3000, 50)])      # total, ocioso + espera: a espera caiu 50
cpu = d.Cpu.__new__(d.Cpu); cpu.limite, cpu.segundos, cpu.desde, cpu.uso = 85, 6, None, None
cpu._ler = lambda: next(leituras); cpu.ant = cpu._ler(); cpu.ler(); cpu.ler()
confere("uso do processador nunca passa de 100", 0 <= cpu.uso <= 100, cpu.uso)
# bateria do notebook: avisa uma vez em cada limite, só descarregando; a do mouse sem fio não conta
_pasta_pilhas = tempfile.TemporaryDirectory(); pilhas = Path(_pasta_pilhas.name) / "power_supply"
def pilha(nome, pct, status="Discharging", tipo="Battery", scope=None):
    (pilhas / nome).mkdir(parents=True, exist_ok=True)
    for arq, v in (("type", tipo), ("capacity", pct), ("status", status)) + ((("scope", scope),) if scope else ()):
        (pilhas / nome / arq).write_text(f"{v}\n")
bat = d.Bateria(15, 5, pilhas, a_cada=0)
confere("sem bateria (desktop): nada", bat.ler() is None and bat.pct is None)
pilha("AC", 1, tipo="Mains"); pilha("hidpp_battery_0", 3, scope="Device"); pilha("BAT0", 40)
confere("o carregador e a pilha do mouse não contam", bat.ler() is None and bat.pct == 40, bat.pct)
pilha("BAT0", 15); confere("chegou a 15% descarregando: fraca", bat.ler() == ("fraca", 15))
pilha("BAT0", 12); confere("...uma vez só", bat.ler() is None)
pilha("BAT0", 5); confere("5%: crítica", bat.ler() == ("critica", 5))
pilha("BAT0", 4); confere("...uma vez só também", bat.ler() is None)
pilha("BAT0", 4, "Charging"); bat.ler(); pilha("BAT0", 14); confere("carregou e voltou a descarregar: avisa de novo", bat.ler() == ("fraca", 14))
pilha("BAT0", 10, "Not charging"); confere("ligado na tomada sem carregar: não avisa", bat.ler() is None)
pilha("BAT1", 30); pilha("BAT0", 0); confere("duas baterias: a média", bat.ler() == ("fraca", 15) and bat.pct == 15, bat.pct)
toca = lambda **k: {"corked": False, "mute": False, "properties": {"application.name": "Firefox"}, **k}
confere("som tocando", S.Som.ouvindo([toca()]) and not S.Som.ouvindo([toca(corked=True)]) and not S.Som.ouvindo([toca(mute=True)])
        and not S.Som.ouvindo([toca(properties={"media.role": "event"})]) and not S.Som.ouvindo([]))
fontes = [{"index": 1, "name": "saida.monitor"}, {"index": 2, "name": "microfone"}]
confere("microfone", S.Som.gravando([{"source": 2, "properties": {}}], fontes) and not S.Som.gravando([{"source": 1, "properties": {}}], fontes)
        and not S.Som.gravando([{"source": 2, "properties": {"media.name": "Peak detect"}}], fontes))
import array, math
class B(S.Barras):
    def __init__(self): self.teto, self.media = 60.0, 0.0
b = B(); bloco = lambda e, r: array.array("h", [v for i in range(660) for v in (int(e * math.sin(i * .3)), int(r * math.sin(i * .3)))]).tobytes()
for _ in range(20): b.calcula(bloco(9000, 900))
e, r, _ = b.calcula(bloco(9000, 900)); confere("barras: o lado mais forte fica mais alto", e == 4 and r < 3, (e, r))
confere("barras: silêncio", b.calcula(bloco(0, 0)) == (0, 0, 0)); confere("barras: pancada", [b.calcula(bloco(300, 300)) for _ in range(30)] and b.calcula(bloco(9000, 9000))[2] == 1)
with tempfile.TemporaryDirectory() as tmp:
    def liga(n, v): (Path(tmp) / n).mkdir(); (Path(tmp) / n / "idVendor").write_text(v + "\n")
    liga("1-1", "8087"); u = S.Usb(tmp); confere("usb: nada novo", u.ler() is None); liga("1-2", "0781"); confere("usb: entrou", u.ler() == "usb" and u.ler() is None)
    import shutil; shutil.rmtree(Path(tmp) / "1-2"); confere("usb: saiu", u.ler() == "usb_sai"); liga("1-3", "2341"); confere("usb: o Arduino não conta", u.ler() is None)
    rota = Path(tmp) / "route"; rota.write_text("Iface Dest\neth0 00000000 0101A8C0 0003 0 0 100 0\n"); r = S.Rede(tmp, demora=0)
    confere("rede: começo não avisa", r.ler() is None); rota.write_text("Iface Dest\n"); confere("rede: caiu", r.ler() == "semrede" and r.ler() is None)
    rota.write_text("Iface Dest\neth0 00000000 0101A8C0 0003 0 0 100 0\n"); confere("rede: voltou", r.ler() == "comrede")
confere("não está desligando", S.desligando() is False)
confere("tempo parado", jan.segundos_parado() >= 0, (type(jan).__name__, jan.segundos_parado()))
print(f"{total - falhas}/{total} testes passaram"); sys.exit(bool(falhas))
