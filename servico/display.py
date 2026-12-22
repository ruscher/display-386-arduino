# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Conversa com o Arduino pela USB. Reconecta sozinho se o cabo for tirado."""
import os
import termios
import threading
import time

import serial
from serial.tools import list_ports

import animacoes
import sobre

# arrancar o cabo pode gerar termios.error, que NÃO é um OSError
ERROS_USB = (OSError, serial.SerialException, termios.error)
NOME = "OK UPSON188"
# na ordem de "enum Etapa" do firmware
ETAPAS = ("início", "comando recebido", "botão turbo", "música", "sensores", "animação", "desenho", "relógio interno")


def firmware_serve(versao):
    """Mesma versão principal e no mínimo a secundária que o serviço usa (ex.: 4.5 serve para 4.5 e 4.9, não para 4.4 nem 5.0)."""
    try:
        principal, secundaria = (int(x) for x in versao.split(".")[:2])
    except ValueError:
        return False
    return principal == sobre.FIRMWARE[0] and secundaria >= sobre.FIRMWARE[1]


def entende_show(versao):
    """O firmware recusado ainda entende "I" (o show de ocioso, que também desfaz o "Bye")? Do 4.2 em diante, sim."""
    try:
        principal, secundaria = (int(x) for x in versao.split(".")[:2])
    except ValueError:
        return False
    return principal == 4 and secundaria >= 2


# Arduino original, clones CH340/CP2102/FTDI
USB_CONHECIDOS = {0x2341: 3, 0x2A03: 3, 0x1A86: 2, 0x10C4: 1, 0x0403: 1}


def portas_possiveis(serie=None):
    """Portas que podem ser o Arduino, as mais prováveis antes. Com 'serie' (o número de série da placa que já respondeu)
    e ela ligada, só ela: abrir a porta reinicia a placa, e outro Arduino ou impressora ligados não têm nada com isso."""
    lista = [(USB_CONHECIDOS[p.vid], p.device, p.serial_number or "") for p in list_ports.comports() if p.vid in USB_CONHECIDOS]
    if serie and any(s == serie for *_, s in lista):
        return [d for _, d, s in lista if s == serie]
    return [d for _, d, _ in sorted(lista, reverse=True)]


def identidade_das_musicas(resposta):
    """O 'musicas=N' da resposta ao '?', ou None (firmware 4.5 não informa)."""
    for parte in resposta.split():
        if parte.startswith("musicas="):
            try:
                n = int(parte.split("=", 1)[1])
            except ValueError:
                return None
            return n if 0 <= n < 65536 else None      # 16 bits; fora disso, a linha veio estragada
    return None


def ligacao(porta):
    """Identifica esta ligação do aparelho na USB: o /dev é recriado quando ele sai e volta, e a marca muda."""
    try:
        return porta, os.stat(porta).st_ctime_ns
    except OSError:
        return None


def numero_de_serie(porta):
    return next((p.serial_number for p in list_ports.comports() if p.device == porta and p.serial_number), None)


