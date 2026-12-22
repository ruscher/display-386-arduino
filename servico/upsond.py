#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Serviço do display UPSON 188: observa o Big WindowMaker e comanda o Arduino."""
import functools
import json
import os
import re
import shlex
import signal
import socket
import sys
import threading
import time
import tomllib
from collections import namedtuple
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import animacoes
import caminhos
import detectores
import diagnostico
import musicas
import sinais
import sobre
from desempenho import PERFIS, Desempenho
from display import Display

RAIZ = Path(__file__).resolve().parent.parent
PADRAO = {
    "porta": "", "brilho": 63, "brilho_dormindo": 12, "ocioso_minutos": 2, "dormir_minutos": 30, "porta_http": 8188,
    "temperatura": {"mostrar": True, "mostrar_cpu": True, "alerta": 80},
    "detectar": {
        "barras_de_progresso": True, "titulos_de_janelas": True, "programas": True, "downloads": True,
        "janela_nova": True, "processador": True, "processador_limite": 90,
        "janela_de_erro": True, "notificacoes": True, "jogos": True, "musica": True, "filmes": True, "microfone": True, "volume": True,
        "usb": True, "rede": True, "tela_bloqueada": True, "hora_cheia": True, "jogos_extras": [],
        "email": True, "bateria": True, "bateria_fraca": 15, "bateria_critica": 5,
        "pastas_de_download": ["~/Downloads"], "ignorar_programas": [], "ignorar_janelas": []},
    "diagnostico": {"ligado": True, "bipes": True, "autoteste": True, "repetir_minutos": 30, "critica": 90, "disco_alerta": 90,
                    "ignorar_servicos": [], "ignorar_programas": []},
    "turbo": {"desempenho": True, "perfil_ligado": "performance", "perfil_desligado": "balanced", "notificar": True},
}

PINOS_SEG = [*range(2, 9), *range(11, 19)]      # D9 e D10 são do speaker e A5 (19) do botão turbo
THRILLER_DE_NOVO = 600      # segundos: se o processador ficar esquentando e esfriando, a música não repete antes disso
REDE_CAIU = 30             # segundos sem rede até virar o problema A7; antes disso é só o "SEM rEdE" (o celular reconectando)
MODEM_DE_NOVO = 300         # segundos: com o Wi-Fi caindo e voltando, o modem não toca a cada volta
EMAIL_DE_NOVO = 60          # segundos: dez e-mails de uma vez tocam a música uma vez só
DESPEDIDA_MAX = 4.0         # segundos que o desligamento espera a música do "Bye" (o systemd espera no máximo 5)
COMEMORAR_DE_NOVO = 20      # segundos: a música tem 19, e uma instalação com várias barras não deve recomeçá-la
TAREFAS = {"instalando", "baixando", "copiando", "carregando", "aguardando", "progresso"}      # todas usam a barra que vai e volta
CARREGANDO = "pingue"
# o que o computador está fazendo por bastante tempo; a temperatura aparece no meio
TEMPERATURA_A_CADA, TEMPERATURA_POR = 45, 7
# em uso, a temperatura e o uso do processador se revezam: tantos segundos de cada
CICLO_TEMPERATURA, CICLO_CPU = 10, 5
# existe se o "Hello" já passou nesta sessão; some sozinho quando o computador desliga
JA_DISSE_HELLO = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "upson-hello-{}")

AVISO_CALOR, TUDO_OK = animacoes.AVISO_CALOR, animacoes.TUDO_OK
AVISO_CALOR_A_CADA = 40     # segundos: entre uma passada e outra, a temperatura pisca com fogo
LETRA_MS = 290
DETECTOR_PARADO = 60        # segundos: detectores presos por mais que isso, e o systemd reinicia o serviço
# texto: passa pelo display; codigo: duas letras paradas; bipes: (longos, curtos), tocados quando a tela aparece
Tela = namedtuple("Tela", "estado progresso numero anim texto codigo bipes", defaults=(None,) * 6)
SEPARA = Tela("alerta", numero=-1)      # a tela em branco entre dois problemas


def nomes_do_sistema(arquivos=("/etc/os-release", "/usr/lib/os-release")):
    """(nome, base) do os-release: o NAME e o "based on ..." do PRETTY_NAME (ex.: Big WindowMaker e BigLinux)."""
    for arquivo in arquivos:
        try:
            linhas = Path(arquivo).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        campos = {}
        for linha in linhas:
            chave, igual, valor = linha.partition("=")
            if igual and not chave.lstrip().startswith("#"):
                try:
                    campos[chave.strip()] = " ".join(shlex.split(valor))     # tira aspas e escapes, como o shell
                except ValueError:
                    pass
        nome = campos.get("NAME", "").strip() or "Linux"       # o padrão da especificação do os-release
        base = re.search(r"\bbased on\s+(.+)", campos.get("PRETTY_NAME", ""), re.I)
        base = base.group(1).strip(" .,;()") if base else ""
        return nome, "" if base.casefold() == nome.casefold() else base
    return "Linux", ""


def duracao_texto(texto):
    return (len(animacoes.texto_livre(texto)) - 1) * LETRA_MS / 1000


def avisar_systemd(recado):
    """O systemd reinicia o serviço se ele parar de mandar WATCHDOG=1 (veja upson.service.modelo)."""
    onde = os.environ.get("NOTIFY_SOCKET")
    if onde:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                s.sendto(recado.encode(), "\0" + onde[1:] if onde[0] == "@" else onde)
        except OSError:
            pass


def avisar(msg):
    print(msg, flush=True)


def ler_config(caminho=None):
    """O config.toml do usuário (ou o do projeto), por cima dos valores padrão."""
    caminho = caminho or caminhos.do_usuario("config.toml")
    c = json.loads(json.dumps(PADRAO))
    try:
        lido = tomllib.loads(caminho.read_text())
    except FileNotFoundError:
        return c
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        avisar(f"config.toml com erro ({e}); usando os valores padrão")
        return c
    secoes = [(c, lido)] + [(c[s], lido[s]) for s in ("temperatura", "detectar", "diagnostico", "turbo") if isinstance(lido.get(s), dict)]
    for destino, origem in secoes:
        for k, v in origem.items():
            if isinstance(v, dict) and isinstance(destino.get(k), dict):
                continue                       # seção, tratada à parte
            minutos = k.endswith("_minutos")
            if minutos and type(v) in (int, float) and v < 0:
                avisar(f"config.toml: ignorei '{k}' (tempo negativo; use 0 para desligar)")
            elif k in destino and isinstance(v, list) and not all(isinstance(x, str) for x in v):
                avisar(f"config.toml: ignorei '{k}' (a lista deve ter só textos entre aspas)")
            elif k == "porta_http" and type(v) is int and not 1024 <= v <= 65535:
                avisar(f"config.toml: ignorei 'porta_http' ({v}; use de 1024 a 65535)")
            elif k in destino and (type(v) is type(destino[k]) or minutos and type(v) is float):
                destino[k] = v
            else:
                avisar(f"config.toml: ignorei '{k}' (nome desconhecido ou tipo errado)")
    for k in ("brilho", "brilho_dormindo"):
        c[k] = max(1, min(63, c[k]))
    return c


