# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Sinais do sistema: som tocando, microfone, volume, avisos na tela, USB, rede e o desligamento.

Tudo fica neste computador: do som só sai a altura das barras, e dos avisos só se guarda o tipo (erro ou mensagem)."""
import array
import json
import math
import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

from detectores import ERRO, laco_glib
from desempenho import APLICATIVO
from display import USB_CONHECIDOS

AMBIENTE = {**os.environ, "LC_ALL": "C"}


def _roda(*cmd):
    """Saída do comando, ou "" se ele falhar."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3, env=AMBIENTE, errors="replace").stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


_abertos = set()


def encerrar():
    """Fecha os comandos que ficaram escutando; sem isto, continuariam abertos depois do serviço."""
    for p in list(_abertos):
        p.kill()


def _escuta(cmd, ao_ler, vivo):
    """Mantém um comando aberto e entrega cada linha dele a ao_ler; se ele cair, começa de novo."""
    def trabalho():
        while vivo():
            try:
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=AMBIENTE)
            except OSError:
                time.sleep(10)
                continue
            _abertos.add(p)
            try:
                with p:
                    for linha in p.stdout:
                        try:
                            ao_ler(linha.decode(errors="replace"))
                        except Exception as e:       # uma linha estranha não pode calar a escuta para sempre
                            print(f"Erro inesperado lendo {cmd[0]}: {type(e).__name__}: {e}", flush=True)
            except OSError:
                pass
            finally:
                _abertos.discard(p)
            time.sleep(10)
    threading.Thread(target=trabalho, daemon=True, name=cmd[0]).start()


# ------------------------------------------------------------------ som
class Som:
    """O que está tocando e se o microfone está em uso (PipeWire ou PulseAudio)."""
    SISTEMA = re.compile(r"speech-dispatcher|libcanberra|notif|big-wm-sound", re.I)
    DEMORA, FOLGA = 2.5, 3.0   # um bipe do sistema não é música; a troca de faixa não é silêncio

    def __init__(self, rodando=lambda: True):
        self.mudou, self.mexeu = threading.Event(), threading.Event()
        self.mudou.set()
        self.mexeu.set()           # a primeira leitura só descobre o volume de agora
        self.proxima = 0.0
        self.tocando = self.microfone = False
        self.desde = self.visto = self.mic_desde = None
        self.volume = None
        _escuta(["pactl", "subscribe"], self._evento, rodando)

    def _evento(self, linha):
        if "sink-input" in linha or "source-output" in linha:
            self.mudou.set()
        elif "'change' on sink " in linha or "on server" in linha:
            self.mexeu.set()

    @staticmethod
    def _json(*que):
        try:
            return json.loads(_roda("pactl", "-f", "json", "list", *que) or "[]")
        except ValueError:
            return []

    @classmethod
    def ouvindo(cls, entradas):
        """Há algum programa tocando de verdade? (não conta o que está pausado, mudo ou é som do sistema)"""
        for e in entradas:
            p = e.get("properties") or {}
            if e.get("corked") or e.get("mute") or p.get("media.role") in ("event", "notification", "a11y"):
                continue
            if not cls.SISTEMA.search(f"{p.get('application.name')} {p.get('application.process.binary')}"):
                return True
        return False

    @staticmethod
    def gravando(saidas, fontes):
        """Alguém usa o microfone? (medidores de volume e quem grava o que sai do alto-falante não contam)"""
        monitores = {f.get("index") for f in fontes if str(f.get("name")).endswith(".monitor")}
        return any(not s.get("corked") and s.get("source") not in monitores
                   and not re.search(r"peak|monitor", str((s.get("properties") or {}).get("media.name")), re.I) for s in saidas)

    def ler(self):
        agora = time.monotonic()
        if self.mudou.is_set() or agora >= self.proxima:
            self.mudou.clear()
            self.proxima = agora + 15
            self._tem = self.ouvindo(self._json("sink-inputs"))
            gravadores = self._json("source-outputs")
            self._grava = bool(gravadores) and self.gravando(gravadores, self._json("short", "sources"))
        if self._tem:
            self.desde, self.visto = self.desde or agora, agora
        elif self.visto is None or agora - self.visto > self.FOLGA:
            self.desde = None
        self.tocando = self.desde is not None and agora - self.desde >= self.DEMORA
        self.mic_desde = (self.mic_desde or agora) if self._grava else None
        self.microfone = self.mic_desde is not None and agora - self.mic_desde >= self.DEMORA

    def volume_novo(self):
        """O volume (0 a 150, ou -1 se mudo) quando alguém acaba de mexer nele; senão, None."""
        if not self.mexeu.is_set():
            return None
        self.mexeu.clear()
        m = re.search(r"(\d+)%", _roda("pactl", "get-sink-volume", "@DEFAULT_SINK@"))
        if not m:
            return None
        antes = self.volume
        self.volume = -1 if "yes" in _roda("pactl", "get-sink-mute", "@DEFAULT_SINK@") else min(150, int(m[1]))
        return self.volume if antes is not None and antes != self.volume else None


