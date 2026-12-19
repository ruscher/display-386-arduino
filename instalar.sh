#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
# Instala tudo dentro desta pasta, grava o Arduino e liga o serviço do usuário. Não precisa de sudo.
# Pode rodar de novo quando quiser (por exemplo, se mudar a pasta de lugar).
#   ./instalar.sh [--sem-gravar]      ./instalar.sh --desinstalar
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ"
UNIDADE="$HOME/.config/systemd/user/upson.service"
if [[ -f /usr/lib/systemd/user/upson.service && ${1:-} != --desinstalar ]]; then
  echo "O pacote upson188 já está instalado: use o dele (upson gravar; systemctl --user enable --now upson)." >&2
  echo "Para usar esta pasta mesmo assim, remova o pacote antes: sudo pacman -R upson188" >&2
  exit 1
fi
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

python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Precisa do Python 3.12 ou mais novo (este é o $(python3 -V))." >&2; exit 1; }

echo "1/5 Ferramentas do Arduino"
# versões fixas, as mesmas dos testes: uma versão nova não muda nada sem ninguém ver
CLI_VERSAO=1.6.0 NUCLEO=arduino:avr@1.8.8
case "$(uname -m)" in      # conferidos com https://downloads.arduino.cc/arduino-cli/$CLI_VERSAO-checksums.txt
  x86_64) CLI_SISTEMA=Linux_64bit CLI_SHA=321ee249f44c78053234fec0f36101092bc6021bf24939e15e0cc2449c5ed250 ;;
  aarch64) CLI_SISTEMA=Linux_ARM64 CLI_SHA=2ed4e1436bb3be1265966af8eba95dd25e28f3a9f92d0a58d371ed14dbaf550f ;;
  *) echo "Processador $(uname -m) não previsto: instale o arduino-cli $CLI_VERSAO em ferramentas/bin/" >&2; exit 1 ;;
esac
mkdir -p ferramentas/bin ferramentas/arduino-data
if [[ ! -x ferramentas/bin/arduino-cli ]]; then
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -fL --retry 3 -o "$tmp/cli.tgz" "https://downloads.arduino.cc/arduino-cli/arduino-cli_${CLI_VERSAO}_${CLI_SISTEMA}.tar.gz"
  echo "$CLI_SHA  $tmp/cli.tgz" | sha256sum -c --quiet || { echo "O arquivo baixado não confere; tente de novo." >&2; exit 1; }
  tar -xzf "$tmp/cli.tgz" -C "$tmp" arduino-cli
  mv "$tmp/arduino-cli" ferramentas/bin/
  rm -r "$tmp"
  trap - EXIT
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
if [[ "$(cli core list)" != *"arduino:avr ${NUCLEO#*@}"* ]]; then cli core update-index; cli core install "$NUCLEO"; fi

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
modelo="${modelo//@PYTHON@/"$RAIZ/ferramentas/venv/bin/python"}"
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
