# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Onde ficam os arquivos.

Na pasta do projeto (git clone + instalar.sh), tudo fica nela. Instalado pelo pacote, o programa fica em
/usr/share/upson188, que o usuário não edita: as cópias dele do config.toml e do musicas.txt ficam em
~/.config/upson188/ e valem no lugar das originais.
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "upson188"


def do_usuario(nome):
    """A cópia do usuário (~/.config/upson188/nome), se ele tiver uma; senão, a do projeto."""
    copia = CONFIG / nome
    return copia if copia.is_file() else RAIZ / nome
