#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
# Publica (ou atualiza) o pacote upson188 no AUR, a partir do PKGBUILD desta pasta.
# Precisa de uma conta em https://aur.archlinux.org com a sua chave SSH (~/.ssh/id_ed25519.pub) cadastrada.
#   ./publicar-aur.sh            confere, mostra o que mudou e pergunta antes de enviar
# O PKGBUILD baixa a tag v$pkgver do GitHub: crie e envie a tag antes (git tag -a vX.Y.Z; git push origin vX.Y.Z).
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$AQUI"
command -v makepkg >/dev/null || { echo "Precisa do makepkg (pacman)." >&2; exit 1; }
ssh -o BatchMode=yes aur@aur.archlinux.org help >/dev/null 2>&1 || {
  echo "O AUR não aceitou a sua chave SSH. Crie a conta em https://aur.archlinux.org/register e cole em" >&2
  echo "\"My Account\" > \"SSH Public Key\" o conteúdo de ~/.ssh/id_ed25519.pub (ou outra chave sua)." >&2
  exit 1
}
versao="$(sed -n 's/^pkgver=//p' PKGBUILD)"
git ls-remote --exit-code --tags https://github.com/ruscher/display-386-arduino "v$versao" >/dev/null ||
  { echo "A tag v$versao ainda não está no GitHub: envie a tag antes." >&2; exit 1; }
namcap PKGBUILD 2>/dev/null || true       # só avisos; não impede

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
git clone -q ssh://aur@aur.archlinux.org/upson188.git "$TMP/aur"      # vazio na primeira vez
cp PKGBUILD upson188.install "$TMP/aur/"
cd "$TMP/aur"
env -u UPSON_SOURCE makepkg --printsrcinfo > .SRCINFO
git add PKGBUILD upson188.install .SRCINFO
if git diff --cached --quiet; then echo "O AUR já está com a versão $versao."; exit 0; fi
git --no-pager diff --cached --stat
read -rp "Enviar upson188 $versao para o AUR? [s/N] " r
[[ $r == [sS] ]] || { echo "Nada enviado."; exit 0; }
git commit -q -m "upson188 $versao"
git push -q origin HEAD:master
echo "Pronto: https://aur.archlinux.org/packages/upson188"
