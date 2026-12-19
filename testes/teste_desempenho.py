#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Teste do botão turbo como chave de desempenho, com um sistema de mentira. Não muda o perfil deste computador."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "servico"))
import desempenho as d

falhas = total = 0
AJUSTES = {"perfil_ligado": "performance", "perfil_desligado": "balanced"}
d.ESPERA = 0.3


def confere(nome, cond, info=""):
    global falhas, total
    total += 1
    falhas += not cond
    print("ok   " if cond else "FALHA", nome, info if not cond else "")


class Sistema:
    def __init__(self, perfil="balanced", recusa=0, demora=0, calado=False):
        self.perfil, self.recusa, self.demora, self.calado, self.trocas = perfil, recusa, demora, calado, []

    def __call__(self, acao, *valor, prazo=5):
        if self.perfil is None:
            return False, "não existe"
        if acao == "get-property":
            return True, f's "{self.perfil}"'
        time.sleep(self.demora)
        if self.recusa:
            self.recusa -= 1
            return False, "Not authorized"
        self.perfil = valor[1]
        self.trocas.append(valor[1])
        return (False, "Connection timed out") if self.calado else (True, "")


NOTAS = []


def notifica(titulo, corpo, icone, troca=0):
    NOTAS.append((titulo, icone, troca))
    return 40 + len(NOTAS)


def novo(sistema, **ajustes):
    recados = []
    d._busctl = sistema
    NOTAS.clear()
    return d.Desempenho({**AJUSTES, **ajustes}, recados.append, notificar=notifica), recados


def aperta(x, ligado, vezes=2):
    r = [x.botao(ligado) for _ in range(vezes)]
    fim = time.time() + 6
    while x.trabalhando and time.time() < fim:
        time.sleep(0.01)
    return r


s = Sistema(); x, r = novo(s); confere("precisa de duas leituras iguais", aperta(x, True) == [False, True]); confere("turbo ligado: máximo", s.trocas == ["performance"], s.trocas)
confere("avisa no registro", r == ["Turbo ligado: desempenho máximo"], r)
aperta(x, True, 5); confere("ligado e parado: não mexe mais", s.trocas == ["performance"]); aperta(x, False, 1); aperta(x, True, 1); confere("uma leitura solta não conta", s.trocas == ["performance"])
aperta(x, False, 1); aperta(x, True, 1); aperta(x, False, 1); confere("nem duas leituras soltas separadas", s.trocas == ["performance"]); aperta(x, False, 1)
confere("turbo desligado: normal", s.perfil == "balanced" and len(s.trocas) == 2, s.trocas)
s.perfil = "performance"; x.lido_em = 0; aperta(x, False, 4); confere("trocado pelo menu de energia: respeita até o próximo toque", s.perfil == "performance" and x.perfil() == "performance")
s = Sistema("performance"); x, r = novo(s); aperta(x, False); confere("ao entrar com o botão solto: sai do máximo", s.perfil == "balanced")
s = Sistema("performance"); x, r = novo(s); aperta(x, True); confere("ao entrar já certo: não troca nem avisa", not s.trocas and not r)
s = Sistema("power-saver"); x, r = novo(s); aperta(x, False); confere("ao entrar: modo econômico do usuário continua", s.perfil == "power-saver"); aperta(x, True); aperta(x, False); confere("...até apertar o botão", s.perfil == "balanced")
s = Sistema(recusa=3); x, r = novo(s); aperta(x, True); confere("recusado no começo: tenta de novo", s.perfil == "performance" and len(r) == 2 and "Not authorized" in r[0], r)
s = Sistema(recusa=99); x, r = novo(s); aperta(x, True); confere("sempre recusado: desiste, com um aviso só", 99 - s.recusa == d.TENTATIVAS and len(r) == 1, (s.recusa, r))
s = Sistema(calado=True); x, r = novo(s); aperta(x, True); confere("trocou, mas a resposta não veio: vale", s.trocas == ["performance"] and r == ["Turbo ligado: desempenho máximo"], (s.trocas, r))
s = Sistema(None); x, r = novo(s); aperta(x, True); confere("sistema sem perfis: não quebra", x.perfil() is None and len(r) == 1, r)
s = Sistema(demora=.2); x, r = novo(s); t = time.time(); x.botao(True); x.botao(True); confere("não segura o display", time.time() - t < .1)
time.sleep(.05); aperta(x, False); confere("apertou de novo durante a troca: vale o último", s.perfil == "balanced", s.trocas)
s = Sistema(); x, r = novo(s, perfil_ligado="turbinado", perfil_desligado="power-saver"); confere("perfil inexistente no config: avisa e usa o padrão", x.perfis[True] == "performance" and len(r) == 1, r); aperta(x, False); confere("perfil do config", s.perfil == "power-saver")

# ---- notificação na tela
s = Sistema(); x, r = novo(s); aperta(x, False); confere("ao ligar o computador: sem notificação", not NOTAS, NOTAS)
aperta(x, True); confere("botão ligado: notifica o desempenho máximo", NOTAS == [("Turbo ligado: desempenho máximo", "power-profile-performance-symbolic", 0)], NOTAS)
aperta(x, False); confere("desligado: a nova toma o lugar da anterior", NOTAS[-1] == ("Turbo desligado: desempenho normal", "power-profile-balanced-symbolic", 41), NOTAS)
s = Sistema(); x, r = novo(s); aperta(x, True); confere("ao ligar com o botão já ligado: sem notificação", s.trocas == ["performance"] and not NOTAS, NOTAS)
s = Sistema("power-saver"); x, r = novo(s); aperta(x, True); confere("botão ligado na entrada sai do econômico", s.perfil == "performance")
s = Sistema(recusa=99); x, r = novo(s); aperta(x, False); aperta(x, True); confere("recusado: uma notificação de aviso, só uma", [n[0] for n in NOTAS] == ["Turbo: o desempenho não mudou"], NOTAS)
s = Sistema(); x, r = novo(s, notificar=False); aperta(x, False); aperta(x, True); confere("notificar = false: nada na tela", not NOTAS and s.perfil == "performance")
s = Sistema("performance"); x, r = novo(s); aperta(x, True); x.turbo = False; aperta(x, True); confere("já estava no máximo pelo menu: o botão avisa assim mesmo", len(NOTAS) == 1, NOTAS)
import json, sinais
def aviso(app, troca=0): return json.dumps({"member": "Notify", "payload": {"data": [app, troca, "", "Turbo ligado: desempenho máximo", "x", [], {}, 4000]}})
confere("o display não pisca o envelope com a própria notificação", sinais.Avisos.tipo(aviso(d.APLICATIVO)) is None and sinais.Avisos.tipo(aviso("Firefox")) == "mensagem")
x = d.Desempenho(AJUSTES); confere("notificador de verdade existe", x.notificar is d.notificar)

print(f"{total - falhas}/{total} testes passaram")
sys.exit(bool(falhas))
