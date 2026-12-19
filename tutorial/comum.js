// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"use strict";
/* Peças usadas por todas as páginas: desenho do display, fotos com fios e conversa com o serviço. */
const NS = "http://www.w3.org/2000/svg";
const $ = (s, r = document) => r.querySelector(s);
function svg(tag, at = {}, pai, texto) {
  const e = document.createElementNS(NS, tag);
  for (const k in at) e.setAttribute(k, at[k]);
  if (texto !== undefined) e.textContent = texto;
  if (pai) pai.append(e);
  return e;
}
const BARRINHAS = 15, UM = 14;      // 7 da dezena, 7 da unidade e o “1” (as duas metades contam como uma)
const NOME_SEG = i => i === UM ? "centena (o “1”)"
  : `${i < 7 ? "dezena" : "unidade"}, ${["em cima (a)", "direita de cima (b)", "direita de baixo (c)", "embaixo (d)", "esquerda de baixo (e)", "esquerda de cima (f)", "meio (g)"][i % 7]}`;
const NOME_PINO = p => p >= 14 ? "A" + (p - 14) : "D" + p;

/* ---------------------------------------------------------------- display 188 */
function criaDisplay(alvo, aoClicar) {
  const s = svg("svg", { viewBox: "0 0 430 260", role: aoClicar ? "group" : "img", "aria-label": "Display de sete segmentos 188" });
  const g = svg("g", { transform: "translate(34 14) skewX(-6)" }, s), segs = [];
  const h = (x, y) => `${x},${y} ${x + 11},${y - 11} ${x + 79},${y - 11} ${x + 90},${y} ${x + 79},${y + 11} ${x + 11},${y + 11}`;
  const v = (x, y) => `${x},${y} ${x + 11},${y + 11} ${x + 11},${y + 79} ${x},${y + 90} ${x - 11},${y + 79} ${x - 11},${y + 11}`;
  const digito = x => [h(x + 4, 18), v(x + 98, 24), v(x + 98, 122), h(x + 4, 216), v(x, 122), v(x, 24), h(x + 4, 117)];
  [...digito(112), ...digito(262), v(52, 24), v(52, 122)].forEach((pts, n) => {
    const i = Math.min(n, UM), p = svg("polygon", { points: pts, class: "seg" }, g);
    svg("title", {}, p, NOME_SEG(i));
    if (aoClicar) {
      p.setAttribute("tabindex", n > UM ? -1 : 0); p.setAttribute("role", "button"); p.setAttribute("aria-label", NOME_SEG(i));
      p.addEventListener("click", () => aoClicar(i));
      p.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); aoClicar(i); } });
    }
    segs.push(p);
  });
  if (aoClicar) s.classList.add("clicavel");
  alvo.append(s);
  return {
    segs,
    niveis(n) { segs.forEach((p, k) => { const o = (0.07 + 0.93 * n[Math.min(k, UM)]).toFixed(2); if (p._o !== o) p.style.fillOpacity = p._o = o; }); },
    classes(f) { segs.forEach((p, k) => p.setAttribute("class", "seg " + (f(Math.min(k, UM)) || ""))); }
  };
}

/* Mesmas contas do firmware (upson188.ino): transição e sequência de quadros. */
const DIGITO = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F];
const mascaraNumero = n => (DIGITO[n % 10] << 7) | (n >= 10 ? DIGITO[Math.floor(n / 10) % 10] : 0) | (n >= 100 ? 0x4000 : 0);
const NOME_MARCA = 0x8000;
/* false se a animação mostra um nome do sistema que não veio (o show a pula, como o firmware) */
const animacaoPronta = n => UPSON.animacoes[n].q.every(([m]) => !(m & NOME_MARCA) || (UPSON.nomes[m & 1] || []).length >= 3);
/* Os nomes do sistema vêm do serviço; aberta como arquivo, a página fica com os de animacoes.js */
/* Créditos no pé de todas as páginas; a versão vem do serviço */
const creditos = document.createElement("footer");
creditos.className = "creditos";
creditos.innerHTML = 'UPSON 188 <span class="versao"></span>· feito por Rafael Ruscher · ' +
  '<a href="https://github.com/ruscher/display-386-arduino">código-fonte</a> · software livre (GPL-3.0)';
