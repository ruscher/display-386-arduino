# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Cliente Wayland mínimo, só com o que o serviço precisa: a lista de janelas e há quanto tempo ninguém mexe no
mouse ou teclado. Fala o protocolo direto no soquete, sem bibliotecas. Serve para wlmaker, labwc, sway e outros."""
import os
import socket
import stat
import struct
import time
from pathlib import Path

JANELAS, PARADO, ASSENTO = "zwlr_foreign_toplevel_manager_v1", "ext_idle_notifier_v1", "wl_seat"
ATIVADA, TELA_CHEIA = 2, 3
PARADO_MS = 1000           # o compositor avisa depois deste tempo sem uso


def soquetes():
    """Sessões Wayland abertas por este usuário. A variável WAYLAND_DISPLAY não serve: o serviço começa antes da sessão."""
    pasta = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
    try:
        return sorted(str(p) for p in pasta.glob("wayland-*") if stat.S_ISSOCK(p.stat().st_mode))
    except OSError:
        return []


class Wayland:
    def __init__(self, caminho):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM | socket.SOCK_CLOEXEC)
        try:
            self.s.settimeout(2)
            self.s.connect(caminho)
            self.resto, self.prox_id = b"", 3
            self.globais = {}              # interface -> (número, versão)
            self.janelas = {}              # id -> {"titulo", "app", "estado", "pronta"}
            self.id_janelas = self.id_parado = None
            self.parado_desde = None
            self.sincronizado = False
            self._pede(1, 1, struct.pack("=I", 2))      # wl_display.get_registry
            self._espera()
            if JANELAS not in self.globais:
                raise OSError("este compositor Wayland não informa as janelas")
            self.id_janelas = self._liga(JANELAS, 3)
            if PARADO in self.globais and ASSENTO in self.globais:
                assento, avisador = self._liga(ASSENTO, 1), self._liga(PARADO, 2)
                self.id_parado = self._novo_id()
                # a versão 2 ignora quem pede para a tela não apagar (vídeos): interessa se há alguém mexendo
                pedido = 2 if self.globais[PARADO][1] >= 2 else 1
                self._pede(avisador, pedido, struct.pack("=III", self.id_parado, PARADO_MS, assento))
            self._espera()
            self.s.setblocking(False)
        except BaseException:
            self.s.close()
            raise

    def fechar(self):
        self.s.close()

    # ---- protocolo
    def _novo_id(self):
        self.prox_id += 1
        return self.prox_id - 1

    def _pede(self, objeto, codigo, corpo=b""):
        self.s.sendall(struct.pack("=IHH", objeto, codigo, 8 + len(corpo)) + corpo)

    def _liga(self, interface, versao_max):
        numero, versao = self.globais[interface]
        novo, texto = self._novo_id(), interface.encode() + b"\0"
        self._pede(2, 0, struct.pack("=II", numero, len(texto)) + texto + b"\0" * (-len(texto) % 4)
                   + struct.pack("=II", min(versao, versao_max), novo))
        return novo

    def _espera(self):
        """Espera o compositor responder a tudo o que já foi pedido."""
        self.sincronizado, fim = False, time.monotonic() + 3
        self.marca = self._novo_id()
        self._pede(1, 0, struct.pack("=I", self.marca))
        while not self.sincronizado:
            if time.monotonic() > fim:
                raise OSError("o compositor Wayland não respondeu")
            self._recebe()

    @staticmethod
    def _texto(corpo):
        n = struct.unpack_from("=I", corpo)[0]
        return corpo[4:4 + max(0, n - 1)].decode(errors="replace")

    def _recebe(self):
        dados = self.s.recv(65536)
        if not dados:
            raise OSError("a sessão Wayland terminou")
        self.resto += dados
        while len(self.resto) >= 8:
            objeto, codigo, tam = struct.unpack_from("=IHH", self.resto)
            if tam < 8:
                raise OSError("resposta inválida do compositor Wayland")
            if len(self.resto) < tam:
                break
            corpo, self.resto = self.resto[8:tam], self.resto[tam:]
            self._evento(objeto, codigo, corpo)

    def _evento(self, objeto, codigo, corpo):
        if objeto == 1 and codigo == 0:                        # wl_display.error
            raise OSError("erro do compositor Wayland: " + self._texto(corpo[8:]))
        if objeto == 2 and codigo == 0:                        # wl_registry.global
            self.globais.setdefault(self._texto(corpo[4:]), (struct.unpack_from("=I", corpo)[0], struct.unpack("=I", corpo[-4:])[0]))
        elif objeto == self.marca:
            self.sincronizado = True
        elif objeto == self.id_parado:
            self.parado_desde = time.monotonic() - PARADO_MS / 1000 if codigo == 0 else None
        elif objeto == self.id_janelas and codigo == 0:
            self.janelas[struct.unpack("=I", corpo)[0]] = {"titulo": "", "app": "", "estado": (), "pronta": False}
        elif j := self.janelas.get(objeto):
            if codigo == 0:
                j["titulo"] = self._texto(corpo)
            elif codigo == 1:
                j["app"] = self._texto(corpo)
            elif codigo == 4:
                j["estado"] = struct.unpack(f"={len(corpo) // 4 - 1}I", corpo[4:])
            elif codigo == 5:
                j["pronta"] = True
            elif codigo == 6:                                  # fechou
                del self.janelas[objeto]
                self._pede(objeto, 7)

    # ---- para o serviço
    def atualiza(self):
        """Recebe as novidades; levanta OSError se a sessão terminou."""
        while True:
            try:
                self._recebe()
            except BlockingIOError:
                return

    def segundos_parado(self):
        if self.id_parado is None:
            return None
        return 0.0 if self.parado_desde is None else time.monotonic() - self.parado_desde
