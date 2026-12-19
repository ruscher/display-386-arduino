// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"use strict";
new Motor(criaDisplay($("#visor")));
const figura = (id, w, h, legenda) => { const f = $(id), s = svg("svg", { viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label": legenda }); f.append(s); const c = document.createElement("figcaption"); c.textContent = legenda; f.append(c); return s; };
const VERMELHO = "#d8261c", PRETO = "#222", LARANJA = "#b35c00";

{ // ---- verso do display
  const s = figura("#fig-verso", 1500, 900, "Verso do display. O conector do meio recebe a energia; os jumpers das laterais escolhem os números.");
  const m = poeFoto(s, "verso", [250, 350, 500, 560], 290, 0, 900 / 560);
  const alvo = (t, y, p, cor) => { seta(s, [275, y], m(p)); etiqueta(s, 275, y, t, cor, "end", 23); };
  const alvoD = (t, y, p, cor) => { seta(s, [1110, y], m(p)); etiqueta(s, 1110, y, t, cor, "start", 23); };
  alvo("Jumpers: TENS", 120, [345, 420]); alvo("Resistor 39 Ω", 420, [468, 615]); alvo("Bloco do “1”", 800, [430, 832]);
  alvoD("Jumpers: ONES", 90, [655, 415]);
  alvoD("L- L+  luz (não usar)", 230, CON["L-"], "#59665f"); alvoD("T  chave: turbo", 340, CON.T); alvoD("G  terra", 430, CON.Ga, PRETO);
  alvoD("N  chave: normal", 520, CON.N); alvoD("G  terra", 610, CON.Gb, PRETO); alvoD("5V  energia", 700, CON["5V"], VERMELHO);
}
{ // ---- arduino
  const s = figura("#fig-arduino", 1500, 1000, "Arduino Uno com a USB para cima. Verde: barrinhas. Azul: speaker e turbo. D0 e D1 ficam livres, pois são da USB.");
  const m = poeFoto(s, "arduino", [200, 140, 761, 1000], 370, 0, 1);
  const marca = (ps, cor) => ps.forEach(p => { const [x, y] = m(FURO[p]); svg("rect", { x: x - 11, y: y - 11, width: 22, height: 22, rx: 4, fill: "none", stroke: cor, "stroke-width": 5 }, s); });
  marca([13, 12, 11, 8, 7, 6, 5, 4, 3, 2].map(n => "D" + n), "#2fe08c"); marca(["A0", "A1", "A2", "A3", "A4"], "#2fe08c"); marca(["D9", "D10", "A5"], "#4db8ff"); marca(["3V3", "5V"], "#ff4b3e"); marca(["GND1", "GND2"], "#fff"); marca(["D0", "D1"], "#ffb84d");
  const L = (t, y, p, c) => { seta(s, [350, y], m(FURO[p])); etiqueta(s, 350, y, t, c, "end", 24); }, R = (t, y, p, c) => { seta(s, [1145, y], m(FURO[p])); etiqueta(s, 1145, y, t, c, "start", 24); };
  L("3.3V", 400, "3V3", VERMELHO); L("5V", 490, "5V", VERMELHO); L("GND (qualquer um)", 590, "GND1", PRETO); L("A0", 690, "A0", "#0b6b45"); L("A4", 790, "A4", "#0b6b45"); L("A5: botão turbo", 880, "A5", "#1668a8");
  R("D13", 400, "D13", "#0b6b45"); R("D10: speaker", 480, "D10", "#1668a8"); R("D9: speaker", 550, "D9", "#1668a8"); R("D8", 620, "D8", "#0b6b45"); R("D7", 690, "D7", "#0b6b45"); R("D2", 790, "D2", "#0b6b45"); R("D1 e D0: não usar", 880, "D0", LARANJA);
}
{ // ---- teste com jumpers
  const s = figura("#fig-teste", 1500, 1000, "Só dois fios: vermelho de 5V a 5V e preto de GND ao G vizinho.");
  const a = poeFoto(s, "arduino", [200, 140, 761, 1000], 0, 0, 1), d = poeFoto(s, "verso", [290, 360, 420, 555], 830, 60, 1.58);
  fio(s, a(FURO["5V"]), d(CON["5V"]), VERMELHO, 60, 9); fio(s, a(FURO.GND1), d(CON.Gb), PRETO, -120, 9);
  etiqueta(s, a(FURO["5V"])[0] - 15, a(FURO["5V"])[1] - 4, "5V", VERMELHO, "end", 26); etiqueta(s, a(FURO.GND1)[0] - 15, a(FURO.GND1)[1] + 34, "GND", PRETO, "end", 26);
}
const ENERGIA = () => montagem.r ? ["5V", "5V"] : ["3V3", "3.3V"];      // furo, texto

/* ---------------------------------------------------------------- ponta de prova */
const sp = figura("#fig-prova", 1500, 1000, "A ponta de prova (laranja) sai do A0. Encoste em um pino por vez.");
function desenhaProva() {
  sp.replaceChildren();
  const a = poeFoto(sp, "arduino", [200, 140, 761, 1000], 0, 0, 1), g = svg("g", { transform: "translate(850 90) scale(1.15)" }, sp), [furo, nome] = ENERGIA();
  desenhaPlaca(g); const d = (x, y) => [850 + x * 1.15, 90 + y * 1.15], ponta = d(PINO.TE8.x, PINO.TE8.y);
  fio(sp, a(FURO[furo]), d(320, 437), VERMELHO, 330, 9);
  if (montagem.r) { fio(sp, a(FURO.A0), [640, 905], LARANJA, 60, 9); resistor(sp, 715, 905, 150); fio(sp, [790, 905], ponta, LARANJA, 0, 9); etiqueta(sp, 715, 955, "330 Ω", LARANJA, "middle", 26); }
  else fio(sp, a(FURO.A0), ponta, LARANJA, 230, 9);
  etiqueta(sp, a(FURO[furo])[0] - 15, a(FURO[furo])[1] - 2, nome, VERMELHO, "end", 26); etiqueta(sp, a(FURO.A0)[0] - 15, a(FURO.A0)[1], "A0", LARANJA, "end", 26);
}
let provando = false, renova = 0, rodada = 0;      // rodada: uma cadeia de consultas só, mesmo religando rápido
const falha = t => { $("#prova-erro").hidden = !t; $("#prova-erro").textContent = t || ""; };
function sinalProva(texto, classe) { $("#s-prova").className = "sinal " + (classe || ""); $("#s-prova b").textContent = texto; }
async function vigiaProva(eu) {
  if (!provando || eu !== rodada) return;
  try {
    if (performance.now() - renova > 5000) { await api({ acao: "cal_vivo" }); renova = performance.now(); }
    const s = await api(), p = s.prova;
    if (!s.conectado) throw new Error("Arduino desconectado: " + s.erro);
    if (!p) throw new Error("A ponta de prova desligou. Clique de novo para ligar.");
    const volts = p.volts.toFixed(1).replace(".", ",") + " V";
    if (p.toca === "barrinha") sinalProva("É uma barrinha! Qual acendeu?", "sim");
    else if (p.toca === "energia") sinalProva(montagem.r ? `Pino de energia (${volts}), pule este` : `Energia direta ou fio vermelho no 5V (${volts})`, "nao");
    else sinalProva("Não encostou em nada útil");
    if (eu !== rodada) return;
    falha(); setTimeout(vigiaProva, 300, eu);
  } catch (e) { if (eu === rodada) { paraProva(); falha(e.message); } }
}
function paraProva() { if (!provando) return; provando = false; $("#prova-liga").textContent = "Ligar a ponta de prova"; sinalProva("Desligada"); api({ acao: "cal_fim" }).catch(() => { }); }
$("#prova-liga").onclick = async () => {
  if (provando) return paraProva();
  try {
    await api({ acao: "cal_resistores", valor: montagem.r }); await api({ acao: "cal_prova", valor: 1 });
    provando = true; renova = performance.now(); $("#prova-liga").textContent = "Desligar a ponta de prova"; vigiaProva(++rodada);
  } catch (e) { falha(e.message); }
};
addEventListener("pagehide", () => { if (provando) fetch("/api/acao", { method: "POST", keepalive: true, headers: { "X-Upson": "1" }, body: '{"acao":"cal_fim"}' }); });

/* ---------------------------------------------------------------- mapa dos pinos */
let mapa = lePinos(), escolhido = null;      // pino da placa -> barrinha
const figMapa = figura("#fig-mapa", 560, 700, "Pinos dos jumpers vistos por trás. Os números são as linhas.");
const nosMapa = desenhaPlaca(figMapa, id => { escolhido = id; atualizaMapa(); });
const visorMapa = criaDisplay($("#mapa-visor"), anota);
function anota(seg) {
  if (!escolhido) { $("#mapa-msg").textContent = "Primeiro clique em um pino da placa."; return; }
  const iguais = Object.keys(mapa).filter(p => mapa[p] === seg && p !== escolhido);
  iguais.slice(0, seg === UM ? iguais.length - 1 : iguais.length).forEach(p => delete mapa[p]);   // o “1” pode ter dois pinos
  mapa[escolhido] = seg; gravaPinos(mapa); atualizaMapa(true); atualizaFios();
}
$("#mapa-limpa").onclick = () => { delete mapa[escolhido]; gravaPinos(mapa); atualizaMapa(); atualizaFios(); };
$("#mapa-zera").onclick = () => { if (confirm("Apagar todos os pinos anotados?")) { mapa = {}; escolhido = null; gravaPinos(mapa); atualizaMapa(); atualizaFios(); } };
function atualizaMapa(salvo) {
  const feitas = new Set(Object.values(mapa)), uns = Object.values(mapa).filter(s => s === UM).length;
  for (const id in nosMapa) { nosMapa[id].classList.toggle("escolhido", id === escolhido); nosMapa[id].querySelector(".base").setAttribute("fill", id in mapa ? "#2fe08c" : "#e3c877"); }
  visorMapa.classes(i => mapa[escolhido] === i ? "marcado" : feitas.has(i) ? "feito" : "");
  $("#mapa-msg").textContent = !escolhido ? "Clique no pino que você está tocando." : salvo ? "Anotado. Encoste no próximo pino e clique nele." : `${PINO[escolhido].nome}. Qual barrinha acendeu?`;
  $("#mapa-conta").textContent = `${feitas.size} de 15 encontradas.` + (uns === 1 ? " Se só metade do “1” acendeu, ache também o pino da outra metade e clique no “1” de novo." : "");
  $("#mapa-limpa").disabled = !(escolhido in mapa);
}

/* ---------------------------------------------------------------- os 15 fios */
let fioAtual = -1, fios = [];
const sl = figura("#fig-ligar", 1900, 1060, "Cada cor é um fio: sai do Arduino, passa pela protoboard e chega ao display.");
function montaLista() {
  fios = listaFios(mapa).map((f, i) => ({ ...f, linha: montagem.proto === "830" ? 3 + 2 * i : 1 + i }));
  $("#fio-aviso").textContent = !Object.keys(mapa).length ? "" : fios.length < 15 ? "Ainda faltam barrinhas no passo 6; a lista cresce conforme você encontra." : "";
}
/* Furos que um fio usa. Com resistor, a segunda metade do “1” tem o seu próprio, que termina na fileira de baixo. */
function furosDe(f) {
  const n = f.linha;
  return montagem.r ? { arduino: ["A", n], resistores: f.pinos.map((_, k) => [[k ? "C" : "D", n], ["G", n + k]]), display: f.pinos.map((_, k) => ["J", n + k]) }
    : { arduino: ["A", n], resistores: [], display: f.pinos.map((_, k) => [k ? "D" : "E", n]) };
}
const nomeFuro = ([l, n]) => `${montagem.proto === "830" ? l.toLowerCase() : l}${n}`;
function atualizaFios() {
  montaLista(); if (fioAtual >= fios.length) fioAtual = -1;
  sl.replaceChildren();
  const a = poeFoto(sl, "arduino", [200, 140, 761, 1000], 0, 30, 1), pb = desenhaProto(sl, 850, 50, 950), dx = 850 + pb.larg + 70;
  sl.setAttribute("viewBox", `0 0 ${dx + 640} 1060`);
  const g = svg("g", { transform: `translate(${dx} 120) scale(1.12)` }, sl); desenhaPlaca(g); const d = (x, y) => [dx + x * 1.12, 120 + y * 1.12];
  const [furo, nome] = ENERGIA(), fe = fio(sl, a(FURO[furo]), d(320, 437), VERMELHO, 480, 8); if (fioAtual >= 0) fe.style.opacity = .12;
  etiqueta(sl, a(FURO[furo])[0] - 14, a(FURO[furo])[1], nome, VERMELHO, "end", 24);
  const corpo = $("#tabela tbody"), p = x => pb.furo(...x); corpo.replaceChildren();
  fios.forEach((f, i) => {
    const cor = `hsl(${(i * 137.5) % 360} 70% 38%)`, gg = svg("g", {}, sl), u = furosDe(f), [ax, ay] = a(FURO[NOME_PINO(f.pino)]);
    u.resistores.forEach(([de, ate]) => { const [x1, y1] = p(de), [x2, y2] = p(ate), r = svg("g", { transform: `translate(${(x1 + x2) / 2} ${(y1 + y2) / 2}) rotate(${Math.atan2(y2 - y1, x2 - x1) * 180 / Math.PI})` }, gg); resistor(r, 0, 0, Math.hypot(x2 - x1, y2 - y1)); });
    fio(gg, [ax, ay], p(u.arduino), cor, 0, 5); f.pinos.forEach((id, k) => fio(gg, p(u.display[k]), d(PINO[id].x, PINO[id].y), cor, 0, 5));
    if (fioAtual >= 0 && fioAtual !== i) gg.style.opacity = .07;
    if (fioAtual === i) {
      etiqueta(gg, ax + (f.pino < 14 ? -20 : 20), ay, NOME_PINO(f.pino), cor, f.pino < 14 ? "end" : "start", 30);
      etiqueta(gg, p(u.arduino)[0] - 16, p(u.arduino)[1], nomeFuro(u.arduino), cor, "end", 26); const ult = p(u.display[0]); etiqueta(gg, ult[0] + 16, ult[1], u.display.map(nomeFuro).join(" e "), cor, "start", 26);
    }
    const tr = corpo.insertRow(); if (fioAtual === i) tr.className = "atual";
    [i + 1, NOME_PINO(f.pino), nomeFuro(u.arduino), ...(montagem.r ? [u.resistores.map(r => r.map(nomeFuro).join("–")).join(" e ")] : []), u.display.map(nomeFuro).join(" e "),
      f.pinos.map(x => PINO[x].nome).join(" + "), f.seg === null ? "a calibração descobre" : NOME_SEG(f.seg)].forEach(t => tr.insertCell().textContent = t);
  });
  $("#fio-todos").setAttribute("aria-pressed", fioAtual < 0);
  const f = fios[fioAtual], u = f && furosDe(f);
  $("#fio-msg").textContent = !f ? `${fios.length} fios do Arduino, mais o vermelho no ${nome}`
    : `Fio ${fioAtual + 1} de ${fios.length}: ${NOME_PINO(f.pino)} → furo ${nomeFuro(u.arduino)}` + (montagem.r ? `; resistor em ${u.resistores.map(r => r.map(nomeFuro).join("–")).join(" e ")}` : "")
    + `; furo ${u.display.map(nomeFuro).join(" e ")} → ${f.pinos.map(x => PINO[x].nome).join(" e ")}`;
}
$("#fio-prox").onclick = () => { fioAtual = (fioAtual + 1) % fios.length; atualizaFios(); };
$("#fio-ant").onclick = () => { fioAtual = (fioAtual <= 0 ? fios.length : fioAtual) - 1; atualizaFios(); };
$("#fio-todos").onclick = () => { fioAtual = -1; atualizaFios(); };
atualizaMapa(); aoMudarMontagem.push(() => { paraProva(); desenhaProva(); atualizaFios(); });
