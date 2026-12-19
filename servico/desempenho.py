# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""O botão turbo muda o desempenho do computador: ligado = máximo, desligado = normal.

Usa os perfis de energia do sistema (power-profiles-daemon, os mesmos do menu de energia), que não pedem senha a quem
está usando o computador. A troca corre em paralelo: o display não espera por ela. Quando o botão é apertado, uma
notificação da área de trabalho conta o resultado; a próxima toma o lugar dela, em vez de se empilhar."""
import subprocess
import threading
import time

PERFIS = {"performance": "máximo", "balanced": "normal", "power-saver": "econômico"}
ONDE = ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles", "ActiveProfile")
TENTATIVAS, ESPERA = 12, 10        # logo depois do login o sistema ainda pode recusar
APLICATIVO = "Display UPSON 188"   # quem lê as notificações (sinais.Avisos) reconhece as nossas por este nome
NOTIFICA = {
    "performance": ("Turbo ligado: desempenho máximo", "O processador fica sempre na velocidade mais alta."),
    "balanced": ("Turbo desligado: desempenho normal", "O processador diminui a velocidade quando não há o que fazer."),
    "power-saver": ("Turbo desligado: modo econômico", "O processador gasta e esquenta o mínimo possível."),
}


def _busctl(acao, *valor, prazo=5):
    """(deu certo?, resposta ou motivo)"""
    try:
        r = subprocess.run(["busctl", "--system", f"--timeout={prazo}", acao, *ONDE, *valor], capture_output=True, text=True, timeout=prazo + 3, errors="replace")
        return r.returncode == 0, (r.stderr if r.returncode else r.stdout).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def notificar(titulo, corpo, icone, troca=0):
    """Mostra uma notificação; com 'troca', no lugar daquela. Devolve o número dela (0 se não deu)."""
    import re
    try:
        r = subprocess.run(["gdbus", "call", "--session", "--timeout=5", "--dest", "org.freedesktop.Notifications",
                            "--object-path", "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify",
                            APLICATIVO, str(troca), icone, titulo, corpo, "[]", "{'category': <'device'>}", "4000"],
                           capture_output=True, text=True, timeout=8, errors="replace")
        m = re.search(r"uint32 (\d+)", r.stdout)
        return int(m[1]) if m else 0
    except (OSError, subprocess.TimeoutExpired):
        return 0


class Desempenho:
    def __init__(self, ajustes, avisar=print, rodando=lambda: True, notificar=notificar):
        self.perfis = {}
        for turbo, k in ((True, "perfil_ligado"), (False, "perfil_desligado")):
            self.perfis[turbo] = ajustes[k]
            if ajustes[k] not in PERFIS:
                self.perfis[turbo] = "performance" if turbo else "balanced"
                avisar(f"config.toml: {k} = \"{ajustes[k]}\" não existe; use {', '.join(PERFIS)}")
        self.avisar, self.rodando = avisar, rodando
        self.notificar = notificar if ajustes.get("notificar", True) else None
        self.notificacao = 0           # a última que mostramos, para a próxima tomar o lugar dela
        self.sem_notificacao = False
        self.turbo = self.visto = None      # posição que vale; última leitura
        self.quer = self._lido = None
        self.lido_em = 0.0
        self.trava, self.trabalhando = threading.Lock(), False

    def perfil(self):
        """O perfil de agora, que também pode ter sido mudado pelo menu de energia. None se o sistema não tem perfis."""
        if time.monotonic() - self.lido_em > 5:
            ok, r = _busctl("get-property")
            self._lido, self.lido_em = r.split('"')[1] if ok and r.count('"') == 2 else None, time.monotonic()
        return self._lido

    def botao(self, ligado):
        """Chamado a cada leitura do botão. Só age quando a posição muda, e depois de duas leituras iguais. Devolve False
        se falta confirmar. Quem trocar o perfil pelo menu de energia fica com ele até apertar o botão de novo."""
        if ligado == self.turbo:
            self.visto = ligado
            return True
        if ligado != self.visto:
            self.visto = ligado
            return False
        primeira, self.turbo = self.turbo is None, ligado
        with self.trava:
            self.quer = (self.perfis[ligado], primeira and not ligado, primeira, ligado)
            if not self.trabalhando:
                self.trabalhando = True
                threading.Thread(target=self._aplica, daemon=True, name="desempenho").start()
        return True

    def _mostra(self, titulo, corpo, icone):
        if not self.notificar:
            return
        numero = self.notificar(titulo, corpo, icone, self.notificacao)
        if numero:
            self.notificacao = numero
        elif not self.sem_notificacao:            # conta uma vez só
            self.sem_notificacao = True
            self.avisar("Turbo: a notificação não apareceu (a sessão está sem serviço de notificações?)")

    def _aplica(self):
        falhas = 0
        while self.rodando():
            with self.trava:
                pedido = self.quer
                if not pedido:
                    self.trabalhando = False
                    return
            perfil, ao_entrar, calado, ligado = pedido      # 'ligado' do pedido: o botão pode já ter mudado de novo
            self.lido_em = 0.0
            agora = self.perfil()
            # ao entrar com o botão solto, o modo econômico escolhido no menu de energia continua
            pronto = agora == perfil or ao_entrar and agora == "power-saver"
            motivo = ""
            if not pronto:
                pronto, motivo = _busctl("set-property", "s", perfil, prazo=20)
                self.lido_em = 0.0
                pronto = pronto or self.perfil() == perfil      # computador engasgado: a resposta atrasa, mas a troca vale
                if pronto:
                    self.avisar(f"Turbo {'ligado' if ligado else 'desligado'}: desempenho {PERFIS[perfil]}")
            if pronto and not calado:         # ao ligar o computador, sem aviso: só quando o botão é apertado
                self._mostra(*NOTIFICA[perfil], f"power-profile-{perfil}-symbolic")
            falhas = 0 if pronto else falhas + 1
            if falhas == 1:
                self.avisar(f"Turbo: não consegui mudar o desempenho ({motivo}); vou tentar de novo")
                if not calado:
                    self._mostra("Turbo: o desempenho não mudou", "O sistema não aceitou a troca agora. Vou tentar de novo.", "dialog-warning")
            with self.trava:
                if self.quer is pedido and (pronto or falhas >= TENTATIVAS):
                    self.quer = None
            if not pronto:
                fim = time.monotonic() + ESPERA
                while self.rodando() and self.quer is pedido and time.monotonic() < fim:
                    time.sleep(0.2)