class Barras:
    """As barras que dançam com o som de verdade: esquerda na dezena, direita na unidade e o "1" nas pancadas."""
    TAXA, POR_SEGUNDO = 8000, 12

    def __init__(self, mostrar, rodando=lambda: True):
        self.ligado, self.mostrar, self.rodando = threading.Event(), mostrar, rodando
        self.teto, self.media = 60.0, 0.0
        threading.Thread(target=self._laco, daemon=True, name="barras").start()

    def altura(self, rms):
        """0 a 4, relativo ao mais alto que tocou há pouco: funciona com qualquer volume."""
        if rms < 5:
            return 0
        return max(0, min(4, int(4.6 + 20 * math.log10(rms / self.teto) / 5)))

    def calcula(self, bloco):
        """(esquerda, direita, pancada) de um bloco de som estéreo de 16 bits."""
        a = array.array("h", bloco)
        canais = [math.sqrt(math.sumprod(c, c) / len(c)) for c in (a[0::2], a[1::2])]
        forte = max(canais)
        self.teto = max(60.0, forte, self.teto * 0.997)
        pancada = forte > 40 and forte > self.media * 1.45
        self.media = self.media * 0.85 + forte * 0.15
        return (*(self.altura(c) for c in canais), int(pancada))

    def _laco(self):
        tam = self.TAXA // self.POR_SEGUNDO * 4
        while self.rodando():
            if not self.ligado.wait(5):
                continue
            try:
                p = subprocess.Popen(["parec", "--device=@DEFAULT_MONITOR@", "--format=s16le", f"--rate={self.TAXA}", "--channels=2",
                                      "--latency-msec=60", "--client-name=Display UPSON", "--stream-name=monitor do display"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            except OSError:
                return                         # sem parec, o Arduino dança sozinho
            with p:
                while self.ligado.is_set() and self.rodando():
                    bloco = p.stdout.read(tam)
                    if len(bloco) < tam:
                        break
                    self.mostrar(*self.calcula(bloco))
                p.kill()
            if self.ligado.is_set():
                time.sleep(3)                  # o som foi reiniciado


# ------------------------------------------------------------------ avisos na tela
class Avisos:
    """As notificações da área de trabalho, sem guardar o que está escrito nelas."""
    TERMINOU = re.compile(r"\b(download|baixad|baixou|c[óo]pia|copiad|transfer|instala|atualiza|convers|extra[ií]|backup|grava|render|compila|build)",
                          re.I)
    FIM = re.compile(r"\b(conclu[ií]d[oa]s?|finalizad[oa]s?|complet[oa]s?|completed?|finished|terminou|terminad[oa]|pronto|done|succe\w+|sucesso)\b", re.I)
    # e-mail: pelo programa que avisa (ou o desktop-entry dele) ou, no navegador, pelo texto (Gmail, Outlook...)
    CORREIO = re.compile(r"thunderbird|betterbird|evolution|geary|kmail|mailspring|claws|sylpheed|trojita|balsa|mailnag|"
                         r"gnome-?mail|\bmail\b", re.I)
    EMAIL = re.compile(r"\b(e-?mails?|gmail|outlook|hotmail|caixa de entrada|inbox|new mail|novo e-?mail)\b", re.I)
    NAVEGADOR = re.compile(r"\b(firefox|librewolf|waterfox|floorp|zen|chrom\w*|google-chrome|brave|vivaldi|opera|edge|epiphany|falkon|web)\b", re.I)
    AGENDA = re.compile(r"alarm|reminder|lembrete|calend|agenda|tasks|tarefas", re.I)     # o Evolution também avisa reuniões

    def __init__(self, rodando=lambda: True):
        self.fila = queue.SimpleQueue()
        _escuta(["busctl", "--user", "--json=short", "monitor", "--match",
                 "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"], self._linha, rodando)

    @classmethod
    def tipo(cls, linha):
        """'erro', 'concluido', 'email', 'mensagem' ou None (volume, brilho e outros que só atualizam um aviso aberto)."""
        try:
            m = json.loads(linha)
            if m.get("member") != "Notify":
                return None
            app, troca, _, titulo, corpo, _, dicas, _ = m["payload"]["data"]
            if app == APLICATIVO or troca or "value" in dicas or any("synchronous" in d for d in dicas):
                return None
            urgente = dicas.get("urgency", {}).get("data") == 2
            texto = f"{titulo} {corpo}"
            quem = f"{app} {dicas.get('desktop-entry', {}).get('data', '')}"
        except (ValueError, KeyError, TypeError, AttributeError):
            return None
        if ERRO.search(titulo) or urgente and ERRO.search(texto):
            return "erro"
        if cls.TERMINOU.search(texto) and cls.FIM.search(texto):
            return "concluido"
        # pelo texto, só no navegador: no Telegram, "manda por e-mail" é conversa
        correio = cls.CORREIO.search(quem) and not cls.AGENDA.search(quem)
        return "email" if correio or cls.NAVEGADOR.search(quem) and cls.EMAIL.search(texto) else "mensagem"

    def _linha(self, linha):
        t = self.tipo(linha)
        if t:
            self.fila.put(t)

    def ler(self):
        vistos = []
        while not self.fila.empty():
            vistos.append(self.fila.get())
        return vistos


# ------------------------------------------------------------------ USB e rede
class Usb:
    """Aparelhos ligados e desligados. O próprio Arduino não conta."""

    def __init__(self, pasta="/sys/bus/usb/devices"):
        self.pasta = Path(pasta)
        self.antes = self._agora({})

    def _agora(self, antes):
        achados = {}
        try:
            nomes = os.listdir(self.pasta)
        except OSError:
            return antes
        for n in nomes:
            if ":" in n or n.startswith("usb"):
                continue
            try:
                achados[n] = antes.get(n) or int((self.pasta / n / "idVendor").read_text(), 16)
            except (OSError, ValueError):
                continue
        return achados

    def ler(self):
        """'usb', 'usb_sai' ou None."""
        antes, self.antes = self.antes, self._agora(self.antes)
        for nome, a, b in (("usb", self.antes, antes), ("usb_sai", antes, self.antes)):
            if any(a[n] not in USB_CONHECIDOS for n in a.keys() - b.keys()):
                return nome
        return None


class Rede:
    """Há uma saída para a internet? Só avisa quando muda e continua assim por alguns segundos."""

    def __init__(self, proc="/proc/net", demora=4):
        self.proc, self.demora = Path(proc), demora
        self.estado = self.candidato = None
        self.desde = 0.0

    def _ligada(self):
        try:
            for l in (self.proc / "route").read_text().splitlines()[1:]:
                c = l.split()
                if len(c) > 3 and c[1] == "00000000" and int(c[3], 16) & 1:
                    return True
            for l in (self.proc / "ipv6_route").read_text().splitlines():
                c = l.split()
                if len(c) > 9 and c[0] == "0" * 32 and c[1] == "00" and c[9] != "lo" and not int(c[8], 16) & 0x200:
                    return True
        except (OSError, ValueError):
            pass
        return False

    def ler(self):
        """'semrede', 'comrede' ou None."""
        agora, l = time.monotonic(), self._ligada()
        if l != self.candidato:
            self.candidato, self.desde = l, agora
        if l == self.estado or agora - self.desde < self.demora:
            return None
        antes, self.estado = self.estado, l
        if antes is None:
            return None                        # ao ligar o computador, não é novidade
        return "comrede" if l else "semrede"


# ------------------------------------------------------------------ desligar e suspender
def desligando():
    """O computador está desligando ou reiniciando?"""
    return _roda("systemctl", "is-system-running").strip() == "stopping"


class Energia:
    """Pede ao systemd para ser avisado antes de desligar ou suspender, com tempo de mandar o "Bye"."""
    ONDE = ("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager")

    def __init__(self, dormir, acordar):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib, self.dormir, self.acordar = Gio, GLib, dormir, acordar
        self.fd = None
        self.barramento = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        for sinal in ("PrepareForShutdown", "PrepareForSleep"):
            self.barramento.signal_subscribe(self.ONDE[0], self.ONDE[2], sinal, self.ONDE[1], None, Gio.DBusSignalFlags.NONE, self._sinal)
        self._segura()
        laco_glib()

    def _segura(self):
        try:
            r, fds = self.barramento.call_with_unix_fd_list_sync(
                *self.ONDE, "Inhibit", self.GLib.Variant("(ssss)", ("shutdown:sleep", "Display UPSON", "Mostrar a despedida", "delay")),
                None, self.Gio.DBusCallFlags.NONE, 3000, None, None)
            self.fd = fds.get(r[0])
        except self.GLib.Error:
            self.fd = None                     # sem isso, o SIGTERM ainda avisa do desligamento

    def _solta(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def _sinal(self, _con, _quem, _onde, _interface, sinal, dados):
        if dados[0]:
            try:
                self.dormir(sinal == "PrepareForShutdown")      # desligando ou reiniciando (e não suspendendo)
            finally:
                self._solta()
        else:
            self.acordar(sinal == "PrepareForSleep")
            self._segura()
