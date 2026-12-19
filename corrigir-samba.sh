#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
# Conserta o alerta "A4: nmb" e tira 1min30 da partida do computador.
# O nmb (nome do computador na rede do Windows) espera a rede antes de dizer que está pronto. Quando a internet vem do
# celular pela USB, não há rede na partida: em 90 s o systemd desiste e o mata, e o smb e o resto da partida ficam parados.
# Com Type=exec o systemd não espera: o nmb fica no ar e começa a atender sozinho quando a rede chegar.
#   ./corrigir-samba.sh      ./corrigir-samba.sh --desfazer
set -euo pipefail
if [[ $EUID -ne 0 ]]; then exec sudo -- "$(realpath "${BASH_SOURCE[0]}")" "$@"; fi
PASTA=/etc/systemd/system/nmb.service.d
AJUSTE="$PASTA/10-nao-esperar-a-rede.conf"

if [[ ${1:-} == --desfazer ]]; then
  rm -f "$AJUSTE"
  rmdir --ignore-fail-on-non-empty "$PASTA" 2>/dev/null || true
  systemctl daemon-reload
  echo "Desfeito: o nmb voltou ao modo original."
  exit 0
fi
systemctl cat nmb.service >/dev/null 2>&1 || { echo "O nmb (Samba) não está instalado: nada a fazer."; exit 0; }
install -d -m 755 "$PASTA"
cat > "$AJUSTE" <<'U'
# Criado por corrigir-samba.sh (display UPSON 188). Para desfazer: ./corrigir-samba.sh --desfazer
[Service]
Type=exec
U
chmod 644 "$AJUSTE"
systemctl daemon-reload
systemctl reset-failed nmb.service 2>/dev/null || true
if systemctl is-enabled -q nmb.service; then systemctl restart nmb.service; sleep 2; fi
echo "nmb: $(systemctl is-active nmb.service || true)"
