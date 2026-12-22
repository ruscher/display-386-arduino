# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Saúde do computador, no estilo dos códigos de bipe das placas-mãe antigas.

Cada problema tem um código: "A" (alerta) toca só bipes curtos; "F" (falha grave) toca um longo antes. O número do
código é o número de bipes curtos. Um único bipe curto quer dizer "tudo certo".
Nada aqui precisa de senha de administrador, e nada é consertado sozinho: só se avisa."""
import json
import os
import re
import shlex
import subprocess
import threading
import time
from collections import deque, namedtuple
from pathlib import Path

from sinais import _escuta, _roda

Codigo = namedtuple("Codigo", "codigo texto nome fazer")
# 'texto' passa no display, que não tem acentos
CODIGOS = {
    # ---- falhas graves: um bipe longo e N curtos
    "temperatura_critica": Codigo("F1", "perigo temperatura critica", "Temperatura crítica do processador",
                                  "Feche os programas pesados já. Limpe a poeira do dissipador e confira a ventoinha e a pasta térmica."),
    "disco_defeito": Codigo("F2", "disco com defeito", "O disco deu erro de leitura ou gravação",
                            "Faça uma cópia dos seus arquivos agora. Depois confira o cabo do disco e rode: sudo smartctl -a /dev/sda"),
    "disco_protegido": Codigo("F3", "disco só leitura", "O disco foi travado contra gravação",
                              "O Linux faz isso quando encontra erros no disco. Copie seus arquivos e reinicie."),
    "disco_cheio": Codigo("F4", "disco lotado", "Não há mais espaço no disco",
                          "Esvazie a lixeira e apague o que não usa. Para o cache dos pacotes: sudo pacman -Sc"),
    "sem_memoria": Codigo("F5", "faltou memoria", "A memória acabou e o Linux fechou um programa à força",
                          "Feche abas e programas. Se acontece sempre, o computador precisa de mais memória."),
    "hardware": Codigo("F6", "falha de hardware", "O processador ou a memória RAM acusou um defeito físico",
                       "Reencaixe os pentes de memória e teste com o memtest86+. Veja: journalctl -k -g 'Hardware Error'"),
    "ventoinha": Codigo("F7", "ventoinha parada", "Uma ventoinha parou de girar",
                        "Desligue e veja se há algo preso nas pás ou se o fio dela soltou."),
    # ---- alertas: N bipes curtos (um só é "tudo certo", por isso começam em dois)
    "erro": Codigo("A2", "erro", "Um programa mostrou uma janela ou aviso de erro", "Leia a janela de erro na tela."),
    "programa": Codigo("A3", "programa fechou", "Um programa travou e fechou sozinho", "Abra de novo. Para saber mais: coredumpctl list"),
    "servico": Codigo("A4", "servico falhou", "Um serviço do sistema não conseguiu funcionar", "Veja os detalhes com: systemctl status NOME. Se não usa esse serviço, ponha o nome em ignorar_servicos, no config.toml."),
    "memoria": Codigo("A5", "memoria cheia", "A memória está quase no fim", "Feche abas e programas antes que o computador fique lento."),
    "disco_quase": Codigo("A6", "disco quase cheio", "O disco está quase cheio", "Apague o que não usa antes que lote."),
    "rede": Codigo("A7", "sem rede", "A conexão com a rede caiu e não voltou", "Confira o cabo, o Wi-Fi ou o roteador."),
    "usb": Codigo("A8", "usb com defeito", "Um aparelho USB não funcionou", "Troque de porta ou de cabo. Pode ser curto ou falta de energia."),
    "arduino": Codigo("A9", "arduino falhou", "O Arduino travou ou a energia da USB dele oscilou, e ele se recuperou",
                      "Se repetir, troque o cabo USB, use uma porta da parte de trás e confira os fios."),
}
POR_CODIGO = {c.codigo.lower(): nome for nome, c in CODIGOS.items()}


def bipes(nome):
    """(longos, curtos)"""
    codigo = CODIGOS[nome].codigo
    return int(codigo[0] == "F"), int(codigo[1])


def legivel(unidade):
    """O systemd escreve alguns caracteres do nome assim: "app-nm\\x2dapplet" é o "app-nm-applet"."""
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), unidade)


def grave(nome):
    return CODIGOS[nome].codigo[0] == "F"


NUCLEO = [      # o que o kernel escreve -> (problema, como tirar o detalhe)
    ("hardware", re.compile(r"\[Hardware Error\]|Machine check events logged|EDAC .*\b(?:CE|UE)\b.* on ")),
    ("temperatura_critica", re.compile(r"temperature (?:is )?above threshold", re.I)),
    ("sem_memoria", re.compile(r"[Oo]ut of memory: Killed process \d+ \((?P<d>[^)]+)\)")),
    ("disco_defeito", re.compile(r"(?:I/O error,? (?:on )?dev |Buffer I/O error on dev(?:ice)? |critical medium error, dev )(?P<disco>[\w-]+)"
                                 r"|(?:BTRFS|EXT4-fs|F2FS-fs) (?:error|critical)[^(]*\((?:device )?(?P<disco2>[\w-]+)"
                                 r"|XFS \((?P<disco3>[\w-]+)\): .*(?:[Cc]orruption|I/O error)")),
    ("usb", re.compile(r"(?P<d>usb \S+): (?:device not accepting address|.*over-current)|usb (?P<d2>\S+): unable to enumerate USB device"
                       r"|(?P<d3>\S+): unable to enumerate USB device", re.I)),
    ("programa", re.compile(r"^(?:traps: )?(?P<d>.+?)\[(?P<pid>\d+)\](?:: segfault at| general protection| trap )"
                            r"|^Process (?P<pid2>\d+) \((?P<d2>[^)]+)\) of user \d+ dumped core")),
]
MOTIVOS = {"timeout": "demorou demais para ligar ou desligar", "exit-code": "terminou com erro", "signal": "foi derrubado",
           "core-dump": "travou e fechou", "watchdog": "parou de responder", "start-limit-hit": "falhou várias vezes seguidas",
           "oom-kill": "faltou memória", "resources": "faltou um recurso do sistema", "dependency": "outro serviço de que ele precisa falhou"}
EVENTO_DURA = 600          # segundos em que um acontecimento (programa que fechou, erro do disco) continua na lista
# testam a placa de vídeo quebrando de propósito num processo à parte: o navegador continua bem
SONDAS = {"gfxtest", "glxtest", "vaapitest", "vulkantest"}
# programas rodando de uma pasta temporária são testes recém-compilados: quebrar faz parte do trabalho
TEMPORARIAS = ("/tmp/", "/var/tmp/", "/dev/shm/")


def coredump_ativo(padrao="/proc/sys/kernel/core_pattern"):
    """O systemd-coredump recebe os travamentos? Então cada um ganha um registro com o caminho do programa."""
    try:
        return "systemd-coredump" in Path(padrao).read_text()
    except OSError:
        return False


def texto_do_registro(valor):
    """Um campo do journal em JSON: o que não é UTF-8 vem como lista de bytes."""
    if isinstance(valor, list):
        try:
            return bytes(valor).decode(errors="replace")
        except (TypeError, ValueError):
            return ""
    return valor if isinstance(valor, str) else ""


def registro_do_travamento(pid, nome, quando=None):
    """O travamento deste número e nome guardado pelo systemd-coredump, em JSON (os testes trocam esta função).
    A janela parte da hora do próprio travamento ('quando', em segundos): o registro sai logo depois da mensagem do
    núcleo, e um mais velho é de outro travamento com o mesmo número e nome."""
    filtro = [f"COREDUMP_PID={pid}"] + [f"COREDUMP_COMM={nome}"] * bool(nome)
    janela = ["--since", f"@{int(quando) - 5}", "--until", f"@{int(quando) + 300}"] if quando else ["--since", "-12min"]
    return subprocess.run(["journalctl", "-b", *janela, "-o", "json", "-n", "1", "--output-fields=COREDUMP_EXE", *filtro],
                          capture_output=True, text=True, timeout=3).stdout


def executavel(pid, nome="", proc="/proc", quando=None):
    """O caminho do programa que travou: pelo /proc enquanto o núcleo ainda guarda o processo, ou pelo registro do
    systemd-coredump. O nome confere que é o mesmo processo (ao entrar, relemos 10 minutos de mensagens, e o número
    pode já ser de outro). "" se não der para saber."""
    nome = nome.strip()[:15]                   # o núcleo guarda só 15 letras do nome
    try:                                       # o nome pode vir cortado no meio de uma letra acentuada
        if not nome or Path(f"{proc}/{pid}/comm").read_text(errors="replace").strip() == nome:
            return os.readlink(f"{proc}/{pid}/exe").removesuffix(" (deleted)")
    except OSError:
        pass
    try:
        saida = registro_do_travamento(pid, nome, quando)
        return texto_do_registro(json.loads(saida.splitlines()[-1]).get("COREDUMP_EXE")) if saida.strip() else ""
    except (OSError, subprocess.SubprocessError, ValueError, IndexError, AttributeError):
        return ""


class Saude:
    """verificar() procura problemas; novidades() diz o que anunciar agora."""
    PASTAS = ("/", "/home", "/var", "/boot")

    def __init__(self, ajustes, rodando=lambda: True, ao_entrar=False, escutar=True,
                 proc="/proc", hwmon="/sys/class/hwmon", cpu="/sys/devices/system/cpu", blocos="/sys/class/block",
                 espera_registro=None):
        self.a = ajustes
        # ao vivo, a mensagem do núcleo chega cerca de 1 s antes do registro do coredump, que diz de onde o programa
        # rodava; se o processo já sumiu, espera esse registro um pouco antes de decidir
        self.espera_registro = (5.0 if coredump_ativo() else 0.0) if espera_registro is None else espera_registro
        self.pendentes, self.trava_pendentes = {}, threading.Lock()      # pid -> (nome, quando)
        self.proc, self.hwmon, self.cpu, self.blocos = Path(proc), Path(hwmon), Path(cpu), Path(blocos)
        self.trava = threading.Lock()
        self.verificando = threading.Lock()      # o painel pode pedir uma verificação enquanto a thread faz a dela
        self.ativos = {}           # nome -> dict(desde, detalhe, ate, anunciado)
        self.calados = set()       # silenciados até o problema passar
        self.historico = deque(maxlen=50)
        self.ventos, self.seguidas, self.freadas = {}, {}, None
        self.placa = None          # última leitura da saúde do Arduino
        self.usb_normal = 0
        self.servicos_em = 0.0
        self.falhas = {}           # serviço -> (é do usuário?, motivo, nome da unidade para o systemctl)
        if escutar:
            # em JSON: cada registro traz a própria hora e, o do systemd-coredump, o caminho do programa que travou
            self.cmd = ["journalctl", "-b", "-f", "-o", "json", "-n", "all" if ao_entrar else "0", "--since", "-10min",
                        "--output-fields=MESSAGE,COREDUMP_EXE", "_TRANSPORT=kernel", "+", "SYSLOG_IDENTIFIER=systemd-coredump"]
            _escuta(self.cmd, self.registro_do_nucleo, rodando)

    # ------------------------------------------------------------ lista de problemas
    def marcar(self, nome, detalhe="", dura=None):
        """Um problema apareceu ou continua. Com 'dura', some sozinho depois desse tempo."""
        agora = time.monotonic()
        with self.trava:
            x = self.ativos.get(nome)
            if not x:      # já completo: outra thread lê sem a trava
                x = self.ativos[nome] = {"desde": time.time(), "anunciado": None, "outro": False, "detalhe": detalhe,
                                         "ate": agora + dura if dura else None}
                self.registrar(nome, detalhe)
            elif dura and detalhe != x["detalhe"]:
                x["outro"] = True              # outro acontecimento do mesmo tipo
                self.registrar(nome, detalhe)
            x["detalhe"], x["ate"] = detalhe, agora + dura if dura else None

    def limpar(self, nome):
        with self.trava:
            self.ativos.pop(nome, None)
            self.calados.discard(nome)

    def _estado(self, nome, ruim, detalhe="", vezes=1):
        """Para o que se mede: só vale depois de 'vezes' leituras ruins seguidas."""
        self.seguidas[nome] = self.seguidas.get(nome, 0) + 1 if ruim else 0
        if self.seguidas[nome] >= vezes:
            self.marcar(nome, detalhe)
        elif not ruim:
            self.limpar(nome)

    def registrar(self, nome, detalhe=""):
        self.historico.appendleft({"quando": time.time(), "nome": nome, "detalhe": detalhe})

    def novidades(self):
        """[(nome, detalhe)] a anunciar: os que apareceram agora e os que continuam há tempo demais. Graves primeiro."""
        agora, dizer = time.monotonic(), []
        with self.trava:
            for nome, x in list(self.ativos.items()):
                if x["ate"] and agora > x["ate"]:
                    del self.ativos[nome]
                    self.calados.discard(nome)
                    continue
                de_novo = self.a["repetir_minutos"] * 60 / (3 if grave(nome) else 1)
                # uma rajada de acontecimentos iguais vira um aviso por minuto
                novo = x["anunciado"] is None or x["outro"] and agora - x["anunciado"] > 60
                if novo or not x["ate"] and de_novo and nome not in self.calados and agora - x["anunciado"] >= de_novo:
                    x["anunciado"], x["outro"] = agora, False
                    dizer.append((nome, x["detalhe"]))
        return sorted(dizer, key=lambda d: not grave(d[0]))

    def repetir(self):
        """Anuncia de novo tudo o que está na lista."""
        with self.trava:
            for x in self.ativos.values():
                x["anunciado"] = None
            self.calados.clear()

    def calar(self):
        with self.trava:
            self.calados |= self.ativos.keys()
            return len(self.ativos)

    def lista(self):
        with self.trava:
            return [{"nome": n, "desde": x["desde"], "detalhe": x["detalhe"], "calado": n in self.calados}
                    for n, x in sorted(self.ativos.items(), key=lambda i: not grave(i[0]))]

    def fazer(self, nome, detalhe=""):
        """O conselho de cada problema. Nos serviços, com o nome e o motivo de verdade."""
        conselho = CODIGOS[nome].fazer
        qual = detalhe.split(", ")[0]
        if nome != "servico" or qual not in self.falhas:
            return conselho
        usuario, motivo, unidade = self.falhas[qual]
        motivo = f"O {qual} {MOTIVOS[motivo]}. " if motivo in MOTIVOS else ""
        return motivo + conselho.replace("systemctl status NOME", f"systemctl {'--user ' if usuario else ''}status {shlex.quote(unidade)}") \
            .replace("o nome em", f'"{qual}" em')

    # ------------------------------------------------------------ medidas
    def verificar(self):
        with self.verificando:
            for medida in (self._memoria, self._discos, self._ventoinhas, self._freada, self._servicos):
                try:
                    medida()
                except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError):   # um arquivo que falta não impede as outras
                    continue

    def _memoria(self):
        m = {l.split(":")[0]: int(l.split()[1]) for l in (self.proc / "meminfo").read_text().splitlines() if ":" in l}
        livre = m["MemAvailable"] / m["MemTotal"]
        troca = m["SwapFree"] / m["SwapTotal"] if m.get("SwapTotal") else 0
        ja = "memoria" in self.ativos
        self._estado("memoria", livre < 0.05 or livre < 0.10 and troca < 0.10 or ja and livre < 0.12, f"{livre:.0%} livre", 1 if ja else 3)

    def _discos(self):
        vistos, protegido, pior = set(), [], (0, "", False)
        for pasta in self.PASTAS:
            try:
                s = os.statvfs(pasta)
            except OSError:
                continue
            if not s.f_blocks or (s.f_blocks, s.f_bfree) in vistos:
                continue                       # o mesmo disco, montado em dois lugares
            vistos.add((s.f_blocks, s.f_bfree))
            if s.f_flag & os.ST_RDONLY and pasta in ("/", "/home"):
                protegido.append(pasta)
            usado = 1 - s.f_bavail / max(1, s.f_blocks - s.f_bfree + s.f_bavail)
            livre, total = s.f_bavail * s.f_frsize, s.f_blocks * s.f_frsize
            pior = max(pior, (usado, f"{pasta} está {usado:.0%} cheio", usado >= 0.98 or total > 5e9 and livre < 5e8))
        usado, detalhe, lotado = pior
        self._estado("disco_protegido", bool(protegido), " ".join(protegido))
        self._estado("disco_cheio", lotado, detalhe)
        self._estado("disco_quase", not lotado and usado * 100 >= self.a["disco_alerta"], detalhe)

    def _ventoinhas(self):
        paradas, existe = [], False
        for arq in self.hwmon.glob("hwmon*/fan*_input"):
            try:
                rpm = int(arq.read_text())
            except (OSError, ValueError):
                continue
            existe = True
            self.ventos[arq] = max(rpm, self.ventos.get(arq, 0))
            if rpm == 0 and self.ventos[arq] > 300:      # conector vazio nunca girou: não conta
                paradas.append(arq.name.split("_")[0])
        if existe:
            self._estado("ventoinha", bool(paradas), " ".join(paradas), 3)

    def _freada(self):
        """O processador diminui a própria velocidade quando chega ao limite de temperatura."""
        vezes = sum(int(a.read_text()) for a in self.cpu.glob("cpu*/thermal_throttle/*_throttle_count"))
        if self.freadas is not None and vezes > self.freadas:
            self.marcar("temperatura_critica", "o processador ficou mais lento para não queimar", EVENTO_DURA)
        self.freadas = vezes

    def temperatura(self, graus):
        """Chamado a cada leitura do termômetro."""
        x = self.ativos.get("temperatura_critica")
        if graus is None or x and x["ate"]:
            return
        self._estado("temperatura_critica", bool(self.a["critica"]) and graus >= self.a["critica"] - (5 if x else 0), f"{graus} °C", 1 if x else 3)

    def _servicos(self):
        if time.monotonic() < self.servicos_em:
            return
        self.servicos_em = time.monotonic() + 60
        falhas = {}
        ignorar = {legivel(n.removesuffix(".service")) for n in self.a["ignorar_servicos"]}
        for de in ((), ("--user",)):
            for l in _roda("systemctl", *de, "list-units", "--failed", "--plain", "--no-legend").splitlines():
                unidade = l.split()[0].removesuffix(".service") if l.strip() else ""
                nome = legivel(unidade)
                if nome and nome not in ignorar:
                    porque = self.falhas.get(nome) or (bool(de), _roda("systemctl", *de, "show", "-p", "Result", "--value", "--", l.split()[0]).strip(), unidade)
                    falhas[nome] = porque
        self.falhas, falhos = falhas, list(falhas)
        antes = self.ativos.get("servico")
        if antes and set(falhos) - set(antes["detalhe"].split(", ")):
            self.limpar("servico")             # mais um serviço falhou: é novidade
        self._estado("servico", bool(falhos), ", ".join(falhos))

    # ------------------------------------------------------------ acontecimentos
    def registro_do_nucleo(self, registro):
        """Um registro do journal em JSON. A mensagem do systemd-coredump tem várias linhas (a pilha vem junto)."""
        try:
            e = json.loads(registro)
            quando = int(e.get("__REALTIME_TIMESTAMP", 0)) / 1e6 or None
        except (ValueError, TypeError, AttributeError):
            return
        exe = texto_do_registro(e.get("COREDUMP_EXE"))
        for linha in texto_do_registro(e.get("MESSAGE")).splitlines():
            self.linha_do_nucleo(linha, quando, exe)

    def linha_do_nucleo(self, linha, quando=None, exe=""):
        """'quando': a hora da mensagem; 'exe': o caminho do programa, se o próprio registro já disse."""
        if hasattr(self, "cmd"):
            self.cmd[6] = "0"                  # se o journalctl cair e voltar, não conta tudo outra vez
        for nome, padrao in NUCLEO:
            m = padrao.search(linha)
            if not m:
                continue
            grupos = m.groupdict()
            achado = next((v for k, v in grupos.items() if v and not k.startswith("pid")), "")
            if nome == "disco_defeito" and not self._disco_fixo(achado):
                return                         # um pendrive tirado sem desmontar também dá erro
            if nome == "programa" and achado.strip() in SONDAS | set(self.a.get("ignorar_programas", ())):
                return
            pid = grupos.get("pid") or grupos.get("pid2")
            if nome == "programa" and pid:
                caminho = exe or executavel(pid, achado, self.proc, quando)
                with self.trava_pendentes:
                    if not caminho and self.espera_registro:
                        if pid not in self.pendentes:      # outra linha do mesmo travamento não espera de novo
                            self.pendentes[pid] = (achado.strip(), quando)
                            t = threading.Timer(self.espera_registro, self._decide_depois, (pid,))
                            t.daemon = True
                            t.start()
                        return
                    # o registro chegou: decide aqui, e quem esperava por ele não decide de novo
                    for p, (n, _) in list(self.pendentes.items()):
                        if p == pid or n == achado.strip():
                            del self.pendentes[p]
                if caminho.startswith(TEMPORARIAS):
                    return
            self.marcar(nome, achado, EVENTO_DURA)
            return

    def _decide_depois(self, pid):
        """O registro do coredump não chegou a tempo: pergunta mais uma vez e, sem resposta, conta o travamento."""
        with self.trava_pendentes:
            espera = self.pendentes.pop(pid, None)
        if espera is None:
            return                             # o registro já decidiu
        achado, quando = espera
        if not executavel(pid, achado, self.proc, quando).startswith(TEMPORARIAS):
            self.marcar("programa", achado, EVENTO_DURA)

    def _disco_fixo(self, nome):
        bloco = self.blocos / nome
        if not bloco.exists() or nome.startswith(("sr", "fd", "loop")):
            return False
        bloco = bloco.resolve()
        for pasta in (bloco, bloco.parent):    # a partição não diz se é removível; o disco, sim
            try:
                return (pasta / "removable").read_text().strip() == "0"
            except OSError:
                continue
        return True

    def arduino(self, s):
        """A placa contou como está (Display.saude())."""
        antes, self.placa = self.placa, s
        if not s:
            self.placa = antes
            return
        self.usb_normal = max(self.usb_normal, s["usb"])
        if antes is None:          # primeira leitura: o que aconteceu antes do serviço ligar não conta, mas o que veio depois, sim
            antes = {"reinicios": 0, "travadas": s["travadas"] - (s["causa"] == "travou" and s["reinicios"] > 0)}
        if s["travadas"] > antes["travadas"]:
            comando = f", comando {s['comando']}" if s["comando"] else ""
            self.marcar("arduino", f"travou em: {s['onde']}{comando}", EVENTO_DURA)
        elif s["reinicios"] > antes["reinicios"]:
            self.marcar("arduino", "reiniciou no meio do uso", EVENTO_DURA)
        if s["usb_min"] < self.usb_normal - 500:
            self.marcar("arduino", f"a energia da USB caiu para {s['usb_min'] / 1000:.1f} V", EVENTO_DURA)
