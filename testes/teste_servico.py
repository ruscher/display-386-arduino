#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Teste de ponta a ponta: serviço e comando 'upson' de verdade, com o Arduino virtual. Não mexe no serviço
instalado (usa outra porta). Precisa da sessão gráfica e abre uma janela por alguns segundos."""
import http.client
import json
import os
import pty
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import arduino_virtual

RAIZ, PORTA = Path(__file__).resolve().parent.parent, 8199
os.environ.pop("NO_AT_BRIDGE", None)
os.environ["UPSON_VE_TESTES"] = "1"     # o serviço testado vê as janelas marcadas; o da sua sessão, não
# o config.toml e o musicas.txt são os da cópia de teste, nunca os do usuário (~/.config/upson188)
SEM_CONFIG = tempfile.TemporaryDirectory(prefix="upson-sem-config-")
os.environ["XDG_CONFIG_HOME"] = SEM_CONFIG.name
falhas = total = 0


def confere(nome, cond, info=""):
    global falhas, total
    total += 1
    falhas += not cond
    print("ok   " if cond else "FALHA", nome, info if not cond else "", flush=True)


def http_(metodo, caminho, corpo=None, **cab):
    c = http.client.HTTPConnection("127.0.0.1", PORTA, timeout=8)
    c.request(metodo, caminho, corpo, cab)
    r = c.getresponse()
    return r.status, r.read()


def estado():
    # "texto" e "numero" só vêm quando há algo na tela: sem eles, a falha é contada em vez de derrubar o teste
    return {"texto": None, "numero": None, **json.loads(http_("GET", "/api/estado")[1])}


def api(**p):
    st, r = http_("POST", "/api/acao", json.dumps(p), **{"X-Upson": "1"})
    return st, json.loads(r)


def observa(seg):
    v, fim = [], time.time() + seg
    while time.time() < fim:
        e = estado()
        x = (e["estado"], e["progresso"])
        if not v or v[-1] != x:
            v.append(x)
        time.sleep(0.2)
    return v


def upsond_atividade():
    return estado()["atividade"] == "musica"


def espera(cond, seg=3):
    fim = time.time() + seg
    while time.time() < fim:
        if cond():
            return True
        time.sleep(0.1)
    return False


# ---- cópia do projeto com outra configuração, para não tocar na sua
tmp = tempfile.TemporaryDirectory()
T = Path(tmp.name) / "projeto"
T.mkdir()
for d in ("servico", "tutorial", "images", "bin"):
    shutil.copytree(RAIZ / d, T / d, ignore=shutil.ignore_patterns("__pycache__"))
for a in ("musicas.txt", "README.md"):
    shutil.copy(RAIZ / a, T / a)
(T / "baixados").mkdir()
HELLO = Path(os.environ["XDG_RUNTIME_DIR"]) / f"upson-hello-{PORTA}"      # o desta porta, não o do serviço instalado
HELLO.unlink(missing_ok=True)
calado = Path(tmp.name) / "calado"; calado.mkdir()      # o que acontece no computador durante o teste não interessa
(calado / "journalctl").write_text("#!/bin/sh\nexec sleep 3000\n"); (calado / "journalctl").chmod(0o755)
(calado / "perfil").write_text("balanced")             # perfil de energia de mentira: o do computador não muda
(calado / "busctl").write_text(f'''#!/bin/sh
case "$*" in
  *get-property*ActiveProfile*) echo "s \\"$(cat "{calado}/perfil")\\"" ;;
  *set-property*ActiveProfile*) for p; do :; done; printf %s "$p" > "{calado}/perfil" ;;
  *) exec {shutil.which("busctl")} "$@" ;;
esac
'''); (calado / "busctl").chmod(0o755)
perfil = lambda: (calado / "perfil").read_text()
(calado / "gdbus").write_text(f'''#!/bin/sh
case "$*" in *Notifications.Notify*) echo "$*" >> "{calado}/notas"; echo "(uint32 9,)" ;; *) exec {shutil.which("gdbus")} "$@" ;; esac
'''); (calado / "gdbus").chmod(0o755)                # notificações de mentira: nada aparece na sua tela
notas = lambda: (calado / "notas").read_text() if (calado / "notas").exists() else ""
os.environ["PATH"] = f"{calado}:{os.environ['PATH']}"
v = arduino_virtual.Virtual()
v("fios 1")


def configura(ocioso, dormir, alerta=0, musica=False, saude='ignorar_servicos = ["nmb"]\nautoteste = false\ndisco_alerta = 99', outros=""):
    (T / "config.toml").write_text(f'porta = "{v.porta}"\nporta_http = {PORTA}\nocioso_minutos = {ocioso}\ndormir_minutos = {dormir}\n'
                                   f"[temperatura]\nalerta = {alerta}\n[detectar]\nprogramas = false\nprocessador = false\njanela_nova = false\ntela_bloqueada = false\nmicrofone = false\nusb = false\nrede = false\nhora_cheia = false\n"
                                   f"notificacoes = false\nemail = false\nbateria = false\nmusica = {str(musica).lower()}\npastas_de_download = ['{T / 'baixados'}']\n{outros}\n[diagnostico]\n{saude}\n")


def liga():
    p = subprocess.Popen([sys.executable, T / "servico/upsond.py"], stdout=open(T / "log", "a"), stderr=subprocess.STDOUT)

    def pronto():
        try:
            return estado()["conectado"]
        except OSError:
            return False
    confere("serviço conecta ao Arduino", espera(pronto, 20), (T / "log").read_text())
    return p


EM_USO = ("temperatura", "cpu")      # em uso, os dois se revezam


def desliga(p):
    p.terminate()
    confere("serviço encerra limpo", p.wait(10) == 0)


UPSON = str(T / "bin/upson")


def u(*a):
    return subprocess.run([UPSON, *a], capture_output=True, text=True)


try:
    configura(10000, 0)                    # nunca ocioso: mostra a temperatura
    srv = liga()
    confere("primeira vez: Hello", espera(lambda: estado()["estado"] == "hello", 3), estado())
    confere("depois, carregando", espera(lambda: estado()["estado"] == "carregando", 6), estado())
    confere("em uso, mostra a temperatura", espera(lambda: estado()["estado"] in EM_USO, 8), estado())
    confere("...e o uso do processador, revezando", espera(lambda: estado()["estado"] == "cpu", 16) and espera(lambda: estado()["estado"] == "temperatura", 16), estado())
    confere("a temperatura é plausível", 10 < estado()["temperatura"] < 110, estado()["temperatura"])

    # segurança da página
    confere("outro site é barrado (Host)", http_("GET", "/api/estado", Host="site-mau.com")[0] == 403)
    confere("POST sem cabeçalho é barrado", http_("POST", "/api/acao", '{"acao":"auto"}')[0] == 403)
    for p in ("/config.toml", "/tutorial/../config.toml", "/tutorial/%2e%2e/config.toml", "/tutorial/../servico/upsond.py", "/images/"):
        confere("não entrega " + p, http_("GET", p)[0] in (403, 404))
    for ruim in ("x", "[]", '{"acao":5}', '{"acao":"progresso"}', '{"acao":"progresso","valor":true}', '{"acao":"progresso","valor":5,"nome":[1]}',
                 '{"acao":"cal_salvar","pinos":[1],"anodo":1,"resistores":0}', '{"acao":"cal_pino","pino":10}', '{"acao":"cal_prova"}',
                 '{"acao":"estado","nome":["a"]}', "{}"):
        st, r = http_("POST", "/api/acao", ruim, **{"X-Upson": "1"})
        confere("recusa " + ruim, st == 400 or "progresso" in ruim and "[1]" in ruim and st == 200, (st, r))
    api(acao="auto")
    for p in ("index.html", "calibrar.html", "turbo.html", "simulador.html", "diagnostico.html", "animacoes.js", "comum.js", "montagem.js", "estilo.css"):
        confere("página " + p, http_("GET", "/tutorial/" + p)[0] == 200)

    # ponta de prova e calibração, como a página faz
    confere("escolhe sem resistores", api(acao="cal_resistores", valor=0)[0] == 200)
    v("erro 6 1"); v("erro 8 1"); r = api(acao="cal_fios", resistores=0)
    confere("confere os fios", r[0] == 200 and r[1]["fios"]["6"] == r[1]["fios"]["8"] == "comum" and list(r[1]["fios"].values()).count("incerto") == 8 and r[1]["fios"]["14"] == "barrinha", r)
    v("erro 6 0"); v("erro 8 0")
    api(acao="cal_prova", valor=1); v("prova 3"); time.sleep(.2)
    confere("ponta de prova", estado()["prova"] and estado()["prova"]["toca"] == "barrinha", estado()["prova"])
    v("prova energia"); time.sleep(.2); confere("ponta no 3,3 V", estado()["prova"]["toca"] == "energia", estado()["prova"])
    api(acao="cal_prova", valor=0); v("fios 1"); v("tensao 5")
    st, r = api(acao="cal_pino", pino=5); confere("fio no 5V: explica o problema", st == 400 and "3.3V" in r["erro"], r)
    v("tensao 3.3"); seg = {}
    for pino in arduino_virtual.FIOS:
        api(acao="cal_pino", pino=pino); time.sleep(.08); v("medir"); time.sleep(.08)
        m = v("medir")["barrinhas_ma"]; seg[m.index(max(m))] = pino          # "olha" qual barrinha acendeu
    confere("calibração acha os 15 fios", {p: b for b, p in seg.items()} == arduino_virtual.FIOS, seg)
    st, r = api(acao="cal_salvar", anodo=1, resistores=0, pinos=[seg[i] for i in range(15)]); confere("grava", st == 200, r)
    api(acao="cal_numero", valor=123); time.sleep(.6); v("medir"); time.sleep(.3); m = v("medir")["barrinhas_ma"]
    import animacoes as an
    confere("123 aparece certo", sum(1 << i for i, x in enumerate(m) if x > .05) == an.num(123)[0], m)
    api(acao="cal_fim"); confere("volta a trabalhar", espera(lambda: estado()["estado"] in EM_USO and estado()["config"]["calibrado"]))

    # comando upson
    u("progresso", "45"); confere("progresso manual", espera(lambda: estado()["progresso"] == 45))
    u("turbo", "ligado"); time.sleep(.3); e = estado()["sensores"]; confere("turbo toca", e["turbo"] and e["musica"] == "starwars", e)
    confere("turbo: desempenho máximo", espera(lambda: perfil() == "performance", 4), perfil()); confere("...e notifica na tela", espera(lambda: "desempenho máximo" in notas(), 4) and "Display UPSON 188" in notas(), notas()); confere("...e o status conta", espera(lambda: estado()["desempenho"] == "máximo", 6) and "máximo" in u("status").stdout, u("status"))
    u("tocar", "walkoflife"); confere("tocar", espera(lambda: estado()["sensores"]["musica"] == "walkoflife", 1))
    u("parar"); confere("parar", espera(lambda: estado()["sensores"]["musica"] is None, 1)); u("turbo", "desligado"); u("parar")
    confere("turbo desligado: desempenho normal", espera(lambda: perfil() == "balanced", 4), perfil())
    v("turbo 1"); confere("botão de verdade: máximo", espera(lambda: perfil() == "performance", 4), perfil()); v("turbo 0"); confere("...e normal", espera(lambda: perfil() == "balanced", 4), perfil()); u("parar")
    confere("música inexistente", u("tocar", "xyz").returncode != 0)
    u("temperatura"); confere("temperatura manual", espera(lambda: estado()["estado"] == "temperatura" and estado()["manual"]))
    u("rindo"); confere("carinha manual", espera(lambda: estado()["estado"] == "rindo"))
    confere("status", "°C" in u("status").stdout and "3.3V" in u("status").stdout, u("status"))
    u("auto"); confere("volta ao automático", espera(lambda: not estado()["manual"]))
    confere("repassa o código de saída", u("rodar", "sh", "-c", "exit 7").returncode == 7)
    confere("erro aparece", espera(lambda: estado()["estado"] == "erro", 1))
    confere("erro: código A2 com dois bipes", estado()["texto"] == "A2" and estado()["sensores"]["musica"] == "bipes", estado())
    confere("comando inexistente", u("rodar", "naoexiste123").returncode == 127); u("silenciar")

    # terminal de mentira: o percentual impresso pelo comando vai para o display
    saida = []

    def terminal(script):
        pid, fd = pty.fork()
        if pid == 0:
            os.execv(UPSON, [UPSON, "rodar", "sh", "-c", script])
        dados = b""
        try:
            while x := os.read(fd, 1000):
                dados += x
        except OSError:
            pass
        saida.append((os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), dados))
    t = threading.Thread(target=terminal, args=("sleep 1; for i in 10 30 50 70; do echo $i%; sleep 1; done; exit 3",)); t.start()
    vistos = []
    while t.is_alive():
        vistos += observa(0.4)
    vistos += observa(1)
    confere("falha não é comemorada", not any(e == "concluido" for e, _ in vistos + observa(3)), vistos)
    confere("comando calado já anima", ("carregando", None) in vistos, vistos)
    confere("percentual do terminal", ("carregando", 50) in vistos and ("erro", None) in vistos, vistos)
    confere("terminal: saída e código", saida[0][0] == 3 and b"70%" in saida[0][1], saida)
    u("parar"); time.sleep(6)
    confere("sucesso: código", u("rodar", "sh", "-c", "sleep 1").returncode == 0)
    confere("sucesso: Concluído com o Tema da Vitória", espera(lambda: estado()["estado"] == "concluido" and estado()["sensores"]["musica"] == "senna", 2), estado())
    confere("sucesso: depois volta ao normal", espera(lambda: estado()["estado"] in EM_USO, 8), estado()); u("parar")
    u("progresso", "60"); time.sleep(.5); u("progresso", "100"); confere("progresso 100 comemora", espera(lambda: estado()["estado"] == "concluido" and estado()["progresso"] == 100, 1.2), estado())
    u("auto"); confere("...mesmo com 'upson auto' em seguida", espera(lambda: estado()["estado"] == "concluido" and estado()["progresso"] is None, 3), estado())
    confere("...e sem recomeçar a música", estado()["sensores"]["musica"] is None)
    time.sleep(20)

    # download: cresce, termina com outro nome, e comemora; cancelado, não
    def baixa(nome, fim):
        parcial, vistos = T / "baixados" / (nome + ".part"), []
        with open(parcial, "wb") as f:
            for _ in range(5):
                f.write(b"x" * 1000); f.flush(); vistos += observa(1)
        fim(parcial)
        return vistos + observa(5)
    vistos = baixa("a", lambda p: p.unlink()); confere("download aparece", ("baixando", None) in vistos, vistos)
    confere("download cancelado não é comemorado", not any(e == "concluido" for e, _ in vistos), vistos)
    vistos = baixa("b", lambda p: p.rename(p.with_suffix(""))); confere("download terminado é comemorado", ("concluido", None) in vistos, vistos)
    confere("download terminado toca a vitória", estado()["sensores"]["musica"] == "senna", estado()["sensores"])
    u("parar"); time.sleep(20)

    # com a tela bloqueada, as janelas não aparecem: não dá para conferir
    bloqueada = subprocess.run(["pgrep", "-x", "swaylock|hyprlock|i3lock"], capture_output=True).returncode == 0
    if bloqueada:
        print("pulei  as janelas de verdade: a tela está bloqueada")
    else:
        # janela de erro
        z = subprocess.Popen(["zenity", "--error", "--title=Erro [teste do upson188]", "--text=Falha de teste"], stderr=open(T / "zenity.log", "w"))
        confere("janela de erro", espera(lambda: estado()["estado"] == "erro", 20), (z.poll(), (T / "zenity.log").read_text(), (T / "log").read_text()[-600:])); z.kill(); z.wait(); time.sleep(4)

        # barra de progresso em uma janela de verdade
        y = subprocess.Popen(["yad", "--progress", "--title=Instalando teste"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        vistos = []
        for n in range(5, 100, 10):
            y.stdin.write(f"{n}\n"); y.stdin.flush(); vistos += observa(1)
        y.kill(); y.wait(); vistos += observa(6)
        confere("barra em janela real vira percentual", any(e == "instalando" and p and p >= 60 for e, p in vistos), vistos)
        confere("comemora no fim", any(e == "concluido" for e, _ in vistos), vistos)
    desliga(srv)
    srv = liga(); time.sleep(1); confere("reiniciar o serviço não repete o Hello", estado()["estado"] not in ("hello", "carregando"), estado()); desliga(srv)

    # música de verdade, bem baixinha, e as barras acompanhando
    import array, math, wave
    with wave.open(str(T / "som.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(array.array("h", [x for i in range(16000 * 9) for x in (int(40 * math.exp(-(i % 8000) / 2500) * math.sin(i * .2)),) * 2]).tobytes())
    configura(10000, 0, musica=True); srv = liga(); toca = subprocess.Popen(["paplay", T / "som.wav"])
    ok_ = espera(lambda: estado()["estado"] in ("musica", "temperatura") and upsond_atividade(), 8)
    confere("música tocando", ok_, estado()); toca.wait(); outro_som = subprocess.run(["pactl", "list", "sink-inputs", "short"], capture_output=True, text=True).stdout.strip()
    confere("música acabou" + (" (não conferido: outro programa está tocando)" if outro_som else ""), outro_som or espera(lambda: estado()["estado"] != "musica", 8), estado()); desliga(srv)

    # diagnóstico: ensaio de um código, texto livre, silenciar, e um serviço que falha de verdade (systemctl de mentira)
    caminho = os.environ["PATH"]; falso = T / "doente"; falso.mkdir()
    def falhos(*nomes):
        linhas = "\n".join(f"{n}.service loaded failed failed X" for n in nomes)
        (falso / "lista").write_text(linhas + "\n" if nomes else "")
    (falso / "systemctl").write_text(f'#!/bin/sh\ncase "$*" in *--user*) ;; *--failed*) cat "{falso}/lista" ;; *show*) echo exit-code ;; *) echo running ;; esac\n'); (falso / "systemctl").chmod(0o755)
    falhos(); os.environ["PATH"] = f"{falso}:{caminho}"; configura(10000, 0, saude="disco_alerta = 99"); srv = liga()
    v("reiniciar"); confere("a placa reinicia sozinha: o serviço percebe e repõe a imagem", espera(lambda: estado()["placa"] and estado()["placa"]["reinicios"] == 1, 12), estado()["placa"])
    confere("...e diz que houve um problema (A9)", espera(lambda: estado()["texto"] == "A9", 8), (estado()["estado"], estado()["diagnosticos"])); u("silenciar")
    confere("silenciar tira o problema da tela", espera(lambda: estado()["estado"] in EM_USO, 2), estado())
    u("testar", "F2"); confere("ensaio: código e bipes", espera(lambda: estado()["texto"] == "F2" and estado()["sensores"]["musica"] == "bipes", 2), estado())
    confere("ensaio: depois, o nome passa", espera(lambda: estado()["texto"] == "disco com defeito", 4), estado())
    u("progresso", "40"); time.sleep(.5); confere("um problema fica na frente do progresso", estado()["estado"] == "alerta", estado())
    confere("...que aparece em seguida", espera(lambda: estado()["progresso"] == 40, 9), estado()); u("auto")
    confere("código desconhecido", u("testar", "Z9").returncode != 0)
    u("texto", "Olá, mundo"); confere("texto livre", espera(lambda: estado()["texto"] == "Olá, mundo", 2), estado()); u("auto")
    confere("texto sem letras é recusado", u("texto", "...").returncode != 0 and u("texto").returncode != 0)
    v("travar"); confere("travou no meio do uso: volta sozinho e conta onde foi", espera(lambda: any("travou em" in h["detalhe"] for h in estado()["historico"]), 15) and estado()["placa"]["travadas"] == 1, (estado()["placa"], estado()["historico"])); u("silenciar")
    falhos("impressora"); r = u("diagnostico"); confere("upson diagnostico lista e explica", r.returncode == 1 and "A4" in r.stdout and "impressora" in r.stdout and "O impressora terminou com erro" in r.stdout and "systemctl status impressora" in r.stdout, r)
    confere("...e o display mostra A4 com o nome do serviço", espera(lambda: estado()["texto"] == "A4", 25) and espera(lambda: estado()["texto"] == "servico falhou impressora", 5), estado())
    confere("status avisa do problema", "A4" in u("status").stdout)
    falhos(); r = u("diagnostico"); confere("consertado: sai da lista e vai para o histórico", "A4" not in r.stdout.split("Já passou")[0] and "A4" in r.stdout, r.stdout)
    u("volume", "30"); v("reiniciar"); espera(lambda: estado()["placa"]["reinicios"] == 3, 12); confere("sem erros com a placa reiniciando", estado()["conectado"])
    desliga(srv); HELLO.unlink(missing_ok=True); srv = liga()
    confere("ao ligar, sem problemas: TUDO OK", espera(lambda: estado()["texto"] == "tudo ok", 35), estado()); desliga(srv); os.environ["PATH"] = caminho

    # desligando o computador (um systemctl de mentira diz que sim): passa Bye, apaga, e continua apagado
    falso = T / "falso"; falso.mkdir(); (falso / "systemctl").write_text("#!/bin/sh\necho stopping\n"); (falso / "systemctl").chmod(0o755)
    caminho = os.environ["PATH"]; os.environ["PATH"] = f"{falso}:{caminho}"; configura(10000, 0); srv = liga(); time.sleep(1)
    # a medida começa antes: o serviço espera a música de encerramento (até 4 s) antes de sair
    def luz(seg): v("medir"); time.sleep(seg); return max(v("medir")["barrinhas_ma"])
    v("medir"); t0 = time.monotonic(); desliga(srv); esperou = time.monotonic() - t0; os.environ["PATH"] = caminho; time.sleep(1)
    confere("ao desligar, passa Bye", max(v("medir")["barrinhas_ma"]) > 0.5)
    confere("...e espera a música de encerramento", 2.5 < esperou < 6, esperou)
    time.sleep(4); confere("...e apaga", luz(1) < 0.01); time.sleep(15); confere("...e continua apagado", luz(1) < 0.01)

    # ocioso, sono e calor
    configura(0, 0); srv = liga(); confere("ocioso: show de animações", espera(lambda: estado()["estado"] == "ocioso"), estado())
    sys.path.insert(0, str(RAIZ / "servico")); import upsond
    confere("o painel mostra os nomes do sistema", estado()["sistema"] == list(upsond.nomes_do_sistema()) and estado()["nomes"][0], estado().get("sistema")); desliga(srv)
    configura(0, 0, alerta=5); srv = liga(); confere("processador quente: alerta", espera(lambda: estado()["estado"] == "quente", 12), estado())
    confere("processador quente: o aviso passa no display", estado()["texto"] == "warning temperatura alta", estado())
    confere("processador quente: toca Thriller", espera(lambda: estado()["sensores"]["musica"] == "thriller", 3), estado()["sensores"])
    confere("...depois a temperatura pisca com fogo", espera(lambda: estado()["estado"] == "quente" and not estado()["texto"], 10), estado())
    u("parar"); time.sleep(3); confere("Thriller não repete enquanto está quente", estado()["sensores"]["musica"] is None, estado()["sensores"]); desliga(srv)
    class Falso:
        conectado, pedidos = True, []
        conexoes, musicas_id = 1, None
        def conectar(self): return True
        aberturas, reinicios = 1, 0
        def comando(self, c, repetir=True): self.pedidos.append(c); return "OK"
        def animar(self, nome): return self.comando("A " + nome)
    cfg = upsond.ler_config(T / "nao-existe"); c = upsond.Cerebro(cfg, Falso()); c.temp, t = 80, c.termometro
    c.bateria = None                   # a bateria deste computador (se for um notebook) não entra nos testes
    def passo(quente): t.quente = quente; c._toca_quente(); return len(Falso.pedidos)
    c.eventos.setdefault("cpu_quente", "thriller"); n = [passo(True), passo(True), passo(False), passo(True), passo(True)]; confere("esfriou e esquentou logo: não repete", n == [1] * 5, n)
    passo(False); c.quente_de_novo = 0; confere("passados os 10 minutos, toca de novo", passo(True) == 2, Falso.pedidos)
    c.avisou_quente, c.quente_de_novo, Falso.conectado = False, 0, False; confere("sem Arduino, não conta como tocado", passo(True) == 2 and not c.avisou_quente)
    # quem aparece: tarefas na frente, e cada atividade com a sua animação
    Falso.conectado, t.quente, c.fila = True, False, []
    for atividade, dorme, esp in (("jogando", 0, "jogando"), ("musica", 99999, "musica"), ("trancado", 60, "trancado"), ("trancado", 99999, "dormindo"), (None, 0, "temperatura"), (None, 300, "ocioso")):
        c.atividade = atividade; c.fila = []; c.dormindo = False
        vistos = set()
        for s_ in range(0, 45, 5): upsond.time = type("T", (), {"monotonic": staticmethod(lambda s_=s_: 1e6 + s_), "time": time.time}); vistos.add(c._decide(dorme).estado)
        confere(f"{atividade}, parado {dorme} s: {esp}", esp in vistos and vistos <= {esp, "temperatura"}, vistos)
    upsond.time = time; c.atividade, c.auto = "jogando", ("trabalhando", None); confere("jogo na frente do processador ocupado", c._decide(0).estado in ("jogando", "temperatura"))
    c.auto = ("baixando", None); confere("download na frente do jogo", c._decide(0).estado == "baixando")
    Falso.pedidos.clear(); c.enviado = None; c._envia(c._decide(0)); confere("download usa a barra que vai e volta", Falso.pedidos[-1] == "A pingue", Falso.pedidos)
    # nomes do sistema: do os-release ao Arduino, a cada conexão
    Falso.pedidos.clear(); c.enviado = c.conexao = None; c._envia(c._decide(0))
    esperado = [f"# {i} {''.join(f'{m:02X}' for m in letras)}".rstrip() for i, letras in enumerate(c.nomes)]
    confere("ao conectar, manda os nomes do sistema", [x for x in Falso.pedidos if x.startswith("#")] == esperado, Falso.pedidos)
    Falso.pedidos.clear(); c.enviado = None; c._envia(c._decide(0)); confere("...e só na conexão", not any(x.startswith("#") for x in Falso.pedidos), Falso.pedidos)
    for nome_, texto_, esp in (("big", 'NAME="Big WindowMaker"\nPRETTY_NAME="Big WindowMaker, based on BigLinux"\n', ("Big WindowMaker", "BigLinux")),
                               ("ubuntu", 'NAME="Ubuntu"\nPRETTY_NAME="Ubuntu 24.04.1 LTS"\n', ("Ubuntu", "")),
                               ("mint", "NAME='Linux Mint'\nPRETTY_NAME=\"Linux Mint 22 (based on Ubuntu)\"\n", ("Linux Mint", "Ubuntu")),
                               ("vazio", "# nada\n", ("Linux", "")), ("quebrado", 'NAME="sem fim\n', ("Linux", ""))):
        (T / nome_).write_text(texto_); confere(f"os-release {nome_}", upsond.nomes_do_sistema((T / nome_,)) == esp, upsond.nomes_do_sistema((T / nome_,)))
    confere("sem os-release: Linux", upsond.nomes_do_sistema((T / "nao-existe",)) == ("Linux", ""))
    # a rede voltou: "rEdE on" e o modem conectando, se o display estiver livre; ocupado, nem um nem outro
    class RedeFalsa:
        def __init__(self, r): self.r = r
        def ler(self): r, self.r = self.r, None; return r
    modem = f"S {c.musicas.index('modem')}"
    confere("o modem é a última da lista, depois das músicas", c.musicas[-1] == "modem" and c.eventos.get("rede_on") == "modem", (c.musicas, c.eventos))
    c.avisos, c.usb, c.hora = None, None, time.localtime().tm_hour
    c.atividade, c.dormindo = None, False
    for ocupado in (False, True):
        c.auto, c.manual, c.fila, c.modem_de_novo = ("baixando", None) if ocupado else None, None, [], 0
        Falso.pedidos.clear(); c.rede = RedeFalsa("comrede"); c._acontecimentos()
        mostrou = any(tela.estado == "comrede" for tela, _ in c.fila)
        confere(f"rede voltou{', display ocupado' if ocupado else ''}: {'nada' if ocupado else 'rEdE on com o modem'}",
                (mostrou, modem in Falso.pedidos) == (not ocupado, not ocupado), (c.fila, Falso.pedidos))
    c.auto, c.fila = None, []
    Falso.pedidos.clear(); c.rede = RedeFalsa("semrede"); c._acontecimentos()
    confere("rede caiu: o modem não toca", modem not in Falso.pedidos, Falso.pedidos)
    c.eventos["rede_on"], c.fila = None, []
    Falso.pedidos.clear(); c.rede = RedeFalsa("comrede"); c._acontecimentos()
    confere("sem rede_on no musicas.txt: rEdE on em silêncio", any(tela.estado == "comrede" for tela, _ in c.fila) and not Falso.pedidos, Falso.pedidos)
    c.eventos["rede_on"], c.fila, c.rede = "modem", [], None
    # queda curta (o celular reconectando, ou alguém testando): "SEM rEdE" sem A7, e a volta não é barrada pelo que ficou na fila
    liga_diag, c.cfg["diagnostico"]["ligado"] = c.cfg["diagnostico"]["ligado"], True
    def da_rede(): return [n for n in c.saude.lista() if n["nome"] == "rede"]
    c.saude.limpar("rede"); c.modem_de_novo = 0; c.rede = RedeFalsa("semrede"); c._acontecimentos()
    confere("rede caiu: SEM rEdE, ainda sem A7", any(tela.anim == "semrede" for tela, _ in c.fila) and not da_rede(), (c.fila, c.saude.lista()))
    Falso.pedidos.clear(); c.rede = RedeFalsa("comrede"); c._acontecimentos()
    confere("voltou logo: rEdE on com o modem, no lugar do SEM rEdE",
            [tela.anim for tela, _ in c.fila] == ["comrede"] and modem in Falso.pedidos and c.sem_rede_desde is None, (c.fila, Falso.pedidos))
    c.fila = []; c.rede = RedeFalsa("semrede"); c._acontecimentos(); c.sem_rede_desde -= upsond.REDE_CAIU; c._acontecimentos()
    confere(f"{upsond.REDE_CAIU} s sem rede: aí é o A7", bool(da_rede()), c.saude.lista())
    c.fila = []; c.anunciar("disco_quase"); c.anunciar("rede"); outro = list(c.fila[:4])
    confere("A7 na fila, depois de outro problema", any(tela.codigo == "A7" for tela, _ in c.fila) and len(c.fila) > 8, c.fila)
    Falso.pedidos.clear(); c.rede = RedeFalsa("comrede"); c._acontecimentos()
    confere("rede voltou: o A7 sai da fila, o outro problema fica", c.fila == outro and not da_rede() and modem not in Falso.pedidos, c.fila)
    c.fila = []; c.anunciar("rede"); c.fila_ate = time.monotonic() + 9; c.modem_de_novo = 0
    Falso.pedidos.clear(); c.rede = RedeFalsa("comrede"); c._acontecimentos()
    confere("rede voltou no meio dos bipes do A7: rEdE on com o modem",
            [tela.anim for tela, _ in c.fila] == ["comrede"] and c.fila_ate is None and modem in Falso.pedidos, (c.fila, Falso.pedidos))
    # o modem não toca a cada volta (Wi-Fi instável), nem dormindo, nem no meio de um filme ou jogo; o "rEdE on" aparece
    for como, prepara in (("logo depois de outro", lambda: None), ("dormindo", lambda: setattr(c, "dormindo", True)),
                          ("num filme", lambda: setattr(c, "atividade", "filme")), ("tela bloqueada", lambda: setattr(c, "atividade", "trancado"))):
        c.fila, c.atividade, c.dormindo = [], None, False
        if como != "logo depois de outro": c.modem_de_novo = 0
        prepara(); Falso.pedidos.clear(); c.rede = RedeFalsa("comrede"); c._acontecimentos()
        confere(f"rede voltou {como}: rEdE on, sem o modem", any(tela.anim == "comrede" for tela, _ in c.fila) and modem not in Falso.pedidos, (c.fila, Falso.pedidos))
    c.atividade, c.dormindo, c.fila = None, False, []
    c.modem_de_novo = time.monotonic() - 1; Falso.pedidos.clear(); c.rede = RedeFalsa("comrede"); c._acontecimentos()
    confere(f"passados {upsond.MODEM_DE_NOVO // 60} minutos, o modem toca de novo", modem in Falso.pedidos, Falso.pedidos)
    # musicas.txt mudou e o Arduino não foi regravado: calado, em vez da música errada
    c.fila, c.modem_de_novo = [], 0; Falso.musicas_id = (c.musicas_id + 1) % 65536; Falso.pedidos.clear()
    c.rede = RedeFalsa("comrede"); c._acontecimentos()
    confere("músicas gravadas diferentes: o modem não toca", modem not in Falso.pedidos and c.musicas_gravadas() is False, Falso.pedidos)
    try: c.acao({"acao": "tocar", "nome": "senna"}); recusou = ""
    except ValueError as e: recusou = str(e)
    confere("...e 'upson tocar' explica o que fazer", "upson gravar" in recusou, recusou)
    Falso.musicas_id = c.musicas_id; c.fila, c.modem_de_novo = [], 0; Falso.pedidos.clear()
    c.rede = RedeFalsa("comrede"); c._acontecimentos()
    confere("músicas gravadas iguais: toca", modem in Falso.pedidos and c.musicas_gravadas() is True, Falso.pedidos)
    Falso.musicas_id = None
    c.cfg["diagnostico"]["ligado"], c.fila, c.rede = liga_diag, [], None
    import caminhos
    confere("sem cópia do usuário, vale o config.toml do projeto", caminhos.do_usuario("config.toml") == caminhos.RAIZ / "config.toml")
    caminhos.CONFIG.mkdir(parents=True, exist_ok=True); (caminhos.CONFIG / "config.toml").write_text("brilho = 7\n")
    confere("a cópia do usuário (~/.config/upson188) vale no lugar", upsond.ler_config()["brilho"] == 7, upsond.ler_config()["brilho"])
    (caminhos.CONFIG / "config.toml").unlink()
    longo = an.nome_livre("W" * 40); confere("nome comprido é cortado para caber na EEPROM", len(longo) == an.NOME_MAX and longo[0] == longo[-1] == 0, len(longo))
    confere("nome sem nada desenhável fica vazio", an.nome_livre("~~~") == [])
    confere("a duração conta o nome", an.duracao("sistema", 1, [an.nome_livre("Big WindowMaker"), []]) > an.duracao("sistema") + 5)
    # desligar: Bye, e mais nada depois
    Falso.pedidos.clear(); c.despedir(); c._envia(upsond.Tela("ocioso")); c.despedir(); confere("ao desligar, só o Bye", Falso.pedidos == [f"F {an.NOMES.index('bye')}"], Falso.pedidos)
    c.acordar(); confere("ao voltar da suspensão, Hello", c.fila[0][0].estado == "hello"); c.enviado = None; c._envia(c._da_fila()); confere("...e volta a falar", Falso.pedidos[-1] == "A hello", Falso.pedidos)
    # 1.4.0: música de abertura ao entrar e de encerramento ao desligar (na suspensão, não)
    bye, abre, fecha = f"F {an.NOMES.index('bye')}", *(f"S {c.musicas.index(c.eventos[k])}" for k in ("ligar", "desligar"))
    c.acordar(False); Falso.pedidos.clear(); c.fila = []; c.saudar(entrou=True)
    confere("ao entrar: Hello com a música de abertura", abre in Falso.pedidos and c.fila[0][0].estado == "hello", Falso.pedidos)
    Falso.pedidos.clear(); c.fila = []; c.saudar(); confere("ao voltar da suspensão: Hello sem música", not any(x.startswith("S ") for x in Falso.pedidos), Falso.pedidos)
    antes, upsond.DESPEDIDA_MAX = upsond.DESPEDIDA_MAX, 0.3
    Falso.pedidos.clear(); t0 = time.monotonic(); c.despedir(desligando=True); durou = time.monotonic() - t0
    confere("ao desligar: Bye, a música de encerramento, e o desligamento espera por ela", Falso.pedidos == [bye, fecha] and durou >= 0.3, (Falso.pedidos, durou))
    c.acordar(False); Falso.pedidos.clear(); c.despedir(); confere("ao suspender: só o Bye", Falso.pedidos == [bye], Falso.pedidos)
    Falso.musicas_id = (c.musicas_id + 1) % 65536; c.acordar(False); Falso.pedidos.clear(); c.despedir(desligando=True)
    confere("músicas gravadas diferentes: Bye sem música", Falso.pedidos == [bye], Falso.pedidos)
    Falso.musicas_id = None; c.eventos["desligar"] = "modem"; c.acordar(False); Falso.pedidos.clear(); t0 = time.monotonic(); c.despedir(desligando=True)
    confere("o modem como música de desligar: também espera (até o limite)", Falso.pedidos[-1] == f"S {c.musicas.index('modem')}" and time.monotonic() - t0 >= 0.3, Falso.pedidos)
    # o prazo da despedida conta desde o Bye: se o envio demorar, a espera da música encurta, não soma
    c.eventos["desligar"] = "encerramento"; c.acordar(False); Falso.pedidos.clear(); comando = c.display.comando
    c.display.comando = lambda texto, repetir=True: (time.sleep(0.3) if texto == bye else None, comando(texto, repetir))[1]
    t0 = time.monotonic(); c.despedir(desligando=True); durou = time.monotonic() - t0; c.display.comando = comando
    confere("o prazo da despedida inclui o envio do Bye", Falso.pedidos == [bye, fecha] and durou < 0.55, (Falso.pedidos, durou))
    c.eventos["desligar"], upsond.DESPEDIDA_MAX = "encerramento", antes; c.acordar(False); c.fila = []
    # e-mail novo: envelope, "E-MAIL" e a música; vários seguidos, uma festa só; num filme, sem música
    class Fila_:
        def __init__(self, *t): self.t = list(t)
        def ler(self): t, self.t = self.t, []; return t
    carta, pilha = f"S {c.musicas.index('carta')}", f"S {c.musicas.index('bateria')}"
    c.usb = c.rede = c.bateria = None; c.hora = time.localtime().tm_hour
    def chega_email(atividade=None):
        c.atividade, c.dormindo, c.fila, c.auto, c.manual = atividade, False, [], None, None
        c.avisos = Fila_("email"); Falso.pedidos.clear(); c._acontecimentos()
        return [t.anim for t, _ in c.fila], carta in Falso.pedidos
    c.email_de_novo = 0; confere("e-mail novo: envelope com E-MAIL e a música", chega_email() == (["email"], True), (c.fila, Falso.pedidos))
    confere("outro e-mail logo em seguida: nada de novo", chega_email() == ([], False), (c.fila, Falso.pedidos))
    c.email_de_novo = 0; confere("e-mail no meio de um filme: sem música", chega_email("filme")[1] is False, Falso.pedidos)
    c.email_de_novo, c.avisou = 0, -1e9; c.cfg["detectar"]["email"] = False
    confere("email = false: vira uma notificação comum, sem música", chega_email() == (["mensagem"], False), (c.fila, Falso.pedidos))
    c.cfg["detectar"]["email"], c.avisos, c.atividade = True, None, None
    # bateria fraca: a pilha esvaziando, a porcentagem e a música, até num filme
    c.fila, c.atividade = [], "filme"; c.bateria = Fila_(); c.bateria.ler = lambda: ("fraca", 14); Falso.pedidos.clear(); c._acontecimentos()
    confere("bateria fraca: a pilha, a % e a música, mesmo num filme",
            [(t.anim, t.numero) for t, _ in c.fila] == [("bateria", None), (None, 14)] and pilha in Falso.pedidos, (c.fila, Falso.pedidos))
    c.bateria, c.fila, c.atividade = None, [], None
    # em uso: a temperatura e o uso do processador se revezam
    class CpuFalsa:
        uso = 37
    cpu_de_verdade, c.cpu, c.temp, c.auto, c.manual, t.quente = c.cpu, CpuFalsa(), 50, None, None, False
    def reveza():
        vistos = {}
        for s_ in range(15):
            upsond.time = type("T", (), {"monotonic": staticmethod(lambda s_=s_: 1.5e6 + s_), "time": time.time})
            x = c._decide(0); vistos[x.estado] = vistos.get(x.estado, 0) + 1
        upsond.time = time
        return vistos
    confere("em uso: 10 s de temperatura e 5 s de CPU", reveza() == {"temperatura": 10, "cpu": 5}, reveza())
    c.cfg["temperatura"]["mostrar_cpu"] = False; confere("mostrar_cpu = false: só a temperatura", reveza() == {"temperatura": 15}, reveza())
    c.cfg["temperatura"]["mostrar_cpu"], c.temp = True, None; confere("sem sensor de temperatura: só a CPU", reveza() == {"cpu": 15}, reveza())
    c.temp, c.atividade, vistos = 50, "jogando", set()
    for s_ in range(0, 90):
        upsond.time = type("T", (), {"monotonic": staticmethod(lambda s_=s_: 45 * 40000 + s_), "time": time.time}); vistos.add(c._decide(0).estado)
    upsond.time, c.atividade, c.temp = time, None, None
    confere("num jogo: de vez em quando a temperatura, na vez seguinte a CPU", vistos == {"jogando", "temperatura", "cpu"}, vistos)
    Falso.pedidos.clear(); c.enviado = None; c._envia(upsond.Tela("cpu", 37))
    confere("a CPU vai como um número com o CPU na abertura", Falso.pedidos[-1] == f"P 37 {an.NOMES.index('cpu')}", Falso.pedidos)
    c.acao({"acao": "estado", "nome": "cpu"}); confere("upson cpu: o número ao vivo", c._decide(0) == upsond.Tela("cpu", 37), c._decide(0))
    guarda, c.cpu, c.temp = c.cpu, None, 55
    c.acao({"acao": "estado", "nome": "cpu"}); x = c._decide(0)
    confere("upson cpu sem o detector do processador: a animação, não a temperatura", x.estado == "cpu" and x.anim == "cpu" and x.progresso is None, x)
    c.cpu, c.temp = guarda, None
    c.automatico(); c.cpu, c.temp = cpu_de_verdade, 80
    confere("alerta padrão em 80 °C", cfg["temperatura"]["alerta"] == 80)
    (T / "negativo.toml").write_text("dormir_minutos = -5\nocioso_minutos = 1.5\n[diagnostico]\nrepetir_minutos = -1\n")
    neg = upsond.ler_config(T / "negativo.toml")      # -5 deixava o display sempre dormindo
    confere("tempo negativo no config.toml é ignorado", (neg["dormir_minutos"], neg["ocioso_minutos"], neg["diagnostico"]["repetir_minutos"]) == (30, 1.5, 30), neg)
    (T / "ruim.toml").write_text('porta_http = 80\n[diagnostico]\nignorar_programas = ["ok", 3]\n')
    ruim = upsond.ler_config(T / "ruim.toml")      # porta privilegiada e lista com número: ficam os padrões
    confere("porta_http fora de 1024-65535 e lista com item errado são ignoradas", (ruim["porta_http"], ruim["diagnostico"]["ignorar_programas"]) == (8188, []), ruim)
    (T / "fechado.toml").write_text("brilho = 7\n"); (T / "fechado.toml").chmod(0)
    fechado = upsond.ler_config(T / "fechado.toml")      # sem permissão de leitura: antes, o serviço reiniciava em laço
    confere("config.toml sem permissão de leitura: valores padrão", os.geteuid() == 0 or fechado["brilho"] == upsond.PADRAO["brilho"], fechado)
    # a porta do painel já é de outra sessão: sai na hora com 75 (o systemd não insiste), sem abrir a placa
    import socket
    with socket.socket() as ocupa:
        ocupa.bind(("127.0.0.1", 0)); ocupa.listen(); ocupada = ocupa.getsockname()[1]
        (T / "config.toml").write_text(f'porta = "{v.porta}"\nporta_http = {ocupada}\n')
        t0 = time.time(); r = subprocess.run([sys.executable, T / "servico/upsond.py"], capture_output=True, text=True, timeout=60)
    confere("porta do painel ocupada: sai com 75, logo", r.returncode == upsond.PORTA_OCUPADA == 75 and "porta_http" in r.stdout + r.stderr
            and time.time() - t0 < 15 and "Arduino:" not in r.stdout, (r.returncode, r.stdout[-500:], r.stderr[-500:]))
    confere("o upson.service não reinicia com o 75", "RestartPreventExitStatus=75" in (RAIZ / "servico/upson.service.modelo").read_text())
    confere("nenhum erro no registro", "Traceback" not in (T / "log").read_text() and "Erro inesperado" not in (T / "log").read_text(), (T / "log").read_text())
finally:
    if "srv" in globals() and srv.poll() is None:
        srv.kill()
    v.fechar()
    if "upsond" in globals():
        upsond.sinais.encerrar()
    HELLO.unlink(missing_ok=True)
    tmp.cleanup()
print(f"{total - falhas}/{total} testes passaram")
sys.exit(bool(falhas))