document.body.append(creditos);
if (location.protocol.startsWith("http"))
  fetch("/api/estado").then(r => r.json()).then(e => {
    if (typeof UPSON !== "undefined" && Array.isArray(e.nomes)) UPSON.nomes = e.nomes;
    if (e.versao) creditos.querySelector(".versao").textContent = e.versao + " ";
  }).catch(() => { });
class Motor {
  constructor(tela) {
    this.tela = tela; this.nivel = new Array(BARRINHAS).fill(0); this.alvo = 0; this.t = 1; this.saco = []; this.temp = null; this.conta = 0;
    this.ocioso(); this.ultimo = performance.now();
    // 25 quadros por segundo bastam; fora da tela, para de desenhar
    let visivel = true; new IntersectionObserver(e => visivel = e[e.length - 1].isIntersecting).observe(tela.segs[0].ownerSVGElement);
    setInterval(() => { if (visivel && !document.hidden) this.tique(performance.now()); }, 40);
  }
  toca(nome, vezes) { this.nome = nome; this.vezes = vezes; this.q = 0; this.nomeL = null; this.quadro(); }
  quadro() {
    const a = UPSON.animacoes[this.nome], [m, ms] = a.q[this.q]; this.t = a.t;
    if (m & NOME_MARCA) {      // um nome do sistema (do /etc/os-release), passando como letreiro; sem ele, pula
      const l = UPSON.nomes[m & 1] || [];
      if (l.length >= 3) { Object.assign(this, { nomeL: l, nomeI: 0, nomeMs: ms }); return this.letraNome(); }
      this.alvo = 0; this.fim = 0; return;
    }
    this.alvo = m; this.fim = performance.now() + ms;
  }
  letraNome() { this.t = 1; this.alvo = this.nomeL[this.nomeI] | this.nomeL[this.nomeI + 1] << 7; this.fim = performance.now() + this.nomeMs; }
  /* true quando a última repetição terminou */
  passo(agora) {
    if (agora < this.fim) return false;
    if (this.nomeL) { if (++this.nomeI < this.nomeL.length - 1) { this.letraNome(); return false; } this.nomeL = null; }
    if (++this.q >= UPSON.animacoes[this.nome].q.length) { this.q = 0; if (this.vezes && --this.vezes === 0) return true; }
    this.quadro(); return false;
  }
  comeca(nome, vezes) { this.modo = "animacao"; this.fase = 0; this.toca(nome, vezes); }
  /* todas as animações em ordem sorteada; a temperatura entra a cada quatro */
  ocioso() {
    this.modo = "show"; this.fase = 0;
    if (this.temp !== null && ++this.conta >= 4) { this.conta = 0; this.fase = 1; return this.toca("graus", 1); }
    for (;;) {      // os nomes podem chegar do serviço depois do saco montado: confere na hora de tirar
      if (!this.saco.length) this.saco = UPSON.ocioso.map(x => [Math.random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
      const item = this.saco.pop(); if (animacaoPronta(item[0])) return this.toca(...item);
    }
  }
  letreiro(letras, ms, vezes) { Object.assign(this, { modo: "letreiro", nome: "letreiro", letras, ms, vezes, i: 0 }); this.letra(); }
  letra() { this.t = 1; this.alvo = this.letras[this.i] | this.letras[this.i + 1] << 7; this.fim = performance.now() + this.ms; }
  desenho(mascara) { this.modo = "fixo"; this.nome = null; this.t = 1; this.alvo = mascara; }
  numero(n) { this.modo = "fixo"; this.nome = null; this.t = 1; this.alvo = mascaraNumero(n); }
  vivo(modo, n, abre, vezes, pisca) {
    const igual = this.modo === modo && this.abre === abre; this.num = n; if (igual) return;
    if (this.modo !== modo) this.atual = 0;
    Object.assign(this, { modo, abre, abreVezes: vezes, pisca, abertura: true, fase: 0 }); this.toca(abre, vezes);
  }
  progresso(n, abre = "pingue") { this.vivo("progresso", n, abre, abre === "pingue" ? 3 : 1, false); }
  temperatura(n, quente) { this.temp = n; this.vivo("temperatura", n, quente ? "quente" : "graus", quente ? 2 : 1, !!quente); }
  anda(agora) {
    if (this.modo === "fixo") return;
    if (this.modo === "letreiro") {
      if (agora < this.fim) return;
      if (++this.i >= this.letras.length - 1) { this.i = 0; if (this.vezes && --this.vezes === 0) return this.desenho(0); }
      return this.letra();
    }
    if (this.modo === "progresso" || this.modo === "temperatura") {
      if (this.abertura) { if (!this.passo(agora)) return; this.abertura = false; this.prox = agora + (this.pisca ? 3000 : this.modo === "progresso" ? 5000 : 15000); }
      const d = this.num - this.atual;
      if (d) this.atual += Math.sign(d) * Math.min(Math.abs(d), Math.abs(d) > 10 ? 3 : 1);
      else if (agora >= this.prox && !(this.modo === "progresso" && this.num === 100)) { this.abertura = true; return this.toca(this.abre, this.abreVezes); }
      this.t = 1; const pisca = this.pisca || this.modo === "progresso" && this.atual === 100;
      this.alvo = pisca && agora % 600 > 450 ? 0 : mascaraNumero(this.atual); return;
    }
    if (this.fase === 2) { if (agora >= this.fim) this.ocioso(); return; }
    if (!this.passo(agora)) return;
    if (this.modo === "show" && this.fase === 1) { this.fase = 2; this.alvo = mascaraNumero(this.temp); this.fim = agora + 3000; } else this.ocioso();
  }
  tique(agora) {
    this.anda(agora);
    let passos = Math.min(60, Math.floor((agora - this.ultimo) / 8)); this.ultimo += passos * 8; if (agora - this.ultimo > 500) this.ultimo = agora;
    while (passos-- > 0) for (let i = 0; i < BARRINHAS; i++) {
      const meta = this.alvo >> i & 1 ? 1 : 0, d = meta - this.nivel[i];
      if (this.t === 0) this.nivel[i] = meta;
      else { const p = Math.max(Math.abs(d) / (d > 0 ? 2 : this.t === 1 ? 4 : 8), 1 / 252); this.nivel[i] += Math.sign(d) * Math.min(Math.abs(d), p); }
    }
    this.tela.niveis(this.nivel.map(n => n * n));
  }
}

/* ---------------------------------------------------------------- a sua montagem: protoboard e resistores */
const montagem = { proto: "830", r: 0 };
try { const m = JSON.parse(localStorage.getItem("upson-montagem")) || {}; if (m.proto === "170") montagem.proto = "170"; if (m.r === 1) montagem.r = 1; } catch { }
const aoMudarMontagem = [];
function aplicaMontagem() {
  document.body.dataset.proto = montagem.proto; document.body.dataset.r = montagem.r;
  document.querySelectorAll("[data-escolha]").forEach(b => { const [k, v] = b.dataset.escolha.split("="); b.setAttribute("aria-pressed", String(montagem[k]) === v); });
  aoMudarMontagem.forEach(f => f());
}
document.querySelectorAll("[data-escolha]").forEach(b => b.onclick = () => {
  const [k, v] = b.dataset.escolha.split("="); montagem[k] = k === "r" ? +v : v;
  try { localStorage.setItem("upson-montagem", JSON.stringify(montagem)); } catch { } aplicaMontagem();
});

/* ---------------------------------------------------------------- fotos */
const FOTO = {
  arduino: { href: "../images/arduino.jpg", w: 961, h: 1280 },
  verso: { href: "../images/display-verso.jpg", w: 961, h: 1280 },
  speaker: { href: "../images/speaker.jpg", w: 1280, h: 961 }
};
/* Recorta um pedaço da foto, põe em (dx,dy) e devolve a função que converte coordenadas da foto. */
function poeFoto(pai, nome, [sx, sy, sw, sh], dx, dy, esc) {
  const f = FOTO[nome], s = svg("svg", { x: dx, y: dy, width: sw * esc, height: sh * esc, viewBox: `${sx} ${sy} ${sw} ${sh}` }, pai);
  svg("image", { href: f.href, width: f.w, height: f.h }, s);
  return ([x, y]) => [dx + (x - sx) * esc, dy + (y - sy) * esc];
}
/* Centro dos furos na foto do Arduino. */
const FURO = {};
[["SCL", 466], ["SDA", 493], ["AREF", 523], ["GND3", 555], ["D13", 586], ["D12", 616], ["D11", 646], ["D10", 677], ["D9", 708], ["D8", 738],
 ["D7", 786], ["D6", 817], ["D5", 848], ["D4", 878], ["D3", 908], ["D2", 939], ["D1", 970], ["D0", 1001]]
  .forEach(([n, y]) => FURO[n] = [910 - (y - 466) * 9 / 535, y]);
[["NC", 567], ["IOREF", 595], ["RESET", 625], ["3V3", 654], ["5V", 684], ["GND1", 712], ["GND2", 742], ["VIN", 773],
 ["A0", 834], ["A1", 864], ["A2", 893], ["A3", 923], ["A4", 952], ["A5", 982]]
  .forEach(([n, y]) => FURO[n] = [325 - (y - 567) * 9 / 415, y]);
/* Protoboard desenhada de pé, com a fileira 1 em cima. Ocupa largura x alt e devolve furo(letra, fileira). */
const PROTO = { "830": { linhas: 34, trilhas: 62, total: 63 }, "170": { linhas: 17, trilhas: 0, total: 17 } };
function desenhaProto(pai, x, y, alt) {
  const c = PROTO[montagem.proto], larg = 330 + 2 * c.trilhas, pas = (alt - 60) / c.linhas, x0 = x + c.trilhas, corte = c.total > c.linhas;
  const t = (tx, ty, s, at = {}) => svg("text", { x: tx, y: ty, "font-size": 15, fill: "#666", "text-anchor": "middle", "font-family": "DejaVu Sans, sans-serif", ...at }, pai, s);
  svg("path", { d: `M${x + 10},${y} h${larg - 20} q10,0 10,10 V${y + alt} ${corte ? Array.from({ length: 10 }, (_, i) => `l${-larg / 20},10 l${-larg / 20},-10`).join(" ") : `h${-larg}`} V${y + 10} q0,-10 10,-10 z`, fill: "#f3f1ea", stroke: "#bdb9ab", "stroke-width": 2 }, pai);
  svg("rect", { x: x0 + 153, y: y + 2, width: 24, height: alt - 4, fill: "#d9d5c6" }, pai);
  const furo = (letra, n) => { const i = "ABCDEFGHIJ".indexOf(letra); return [x0 + (i < 5 ? 42 + i * 22 : 200 + (i - 5) * 22), y + 30 + (n - .5) * pas]; };
  for (const l of "ABCDEFGHIJ") t(furo(l, 1)[0], y + 20, c.trilhas ? l.toLowerCase() : l);
  for (let n = 1; n <= c.linhas; n++) {
    for (const l of "ABCDEFGHIJ") { const [fx, fy] = furo(l, n); svg("rect", { x: fx - 4, y: fy - 4, width: 8, height: 8, rx: 1, fill: "#8c897d" }, pai); }
    t(x0 + 16, furo("A", n)[1] + 5, n); t(x0 + 314, furo("A", n)[1] + 5, n);
    if (c.trilhas && n % 6) for (const tx of [x + 18, x + 42, x + larg - 42, x + larg - 18]) svg("rect", { x: tx - 4, y: furo("A", n)[1] - 4, width: 8, height: 8, rx: 1, fill: "#8c897d" }, pai);
  }
  if (c.trilhas) for (const [tx, cor, s] of [[x + 7, "#d8261c", "+"], [x + 54, "#1668a8", "−"], [x + larg - 54, "#d8261c", "+"], [x + larg - 7, "#1668a8", "−"]]) {
    svg("line", { x1: tx, x2: tx, y1: y + 34, y2: y + alt - 14, stroke: cor, "stroke-width": 3 }, pai); t(tx, y + 24, s, { fill: cor, "font-weight": 700, "font-size": 20 });
  }
  if (corte) t(x + larg / 2, y + alt + 34, "continua até a fileira 63", { "font-size": 22, fill: "#59665f" });
  return { furo, larg };
}
/* Conector de 7 pinos na foto do verso. */
const CON = {}; ["L-", "L+", "T", "Ga", "N", "Gb", "5V"].forEach((n, i) => CON[n] = [532 - i * .6, 519.5 + i * 34.1]);

function fio(pai, a, b, cor, curva = 0, larg = 7) {
  const [x1, y1] = a, [x2, y2] = b, mx = (x1 + x2) / 2;
  const d = `M${x1},${y1} C${mx},${y1 + curva} ${mx},${y2 + curva} ${x2},${y2}`;
  const g = svg("g", { class: "fio" }, pai);
  svg("path", { d, fill: "none", stroke: "#fff", "stroke-opacity": .75, "stroke-width": larg + 4, "stroke-linecap": "round" }, g);
  svg("path", { d, fill: "none", stroke: cor, "stroke-width": larg, "stroke-linecap": "round" }, g);
  for (const [x, y] of [a, b]) svg("circle", { cx: x, cy: y, r: larg + 1, fill: cor, stroke: "#fff", "stroke-width": 2.5 }, g);
  return g;
}
function etiqueta(pai, x, y, texto, cor = "#16211b", ancora = "start", tam = 24) {
  const g = svg("g", {}, pai), larg = texto.length * tam * .58 + 20;
  const x0 = ancora === "start" ? x : ancora === "end" ? x - larg : x - larg / 2;
  svg("rect", { x: x0, y: y - tam * .8, width: larg, height: tam * 1.55, rx: 6, fill: cor }, g);
  svg("text", { x: x0 + larg / 2, y: y + tam * .34, fill: "#fff", "font-size": tam, "font-weight": 600, "text-anchor": "middle", "font-family": "Noto Sans, DejaVu Sans, sans-serif", textLength: larg - 20, lengthAdjust: "spacingAndGlyphs" }, g, texto);
  return g;
}
function seta(pai, de, ate, cor = "#ffb84d") {
  svg("line", { x1: de[0], y1: de[1], x2: ate[0], y2: ate[1], stroke: "#000", "stroke-opacity": .5, "stroke-width": 7 }, pai);
  svg("line", { x1: de[0], y1: de[1], x2: ate[0], y2: ate[1], stroke: cor, "stroke-width": 4 }, pai);
  svg("circle", { cx: ate[0], cy: ate[1], r: 8, fill: "none", stroke: cor, "stroke-width": 4 }, pai);
}
function resistor(pai, x, y, larg = 90, vertical = false) {   // 330 ohms: laranja, laranja, marrom, dourado
  const g = svg("g", { transform: `translate(${x} ${y})${vertical ? " rotate(90)" : ""}` }, pai), c = larg * .6;
  svg("line", { x1: -larg / 2, x2: larg / 2, y1: 0, y2: 0, stroke: "#9aa19d", "stroke-width": larg / 26 }, g);
  svg("rect", { x: -c / 2, y: -larg * .11, width: c, height: larg * .22, rx: larg * .07, fill: "#e8d3a6", stroke: "#a58d5b", "stroke-width": 1 }, g);
  ["#f07c1d", "#f07c1d", "#7a4522", "#c9a227"].forEach((k, i) => svg("rect", { x: -c / 2 + c * [.16, .34, .52, .78][i], y: -larg * .11, width: c * .09, height: larg * .22, fill: k }, g));
  return g;
}

/* ---------------------------------------------------------------- pinos dos jumpers (verso, UPSON embaixo) */
const PINOS = [];
for (let l = 1; l <= 15; l++) {
  PINOS.push({ id: "TE" + l, x: 70, y: 40 + l * 40, nome: `TENS, coluna de fora, linha ${l}` });
  PINOS.push({ id: "TD" + l, x: 110, y: 40 + l * 40, nome: `TENS, coluna de dentro, linha ${l}` });
  PINOS.push({ id: "OD" + l, x: 450, y: 40 + l * 40, nome: `ONES, coluna de dentro, linha ${l}` });
  PINOS.push({ id: "OF" + l, x: 490, y: 40 + l * 40, nome: `ONES, coluna de fora, linha ${l}` });
}
for (const l of [14, 15]) for (const [c, x] of [["3", 150], ["4", 190]])
  PINOS.push({ id: "X" + c + l, x, y: 40 + l * 40, nome: `TENS, coluna ${c}, linha ${l}` });
const PINO = Object.fromEntries(PINOS.map(p => [p.id, p]));

function desenhaPlaca(pai, aoClicar) {   // ocupa 560 x 690
  if (aoClicar) (pai.ownerSVGElement || pai).setAttribute("role", "group");      // com pinos clicáveis, não é só uma imagem
  svg("rect", { x: 30, y: 20, width: 500, height: 655, rx: 6, fill: "#0b6b45" }, pai);
  for (const [x, y, l, a] of [[50, 60, 80, 600], [50, 580, 160, 80], [430, 60, 80, 600]]) svg("rect", { x, y, width: l, height: a, fill: "#1a1f1c" }, pai);
  const txt = (x, y, t, at = {}) => svg("text", { x, y, fill: "#fff", "font-size": 24, "font-weight": 700, "font-family": "DejaVu Sans, sans-serif", "text-anchor": "middle", ...at }, pai, t);
  txt(170, 100, "TENS", { transform: "rotate(90 170 100)" }); txt(395, 100, "ONES", { transform: "rotate(90 395 100)" }); txt(330, 655, "UPSON");
  for (const [x, y] of [[225, 85], [280, 85], [275, 570]]) svg("rect", { x: x - 14, y: y - 20, width: 28, height: 40, rx: 14, fill: "#caa27a" }, pai);
  svg("rect", { x: 165, y: 170, width: 210, height: 320, fill: "none", stroke: "#fff", "stroke-width": 2 }, pai);
  svg("rect", { x: 303, y: 196, width: 34, height: 262, fill: "#1a1f1c" }, pai);
  ["L-", "L+", "T", "G", "N", "G", "5V"].forEach((n, i) => { const y = 215 + i * 37;
    svg("rect", { x: 313, y: y - 7, width: 14, height: 14, fill: "#e3c877" }, pai); txt(276, y + 8, n, { "font-size": 20 }); });
  for (const [x, k] of [[52, "end"], [508, "start"]]) for (let l = 1; l <= 15; l++)
    svg("text", { x: k === "end" ? 24 : 536, y: 46 + l * 40, "font-size": 17, fill: "#59665f", "text-anchor": k, "font-family": "DejaVu Sans, sans-serif" }, pai, l);
  const nos = {};
  for (const p of PINOS) {
    const g = svg("g", aoClicar ? { class: "pino", tabindex: 0, role: "button", "aria-label": p.nome } : {}, pai);
    svg("title", {}, g, p.nome);
    svg("rect", { x: p.x - 19, y: p.y - 19, width: 38, height: 38, fill: "transparent" }, g);
    svg("rect", { x: p.x - 11, y: p.y - 11, width: 22, height: 22, rx: 3, fill: "#e3c877", stroke: "#000", "stroke-width": 1, class: "base" }, g);
    if (aoClicar) { g.addEventListener("click", () => aoClicar(p.id));
      g.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); aoClicar(p.id); } }); }
    nos[p.id] = g;
  }
  return nos;
}
/* pino da placa -> barrinha. (Versões antigas guardavam listas e as duas metades do “1” separadas.) */
const lePinos = () => {
  try { return Object.fromEntries(Object.entries(JSON.parse(localStorage.getItem("upson-pinos")) || {}).filter(([p]) => PINO[p]).map(([p, s]) => [p, Math.min(UM, +[s].flat()[0])]).filter(([, s]) => s >= 0)); }
  catch { return {}; }
};
/* Onde fica cada barrinha. Medido nesta placa em 16/12/2026: nas linhas 2, 6, 10 e 14 a barrinha está na coluna de
   fora; nas linhas 4, 8 e 12, na de dentro (o pino de fora ali é o terra comum). O “1” tem um pino só.
   O meio (linha 10) é certo; a ordem das outras seis é só um exemplo, e a calibração descobre. */
