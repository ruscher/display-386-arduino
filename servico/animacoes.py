#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Fonte única das animações do display UPSON 188.

Rode este arquivo depois de editar: ele gera
  firmware/upson188/animacoes.h   (usado pelo Arduino)
  tutorial/animacoes.js           (usado pelo simulador)

Barrinhas (bit):  dezena a..g = 0..6 | unidade a..g = 7..13 | o "1" inteiro = 14
Bit 15: marca de um nome do sistema (ver nome()), que o Arduino lê da EEPROM na hora
(as duas metades do "1" dividem um fio só, para sobrar o pino D10 para o speaker)

     aaa
    f   b
     ggg
    e   c
     ddd
"""
import json
import random
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

SEGMENTOS = 15
DIGITOS = ["abcdef", "bc", "abdeg", "abcdg", "bcfg", "acdfg", "acdefg", "abc", "abcdefg", "abcdfg"]
LETRAS = {"A": "abcefg", "b": "cdefg", "C": "adef", "d": "bcdeg", "E": "adefg", "F": "aefg", "G": "acdef", "g": "abcdfg",
          "H": "bcefg", "i": "c", "I": "ef", "J": "bcd", "K": "acefg", "L": "def", "n": "ceg", "o": "cdeg", "P": "abefg", "q": "abcfg", "r": "eg",
          "S": "acdfg", "t": "defg", "U": "bcdef", "u": "cde", "Y": "bcdfg", "-": "g", " ": "", "°": "abfg"}
LARGAS = {"W": ("cdef", "bcde"), "M": ("abef", "abcf")}      # não cabem em um algarismo: ocupam dois (só no letreiro)
SECO, SUAVE, RASTRO = 0, 1, 2  # velocidade da transição entre quadros


def q(dez="", uni="", um=False, ms=200):
    """Um quadro: barrinhas da dezena, da unidade e o "1"."""
    m = 0
    for s in dez:
        m |= 1 << "abcdefg".index(s)
    for s in uni:
        m |= 1 << (7 + "abcdefg".index(s))
    return (m | (1 << 14 if um else 0), ms)


def num(n, ms=600):
    """Um número de 0 a 199, sem zeros à esquerda."""
    return q(DIGITOS[n // 10 % 10] if n >= 10 else "", DIGITOS[n % 10], n >= 100, ms)


def simbolo(c):
    return DIGITOS[int(c)] if c.isdigit() else LETRAS[c]


def txt(dois, ms=600):
    """Duas letras: txt('oi')."""
    return q(simbolo(dois[0]), simbolo(dois[1]), False, ms)


def letreiro(texto, ms=330):
    """Texto passando da direita para a esquerda."""
    c = [x for letra in " " + texto + "  " for x in LARGAS.get(letra) or (simbolo(letra),)]
    return [q(c[i], c[i + 1], False, ms) for i in range(len(c) - 1)]


# ---- letreiro com qualquer texto, montado pelo serviço na hora
JEITO = {**{c: c for c in "ACEFGHJLPSUYbdnortiq"}, "K": "K", "M": "M", "W": "W", "V": "U", "X": "H", "Z": "2"}
JEITO = {c.upper(): j for c, j in JEITO.items()}       # cada letra, maiúscula ou não, no desenho que se lê melhor
SINAIS = {"-": "g", "_": "d", "=": "dg", "°": "abfg", "?": "abeg", "!": "bc", "'": "f", '"': "bf", "(": "adef", ")": "abcd", "/": "beg"}
AVISO_CALOR, TUDO_OK = "warning temperatura alta", "tudo ok"
LETRAS_MAX = 48            # o mesmo do firmware


def simbolo_livre(c):
    """Os algarismos (máscaras de 7 bits) que desenham um caractere: um, dois para M e W, ou um espaço se não há jeito."""
    c = unicodedata.normalize("NFD", c)[0].upper()
    j = JEITO.get(c, c)
    desenhos = LARGAS.get(j) or (SINAIS.get(c) or (simbolo(j) if j in LETRAS or c in "0123456789" else ""),)
    return [sum(1 << "abcdefg".index(s) for s in d) for d in desenhos]


NOME_MARCA = 1 << 15        # quadro que é um nome do sistema: o Arduino o passa como letreiro
NOME_MAX = 32              # algarismos de cada nome guardado na EEPROM do Arduino
NOME, BASE = 0, 1          # os dois nomes: o do sistema (NAME do os-release) e o da base ("based on ..." do PRETTY_NAME)
NOMES_PADRAO = ("Linux", "")      # sem o serviço (tutorial aberto como arquivo): o NAME padrão do os-release


def nome(qual, ms=380):
    """Quadro que mostra um nome do sistema, ms por passo; sem esse nome, a animação o pula."""
    return (NOME_MARCA | qual, ms)


def nome_livre(texto):
    """Os algarismos de um nome do sistema, como no texto_livre, cortados para caber na EEPROM; [] se não há nada."""
    meio = [m for c in texto for m in simbolo_livre(c)][:NOME_MAX - 3]
    return [0, *meio, 0, 0] if any(meio) else []


def texto_livre(texto):
    """Entra pela direita e sai pela esquerda. O que não cabe na memória do Arduino é cortado."""
    meio = [m for c in texto for m in simbolo_livre(c)][:LETRAS_MAX - 3]
    return [0, *meio, 0, 0]


def bit(s):
    """'Ta' -> dezena a; 'Ua' -> unidade a; 'H' -> o 1."""
    return 1 << (14 if s == "H" else "abcdefg".index(s[1]) + (7 if s[0] == "U" else 0))


def trilha(caminho, tamanho, ms):
    """Uma 'cobrinha' que percorre o caminho em círculo. 'Ta+Ud' acende as duas no mesmo passo."""
    c = [sum(bit(x) for x in s.split("+")) for s in caminho.split()]
    saida = []
    for i in range(len(c)):
        m = 0
        for k in range(tamanho):
            m |= c[(i - k) % len(c)]
        saida.append((m, ms))
    return saida


def piscar(n, vezes=3, ligado=220, desligado=130):
    return [f for _ in range(vezes) for f in (num(n, ligado), q(ms=desligado))]


NADA = q(ms=250)
CHEIO = num(188, 300)

# ---- carinhas: olhos em cima, boca embaixo; cada algarismo é metade do rosto ----
ABERTO = "abfg"       # olho redondo
FELIZ = q("ade", "acd", ms=1300)
RISO = q("adeg", "acdg", ms=130)
FECHADA = q("gd", "gd", ms=120)
OLHOS_BOCA = q(ABERTO + "d", ABERTO + "d", ms=1300)
TRISTE = q("aeg", "acg", ms=900)


def rosto(ms):
    return (OLHOS_BOCA[0], ms)


CARINHA = [
    OLHOS_BOCA, FECHADA, rosto(900), FECHADA, rosto(180), FECHADA,
    q("afd", "afd", ms=500), q("abd", "abd", ms=500),          # olha p/ um lado e outro
    rosto(500), FELIZ, q("gde", "gcd", ms=130), FELIZ,
]
PISCADELA = [OLHOS_BOCA, q(ABERTO + "d", "gd", ms=350), OLHOS_BOCA, q("ade", "gcd", ms=400), FELIZ]

PERIMETRO = "Ta Ua Ub Uc Ud Td Te Tf"
OITO = "Ta Tb Tg Te Td Ud Uc Ug Uf Ua"
HELICE = "Ta+Ua Tb+Uf Tc+Ue Td+Ud Te+Uc Tf+Ub"


def roleta():
    """Números sorteados, cada vez mais devagar, até parar no 77."""
    r = random.Random(386)
    return [num(r.randrange(10, 200), ms) for ms in (55,) * 10 + (80, 80, 110, 110, 150, 200, 270, 360, 480)] \
        + piscar(77, 4, 160, 90) + [num(77, 900), NADA]


def enchente():
    """Barrinhas acendem ao acaso até completar o 188 e depois se apagam."""
    r = random.Random(486)
    ordem, m, saida = list(range(SEGMENTOS)), 0, []
    r.shuffle(ordem)
    for liga in (True, False):
        for s in ordem:
            m = m | 1 << s if liga else m & ~(1 << s)
            saida.append((m, 95))
        saida[-1] = (m, 600 if liga else 300)
    return saida


def chuva():
    r = random.Random(586)
    saida = []
    for _ in range(9):
        a, b = r.choice([("a", ""), ("", "a"), ("f", "b"), ("b", "f"), ("a", "a")])
        meio = {"a": "g", "f": "e", "b": "c", "": ""}
        saida += [q(a, b, ms=90), q(meio[a], meio[b], ms=90), q("d" if a else "", "d" if b else "", ms=110)]
    return saida + [NADA]


def pong():
    """Duas raquetes e uma bolinha indo e voltando."""
    saida = []
    for bola in "Tg Ug Ua Ta Tg Ug Ud Td".split():
        m, ms = q("ef", "bc", ms=120)
        saida.append((m | bit(bola), ms))
    return saida


UMUP = q("bcdef", "abefg", True, 420)         # "1UP", dos fliperamas
CARTA = q("adef", "abcd", ms=260)             # um envelope...
CARTA_ABA = q("adefg", "abcdg", ms=260)       # ...e a aba dele

# nome: (transição, quadros)
ANIMACOES = {
    # ---- o computador liga, desliga e termina as coisas
    "hello": (SUAVE, letreiro("HELLo", 340) + [FELIZ, NADA]),
    "bye": (SUAVE, letreiro("bYE", 340) * 2 + [rosto(500), FECHADA, q("g", "g", ms=500), q(ms=300)]),
    "concluido": (SUAVE, letreiro("ConCLUIdo", 290) + [FELIZ, q("deg", "cdg", ms=130), FELIZ]),
    # ---- estados do computador
    "ligando": (RASTRO, [
        q(um=True, ms=120), q("ef", "", True, 70), q("adefg", "", True, 70), q("abcdefg", "", True, 70),
        q("abcdefg", "ef", True, 70), q("abcdefg", "adefg", True, 70), CHEIO, CHEIO,
        q("abcdefg", "abcdefg", ms=70), q("bc", "abcdefg", ms=70), q("", "abcdefg", ms=70), q("", "bc", ms=70), NADA]),
    "carregando": (RASTRO, trilha(PERIMETRO, 2, 85)),
    "instalando": (SUAVE, [
        q("d", "d", ms=160), q("cde", "cde", ms=160), q("cdeg", "cdeg", ms=160), q("bcdefg", "bcdefg", True, 160),
        q("abcdefg", "abcdefg", True, 420), q("abcefg", "abcefg", True, 90), q("abfg", "abfg", ms=90),
        q("abf", "abf", ms=90), q("a", "a", ms=90), q(ms=160)]),
    "baixando": (RASTRO, [
        q("a", "a", ms=110), q("bf", "bf", ms=110), q("g", "g", ms=110), q("ce", "ce", ms=110),
        q("d", "d", ms=170), q(ms=110)]),
    "copiando": (RASTRO, [
        q(um=True, ms=110), q("ef", ms=110), q("adg", ms=110), q("bc", ms=110),
        q("", "ef", ms=110), q("", "adg", ms=110), q("", "bc", ms=110), q(ms=140)]),
    "aguardando": (SUAVE, [q("g", ms=420), q("g", "g", ms=620), q("", "g", ms=320), q(ms=420)]),
    "trabalhando": (RASTRO, trilha(OITO, 3, 70)),
    "sucesso": (SUAVE, [CHEIO, q(ms=110), CHEIO, q(ms=110), FELIZ, q("deg", "cdg", ms=130), FELIZ]),
    "erro": (SECO, [txt("Er", 260), q(ms=110)] * 2 + letreiro("Erro", 280) + [TRISTE, q(ms=200)]),
    "janela": (RASTRO, [
        q("bc", "ef", ms=80), q("abcd", "adef", ms=80), q("abcdef", "abcdef", ms=160), q(ms=60)]),
    "jogando": (SECO, [UMUP, q(ms=160)] * 3 + pong() * 3 + [q(ms=250)]),
    "filme": (SUAVE, [f for n in (3, 2, 1) for f in (num(n, 700), q(ms=250))]                  # contagem dos filmes antigos
              + [q("be", "be", ms=450), q("cf", "cf", ms=450)] * 12 + [q(ms=400)]),              # e a película rodando
    "noar": (SUAVE, letreiro("no Ar", 360) + [q("cdeg", "", True, 500), q("cdeg", ms=350)] * 4 + [NADA]),    # microfone em uso
    "mensagem": (SECO, [CARTA, CARTA_ABA] * 3 + [(CARTA_ABA[0], 600), q(ms=120)]),
    "usb": (SUAVE, letreiro("USb", 300) + [q("bc", "ef", ms=110), q("bcg", "efg", ms=600), NADA]),
    "usb_sai": (SUAVE, [q("bcg", "efg", ms=400), q("bc", "ef", ms=160), q("ef", "bc", ms=160)] + letreiro("USb", 300)[::-1] + [NADA]),
    "semrede": (SUAVE, letreiro("SEM rEdE", 320) + [TRISTE, NADA]),
    "comrede": (SUAVE, letreiro("rEdE on", 320) + [FELIZ, NADA]),
    "trancado": (SUAVE, letreiro("bLoqUEAdo", 340) + [q(ms=2500), q("g", "g", ms=700), q("fg", "fg", ms=350), q("g", "g", ms=200),
                                                       q("bg", "bg", ms=350), q("g", "g", ms=500), q(ms=3000)]),
    "mudo": (SUAVE, letreiro("MUdo", 300) + [NADA]),
    # ---- temperatura: o termômetro sobe e aparece "°C" (o firmware põe o número em seguida)
    "graus": (SUAVE, [
        q("d", ms=110), q("cde", ms=110), q("cdeg", ms=110), q("bcdefg", ms=110), q("abcdefg", ms=220),
        txt("°C", 900)]),
    "quente": (RASTRO, [
        q("de", "cd", ms=90), q("cdeg", "cde", ms=90), q("def", "bcdg", ms=90), q("cdefg", "cdeg", ms=90),
        q("abdeg", "acdef", ms=90), q("cdeg", "bcdeg", ms=90), q("de", "cdg", ms=90), q(ms=70)]),
    # ---- carinhas
    "carinha": (SUAVE, CARINHA),
    "piscadela": (SUAVE, PISCADELA),
    "rindo": (SECO, [(FELIZ[0], 600)] + [RISO, (FELIZ[0], 130)] * 6 + [(FELIZ[0], 900), NADA]),
    "surpresa": (SUAVE, [
        rosto(900), FECHADA, q(ABERTO + "cd", ABERTO + "de", ms=1200), FECHADA,
        q(ABERTO + "cd", ABERTO + "de", ms=700), FELIZ]),
    "bravo": (SUAVE, [
        rosto(600), q("dfg", "bdg", ms=900), q("dfg", "bdg", True, 110), q("dfg", "bdg", ms=110),
        q("dfg", "bdg", True, 110), q("dfg", "bdg", ms=900), FECHADA, FELIZ]),
    "chorando": (SUAVE, [TRISTE] + [q("aefg", "abcg", ms=220), TRISTE[:1] + (260,)] * 4 + [FECHADA, rosto(600), FELIZ]),
    "espiando": (SUAVE, [
        q("g", "g", ms=700), q("fg", "fg", ms=350), q("g", "g", ms=200), q("bg", "bg", ms=350), q("g", "g", ms=200),
        rosto(800), FECHADA, FELIZ]),
    "dormindo": (SUAVE, [
        q("g", "g", ms=1800), q(ms=900), q("", "abdeg", ms=900), q("abdeg", ms=900), q(ms=900)]),
    # ---- palavras
    "oi": (SUAVE, [txt("oi", 900), q(ms=200), txt("oi", 900), FELIZ]),
    "haha": (SECO, [txt("HA", 260), q(ms=110)] * 5 + [FELIZ]),
    "letreiro": (SUAVE, letreiro("tUrbo 386 dX2".replace("X", "H")) + [NADA]),
    "ola": (SUAVE, letreiro("oLA UPSon 188") + [NADA]),
    # os nomes vêm do /etc/os-release, pelo serviço (ex.: "BigLinux" e "Big WindowMaker")
    "base": (SUAVE, [nome(BASE), FELIZ, NADA]),
    "sistema": (SUAVE, [q("bc", "ef", ms=110), q("abcd", "adef", ms=110), q("abcdef", "abcdef", ms=350), NADA]      # uma janela abrindo
                + [nome(NOME), NADA]),
    "contagem": (SUAVE, [f for n in (5, 4, 3, 2, 1) for f in (num(n, 420), q(ms=130))] + [txt("Go", 260), q(ms=90)] * 4 + [NADA]),
    # ---- efeitos
    "cobra": (RASTRO, trilha("H Tf Te Tg Tb Ua Ub Ug Ue Ud Uc Ug Uf Ua Tb Tg Tf Ta", 3, 85)),
    "helice": (RASTRO, trilha(HELICE, 2, 80)),
    "pingue": (RASTRO, [q(um=True, ms=90), q("ef", ms=90), q("bc", ms=90), q("", "ef", ms=90), q("", "bc", ms=140),
                        q("", "ef", ms=90), q("bc", ms=90), q("ef", ms=90)]),
    "fogos": (RASTRO, [
        q("d", ms=90), q("g", ms=90), q("a", ms=120), q("abfg", ms=90), q("abcdefg", ms=240), q(ms=260),
        q("", "d", ms=90), q("", "g", ms=90), q("", "a", ms=120), q("", "abfg", ms=90), q("", "abcdefg", ms=240), q(ms=200),
        CHEIO, q(ms=90), CHEIO, q(ms=600)]),
    "cortina": (RASTRO, [
        q(um=True, ms=130), q("ef", "bc", True, 130), q("adefg", "abcdg", True, 130), num(188, 500),
        q("adefg", "abcdg", True, 130), q("ef", "bc", True, 130), q(um=True, ms=130), NADA]),
    "respirando": (RASTRO, [num(188, 900), q(ms=800)]),
    "batimento": (RASTRO, [q("g", "g", ms=420), q("bcg", "g", ms=80), q("g", "efg", ms=80), q("g", "g", ms=160), q("g", "bcg", ms=80)]),
    "chuva": (RASTRO, chuva()),
    "enchente": (SUAVE, enchente()),
    "equalizador": (RASTRO, [
        q("d", "cdeg", ms=130), q("cdeg", "d", True, 130), q("abcdefg", "cdeg", ms=130), q("cde", "abcdefg", ms=130),
        q("d", "bcdefg", ms=130), q("bcdefg", "cde", True, 130), q("cdeg", "d", ms=130), q("cde", "abcdefg", ms=130)]),
    # ---- números
    "roleta": (SECO, roleta()),
    "n166": (SUAVE, piscar(166) + [num(166, 1600), NADA]),
    "n199": (SUAVE, piscar(199) + [num(199, 1600), NADA]),
    "n188": (SUAVE, piscar(188, 2) + [num(188, 1200), NADA]),
    "turbo": (SECO, [num(n, 75) for n in range(33, 67, 3)] + piscar(66, 3) + [num(66, 900)]
              + [num(n, 60) for n in (80, 90, 100, 110, 120, 133)] + [num(133, 900), NADA]),
    "historia": (SUAVE, [f for n in (16, 25, 33, 40, 50, 66, 75, 90, 100, 120, 133, 150, 166, 180, 199)
                         for f in (num(n, 480), q(ms=60))]),
    # ---- novas no firmware 4.7 (no fim: as de antes não mudam de número)
    # uso do processador: "CPU" passa e o firmware põe a porcentagem em seguida, como nos "°C" da temperatura
    "cpu": (SUAVE, letreiro("CPU", 260)[:-1]),
    # e-mail novo: o envelope chega, "E-MAIL" passa e ele fica aberto um instante
    "email": (SECO, [CARTA, CARTA_ABA] * 2 + letreiro("E-MAIL", 280) + [(CARTA_ABA[0], 700), q(ms=120)]),
    # bateria fraca: a pilha (as duas casas) esvazia e pisca vazia; o serviço mostra a porcentagem depois
    "bateria": (SUAVE, letreiro("bAtErIA", 300) + [q("adefg", "abcdg", ms=420), q("adefg", "abcd", ms=420), q("adef", "abcd", ms=420)]
                + [q(ms=200), q("adef", "abcd", ms=300)] * 3 + [q(ms=200)]),
}

# show de quando o display está ocioso: (animação, repetições). Todas passam antes de alguma repetir.
OCIOSO = [
    ("carinha", 1), ("piscadela", 1), ("rindo", 1), ("surpresa", 1), ("bravo", 1), ("chorando", 1), ("espiando", 1),
    ("oi", 1), ("haha", 1), ("letreiro", 1), ("ola", 1), ("base", 1), ("sistema", 1), ("contagem", 1),
    ("cobra", 2), ("helice", 6), ("pingue", 4), ("fogos", 2), ("cortina", 2), ("respirando", 3), ("batimento", 5),
    ("chuva", 2), ("enchente", 1), ("equalizador", 3), ("trabalhando", 3),
    ("jogando", 1), ("mensagem", 1), ("roleta", 1), ("n166", 1), ("n199", 1), ("turbo", 1), ("historia", 1),
]

NOMES = list(ANIMACOES)


def duracao(anim, vezes=1, nomes=()):
    """Segundos que a animação leva; nomes: os algarismos de cada nome do sistema (nome_livre)."""
    def quadro(m, ms):
        if not m & NOME_MARCA:
            return ms
        letras = nomes[m & 1] if m & 1 < len(nomes) else []
        return ms * (len(letras) - 1) if letras else 0
    return vezes * sum(quadro(m, ms) for m, ms in ANIMACOES[anim][1]) / 1000


def confere():
    """Limites do firmware; melhor falhar aqui do que no Arduino."""
    if not 2 <= len(OCIOSO) <= 32:
        raise ValueError("OCIOSO precisa de 2 a 32 itens")
    for nome, (t, fs) in ANIMACOES.items():
        if not 0 < len(fs) < 256 or t not in (SECO, SUAVE, RASTRO):
            raise ValueError(f"animação inválida: {nome}")
        for m, ms in fs:
            if m & NOME_MARCA and m & ~NOME_MARCA in (NOME, BASE) and 60 <= ms <= 5000:
                continue
            if not (0 <= m < 1 << SEGMENTOS and 8 <= ms <= 65535):
                raise ValueError(f"quadro inválido em {nome}: {m:#x}, {ms} ms")
    for n, v in OCIOSO:
        if n not in ANIMACOES or not 0 < v < 256:
            raise ValueError(f"OCIOSO: {n}")


def gerar_h():
    s = ["// SPDX-License-Identifier: GPL-3.0-or-later", "// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>",
         "// GERADO por servico/animacoes.py - nao edite aqui", "#pragma once", "#include <avr/pgmspace.h>",
         "struct Quadro { uint16_t mascara; uint16_t ms; };",
         "struct Animacao { const Quadro* quadros; uint8_t total; uint8_t transicao; };",
         "struct ItemOcioso { uint8_t anim; uint8_t vezes; };", ""]
    for i, (nome, (_, fs)) in enumerate(ANIMACOES.items()):
        s.append(f"const Quadro Q{i}[] PROGMEM = {{ // {nome}")
        s.append("  " + ", ".join(f"{{0x{m:04X},{ms}}}" for m, ms in fs))
        s.append("};")
    s.append("const Animacao ANIMACOES[] PROGMEM = {")
    s += [f"  {{Q{i}, {len(fs)}, {t}}}, // {i} {n}" for i, (n, (t, fs)) in enumerate(ANIMACOES.items())]
    s += ["};", f"#define TOTAL_ANIMACOES {len(ANIMACOES)}"]
    s += [f"#define ANIM_{n.upper()} {NOMES.index(n)}" for n in ("hello", "pingue", "equalizador", "graus", "quente")]
    s += [f"#define NOME_MARCA 0x{NOME_MARCA:04X}", f"#define NOME_MAX {NOME_MAX}"]
    s += ["", "const ItemOcioso OCIOSO[] PROGMEM = {"]
    s += [f"  {{{NOMES.index(n)}, {v}}}, // {n}" for n, v in OCIOSO]
    s += ["};", f"#define TOTAL_OCIOSO {len(OCIOSO)}", ""]
    return "\n".join(s)


def gerar_js():
    import diagnostico             # só aqui: ele não é necessário para desenhar
    dados = {"animacoes": {n: {"t": t, "q": fs} for n, (t, fs) in ANIMACOES.items()}, "ocioso": OCIOSO,
             "diagnosticos": {n: {**c._asdict(), "codigo_m": [m for x in c.codigo for m in simbolo_livre(x)], "letras": texto_livre(c.texto),
                                  "bipes": diagnostico.bipes(n)} for n, c in diagnostico.CODIGOS.items()},
             "aviso_calor": texto_livre(AVISO_CALOR), "tudo_ok": texto_livre(TUDO_OK),
             "nomes": [nome_livre(t) for t in NOMES_PADRAO]}      # o serviço manda os de verdade
    return ("// SPDX-License-Identifier: GPL-3.0-or-later\n// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>\n"
            "// GERADO por servico/animacoes.py - nao edite aqui\nconst UPSON = ") + json.dumps(dados) + ";\n"


if __name__ == "__main__":
    confere()
    (RAIZ / "firmware/upson188/animacoes.h").write_text(gerar_h())
    (RAIZ / "tutorial/animacoes.js").write_text(gerar_js())
    print(len(ANIMACOES), "animações,", sum(len(f) for _, f in ANIMACOES.values()), "quadros gerados")