class Display:
    """Todos os métodos podem ser chamados de qualquer thread; nenhum levanta erro de USB."""

    def __init__(self, porta=None, avisar=print):
        self.porta_fixa, self.avisar = porta, avisar
        self.trava = threading.RLock()
        self.serial = None
        self.porta = None
        self.versao = ""
        self.ultimo_erro = ""
        self.proxima_tentativa = 0.0
        self.conexoes = 0   # aumenta a cada reconexão, e quando a placa reinicia: hora de mandar tudo de novo
        self.reinicios = 0  # vezes que a placa reiniciou sozinha, sem sair da USB
        self.perdidas = 0   # comandos que precisaram ser repetidos
        self.avisou_perda = -1e9
        self.conectado = False
        self.partidas = None        # quantas vezes a placa já ligou, na última conta
        self.viu_inicio = False     # a placa anunciou que acabou de ligar enquanto a chamávamos
        self.serie = None           # número de série da placa que respondeu como UPSON
        self.acordada = None        # (porta, versão) da placa recusada que já mandamos para o show
        # aparelhos que não responderam como UPSON nem depois do reset: abrir a porta reinicia muitos deles (outro
        # Arduino, uma impressora 3D), então só são chamados de novo depois de sair e voltar à USB, ou de 'upson gravar'
        self.mudas = set()
        self.musicas_id = None      # a identidade da tabela de músicas gravada na placa (firmware 4.6 em diante)

    def _fecha_porta(self):
        self.conectado = False
        if self.serial:
            try:
                self.serial.close()
            except ERROS_USB:
                pass
        self.serial = None

    def _falhou(self, motivo, espera=3):
        self._fecha_porta()
        self.proxima_tentativa = time.monotonic() + espera
        if motivo != self.ultimo_erro:
            self.ultimo_erro = motivo
            self.avisar("Arduino: " + motivo)

    def _chama(self, segundos):
        """Pergunta "?" até a placa responder. Devolve a resposta, ou "" se ela ficou muda.

        Por 1 segundo depois de um reset quem escuta é o gravador de programas (optiboot), que entende algumas letras:
        um "B 63" nessa hora o faz esperar mais 20 bytes, e cada byte renova o prazo dele. Perguntando aos poucos, a placa
        ficava muda por mais de 4 segundos. As linhas vazias completam a espera de uma vez, e o programa dá conta de ignorá-las."""
        fim, self.viu_inicio = time.monotonic() + segundos, False
        while time.monotonic() < fim:
            self.serial.write(b"\n" * 24 + b"?\n")
            # o prazo vale também aqui dentro: outro aparelho na USB (GPS, impressora 3D) pode falar sem parar
            while time.monotonic() < fim and (l := self._linha()):
                if l.startswith(NOME):
                    if "calibrado=" in l:
                        return l
                    self.viu_inicio = True
        return ""

    def _linha(self):
        l = self.serial.readline()
        if l and not l.endswith(b"\n"):        # veio pela metade
            l += self.serial.readline()
        return l.decode("ascii", "replace").strip()

    def _aperta_reset(self):
        """O DTR passa por um capacitor até o reset do Uno: abaixar e levantar é como apertar o botão."""
        try:
            self.serial.dtr = False
            time.sleep(0.1)
            self.serial.dtr = True
        except ERROS_USB:
            pass

    def conectar(self):
        with self.trava:
            if self.conectado:
                return True
            if time.monotonic() < self.proxima_tentativa:
                return False
            candidatas = [self.porta_fixa] if self.porta_fixa else portas_possiveis(self.serie)
            if not candidatas:
                self._falhou("nenhuma placa encontrada na USB")
                return False
            motivo, espera = "", 3
            for porta in candidatas:
                if not self.porta_fixa and ligacao(porta) in self.mudas and not (self.serie and numero_de_serie(porta) == self.serie):
                    continue                   # a placa do display, já conhecida, é sempre chamada
                try:
                    self.serial = serial.Serial(porta, 115200, timeout=0.5, write_timeout=1, exclusive=True)
                    self._nao_reinicia_ao_fechar()
                    r = self._chama(2.5)
                    if not r:
                        self._aperta_reset()
                        r = self._chama(4)
                    if r:
                        versao = (r.split() + ["?"])[2]
                        if firmware_serve(versao):
                            self.porta, self.versao, self.ultimo_erro = porta, versao, ""
                            self.serie = numero_de_serie(porta) or self.serie
                            self.musicas_id = identidade_das_musicas(r)
                            self.conexoes += 1
                            self.conectado = True
                            self.avisar(f"Arduino: conectado em {porta} (firmware {versao})")
                            self.partidas = self._conta_partidas()
                            return True
                        # os comandos e os números das animações mudaram: sairiam trocados
                        motivo, espera = f"o programa gravado é de outra versão ({versao}); rode: upson gravar", 60
                        self._acorda_recusada(porta, versao)
                    else:
                        motivo = motivo or f"{porta} não respondeu; grave o programa com: upson gravar"
                        if not self.porta_fixa:
                            self.mudas.add(ligacao(porta))
                except ERROS_USB as e:
                    motivo = f"não consegui abrir {porta}: {e}"
                self._fecha_porta()
            self._falhou(motivo or "nenhuma placa respondeu como o display; grave o programa com: upson gravar", espera)
            return False

    def _acorda_recusada(self, porta, versao):
        """Uma placa que ficou ligada na USB durante o reboot ainda está no "Bye" do desligamento: escura até chegar um
        comando, e o "?" não conta. Recusada, ela não receberia mais nada; com "I" faz o show sozinha até ser regravada."""
        if self.acordada == (porta, versao) or not entende_show(versao):
            return
        self.serial.write(b"I\n")
        for _ in range(4):      # antes do OK podem vir respostas atrasadas dos "?"
            if (l := self._linha()) == "OK":
                self.acordada = (porta, versao)
                return
            if not l:
                return

    def _nao_reinicia_ao_fechar(self):
        """Sem isto, cada vez que o serviço reinicia o Arduino reinicia junto."""
        try:
            a = termios.tcgetattr(self.serial.fd)
            a[2] &= ~termios.HUPCL
            termios.tcsetattr(self.serial.fd, termios.TCSANOW, a)
        except ERROS_USB:
            pass

    def _reiniciou(self):
        self.conexoes += 1
        self.reinicios += 1
        self.avisar("Arduino: a placa reiniciou sozinha; mandando a imagem de novo")

    def _conta_partidas(self):
        """Quantas vezes a placa ligou desde que recebeu energia, ou None (firmware 4.0 não conta)."""
        self.serial.write(b"!\n")
        for _ in range(4):
            l = self._linha()
            if "partidas=" in l:
                try:
                    return int(l.split("partidas=")[1].split()[0])
                except (ValueError, IndexError):
                    return None
        return None

    def _explica_mudez(self):
        """Depois de apertar o reset de uma placa muda: ela tinha reiniciado sozinha, ou só a conversa parou?"""
        antes, self.partidas = self.partidas, self._conta_partidas()
        if antes is None or self.partidas is None:
            return
        sozinha = self.partidas - antes - 1        # uma é a nossa
        self.avisar("Arduino: voltou. " + ("A placa tinha ficado sem energia" if sozinha < 0 else
                    f"Antes disso, ela já tinha reiniciado sozinha ({sozinha}x)" if sozinha else
                    "Ela não tinha reiniciado: o programa dela ou a conversa pela USB parou"))

    def _resposta(self, texto, segundos):
        """A resposta a 'texto', "" se não veio, ou None se a placa acabou de reiniciar."""
        fim = time.monotonic() + segundos
        while True:
            l = self._linha()
            if l.startswith(NOME) and texto != "?":
                if "calibrado=" not in l:
                    return None
                continue                       # resposta atrasada de um '?' anterior
            if l or time.monotonic() >= fim:
                return l

    def comando(self, texto, repetir=True, espera=None):
        """Envia uma linha e devolve a resposta, ou None se a placa não estiver disponível.

        Na USB uma linha pode se perder (ruído, computador ocupado). Isso não é uma placa travada: confirmamos que ela
        está viva e repetimos. Só reiniciamos o Arduino se ele continuar mudo."""
        # espera: segundos que aceita aguardar a porta (o painel não fica preso enquanto a placa reconecta)
        if not self.trava.acquire(timeout=-1 if espera is None else espera):
            return None
        try:
            if not self.conectar():
                return None
            try:
                for _ in range(3):
                    if self.serial.in_waiting and NOME.encode() in (velho := self.serial.read(self.serial.in_waiting)) \
                            and b"calibrado=" not in velho:
                        self._reiniciou()
                    self.serial.write((texto + "\n").encode("ascii"))
                    r = self._resposta(texto, 1)
                    if r:
                        return r
                    if r is None:              # reiniciou bem agora, e o comando pode ter se perdido
                        self._reiniciou()
                        if not repetir:
                            return None
                        continue
                    if not repetir:
                        return None
                    self.perdidas += 1
                    if self._chama(4):
                        if self.viu_inicio:
                            self._reiniciou()
                            continue
                        if time.monotonic() - self.avisou_perda > 60:
                            self.avisou_perda = time.monotonic()
                            self.avisar(f"Arduino: um comando se perdeu na USB e foi repetido ({self.perdidas} desde que o serviço ligou)")
                        continue
                    self.avisar("Arduino: parou de responder; reiniciando a placa")
                    self._aperta_reset()
                    if not self._chama(4):
                        break
                    self._explica_mudez()
                    self.conexoes += 1
                    self.reinicios += 1
            except ERROS_USB as e:
                self._falhou(f"conexão perdida ({e})")
                return None
            self._falhou("parou de responder, mesmo depois de reiniciar")
            return None
        finally:
            self.trava.release()

    def animar(self, nome, vezes=0):
        return self.comando(f"A {animacoes.NOMES.index(nome)} {vezes}")

    def _campos(self, comando, espera=None):
        """Resposta 'OK a=1 b=2' como dicionário, ou None."""
        r = self.comando(comando, espera=espera)
        if not r or not r.startswith("OK"):
            return None
        return dict(p.split("=", 1) for p in r.split()[1:] if "=" in p)

    def sensores(self, espera=None):
        """Turbo, música, speaker e se as barrinhas estão mesmo sendo acionadas."""
        c = self._campos("U", espera)
        if not c or "em5v" not in c:
            return None
        try:
            return self._sensores(c)
        except (KeyError, ValueError):         # uma linha que chegou estragada pela USB
            return None

    @staticmethod
    def _sensores(c):
        musica = int(c["musica"])
        return {"turbo": c["turbo"] == "1", "musica": None if musica < 0 else musica, "nota": int(c["nota"]),
                "speaker": None if c["speaker"] == "2" else c["speaker"] == "1",      # None = tocando, não dá para medir
                "ponte": c["ponte"] == "1", "saidas": c["saidas"] == "1", "em5v": c["em5v"] == "1"}

    def saude(self):
        """O que a placa sabe sobre ela mesma: por que ligou, se travou e onde, e a tensão da USB."""
        c = self._campos("!")
        if not c or "causa" not in c:
            return None
        try:
            return self._saude(c)
        except (KeyError, ValueError):
            return None

    def _saude(self, c):
        onde, comando = int(c["onde"]), int(c["comando"])
        self.partidas = int(c["partidas"]) if "partidas" in c else None
        return {"ligado": int(c["ligado"]), "causa": c["causa"], "travadas": int(c["travadas"]),
                "onde": ETAPAS[onde] if onde < len(ETAPAS) else str(onde), "comando": chr(comando) if comando else "",
                "usb": int(c["usb"]), "usb_min": int(c["usbmin"]), "reinicios": self.reinicios, "perdidas": self.perdidas}

    def prova(self, espera=None):
        """Ponta de prova: 'nada', 'barrinha' ou 'energia'."""
        c = self._campos("D", espera)
        if not c or c.get("prova") != "1":
            return None
        try:
            return {"toca": ("nada", "barrinha", "energia")[int(c["toca"])], "volts": int(c["mv"]) / 1000}
        except (KeyError, ValueError, IndexError):
            return None

    def fios(self, resistores=True):
        """Confere cada fio de barrinha: {pino: 'barrinha' | 'comum' | 'solto' | 'terra' | 'energia' | 'sem_resistor' | 'unido'
        | 'incerto'}. No 3.3V (sem resistores) só A0 a A4 conseguem ver a barrinha: os digitais ficam 'incerto'."""
        r = self.comando("L")
        if not r or not r.startswith("OK "):
            return r                           # None, ou o "ERR ..." do Arduino
        leituras, unidos = {}, []
        for parte in r.split()[1:]:
            chave, valor = parte.split(":")
            nums = [int(x) for x in valor.split("/")]
            if chave == "unidos":
                unidos.append(set(nums))
            else:
                leituras[int(chave)] = nums
        fios = {}
        for p, (solto, puxado, acionado) in leituras.items():
            mv = p >= 14                       # A0 a A4 medem a tensão; os outros, só 0 ou 1
            outros = any(p in g for g in unidos)
            if not puxado or mv and puxado < 1000:
                fios[p] = "terra"
            elif mv and (solto > 4300 or acionado > 2500) or not mv and acionado:
                fios[p] = "energia"
            elif solto > (2000 if resistores else 1000) if mv else solto:
                fios[p] = "unido" if outros else "sem_resistor" if mv and resistores and acionado > 600 else "barrinha"
            else:
                fios[p] = "comum" if outros else "solto" if mv or resistores else "incerto"
        return fios

    def config(self, espera=None):
        c = self._campos("Q", espera)
        if not c or "pinos" not in c:
            return None
        return {"anodo": c["anodo"] == "1", "resistores": c["resistores"] == "1", "calibrado": c["calibrado"] == "1",
                "brilho": int(c["brilho"]), "pinos": [int(p) for p in c["pinos"].split(",")]}

    def fechar(self, despedida=False):
        """Com despedida, o "Bye" que está passando continua depois que a porta fecha."""
        with self.trava:
            if self.serial and not despedida:
                self.comando("I")          # se o cabo acabou de sair, isto já fecha a porta
            self._fecha_porta()
