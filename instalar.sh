#!/usr/bin/env bash
# Instala tudo dentro desta pasta, grava o Arduino e liga o serviço do usuário. Não precisa de sudo.
# Pode rodar de novo quando quiser (por exemplo, se mudar a pasta de lugar).
#   ./instalar.sh [--sem-gravar]      ./instalar.sh --desinstalar
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ"
UNIDADE="$HOME/.config/systemd/user/upson.service"
ATALHO="$HOME/.local/bin/upson"
MARCA="# upson: comandos em ~/.local/bin"

if [[ ${1:-} == --desinstalar ]]; then
  systemctl --user disable --now upson 2>/dev/null || true
  rm -f "$UNIDADE"
  if [[ -L $ATALHO ]]; then rm -f "$ATALHO"; fi
  if [[ -f $HOME/.bashrc ]]; then sed -i --follow-symlinks "\|$MARCA\$|d" "$HOME/.bashrc"; fi
  systemctl --user daemon-reload
  echo "Serviço e comando removidos. A pasta do projeto continua aqui."
  exit 0
fi

echo "1/5 Ferramentas do Arduino"
mkdir -p ferramentas/bin ferramentas/arduino-data
if [[ ! -x ferramentas/bin/arduino-cli ]]; then
  tmp="$(mktemp -d)"
  curl -fL --retry 3 -o "$tmp/cli.tgz" https://downloads.arduino.cc/arduino-cli/arduino-cli_latest_Linux_64bit.tar.gz
  tar -xzf "$tmp/cli.tgz" -C "$tmp" arduino-cli
  mv "$tmp/arduino-cli" ferramentas/bin/
  rm -r "$tmp"
fi
cat > ferramentas/arduino-cli.yaml <<Y
directories:
  data: "$RAIZ/ferramentas/arduino-data"
  downloads: "$RAIZ/ferramentas/arduino-data/staging"
  user: "$RAIZ/ferramentas/arduino-data/user"
metrics:
  enabled: false
Y
cli() { ferramentas/bin/arduino-cli --config-file ferramentas/arduino-cli.yaml "$@"; }
if [[ "$(cli core list)" != *arduino:avr* ]]; then cli core update-index; cli core install arduino:avr; fi

echo "2/5 Bibliotecas Python"
if ! ferramentas/venv/bin/python -c 'import serial, Xlib' 2>/dev/null; then
  python3 -m venv --clear --system-site-packages ferramentas/venv
  ferramentas/venv/bin/python -m pip -q --disable-pip-version-check install pyserial python-xlib
fi
ferramentas/venv/bin/python -c 'import gi; gi.require_version("Atspi", "2.0")' 2>/dev/null ||
  echo "   Aviso: sem python-gobject/at-spi2-core, as barras dentro das janelas não serão lidas."

echo "3/5 Programa do Arduino"
if [[ ${1:-} == --sem-gravar ]]; then echo "   pulado"; else
  ./gravar-arduino.sh || echo "   Não gravei agora. Ligue o Arduino e rode ./gravar-arduino.sh"; fi

echo "4/5 Serviço do usuário"
mkdir -p "$(dirname "$UNIDADE")" "$(dirname "$ATALHO")"
modelo="$(<servico/upson.service.modelo)"
printf '%s\n' "${modelo//@RAIZ@/"$RAIZ"}" > "$UNIDADE"
systemctl --user daemon-reload
systemctl --user enable -q upson
systemctl --user restart upson

echo "5/5 Comando 'upson'"
if [[ -e $ATALHO && ! -L $ATALHO ]]; then echo "   $ATALHO já existe e não é nosso; mantive."; else ln -sfn "$RAIZ/bin/upson" "$ATALHO"; fi
# um terminal novo precisa achar o comando; alguns abrem sem ~/.local/bin no PATH
if ! env -i HOME="$HOME" USER="${USER:-}" TERM=xterm bash -ic 'command -v upson' >/dev/null 2>&1; then
  if [[ -f $HOME/.bashrc ]]; then cp -p "$HOME/.bashrc" "$HOME/.bashrc.antes-do-upson"; fi
  printf '\n%s\n' "[[ \":\$PATH:\" == *\":\$HOME/.local/bin:\"* ]] || export PATH=\"\$HOME/.local/bin:\$PATH\"  $MARCA" >> "$HOME/.bashrc"
  echo "   Adicionei ~/.local/bin ao ~/.bashrc. Neste terminal, rode: source ~/.bashrc"
fi
sleep 4
bin/upson status || true
echo
echo "Tudo pronto. Tutorial e calibração: http://localhost:8188  (ou: upson painel)"
