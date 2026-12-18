#!/usr/bin/env bash
# Gera as animações, compila e grava o programa no Arduino Uno.
#   ./gravar-arduino.sh               grava o programa do display
#   ./gravar-arduino.sh --compilar    só gera e compila, sem precisar do Arduino ligado
#   ./gravar-arduino.sh --restaurar   devolve o programa original (backup/)
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ"
PY="$RAIZ/ferramentas/venv/bin/python"
[[ -x $PY && -x ferramentas/bin/arduino-cli ]] || { echo "Faltam ferramentas. Rode antes: ./instalar.sh" >&2; exit 1; }
cli() { ferramentas/bin/arduino-cli --config-file ferramentas/arduino-cli.yaml "$@"; }
gera() { "$PY" servico/animacoes.py; "$PY" servico/musicas.py; cli compile -b arduino:avr:uno firmware/upson188; }

case ${1:-} in
  ''|--restaurar) ;;
  --compilar) gera; exit 0 ;;
  *) echo "Opção desconhecida: $1 (use --compilar ou --restaurar)" >&2; exit 1 ;;
esac

# a porta do config.toml, se houver; senão, a única placa possível. Com várias, pergunta: gravar na errada apagaria o programa dela
PORTAS="$(cd servico && "$PY" -c '
import tomllib, display
from pathlib import Path
try: fixa = tomllib.loads(Path("../config.toml").read_text()).get("porta", "")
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

if [[ -z ${1:-} ]]; then gera; fi      # compila antes de parar o serviço: um erro aqui não interrompe nada

ativo=0
if systemctl --user is-active --quiet upson 2>/dev/null; then ativo=1; systemctl --user stop upson; fi
religa() { if ((ativo)); then systemctl --user start upson; fi; }
trap religa EXIT

if [[ ${1:-} == --restaurar ]]; then
  # (o bootloader do Uno não acessa a EEPROM; o programa original também não a usava)
  ativo=0    # o programa antigo não entende o serviço
  T="$(find ferramentas/arduino-data/packages/arduino/tools/avrdude -mindepth 1 -maxdepth 1 -type d | head -n1)"
  "$T/bin/avrdude" -C "$T/etc/avrdude.conf" -p atmega328p -c arduino -P "$PORTA" -b 115200 \
    -U flash:w:backup/arduino-original-flash.hex:i
  echo "Programa original restaurado. O serviço 'upson' ficou parado."
  exit 0
fi
cli upload -b arduino:avr:uno -p "$PORTA" firmware/upson188
echo "Pronto: programa gravado em $PORTA."