def pid_vivo(pid):
    return os.path.exists(f"/proc/{pid}")


class Cerebro:
    """Decide o que mostrar. Ordem: calibração > problema do computador (diagnóstico) > aviso de temperatura alta > pedido manual
    > acontecimento (concluído, USB...) > percentual > CPU quente > tarefa > sono > tela bloqueada > jogo > filme > microfone > música > temperatura ou show."""

    def __init__(self, cfg, display):
        self.cfg, self.display = cfg, display
        self.trava = threading.RLock()
        self.manual = None          # dict(estado, progresso, numero, ate, pid)
        self.fila = []              # [(Tela, segundos)]: acontecimentos, um depois do outro
        self.fila_ate = None        # quando o primeiro da fila termina
        self.calibrando_ate = 0.0
        self.auto = None            # (estado, progresso) detectado
        self.tarefas = {}           # de onde veio -> a tarefa que está sendo acompanhada
        self.atividade = None       # "trancado", "jogando", "filme", "noar" ou "musica"
        self.comemorou = self.deu_erro = self.avisou = -1e9
        self.hora = time.localtime().tm_hour
        self.envio = threading.RLock()      # quem está mandando algo para o display
        self.ja_saudou = Path(JA_DISSE_HELLO.format(cfg["porta_http"]))
        self.despedida = False      # o computador está desligando ou suspendendo
        self.dormindo = False
        self.temp = None            # °C
        self.proxima_temp = 0.0
        self.enviado = self.conexao = None
        self.ultimo_envio = 0.0
        self.rodando = True
        self.parado = None          # segundos sem mouse nem teclado
        self.volume = None          # o do musicas.txt ou o de 'upson volume': a placa esquece quando reinicia
        self.quente_desde = None
        self.sem_rede_desde = None  # quando a rede caiu, enquanto não volta
        self.autoteste_em = None
        self.detectou_em = time.monotonic()
        self.reinicios_vistos = 0
        self.sistema = nomes_do_sistema()
        self.nomes = [animacoes.nome_livre(t) for t in self.sistema]      # o Arduino os guarda e mostra no show
        self.mostrando = {"estado": "ocioso", "progresso": None}
        self.eventos, self.avisou_quente, self.quente_de_novo = {}, False, 0.0
        try:
            lidas, self.eventos, self.volume = musicas.ler()
            self.musicas = musicas.nomes(lidas)       # na ordem do Arduino: as músicas e, por último, o modem
            self.musicas_id = musicas.identidade(lidas, self.eventos)
        except (OSError, ValueError) as e:
            avisar(f"musicas.txt: {e}")
            self.musicas, self.musicas_id = [], None
        self.avisou_musicas = None  # a identidade da placa sobre a qual já avisamos
        self.modem_de_novo = self.email_de_novo = 0.0
        self.duracoes = {**musicas.DURACAO_EFEITOS, **{n: sum(ms for _, ms in v) / 1000 for n, v in lidas.items()}} if self.musicas else {}
        self._monta_detectores()
        self.desempenho = Desempenho(cfg["turbo"], avisar, lambda: self.rodando) if cfg["turbo"]["desempenho"] else None
        self.proximo_turbo = 0.0
        d = cfg["diagnostico"]
        self.saude = diagnostico.Saude(d, lambda: self.rodando, ao_entrar=not self.ja_saudou.exists(), escutar=d["ligado"])

    # ------------------------------------------------------------ detectores
    def _monta_detectores(self):
        d = self.cfg["detectar"]
        jogos = detectores.jogos_instalados() | set(d["jogos_extras"]) if d["jogos"] else None
        self.proc = detectores.Processos(d["ignorar_programas"], jogos)
        pastas = [os.path.expanduser(p) for p in d["pastas_de_download"]]
        self.down = detectores.Downloads(pastas) if d["downloads"] else None
        self.cpu = detectores.Cpu(d["processador_limite"]) if d["processador"] or self.cfg["temperatura"]["mostrar_cpu"] else None
        self.bateria = detectores.Bateria(d["bateria_fraca"], d["bateria_critica"]) if d["bateria"] else None
        t = self.cfg["temperatura"]
        self.termometro = detectores.Temperatura(t["alerta"])
        self.jan = self.barras = None
        self.tentar_x = 0.0
        self.erro_x = ""
        vivo = lambda: self.rodando
        self.som = sinais.Som(vivo) if d["musica"] or d["filmes"] or d["microfone"] or d["volume"] else None
        self.dancando = sinais.Barras(self._altura_das_barras, vivo) if d["musica"] else None
        self.avisos = sinais.Avisos(vivo) if d["notificacoes"] or d["janela_de_erro"] or d["email"] else None
        self.usb = sinais.Usb() if d["usb"] else None
        self.rede = sinais.Rede() if d["rede"] else None

    def _janelas(self):
        if self.jan is None and time.monotonic() >= self.tentar_x:
            self.tentar_x = time.monotonic() + 10
            os.environ.setdefault("DISPLAY", ":0")
            try:
                self.jan = detectores.Janelas()
                self.erro_x = ""
                if self.barras is None and self.cfg["detectar"]["barras_de_progresso"]:
                    self.barras = detectores.BarrasDeProgresso(self.cfg["detectar"]["ignorar_janelas"])
                avisar(f"Window Maker: conectado ({'Wayland' if isinstance(self.jan, detectores.JanelasWayland) else 'X11'})")
            except Exception as e:             # sem sessão gráfica (ainda): tenta de novo depois
                if str(e) != self.erro_x:
                    self.erro_x = str(e)
                    avisar(f"Sem acesso às janelas por enquanto: {e}")
        return self.jan

    def _detecta(self):
        """Uma leitura de todos os detectores. Devolve ({origem: (estado, progresso)}, segundos parado ou None)."""
        d, achados, parado = self.cfg["detectar"], {}, None      # None: sem sessão gráfica para saber
        jan = self._janelas()
        cheia = None
        if jan:
            try:
                titulo = jan.ler()
                parado, cheia = jan.segundos_parado(), jan.cheia
                erro = jan.erro
                if self.barras:
                    self.barras.interessar(*jan.interessantes())
                    achados["barras"] = self.barras.ler()
                    erros, prontas = self.barras.acontecimentos()
                    erro = erro or bool(erros)
                    if prontas:
                        self.comemorar()
                if d["titulos_de_janelas"]:
                    achados["titulos"] = titulo
                if erro and d["janela_de_erro"]:
                    self.acusar_erro()
                elif jan.nova and d["janela_nova"] and self.atividade not in ("jogando", "filme"):
                    self.mostrar_avulso("janela", 1.2, so_ocioso=True)
            except Exception as e:             # a sessão terminou
                avisar(f"Window Maker: conexão perdida ({e})")
                self.jan = None
                try:
                    jan.fechar()
                except Exception:
                    pass
        programas = self.proc.ler()
        if d["programas"] and programas:
            # um compilador não esconde o fim da instalação que o chamou
            achados["compilador" if programas[0] == "trabalhando" else "programas"] = programas
        if self.down:
            achados["downloads"] = self.down.ler(self.proc.navegadores)
            if self.down.concluidos:
                self.comemorar()
        if self.cpu:
            ocupado = self.cpu.ler()
            if d["processador"]:
                achados["processador"] = ocupado
        if time.monotonic() >= self.proxima_temp:
            self.proxima_temp = time.monotonic() + 2
            self.temp = self.termometro.ler()
            if self.cfg["diagnostico"]["ligado"]:
                self.saude.temperatura(self.temp)
        self._ve_atividade(cheia)              # antes dos acontecimentos: o modem olha se começou um filme agora
        self._acontecimentos()
        return {k: v for k, v in achados.items() if v}, parado

    def _acontecimentos(self):
        """Notificações, USB, rede e a hora cheia."""
        d, agora = self.cfg["detectar"], time.monotonic()
        for tipo in self.avisos.ler() if self.avisos else ():
            if tipo == "erro" and d["janela_de_erro"]:
                self.acusar_erro()
            elif tipo == "concluido" and d["notificacoes"]:
                self.comemorar()
            elif tipo == "email" and d["email"]:
                self._chegou_email()
            elif d["notificacoes"] and agora - self.avisou > 10:
                self.avisou = agora
                self.mostrar_avulso("mensagem", so_ocioso=True)
        for x in (self.usb, self.rede):
            nome = x.ler() if x else None
            if nome == "semrede":
                self.sem_rede_desde = agora
            elif nome == "comrede":
                self.sem_rede_desde = None
                self.saude.limpar("rede")
                self._tira_da_fila(self._e_da_rede)     # o "SEM rEdE" e o A7 ficaram velhos: não barram a volta
            if nome and self.mostrar_avulso(nome, so_ocioso=True) and nome == "comrede":
                self._toca_modem()                 # o modem discado conectando, junto com o "rEdE on"
        bateria = self.bateria.ler() if self.bateria else None
        if bateria:
            self._bateria_fraca(*bateria)
        if self.sem_rede_desde is not None and agora - self.sem_rede_desde >= REDE_CAIU and self.cfg["diagnostico"]["ligado"]:
            self.saude.marcar("rede")              # caiu e não voltou: aí é problema
        h = time.localtime()
        if h.tm_hour != self.hora:
            self.hora = h.tm_hour
            if d["hora_cheia"] and h.tm_min == 0 and not self.dormindo:
                self.mostrar([(Tela("hora", anim="janela"), 0.9), (Tela("hora", numero=h.tm_hour), 3)], so_ocioso=True)

    def _chegou_email(self):
        """O envelope com "E-MAIL" e a música; vários e-mails seguidos não repetem a festa."""
        agora = time.monotonic()
        if agora < self.email_de_novo:
            return
        self.email_de_novo = agora + EMAIL_DE_NOVO
        if self.mostrar_avulso("email", so_ocioso=self.atividade in ("filme", "jogando")):
            self._toca_com_respeito("email")

    def _bateria_fraca(self, nivel, pct):
        """A pilha esvaziando e a porcentagem, com música (até no meio de um filme: é para não perder o trabalho)."""
        self.dormindo = False
        self.mostrar([(Tela("bateria", anim="bateria"), animacoes.duracao("bateria") - 0.15), (Tela("bateria", numero=pct), 3)])
        self._toca("bateria_fraca")
        avisar(f"Bateria {'crítica' if nivel == 'critica' else 'fraca'}: {pct}%")

    def _ve_atividade(self, cheia):
        d = self.cfg["detectar"]
        tocando = microfone = False
        if self.som:
            self.som.ler()
            tocando, microfone = self.som.tocando, self.som.microfone
        self.atividade = ("trancado" if d["tela_bloqueada"] and self.proc.bloqueado else
                          "jogando" if d["jogos"] and self.proc.jogando else
                          "filme" if d["filmes"] and cheia and tocando else
                          "noar" if d["microfone"] and microfone else
                          "musica" if d["musica"] and tocando else None)
        if self.dancando:
            (self.dancando.ligado.set if self.atividade == "musica" else self.dancando.ligado.clear)()

    def _altura_das_barras(self, esquerda, direita, pancada):
        """Chamado umas 12 vezes por segundo enquanto há música."""
        if self.mostrando["estado"] == "musica" and not self.despedida and self.display.conectado:
            self.display.comando(f"Y {esquerda} {direita} {pancada}", repetir=False)

    def _atualiza_auto(self, achados):
        """Acompanha cada tarefa do começo ao fim. A que termina é comemorada; a que foi abandonada no meio, não."""
        agora = time.monotonic()
        for origem, (estado, pct) in achados.items():
            x = self.tarefas.setdefault(origem, {"inicio": agora, "leituras": 0, "pct": None, "ritmo": 0.0, "lido": agora})
            if pct is not None:
                if x["pct"] is not None and agora > x["lido"]:
                    x["ritmo"] = max(0.0, (pct - x["pct"]) / (agora - x["lido"])) if pct != x["pct"] else x["ritmo"]
                if pct != x["pct"]:
                    x["lido"] = agora
            x.update(estado=estado, atual=pct, visto=agora, leituras=x["leituras"] + 1, pct=pct if pct is not None else x["pct"])
        for origem, x in list(self.tarefas.items()):
            if agora - x["visto"] <= 1.8:
                continue
            del self.tarefas[origem]
            # os downloads avisam sozinhos quando terminam; e o processador nunca "conclui"
            if x["estado"] == "trabalhando" or origem == "downloads":
                continue
            durou = x["visto"] - x["inicio"]
            # entre uma leitura e outra passa 1 segundo: uma cópia rápida some antes de ser vista em 100%
            if durou > 4 if x["pct"] is None else durou >= 1 and x["pct"] + 1.5 * x["ritmo"] >= 95:
                self.comemorar()
        # sem percentual, precisa aparecer em duas leituras seguidas; um percentual vale mais que um estado sem número
        prontas = [x for x in self.tarefas.values() if x["atual"] is not None or x["leituras"] > 1]
        ordem = sorted(prontas, key=lambda x: (x["atual"] is None, x["estado"] == "trabalhando", -x["visto"]))
        self.auto = (ordem[0]["estado"], ordem[0]["atual"]) if ordem else None

    # ------------------------------------------------------------ pedidos externos
    def mostrar(self, itens, so_ocioso=False):
        """Uma sequência de [(Tela, segundos)] por cima do que estiver aparecendo. Devolve se entrou na fila."""
        with self.trava:
            if so_ocioso and (self.auto or self.manual or self.fila):
                return False
            problemas = self._problemas_na_fila()
            self.fila = problemas + list(itens)
            if not problemas:
                self.fila_ate = None
            return True

    def _problemas_na_fila(self):
        return [x for x in self.fila if self._e_problema(x[0])]

    @staticmethod
    def _e_da_rede(tela):
        c = diagnostico.CODIGOS["rede"]
        return tela.anim == "semrede" or tela.codigo == c.codigo or (tela.estado == "alerta" and tela.texto == c.texto)

    def _tira_da_fila(self, tirar):
        """Tira da fila as telas que 'tirar' aponta, e as telas em branco que separavam os problemas tirados."""
        with self.trava:
            fila = [x for x in self.fila if not tirar(x[0])]
            fila = [x for i, x in enumerate(fila) if x[0] != SEPARA or 0 < i < len(fila) - 1 and fila[i + 1][0] != SEPARA]
            if fila[:1] != self.fila[:1]:
                self.fila_ate = None               # o que aparecia saiu: o próximo começa agora
            self.fila = fila

    @staticmethod
    def _e_problema(tela):
        return bool(tela.codigo) or tela.estado in ("alerta", "erro")

    def anunciar(self, nome, detalhe="", so_um=False):
        """Um problema: o código com os bipes, e o nome passando. As falhas graves repetem os bipes."""
        c, (longos, curtos) = diagnostico.CODIGOS[nome], diagnostico.bipes(nome)
        if nome == "erro":
            diz = (Tela("erro", anim="erro"), animacoes.duracao("erro") - 0.15)
        else:
            # o nome do serviço ou do programa cabe no letreiro; o resto do detalhe fica para o 'upson diagnostico'
            extra = f" {detalhe.split(',')[0][:14]}" if nome in ("servico", "programa", "sem_memoria") and detalhe else ""
            diz = (Tela("alerta", texto=c.texto + extra), duracao_texto(c.texto + extra))
        codigo = (Tela("erro" if nome == "erro" else "alerta", codigo=c.codigo, bipes=(longos, curtos)), longos * 1.15 + curtos * 0.36 + 0.8)
        sem_bipe = (Tela("alerta", codigo=c.codigo), 1.5)
        itens = [codigo, diz]
        if nome != "erro" and not so_um:
            itens += [codigo if longos else sem_bipe, diz]
        with self.trava:
            problemas = self._problemas_na_fila()
            # uma tela em branco entre dois problemas: os bipes de um não se juntam aos do outro
            self.fila = problemas + ([(SEPARA, 1.2)] if problemas else []) + itens
            if not problemas:
                self.fila_ate = None
        avisar(f"Diagnóstico {c.codigo}: {c.nome}{f' ({detalhe})' if detalhe else ''}. {self.saude.fazer(nome, detalhe)}")

    def tudo_certo(self):
        self.mostrar([(Tela("autoteste", texto=TUDO_OK, bipes=(0, 1)), duracao_texto(TUDO_OK))])

    def mostrar_avulso(self, nome, segundos=None, so_ocioso=False, vezes=1):
        # um pouco menos que a duração: o começo da repetição seguinte não aparece
        return self.mostrar([(Tela(nome, anim=nome), segundos or animacoes.duracao(nome, vezes, self.nomes) - 0.15)], so_ocioso)

    def comemorar(self, sempre=False):
        """Terminou um download ou uma barra de progresso: 100, "Concluído" e o Tema da Vitória."""
        agora = time.monotonic()
        with self.trava:
            repetida = agora - self.comemorou < COMEMORAR_DE_NOVO
            if repetida and not sempre:
                return
            auto, manual = self.auto, self.manual      # outra thread pode zerar no meio da conta
            tinha_numero = auto and auto[1] is not None or manual and manual["tela"].progresso is not None
            self.mostrar([(Tela("concluido", progresso=100), 1.6)] * bool(tinha_numero)
                         + [(Tela("concluido", anim="concluido"), animacoes.duracao("concluido") - 0.15)])
            if not repetida:
                self.comemorou = agora
        if not repetida:
            self._toca("concluido")

    def _sem_comemorar(self):
        """O programa que falhou ou foi interrompido também some da lista de tarefas: isso não é uma vitória."""
        self.comemorou = max(self.comemorou, time.monotonic() - COMEMORAR_DE_NOVO + 5)

    def acusar_erro(self, sempre=False):
        agora = time.monotonic()
        with self.trava:
            if agora - self.deu_erro < 8 and not sempre:
                return
            self.deu_erro = agora
        if self.cfg["diagnostico"]["ligado"]:
            self.saude.registrar("erro")
            self.anunciar("erro")
        else:
            self.mostrar_avulso("erro")

    def _toca(self, evento):
        """Toca a música do evento, se houver uma no musicas.txt. Fica quieto se o microfone estiver em uso."""
        nome = self.eventos.get(evento)
        with self.envio:                       # o "Bye" pode estar saindo agora, em outra thread
            if self.despedida or time.monotonic() < self.calibrando_ate:
                return False                   # nada por cima do "Bye" nem da calibração
            if any(t.bipes for t, _ in self.fila[:1]):
                return False                   # não atropela os bipes de um problema: quem conta precisa ouvir todos
            if nome and nome in self.musicas and not (self.som and self.som.microfone) and self.musicas_gravadas() is not False:
                return self.display.conectado and self.display.comando(f"S {self.musicas.index(nome)}") == "OK"
            return False

    def musicas_gravadas(self):
        """A placa tem as músicas do musicas.txt? None se não dá para saber (firmware 4.5, ou sem placa)."""
        da_placa = self.display.musicas_id if self.display.conectado else None
        if da_placa is None or self.musicas_id is None:
            return None
        if da_placa != self.musicas_id and self.avisou_musicas != da_placa:
            self.avisou_musicas = da_placa
            avisar("musicas.txt: mudou depois da última gravação; até rodar 'upson gravar', as músicas ficam caladas "
                   "(o Arduino tocaria a errada)")
        return da_placa == self.musicas_id

    def _toca_com_respeito(self, evento):
        """Música de um acontecimento que pode esperar: nem dormindo, nem num filme ou jogo, nem com a tela bloqueada."""
        if self.dormindo or self.atividade in ("filme", "jogando", "trancado"):
            return False
        return self._toca(evento)

    def _toca_modem(self):
        """O modem da volta da rede, com respeito e não a cada volta."""
        agora = time.monotonic()
        if agora >= self.modem_de_novo and self._toca_com_respeito("rede_on"):
            self.modem_de_novo = agora + MODEM_DE_NOVO

    def pedir(self, pid=None, segundos=None, **o_que):
        with self.trava:
            self.fila = self._problemas_na_fila()
            self.manual = {"tela": Tela(**o_que), "pid": pid, "ate": time.monotonic() + (segundos or 3600)}

    def automatico(self):
        with self.trava:
            self.manual = None
            if not any(tela.estado == "concluido" for tela, _ in self.fila):    # deixa a comemoração terminar
                self.fila = self._problemas_na_fila()

    # ------------------------------------------------------------ ligar, desligar e suspender
    def saudar(self, entrou=False):
        """O "Hello". Ao entrar no computador (e não ao voltar da suspensão), com a música de abertura."""
        self.mostrar([(Tela("hello", anim="hello"), animacoes.duracao("hello") - 0.15), (Tela("carregando", anim=CARREGANDO), 5)])
        if entrou:
            self._toca("ligar")
        if self.cfg["diagnostico"]["ligado"] and self.cfg["diagnostico"]["autoteste"]:
            self.autoteste_em = time.monotonic() + 20

    def despedir(self, desligando=False):
        """Manda o "Bye" e não fala mais com o display. O Arduino passa o letreiro sozinho, mesmo com o computador já parando.
        Desligando ou reiniciando, toca a música de encerramento e segura o desligamento até ela acabar (no máximo 4 s)."""
        ate = inicio = time.monotonic()
        with self.envio:
            if not self.despedida:
                self.despedida = True
                # sem repetir: no desligamento não dá tempo de chamar e reiniciar a placa, e o prazo conta desde o Bye
                self.display.comando(f"F {animacoes.NOMES.index('bye')}", repetir=False)   # o F cala o speaker: a música vem depois
                nome = self.eventos.get("desligar")
                if desligando and nome in self.musicas and self.display.conectado and self.musicas_gravadas() is not False \
                        and self.display.comando(f"S {self.musicas.index(nome)}", repetir=False) == "OK":
                    ate = inicio + min(self.duracoes.get(nome, DESPEDIDA_MAX), DESPEDIDA_MAX)
        time.sleep(max(0.0, ate - time.monotonic()))

    def acordar(self, dormiu=True):
        with self.envio:
            self.despedida, self.enviado = False, None
        if dormiu:
            self.saudar()

    # ------------------------------------------------------------ decisão
    def _da_fila(self):
        agora = time.monotonic()
        while self.fila:
            tela, segundos = self.fila[0]
            if self.fila_ate is None:
                self.fila_ate = agora + segundos
            if agora < self.fila_ate:
                return tela
            self.fila, self.fila_ate = self.fila[1:], None
        return None

    def _decide(self, parado):
        agora = time.monotonic()
        with self.trava:
            m = self.manual
            if m and (agora > m["ate"] or (m["pid"] and not pid_vivo(m["pid"]))):
                m = self.manual = None
            avulso = self._da_fila()
            if avulso and self._e_problema(avulso):
                return avulso
            quente = self.temp is not None and self.termometro.quente
            if not quente:
                self.quente_desde = None
            else:
                self.quente_desde = self.quente_desde or agora
                if (agora - self.quente_desde) % AVISO_CALOR_A_CADA < duracao_texto(AVISO_CALOR):
                    self.dormindo = False
                    return Tela("quente", texto=AVISO_CALOR)
            if avulso and not (m and m["tela"].progresso is not None):
                return avulso
            if m:
                if m["tela"].estado == "cpu" and self.cpu:          # o número ao vivo
                    return Tela("cpu", self.cpu.uso)
                if m["tela"].estado == "temperatura":
                    return Tela("temperatura", self.temp)
                return m["tela"]
        auto = self.auto
        if auto and auto[0] == "trabalhando" and self.atividade:
            auto = None                        # um jogo ocupa o processador, e não é novidade
        if auto and (auto[1] is not None or not quente):
            self.dormindo = False
            return Tela(*auto)
        if quente:                             # compilando sem percentual, o aviso de calor aparece
            self.dormindo = False
            return Tela("quente", self.temp)
        dormir = self.cfg["dormir_minutos"] * 60
        dorme = bool(dormir) and parado is not None and parado > dormir and self.atividade in (None, "trancado")
        if self.dormindo and not dorme:
            self.mostrar_avulso("oi", 3.5)
        self.dormindo = dorme
        if dorme:
            return Tela("dormindo")
        em_uso = parado is not None and parado < self.cfg["ocioso_minutos"] * 60
        if self.atividade:
            # numa atividade, os números passam de vez em quando: uma vez a temperatura, na seguinte a CPU
            numeros = self._numeros(agora // TEMPERATURA_A_CADA % 2 == 1)
            if numeros and self.atividade != "trancado" and agora % TEMPERATURA_A_CADA < TEMPERATURA_POR:
                return numeros
            return Tela(self.atividade)
        numeros = self._numeros(agora % (CICLO_TEMPERATURA + CICLO_CPU) >= CICLO_TEMPERATURA)
        return numeros if em_uso and numeros else Tela("ocioso")

    def _numeros(self, vez_da_cpu):
        """A temperatura ou o uso do processador (o que estiver ligado e tiver leitura; a CPU na vez dela), ou None."""
        temperatura = self.temp is not None and self.cfg["temperatura"]["mostrar"]
        uso = self.cpu.uso if self.cpu and self.cfg["temperatura"]["mostrar_cpu"] else None
        if uso is not None and (vez_da_cpu or not temperatura):
            return Tela("cpu", uso)
        return Tela("temperatura", self.temp) if temperatura else None

    def _envia(self, tela):
        with self.envio:
            if not self.despedida:
                self._manda(tela)

    def _manda(self, tela):
        estado, progresso, numero, anim, texto, codigo, bipes = tela
        agora = time.monotonic()
        brilho = self.cfg["brilho_dormindo" if estado in ("dormindo", "trancado", "filme") else "brilho"]
        alvo = (*tela, brilho)
        termico = estado in ("temperatura", "quente", "cpu") and progresso is not None
        self.mostrando = {"estado": estado or "numero", "progresso": None if termico else progresso, "numero": numero,
                          "texto": codigo or texto}
        if self.display.conectado and alvo == self.enviado and self.conexao == self.display.conexoes:
            if agora - self.ultimo_envio > 5:
                self.ultimo_envio = agora
                # sinal de vida (sem ele o Arduino assume sozinho) e temperatura para o show de ocioso
                self.display.comando(f"H {self.temp}" if self.temp is not None else "?")
            return
        if not self.display.conectar():
            return
        if not self.enviado or self.conexao != self.display.conexoes or self.enviado[-1] != brilho:
            self.display.comando(f"B {brilho}")
        if self.conexao != self.display.conexoes:
            if self.volume is not None:
                self.display.comando(f"V {self.volume}")
            for i, letras in enumerate(self.nomes):      # na EEPROM: o Arduino só regrava o que mudou
                self.display.comando(f"# {i} {''.join(f'{m:02X}' for m in letras)}".rstrip())
        if bipes and self.pode_bipar(bipes):
            self.display.comando(f"J {bipes[0]} {bipes[1]}")
        if codigo:
            d, u = (animacoes.simbolo_livre(c)[0] for c in codigo)
            r = self.display.comando(f"X {d | u << 7:04X}")
        elif texto:
            r = self.display.comando(f"= {LETRA_MS} 0 " + "".join(f"{m:02X}" for m in animacoes.texto_livre(texto)))
        elif termico and estado == "cpu":                 # como um progresso, com o "CPU" no lugar da barra
            r = self.display.comando(f"P {progresso} {animacoes.NOMES.index('cpu')}")
        elif termico:
            r = self.display.comando(f"K {progresso} {int(estado == 'quente')}")
        elif progresso is not None:
            r = self.display.comando(f"P {progresso} {animacoes.NOMES.index(CARREGANDO)}")
        elif numero is not None:
            r = self.display.comando(f"N {numero}" if numero >= 0 else "N")
        elif estado in ("ocioso", "temperatura"):      # sem sensor de temperatura: show
            if self.temp is not None:
                self.display.comando(f"H {self.temp}")
            r = self.display.comando("I")
        elif estado == "musica":
            r = self.display.comando("Y")
        else:
            r = self.display.animar(anim or (CARREGANDO if estado in TAREFAS else estado))
        if r and r.startswith("OK"):
            self.enviado, self.conexao, self.ultimo_envio = alvo, self.display.conexoes, agora
        else:
            self.enviado = None

    def pode_bipar(self, bipes):
        """Quieto com o microfone aberto; e, em um filme, só as falhas graves tocam."""
        return self.cfg["diagnostico"]["bipes"] and not (self.som and self.som.microfone) and not (self.atividade == "filme" and not bipes[0])

    def _toca_quente(self):
        """Uma música quando o processador passa do alerta; só toca de novo depois de ele esfriar."""
        if self.temp is None or not self.termometro.quente:
            self.avisou_quente = False
        elif not self.avisou_quente and self.eventos.get("cpu_quente"):
            agora = time.monotonic()
            if agora < self.quente_de_novo:
                self.avisou_quente = True
            elif self._toca("cpu_quente"):
                self.avisou_quente, self.quente_de_novo = True, agora + THRILLER_DE_NOVO

    # ------------------------------------------------------------ três laços: um detector lento não congela o display
    def _repete(self, nome, f, pausa):
        while self.rodando:
            try:
                f()
            except Exception as e:             # nenhum imprevisto pode derrubar o serviço
                avisar(f"Erro inesperado em {nome}: {type(e).__name__}: {e}")
                time.sleep(2)
            time.sleep(pausa)

    def _laco_detectores(self):
        agora = time.monotonic()
        if agora >= self.proxima_deteccao:
            self.proxima_deteccao = agora + 1
            lido, self.parado = self._detecta()
            self._atualiza_auto(lido)
        if agora >= self.calibrando_ate:
            volume = self.som.volume_novo() if self.som and self.cfg["detectar"]["volume"] else None
            fila = self.fila                   # as outras threads trocam a fila inteira: uma leitura só
            if volume is not None and (not fila or fila[0][0].estado == "volume"):
                self.mostrar([(Tela("volume", anim="mudo"), animacoes.duracao("mudo")) if volume < 0
                              else (Tela("volume", numero=volume), 2)])
        self.detectou_em = time.monotonic()

    def _laco_saude(self):
        """Procura problemas a cada 5 segundos e pergunta à placa como ela está, a cada minuto ou quando ela reinicia."""
        self.saude.verificar()
        agora = time.monotonic()
        calibrando = agora < self.calibrando_ate
        if self.display.conectado and not calibrando and (agora >= self.proxima_placa or self.display.reinicios != self.reinicios_vistos):
            self.proxima_placa = agora + 60
            self.reinicios_vistos = self.display.reinicios
            s = self.display.saude()
            if s:
                self.saude.arduino(s)
        if self.autoteste_em and agora >= self.autoteste_em and self.display.conectado:
            self.autoteste_em = None
            if not self.saude.lista():
                self.tudo_certo()
        if self.display.conectado and not self.despedida and not calibrando:      # sem placa, ninguém veria: espera
            for nome, detalhe in self.saude.novidades():
                if nome == "rede" and self.sem_rede_desde is None:
                    continue                   # a rede voltou bem agora: o A7 já não vale
                self.anunciar(nome, detalhe)

    def _ve_turbo(self):
        """Olha o botão uma vez por segundo; a música e o número são por conta do Arduino."""
        if self.desempenho and self.display.conectado and time.monotonic() >= self.proximo_turbo:
            s = self.display.sensores()
            confirmado = s is None or self.desempenho.botao(s["turbo"])
            self.proximo_turbo = time.monotonic() + (1 if confirmado else 0)

    def _laco_display(self):
        if not self.ja_saudou.exists() and self.display.conectar():      # a primeira vez desde o login
            self.ja_saudou.touch()
            self.saudar(entrou=True)
        if time.monotonic() < self.calibrando_ate:
            self.enviado = None
            self.display.conectar()
        else:
            self._envia(self._decide(self.parado))
            if not self.despedida:
                self._toca_quente()
                self._ve_turbo()
        if time.monotonic() - self.detectou_em < DETECTOR_PARADO:
            avisar_systemd("WATCHDOG=1")

    def laco(self):
        self.proxima_deteccao = self.proxima_placa = 0.0
        lacos = [("detectores", self._laco_detectores, 0.2)] + [("diagnóstico", self._laco_saude, 5)] * self.cfg["diagnostico"]["ligado"]
        for l in lacos:
            threading.Thread(target=self._repete, args=l, daemon=True, name=l[0]).start()
        self._repete("display", self._laco_display, 0.2)

    # ------------------------------------------------------------ painel e comando 'upson'
    def estado(self):
        calibrando = time.monotonic() < self.calibrando_ate
        # no máximo 2 s pela porta: se a placa está reconectando, o painel mostra o resto
        c = self.display.config(espera=2) if self.display.conectado else None
        s = self.display.sensores(espera=2) if self.display.conectado else None
        if s and s["musica"] is not None:
            s["musica"] = self.musicas[s["musica"]] if s["musica"] < len(self.musicas) else "bipes"
        prova = self.display.prova(espera=2) if calibrando and self.display.conectado else None
        return {**self.mostrando, "temperatura": self.temp, "prova": prova, "sensores": s, "musicas": self.musicas,
                "atividade": self.atividade, "manual": bool(self.manual), "calibrando": calibrando,
                "conectado": self.display.conectado, "porta": self.display.porta, "erro": self.display.ultimo_erro,
                "config": c, "animacoes": animacoes.NOMES, "diagnosticos": [self._descreve(x) for x in self.saude.lista()],
                "historico": [self._descreve(x) for x in list(self.saude.historico)],
                "placa": self.saude.placa, "desempenho": self.desempenho and PERFIS.get(self.desempenho.perfil()),
                "sistema": list(self.sistema), "nomes": self.nomes,
                "versao": sobre.VERSAO, "firmware": self.display.versao, "musicas_gravadas": self.musicas_gravadas()}

    def _descreve(self, x):
        c = diagnostico.CODIGOS[x["nome"]]
        return {**x, "codigo": c.codigo, "titulo": c.nome, "fazer": self.saude.fazer(x["nome"], x["detalhe"])}

    def _solta_manual(self):
        with self.trava:
            self.manual = None

    def acao(self, p):
        """Executa um pedido {acao: ...}. Levanta ValueError se for inválido."""
        def inteiro(k, lo, hi):
            v = p.get(k)
            if type(v) is not int or not lo <= v <= hi:
                raise ValueError(f"'{k}' deve ser um número de {lo} a {hi}")
            return v

        a = p.get("acao")
        pid = inteiro("pid", 1, 2 ** 31) if p.get("pid") is not None else None
        if a == "concluir":
            self.comemorar(sempre=True)
            self._solta_manual()
        elif a == "falhou":
            self._solta_manual()
            self._sem_comemorar()
            self.acusar_erro(sempre=True)
        elif a == "estado":
            nome = p.get("nome")
            if not isinstance(nome, str) or nome not in ("ocioso", "temperatura") and nome not in animacoes.ANIMACOES:
                raise ValueError("animação desconhecida: " + str(nome))
            if nome == "temperatura" and self.temp is None:
                raise ValueError("não encontrei um sensor de temperatura do processador")
            vivo = nome in ("ocioso", "temperatura") or nome == "cpu" and p.get("segundos") is None and self.cpu is not None
            if p.get("segundos") is not None:
                self.automatico()
                self.mostrar_avulso(nome, inteiro("segundos", 1, 3600))
            else:
                self.pedir(pid, estado=nome, anim=None if vivo else nome)
        elif a == "progresso":
            nome = p.get("nome") if p.get("nome") in tuple(TAREFAS) else "progresso"
            valor = inteiro("valor", 0, 100)
            self.pedir(pid, None if pid else 120, estado=nome, progresso=valor)
            if valor == 100 and not pid:       # 'upson rodar' espera o programa terminar para saber se deu certo
                self.comemorar(sempre=True)
                self._solta_manual()
        elif a == "tarefa":                    # em andamento, sem percentual
            nome = p.get("nome") if p.get("nome") in tuple(TAREFAS) else "carregando"
            self.pedir(pid, estado=nome)
        elif a == "numero":
            self.pedir(pid, estado=None, numero=inteiro("valor", -1, 199))
        elif a == "auto":
            self.automatico()
            self._sem_comemorar()
        elif a == "brilho":
            self.cfg["brilho"] = inteiro("valor", 1, 63)
        elif isinstance(a, str) and a.startswith("cal_"):
            antes, self.calibrando_ate = self.calibrando_ate, time.monotonic() + 30   # a página renova a cada 5 s
            try:
                return self._calibracao(a, p, inteiro)
            except ValueError:
                self.calibrando_ate = antes        # pedido inválido não prende o display
                raise
        elif a == "diagnosticar":              # confere tudo agora; mostra os problemas, ou "tudo ok"
            self.saude.servicos_em = 0.0
            self.saude.verificar()
            problemas = self.saude.lista()
            if problemas:
                self.saude.repetir()
            else:
                self.tudo_certo()
            return {"diagnosticos": [self._descreve(x) for x in problemas]}
        elif a == "testar":                    # ensaio: mostra e toca, sem haver problema nenhum
            nome = str(p.get("nome")).lower()
            nome = diagnostico.POR_CODIGO.get(nome, nome)
            if nome not in diagnostico.CODIGOS:
                raise ValueError(f"código desconhecido; existem: {', '.join(c.codigo for c in diagnostico.CODIGOS.values())}")
            self.anunciar(nome, "ensaio", so_um=True)
        elif a == "testar_calor":
            self.mostrar([(Tela("quente", texto=AVISO_CALOR), duracao_texto(AVISO_CALOR))])
            self._toca("cpu_quente")
        elif a == "silenciar":
            self.display.comando("S")
            with self.trava:
                self.fila = [x for x in self.fila if x not in self._problemas_na_fila()]
                self.fila_ate = None
            return {"calados": self.saude.calar()}
        elif a == "texto":
            texto = p.get("valor")
            if not isinstance(texto, str) or not 0 < len(texto) <= 200 or not any(animacoes.texto_livre(texto)):
                raise ValueError("escreva um texto com letras ou números")
            self.automatico()
            self.mostrar([(Tela("texto", texto=texto), 2 * duracao_texto(texto))])
        elif a in ("tocar", "parar", "turbo", "volume"):
            if a == "tocar" and p.get("nome") not in self.musicas:
                raise ValueError(f"música desconhecida; existem: {', '.join(self.musicas)}")
            if a == "tocar" and self.display.conectar() and self.musicas_gravadas() is False:
                raise ValueError("o musicas.txt mudou depois da última gravação: rode 'upson gravar' (o Arduino tocaria a música errada)")
            r = self.display.comando("S" if a == "parar" else f"S {self.musicas.index(p['nome'])}" if a == "tocar"
                                     else f"U {inteiro('valor', 0, 1)}" if a == "turbo" else f"V {inteiro('valor', 0, 100)}")
            if r != "OK":
                raise ValueError("Arduino desconectado" if not r else f"o Arduino respondeu: {r} (grave de novo com: upson gravar)")
            if a == "volume":
                self.volume = p["valor"]
        elif a == "medir":
            r = self.display.comando("E")
            if not r:
                raise ValueError("Arduino desconectado")
            return {"medida": r.split()[1:]}
        else:
            raise ValueError("ação desconhecida")
        return {}

    def _calibracao(self, a, p, inteiro):
        if not self.display.conectado:
            raise ValueError("Arduino desconectado: " + self.display.ultimo_erro)

        def manda(c):
            r = self.display.comando(c)
            if not r:
                raise ValueError("Arduino desconectado: " + self.display.ultimo_erro)
            if not r.startswith("OK"):
                raise ValueError("o Arduino recusou: " + r.removeprefix("ERR "))

        if a == "cal_pino":
            if p.get("pino") not in PINOS_SEG:
                raise ValueError("'pino' não é de barrinha")
            manda(f"T {inteiro('pino', 2, 18)}")
        elif a == "cal_resistores":
            manda(f"R {inteiro('valor', 0, 1)}")
        elif a == "cal_fios":
            r = inteiro("resistores", 0, 1)
            manda(f"R {r}")
            fios = self.display.fios(bool(r))
            if not isinstance(fios, dict):
                raise ValueError("o Arduino recusou: " + fios.removeprefix("ERR ") if fios else "Arduino desconectado")
            return {"fios": fios}
        elif a == "cal_prova":
            manda(f"D {inteiro('valor', 0, 1)}")
        elif a == "cal_polaridade":
            manda(f"C {inteiro('anodo', 0, 1)}")
        elif a == "cal_numero":
            manda(f"N {inteiro('valor', 0, 199)}")
        elif a == "cal_vivo":
            manda("?")
        elif a == "cal_salvar":
            pinos = p.get("pinos")
            if (not isinstance(pinos, list) or len(pinos) != animacoes.SEGMENTOS
                    or any(type(x) is not int or x not in (*PINOS_SEG, 255) for x in pinos)):
                raise ValueError("'pinos' deve ter 15 pinos de barrinha (ou 255)")
            anodo, resistores = inteiro("anodo", 0, 1), inteiro("resistores", 0, 1)     # confere tudo antes de mandar
            manda("T")
            manda(f"R {resistores}")
            manda(f"C {anodo}")
            for i, x in enumerate(pinos):
                manda(f"M {i} {x}")
            manda(f"B {self.cfg['brilho']}")
            manda("W")
            manda("N 188")
        elif a == "cal_fim":
            self.calibrando_ate = 0.0              # mesmo se o Arduino tiver sumido, o painel é liberado
            manda("T")
        else:
            raise ValueError("ação desconhecida")
        return {}


class Pagina(SimpleHTTPRequestHandler):
    """Entrega o tutorial e a API, só para este computador."""
    cerebro = None
    hosts = ()
    timeout = 10               # um pedido que não chega inteiro não prende uma thread para sempre

    def log_message(self, *a):
        pass

    def _permitido(self):
        # impede que um site aberto no navegador converse com o serviço (DNS rebinding)
        if self.headers.get("Host") in self.hosts:
            return True
        self.send_error(403)
        return False

    def handle(self):
        try:
            super().handle()
        except ConnectionError:            # a página foi fechada antes da resposta
            pass

    def _json(self, codigo, dados):
        corpo = json.dumps(dados).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def _api(self, f):
        """Responde com o resultado de f(); um imprevisto vira um erro 500 explicado, e não uma conexão cortada."""
        try:
            self._json(200, f())
        except ValueError as e:
            self._json(400, {"ok": False, "erro": str(e)})
        except Exception as e:
            avisar(f"Erro inesperado no painel: {type(e).__name__}: {e}")
            self._json(500, {"ok": False, "erro": f"erro inesperado no serviço ({type(e).__name__}); veja: journalctl --user -u upson"})

    def do_GET(self):
        if not self._permitido():
            return
        caminho = urlsplit(self.path).path
        if caminho == "/api/estado":
            return self._api(self.cerebro.estado)
        if caminho == "/":
            self.send_response(302)
            self.send_header("Location", "/tutorial/index.html")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # compara o caminho já resolvido: '/tutorial/../config.toml' não pode escapar
        real = Path(self.translate_path(self.path)).resolve()
        if not any(real.is_relative_to(RAIZ / d) for d in ("tutorial", "images")):
            return self.send_error(404)
        super().do_GET()

    do_HEAD = do_GET

    def list_directory(self, path):
        self.send_error(404)

    def do_POST(self):
        if not self._permitido():
            return
        if self.path != "/api/acao" or self.headers.get("X-Upson") != "1":
            return self.send_error(403)
        def executa():
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= 4096:
                raise ValueError("pedido vazio ou grande demais")
            pedido = json.loads(self.rfile.read(n))
            if not isinstance(pedido, dict):
                raise ValueError("esperava um objeto JSON")
            return {"ok": True, **self.cerebro.acao(pedido)}
        try:
            self._api(executa)
        except TimeoutError:                   # o pedido não chegou inteiro
            self.close_connection = True


PORTA_OCUPADA = 75      # o upson.service não reinicia com este código: outro serviço já usa a porta do painel


def main():
    cfg = ler_config()
    porta = cfg["porta_http"]
    # a porta primeiro: ocupada, sai antes de abrir a placa e os detectores
    try:
        http = ThreadingHTTPServer(("127.0.0.1", porta), functools.partial(Pagina, directory=str(RAIZ)))
    except OSError as e:
        avisar(f"Não consegui abrir a porta {porta}: {e}. O serviço já está rodando (talvez em outra sessão)? "
               "Para dois usuários, mude 'porta_http' no config.toml de um deles.")
        sys.exit(PORTA_OCUPADA)
    display = Display(cfg["porta"] or None, avisar)
    cerebro = Cerebro(cfg, display)
    Pagina.cerebro = cerebro
    Pagina.hosts = (f"localhost:{porta}", f"127.0.0.1:{porta}")
    http.daemon_threads = True
    threading.Thread(target=http.serve_forever, daemon=True).start()
    avisar(f"Painel: http://localhost:{porta}")

    def parar(*_):
        cerebro.rodando = False
    signal.signal(signal.SIGTERM, parar)
    signal.signal(signal.SIGINT, parar)
    try:
        sinais.Energia(cerebro.despedir, cerebro.acordar)
    except Exception as e:                     # sem python-gobject: o SIGTERM ainda avisa
        avisar(f"Sem aviso antecipado de desligamento: {e}")
    cerebro.laco()
    sinais.encerrar()
    desligando = sinais.desligando()
    if cerebro.despedida or desligando:
        cerebro.despedir(desligando)
        display.fechar(despedida=True)
    else:
        display.fechar()


if __name__ == "__main__":
    main()