const PALPITE = Object.fromEntries([...["T", "O"].flatMap(d => [2, 4, 6, 8, 10, 12, 14].map(l => d + (l % 4 ? d === "T" ? "E" : "F" : "D") + l)), "X315"].map((p, i) => [p, i]));
const ORDEM = [13, 12, 11, 8, 7, 6, 5, 4, 3, 2, 14, 15, 16, 17, 18];   // de cima para baixo na foto: os fios não se cruzam
/* Os fios a ligar: com os pinos que você anotou, ou os medidos se não anotou nenhum. */
function listaFios(mapa) {
  const proprio = Object.keys(mapa).length > 0, usa = proprio ? mapa : PALPITE;
  return [...new Set(Object.values(usa))].sort((a, b) => a - b).map((seg, i) => ({ seg: proprio ? seg : null, um: seg === UM, pinos: Object.keys(usa).filter(p => usa[p] === seg), pino: ORDEM[i] }));
}
const gravaPinos = m => { try { localStorage.setItem("upson-pinos", JSON.stringify(m)); } catch { } };   // navegador sem armazenamento: vale até fechar a página

/* ---------------------------------------------------------------- serviço local */
const LOCAL = location.protocol.startsWith("http");
async function api(pedido) {
  if (!LOCAL) throw new Error("Abra esta página por http://localhost:8188 (o serviço precisa estar rodando).");
  let r;
  try {
    r = await fetch(pedido ? "/api/acao" : "/api/estado", pedido ? { method: "POST", headers: { "X-Upson": "1", "Content-Type": "application/json" }, body: JSON.stringify(pedido) } : {});
  } catch { throw new Error("O serviço não respondeu. Inicie com: systemctl --user start upson"); }
  const j = await r.json().catch(() => null);
  if (!r.ok || !j) throw new Error((j && j.erro) || `Erro ${r.status}: abra esta página por http://localhost:8188`);
  return j;
}
/* Aviso em #erro. O de uma ação (acao = true) fica 8 s ou até a próxima ação: a consulta de estado não o apaga. */
let erroAcao = "", erroAcaoAte = 0;
function avisaErro(t, acao) {
  const e = $("#erro"); if (!e) return;
  if (acao) [erroAcao, erroAcaoAte] = [t || "", t ? performance.now() + 8000 : 0];
  else if (!t && performance.now() < erroAcaoAte) t = erroAcao;      // o estado voltou ao normal: reaparece o erro da ação
  e.hidden = !t; e.textContent = t || "";
}
const aoMudarEstado = [];
async function vigiaEstado() {
  const e = $("#estado");
  try {
    const s = await api();
    if (e) e.textContent = !s.conectado ? "Arduino desconectado" : s.sensores && s.sensores.em5v ? "Display no 5V: passe para o 3.3V" : `Arduino conectado, ${s.config && s.config.calibrado ? "calibrado" : "sem calibração"}`;
    aoMudarEstado.forEach(f => f(s));
  } catch (x) { if (e) e.textContent = LOCAL ? "Serviço parado" : "Página aberta como arquivo"; aoMudarEstado.forEach(f => f(null, x.message)); }
  setTimeout(vigiaEstado, document.body.dataset.ritmo || 3000);
}
addEventListener("DOMContentLoaded", () => { aplicaMontagem(); vigiaEstado(); });
