#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
# Grava o programa no Arduino Uno (ou: upson gravar).
#   ./gravar-arduino.sh               grava o programa do display
#   ./gravar-arduino.sh --compilar    só compila, sem precisar do Arduino ligado
#   ./gravar-arduino.sh --restaurar   devolve o programa original (backup/)
# Na pasta do projeto (instalar.sh): gera as animações e as músicas e compila com o arduino-cli de ferramentas/.
# Instalado pelo pacote: grava o programa que veio pronto. Se o musicas.txt do usuário (~/.config/upson188) tem
# outras músicas, recompila uma cópia em ~/.cache/upson188 com o avr-gcc do sistema.
set -euo pipefail
RAIZ="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
cd "$RAIZ"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/upson188"
if [[ -x ferramentas/bin/arduino-cli ]]; then
  MODO=projeto PY="$RAIZ/ferramentas/venv/bin/python"
elif [[ -f firmware/upson188.hex ]]; then
  MODO=pacote PY=python3
else
  echo "Faltam ferramentas. Rode antes: ./instalar.sh" >&2; exit 1
fi
cli() { ferramentas/bin/arduino-cli --config-file ferramentas/arduino-cli.yaml "$@"; }

# Deixa em HEX o programa a gravar
compila() {
  if [[ $MODO == projeto ]]; then
    "$PY" servico/animacoes.py; "$PY" servico/musicas.py; cli compile -b arduino:avr:uno firmware/upson188
    return
  fi
  mkdir -p "$CACHE"
  "$PY" servico/musicas.py "$CACHE/musicas.h" >/dev/null
  if [[ ${1:-} != sempre ]] && cmp -s "$CACHE/musicas.h" firmware/upson188/musicas.h; then
    HEX="$RAIZ/firmware/upson188.hex"; return      # as músicas de sempre: o programa pronto serve
  fi
  if ! command -v avr-gcc >/dev/null; then
    if [[ ${1:-} == sempre ]]; then echo "Para compilar, instale: sudo pacman -S avr-gcc avr-libc" >&2
    else echo "Suas músicas (musicas.txt) mudaram e é preciso recompilar. Instale: sudo pacman -S avr-gcc avr-libc" >&2; fi
    exit 1
  fi
  rm -rf "$CACHE/firmware" "$CACHE/build"; mkdir -p "$CACHE/firmware"
  cp firmware/upson188/upson188.ino firmware/upson188/animacoes.h "$CACHE/firmware/"
  mv "$CACHE/musicas.h" "$CACHE/firmware/"
  make -s -C firmware CORE="$RAIZ/firmware/nucleo" SKETCH="$CACHE/firmware" BUILD="$CACHE/build"
  HEX="$CACHE/build/upson188.hex"
}
avrdude_() {
  if [[ $MODO == projeto ]]; then
    local T; T="$(find ferramentas/arduino-data/packages/arduino/tools/avrdude -mindepth 1 -maxdepth 1 -type d | head -n1)"
    "$T/bin/avrdude" -C "$T/etc/avrdude.conf" "$@"
  else
    command -v avrdude >/dev/null || { echo "Falta o avrdude: sudo pacman -S avrdude" >&2; exit 1; }
    avrdude "$@"
  fi
}

case ${1:-} in
  ''|--restaurar) ;;
  --compilar) compila sempre; exit 0 ;;
  *) echo "Opção desconhecida: $1 (use --compilar ou --restaurar)" >&2; exit 1 ;;
esac

# a porta do config.toml, se houver; senão, a única placa possível. Com várias, pergunta: gravar na errada apagaria o programa dela
PORTAS="$(cd servico && "$PY" -c '
import tomllib, caminhos, display
try: fixa = tomllib.loads(caminhos.do_usuario("config.toml").read_text()).get("porta", "")
except (OSError, ValueError): fixa = ""
print(fixa or "\n".join(display.portas_possiveis()))')"
[[ -n $PORTAS ]] || { echo "Nenhum Arduino encontrado. Confira o cabo USB (alguns cabos só carregam)." >&2; exit 1; }
if [[ $PORTAS == *$'\n'* ]]; then
  echo "Há mais de uma placa na USB: ${PORTAS//$'\n'/ }" >&2
  echo "Escreva a do display em config.toml, por exemplo: porta = \"${PORTAS%%$'\n'*}\"" >&2
  exit 1
fi
PORTA=$PORTAS
[[ -w $PORTA ]] || { echo "Sem permissão em $PORTA. Rode: sudo usermod -aG $(stat -c %G "$PORTA") \$USER   e entre de novo na sessão." >&2; exit 1; }

if [[ -z ${1:-} ]]; then compila; fi      # compila antes de parar o serviço: um erro aqui não interrompe nada

ativo=0
if systemctl --user is-active --quiet upson 2>/dev/null; then ativo=1; systemctl --user stop upson; fi
religa() { if ((ativo)); then systemctl --user start upson; fi; }
trap religa EXIT

if [[ ${1:-} == --restaurar ]]; then
  # (o bootloader do Uno não acessa a EEPROM; o programa original também não a usava)
  ativo=0    # o programa antigo não entende o serviço
  avrdude_ -p atmega328p -c arduino -P "$PORTA" -b 115200 -D -U flash:w:backup/arduino-original-flash.hex:i
  echo "Programa original restaurado. O serviço 'upson' ficou parado."
  exit 0
fi
grava() {
  if [[ $MODO == projeto ]]; then
    cli upload -b arduino:avr:uno -p "$PORTA" firmware/upson188
  else
    avrdude_ -p atmega328p -c arduino -P "$PORTA" -b 115200 -D -U "flash:w:$HEX:i"
  fi
}
# Placa recém-ligada: o ModemManager pode estar sondando a porta (uns 25 s) e ela responde "busy". Espera e tenta de novo.
SAIDA="$(mktemp)"; trap 'rm -f "$SAIDA"; religa' EXIT
for tentativa in 1 2 3 4; do
  if grava 2>&1 | tee "$SAIDA"; then break; fi
  if ((tentativa < 4)) && grep -qi "busy" "$SAIDA"; then
    echo "A porta $PORTA está ocupada por outro programa (o ModemManager sonda placas recém-ligadas). Tentando de novo em 10 s..." >&2
    sleep 10
  else
    exit 1
  fi
done
echo "Pronto: programa gravado em $PORTA."
