# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Rafael Ruscher <rruscher@gmail.com>
"""Descobre o que o Big WindowMaker está fazendo, sem precisar mudar nenhum programa.

Cada detector devolve None ou (estado, progresso), com progresso de 0 a 100 ou None.
"""
import ctypes
import os
import re
import shlex
import struct
import threading
import time
from collections import deque
from pathlib import Path

# ------------------------------------------------------------------ programas em execução
INSTALADORES = {"pacman", "yay", "paru", "pamac", "pamac-daemon", "makepkg", "pip", "pip3", "npm", "flatpak",
                "snap", "apt", "apt-get", "dpkg", "dnf", "cargo", "mkinitcpio", "dkms"}
# estes fazem muito mais do que instalar ('npm start', 'cargo run'...): só contam com estas palavras
PRECISA_ACAO = {"pip", "pip3", "npm", "cargo", "flatpak", "snap", "apt", "apt-get", "dnf", "pamac"}
ACOES = {"install", "i", "ci", "add", "update", "upgrade", "full-upgrade", "dist-upgrade", "build", "remove",
         "uninstall", "reinstall", "refresh"}
INTERPRETES = re.compile(r"^(python[\d.]*|bash|sh|dash|zsh|perl|ruby|node)$")
COPIADORES = {"cp", "mv", "rsync", "dd", "tar", "bsdtar", "unzip", "7z", "7zz", "7za", "xz", "gzip", "zstd",
              "unrar", "ffmpeg", "pv"}
BAIXADORES = {"wget", "wget2", "curl", "aria2c", "yt-dlp", "git-remote-http"}
NAVEGADORES = {"firefox", "firefox-bin", "librewolf", "floorp", "zen-bin", "chrome", "chromium", "brave", "vivaldi-bin", "opera",
               "msedge", "epiphany", "falkon"}
BLOQUEIOS = {"gtklock", "swaylock", "i3lock", "xsecurelock", "hyprlock", "waylock", "slock"}
COMPILADORES = {"cc1", "cc1plus", "rustc", "ld", "make", "ninja", "cmake", "go", "javac"}
# um 'pacman -Q' rápido não é instalação: só conta quando altera algo
CONSULTA = re.compile(r"^-{1,2}(Q\w*|Ss\w*|Si\w*|F\w*|T|V|query|version|help|h)$")
TRANSFERENCIA_MIN = 20 * 1024 * 1024     # arquivos menores terminam antes de dar tempo de ver


# ------------------------------------------------------------------ jogos
# estão na categoria Jogos, mas são lojas, ou são só o intérprete que abre o jogo
NAO_E_JOGO = {"steam", "lutris", "heroic", "itch", "bottles", "big-remote-play", "gamescope", "gamemoderun", "mangohud", "protonup-qt",
              "flatpak", "snap", "env", "sh", "bash", "python", "python3", "java", "wine", "xdg-open", "gjs", "mono", "dosbox-staging"}
PASTA_DE_JOGO = re.compile(r"/steamapps/common/|SteamLaunch|net\.minecraft|/(Games|Jogos|GOG Games|Heroic)/.*\.exe$", re.I)


def jogos_instalados():
    """Programas da categoria Jogos do menu."""
    pastas = [Path.home() / ".local/share"] + [Path(p) for p in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":") if p]
    achados = set()
    for pasta in pastas:
        for arq in (pasta / "applications").glob("*.desktop"):
            try:
                texto = arq.read_text(errors="replace").split("\n[Desktop Action", 1)[0]
                if not re.search(r"^Categories=(?:.*;)?Game(?:;|$)", texto, re.M):
                    continue
                palavras = shlex.split(re.search(r"^Exec=(.+)$", texto, re.M)[1])
                while palavras and ("=" in palavras[0] or os.path.basename(palavras[0]) in ("env", "gamemoderun", "mangohud")):
                    palavras.pop(0)
                if palavras:
                    achados.add(os.path.basename(palavras[0]))
            except (OSError, TypeError, ValueError):
                continue
    return achados - NAO_E_JOGO


class _Cache:
    """Processos que já se mostraram irrelevantes não precisam ser relidos a cada segundo."""
    ate = {}


def processos(relevante):
    """(pid, nome, argumentos, sou_eu_o_dono, idade em segundos) dos processos relevantes."""
    meu, agora = os.getuid(), time.clock_gettime(time.CLOCK_BOOTTIME)
    tique = os.sysconf("SC_CLK_TCK")
    vivos = {}
    for pid in (n for n in os.listdir("/proc") if n.isdigit()):
        ate = _Cache.ate.get(pid, 0)
        if ate > agora:
            vivos[pid] = ate
            continue
        try:
            with open(f"/proc/{pid}/stat", "rb") as f:
                st = f.read().decode(errors="replace")
            nome = st[st.index("(") + 1:st.rindex(")")]
            campos = st[st.rindex(")") + 2:].split()
            idade = agora - int(campos[19]) / tique
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = f.read().decode(errors="replace").split("\0")[:-1]
            if not relevante(nome, args):
                if idade > 5:                     # novos podem ainda trocar de programa (exec)
                    vivos[pid] = agora + 60
                continue
            if campos[0] not in "ZT":             # nem zumbi nem pausado
                yield int(pid), nome, args, os.stat(f"/proc/{pid}").st_uid == meu, idade
        except (OSError, ValueError, IndexError):
            continue
    _Cache.ate = vivos


def progresso_arquivo(pid):
    """Percentual de leitura do maior arquivo aberto (a mesma ideia do comando 'progress')."""
    melhor = (TRANSFERENCIA_MIN, None)
    try:
        for fd in os.listdir(f"/proc/{pid}/fd"):
            try:
                caminho = f"/proc/{pid}/fd/{fd}"
                if not os.readlink(caminho).startswith("/"):
                    continue
                st = os.stat(caminho)
                if (st.st_mode & 0o170000) != 0o100000 or st.st_size < melhor[0]:
                    continue
                info = Path(f"/proc/{pid}/fdinfo/{fd}").read_text()
                pos = int(re.search(r"pos:\s*(\d+)", info)[1])
                modo = int(re.search(r"flags:\s*(\d+)", info)[1], 8) & 3
                if modo == os.O_RDONLY:           # só quem está sendo lido tem tamanho final conhecido
                    melhor = (st.st_size, min(100, pos * 100 // st.st_size))
            except (OSError, TypeError, ValueError):
                continue
    except OSError:
        pass
    return melhor[1]


class Processos:
    def __init__(self, ignorar=(), jogos=None):
        self.ignorar = set(ignorar)
        self.ver_jogos = jogos is not None
        self.jogos = {*(jogos or ())} - self.ignorar
        self.todos = INSTALADORES | COPIADORES | BAIXADORES | COMPILADORES | NAVEGADORES | BLOQUEIOS | self.jogos
        self.jogando = self.bloqueado = False
        self.navegadores = []       # pids

    def _e_jogo(self, nomes, args):
        return bool(nomes & self.jogos) or self.ver_jogos and any(PASTA_DE_JOGO.search(a) for a in args[:4])

    def _nomes(self, nome, args):
        # scripts (yay, pip, flatpak...) aparecem como 'python3 /usr/bin/pip install'
        n = {nome, os.path.basename(args[0]) if args else nome}
        if len(args) > 1 and any(INTERPRETES.match(x) for x in n):
            n.add(os.path.basename(args[1]))
        return n - self.ignorar

    def ler(self):
        """A tarefa em andamento. Atualiza também self.jogando, self.bloqueado e self.navegadores."""
        achados, jogando, bloqueado, navegadores = {}, False, False, []

        def relevante(nome, args):
            nomes = self._nomes(nome, args)
            if nomes & NAVEGADORES and any(a == "-contentproc" or a.startswith("--type=") for a in args[1:8]):
                return False                      # as abas são processos filhos
            return nomes & self.todos or self._e_jogo(nomes, args)
        for pid, nome, args, meu, idade in processos(relevante):
            nomes = self._nomes(nome, args)
            if nomes & NAVEGADORES:
                if meu:
                    navegadores.append(pid)
            elif nomes & BLOQUEIOS:
                bloqueado |= meu
            elif self._e_jogo(nomes, args):
                jogando |= meu and idade >= 2
            elif nomes & INSTALADORES:
                if nome == "pamac-daemon" or any(CONSULTA.match(a) for a in args[1:]):
                    continue                      # fica sempre aberto / só consulta
                if nomes & PRECISA_ACAO and not ACOES & set(args[1:5]):
                    continue
                if idade >= 1.5:
                    achados.setdefault("instalando", None)
            elif nomes & COPIADORES and meu:
                p = progresso_arquivo(pid)
                if p is not None:
                    achados["copiando"] = p
                elif idade >= 2 and nome != "tar":
                    achados.setdefault("copiando", None)
            elif nomes & BAIXADORES and idade >= 2:
                achados.setdefault("baixando", None)
            elif nomes & COMPILADORES and idade >= 1:
                achados.setdefault("trabalhando", None)
        if "instalando" not in achados and os.path.exists("/var/lib/pacman/db.lck"):
            try:   # trava esquecida por uma queda de energia não conta
                if time.time() - os.stat("/var/lib/pacman/db.lck").st_mtime < 3600:
                    achados["instalando"] = None
            except OSError:
                pass
        self.jogando, self.bloqueado, self.navegadores = jogando, bloqueado, navegadores
        for estado in ("instalando", "copiando", "baixando", "trabalhando"):
            if estado in achados:
                return estado, achados[estado]
        return None


# ------------------------------------------------------------------ downloads do navegador
class Vigia:
    """O inotify do Linux: avisa quando arquivos mudam de nome ou são apagados, mesmo os que duram menos de um segundo."""
    SAIU, ENTROU, APAGADO, MUITOS = 0x40, 0x80, 0x200, 0x4000

    def __init__(self):
        self.c = ctypes.CDLL(None, use_errno=True)
        self.fd = self.c.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify")

    def vigiar(self, pasta):
        return self.c.inotify_add_watch(self.fd, os.fsencode(pasta), self.SAIU | self.ENTROU | self.APAGADO)

    def esquecer(self, numero):
        self.c.inotify_rm_watch(self.fd, numero)

    def ler(self):
        """[(número da pasta, tipo, cookie, nome)]"""
        dados, eventos, i = b"", [], 0
        try:
            while len(dados) < 1 << 20:
                dados += os.read(self.fd, 65536)
        except BlockingIOError:
            pass
        while i + 16 <= len(dados):
            pasta, tipo, cookie, n = struct.unpack_from("=iIII", dados, i)
            eventos.append((pasta, tipo, cookie, os.fsdecode(dados[i + 16:i + 16 + n].split(b"\0", 1)[0])))
            i += 16 + n
        return eventos


class SemVigia:
    """No lugar do Vigia quando o Linux nega mais um inotify (o limite é de 128 por usuário): as pastas são varridas
    do mesmo jeito, e o fim é o parcial que some deixando o arquivo final (Downloads.ler)."""
    def vigiar(self, pasta):
        return -1

    def esquecer(self, numero):
        pass

    def ler(self):
        return []


class Downloads:
    """Arquivos parciais (.part, .crdownload...) que estão crescendo. Um download termina quando o parcial recebe o
    nome definitivo; se for cancelado ele é apagado, e se for pausado só para de crescer."""
    FINAIS = (".part", ".crdownload", ".download", ".opdownload", ".aria2", ".!qB")

    def __init__(self, pastas):
        self.fixas = [os.path.realpath(p) for p in pastas]
        self.tamanhos, self.ate, self.concluidos = {}, 0.0, 0
        self.extras, self.ver_extras = {}, 0.0       # pastas escolhidas em "Salvar como" -> até quando olhar
        try:
            self.vigia = Vigia()
        except OSError as e:
            print(f"Downloads sem aviso imediato do fim: {e}", flush=True)
            self.vigia = SemVigia()
        self.vigiadas, self.saiu = {}, {}
        self._vigia_pastas()

    def _vigia_pastas(self):
        querer = {*self.fixas, *self.extras}
        for pasta, n in list(self.vigiadas.items()):
            if pasta not in querer or not os.path.isdir(pasta):
                self.vigia.esquecer(n)
                del self.vigiadas[pasta]
        for pasta in querer - self.vigiadas.keys():
            n = self.vigia.vigiar(pasta)
            if n >= 0 or isinstance(self.vigia, SemVigia):     # sem vigia, a pasta ainda é varrida
                self.vigiadas[pasta] = n

    def _pastas_dos_navegadores(self, pids):
        """O navegador mantém o parcial aberto: assim achamos a pasta, seja ela qual for."""
        agora = time.monotonic()
        for pid in pids:
            try:
                for fd in os.listdir(f"/proc/{pid}/fd"):
                    try:
                        alvo = os.readlink(f"/proc/{pid}/fd/{fd}")
                    except OSError:
                        continue
                    if alvo.startswith("/") and alvo.endswith(self.FINAIS):
                        self.extras[os.path.dirname(alvo)] = agora + 60
            except OSError:
                continue
        self.extras = {p: t for p, t in self.extras.items() if t > agora}

    def ler(self, navegadores=()):
        """("baixando", None) enquanto algo cresce. self.concluidos conta os que terminaram desde a última leitura."""
        agora = time.monotonic()
        if agora >= self.ver_extras:
            self.ver_extras = agora + 2
            self._pastas_dos_navegadores(navegadores)
            self._vigia_pastas()
        self.concluidos, caminho = 0, {n: p for p, n in self.vigiadas.items()}
        # o que saiu e não chegou a outra pasta vigiada foi movido para longe: também terminou
        self.concluidos += sum(1 for t in self.saiu.values() if agora - t > 0.5)
        self.saiu = {c: t for c, t in self.saiu.items() if agora - t <= 0.5}
        for pasta, tipo, cookie, nome in self.vigia.ler():
            parcial = nome.endswith(self.FINAIS)
            if tipo & Vigia.SAIU and parcial:
                self.saiu[cookie] = agora
            elif tipo & Vigia.ENTROU and self.saiu.pop(cookie, None) and not parcial:
                self.concluidos += 1
            elif tipo & Vigia.APAGADO and nome.endswith(".aria2"):      # o aria2 só apaga o controle quando termina
                self.concluidos += os.path.exists(os.path.join(caminho.get(pasta, ""), nome[:-6]))
        novos = {}
        for pasta in self.vigiadas:
            try:
                for e in os.scandir(pasta):
                    if e.name.endswith(self.FINAIS) and e.is_file():
                        novos[e.path] = e.stat().st_size
            except OSError:
                continue
        if isinstance(self.vigia, SemVigia):  # sem os avisos do inotify: o parcial sumiu e o arquivo final ficou
            for c in self.tamanhos.keys() - novos.keys():
                fim = next(f for f in self.FINAIS if c.endswith(f))
                self.concluidos += os.path.exists(c[:-len(fim)])
        if any(t > self.tamanhos.get(c, t) for c, t in novos.items()):
            self.ate = agora + 5
        self.tamanhos = novos
        return ("baixando", None) if novos and agora < self.ate else None


# ------------------------------------------------------------------ títulos das janelas
PORCENTO = re.compile(r"(?<![\d.,])(\d{1,3})(?:[.,]\d+)?\s?%")
PALAVRAS = [
    ("instalando", re.compile(r"\b(instalando|atualizando|installing|updating|upgrading)\b", re.I)),
    ("baixando", re.compile(r"\b(baixando|downloading)\b", re.I)),
    ("copiando", re.compile(r"\b(copiando|movendo|extraindo|copying|moving|extracting)\b", re.I)),
    ("carregando", re.compile(r"\b(carregando|abrindo|loading)\b", re.I)),
    ("aguardando", re.compile(r"\b(aguarde|aguardando|please wait|waiting)\b", re.I)),
]


ERRO = re.compile(r"(?<!nenhum )(?<!sem )(?<!no )(?<!0 )\b(erros?|errors?|falhas?|falhou|fail(ed|ure)|não foi possível|não respond\w+|not responding|"
                  r"crash(ed)?|parou de funcionar|stopped working|exception|segmentation fault)\b", re.I)
MARCA_DE_TESTE = "[teste do upson188]"


def de_teste(texto):
    """Janela aberta pelos testes do projeto, que rodam na sua sessão: o serviço de verdade não acusa erro por ela.
    O serviço que os próprios testes sobem (com UPSON_VE_TESTES) vê."""
    return MARCA_DE_TESTE in texto and not os.environ.get("UPSON_VE_TESTES")


# o título destes é o da página ou do arquivo aberto: "Como corrigir o erro 404" não é um erro do computador
TITULO_LIVRE = re.compile(r"firefox|librewolf|chrom|brave|vivaldi|opera|edge|epiphany|falkon|code|codium|term|konsole|kitty|alacritty|foot|"
                          r"gedit|kate|geany|mousepad|xed|writer|soffice|libreoffice|evince|okular|mpv|vlc|telegram|discord|thunderbird", re.I)


def estado_do_texto(texto):
    for estado, padrao in PALAVRAS:
        if padrao.search(texto):
            return estado
    return None


def analisa_titulo(titulo):
    """'Copiando 45%' -> ('copiando', 45);  '45% - x' -> (None, 45);  'foto.png' -> None"""
    m = PORCENTO.search(titulo)
    if m and int(m[1]) <= 100:
        return estado_do_texto(titulo), int(m[1])
    return None


class _Janelas:
    """O que se tira da lista de janelas, venha ela do X11 ou do Wayland."""
    NOVA_POR = 15              # segundos em que uma janela ainda é nova
    ERROS = (OSError,)

    def __init__(self):
        self.abertas = None    # id -> {"desde", "erro", "nova"}
        self.nova = False      # abriu uma janela desde a última leitura
        self.erro = False      # abriu uma janela de erro desde a última leitura
        self.cheia = None      # programa da janela ativa em tela cheia
        self.valores = {}      # janela -> (primeiro percentual, último, instante da mudança)
        self.lista = {}        # id -> (título, programa)
        self.ativa = None

    def ler(self):
        agora, antes = time.monotonic(), self.abertas
        self.lista, normais = self._lista()
        self.nova = self.erro = False
        self.abertas = {}
        for i, (titulo, app) in self.lista.items():
            j = self.abertas[i] = (antes or {}).get(i) or {"desde": agora, "erro": antes is None, "nova": antes is not None}
            if antes is not None and i not in antes and i in normais:
                self.nova = True
            if not j["erro"] and agora - j["desde"] < 5 and ERRO.search(titulo) and not TITULO_LIVRE.search(app) and not de_teste(titulo):
                j["erro"] = self.erro = True
        valores, resultado = {}, None
        for i, (titulo, _) in self.lista.items():
            r = analisa_titulo(titulo)
            if not r:
                continue
            estado, pct = r
            ant = self.valores.get(i)
            valores[i] = v = (pct, pct, agora) if not ant else (ant[0], pct, agora) if ant[1] != pct else ant
            # 'Promoção 50%' nunca muda; um progresso de verdade, sim
            if (estado or v[0] != v[1]) and agora - v[2] < 60:
                resultado = resultado or (estado or "progresso", pct)
        self.valores = valores
        return resultado

    def novas(self):
        agora = time.monotonic()
        return [i for i, j in (self.abertas or {}).items() if j["nova"] and agora - j["desde"] < self.NOVA_POR]


class JanelasWayland(_Janelas):
    """wlmaker, labwc, sway... O Wayland não conta o pid de cada janela: elas são achadas pelo título."""

    def __init__(self):
        super().__init__()
        import wayland
        erro = OSError("nenhuma sessão Wayland aberta")
        for caminho in wayland.soquetes():
            try:
                self.w = wayland.Wayland(caminho)
                return
            except OSError as e:
                erro = e
        raise erro

    def _lista(self):
        self.w.atualiza()
        prontas = {i: j for i, j in self.w.janelas.items() if j["pronta"]}
        self.ativa = next((i for i, j in prontas.items() if 2 in j["estado"]), None)
        self.cheia = prontas[self.ativa]["app"] or "?" if self.ativa and 3 in prontas[self.ativa]["estado"] else None
        return {i: (j["titulo"], j["app"]) for i, j in prontas.items()}, set(prontas)

    def interessantes(self):
        """(novas, ativas) para BarrasDeProgresso.interessar(): cada uma é (pid, título, programa)."""
        return [(None, *self.lista[i]) for i in self.novas()], [(None, *self.lista[self.ativa])] if self.ativa in self.lista else []

    def segundos_parado(self):
        return self.w.segundos_parado()

    def fechar(self):
        self.w.fechar()


class JanelasX11(_Janelas):
    def __init__(self):
        super().__init__()
        from Xlib import X, display as xdisplay, error
        self.X, self.ErroX = X, error.XError
        self.d = xdisplay.Display()
        self.raiz = self.d.screen().root
        a = self.d.intern_atom
        self.a_lista, self.a_nome, self.a_utf8, self.a_tipo = (
            a("_NET_CLIENT_LIST"), a("_NET_WM_NAME"), a("UTF8_STRING"), a("_NET_WM_WINDOW_TYPE"))
        self.a_normal, self.a_dialogo = a("_NET_WM_WINDOW_TYPE_NORMAL"), a("_NET_WM_WINDOW_TYPE_DIALOG")
        self.a_pid, self.a_ativa = a("_NET_WM_PID"), a("_NET_ACTIVE_WINDOW")
        self.a_estado, self.a_cheia = a("_NET_WM_STATE"), a("_NET_WM_STATE_FULLSCREEN")
        self.tem_parado = self.d.has_extension("MIT-SCREEN-SAVER")
        self.fixos = {}        # id -> (programa, é janela normal, pid): não mudam

    def _prop(self, w, atomo):
        p = w.get_full_property(atomo, self.X.AnyPropertyType)
        return p.value if p else ()

    def _titulo(self, w):
        p = w.get_full_property(self.a_nome, self.a_utf8)
        if p:
            return p.value.decode(errors="replace") if isinstance(p.value, bytes) else str(p.value)
        n = w.get_wm_name() or ""
        try:                           # o python-xlib lê como latin-1 o que os programas escrevem em UTF-8
            return (n if isinstance(n, bytes) else n.encode("latin-1")).decode()
        except UnicodeError:
            return n if isinstance(n, str) else n.decode("latin-1")

    def _lista(self):
        lista = {}
        for i in self._prop(self.raiz, self.a_lista):
            w = self.d.create_resource_object("window", i)
            try:
                if i not in self.fixos:
                    tipo, pid = self._prop(w, self.a_tipo), self._prop(w, self.a_pid)
                    self.fixos[i] = (" ".join(w.get_wm_class() or ()), not len(tipo) or self.a_normal in tipo or self.a_dialogo in tipo,
                                     pid[0] if len(pid) else None)
                lista[i] = (self._titulo(w), self.fixos[i][0])
            except self.ErroX:         # a janela fechou no meio da leitura
                self.fixos.pop(i, None)
        self.fixos = {i: f for i, f in self.fixos.items() if i in lista}
        self.ativa = self.cheia = None
        try:
            a = self._prop(self.raiz, self.a_ativa)
            if len(a) and a[0] in lista:
                self.ativa = a[0]
                if self.a_cheia in self._prop(self.d.create_resource_object("window", self.ativa), self.a_estado):
                    self.cheia = lista[self.ativa][1] or "?"
        except self.ErroX:
            pass
        return lista, {i for i in lista if self.fixos[i][1]}

    def interessantes(self):
        def dados(i):
            return (self.fixos[i][2], *self.lista[i])
        return [dados(i) for i in self.novas()], [dados(self.ativa)] if self.ativa in self.lista else []

    def segundos_parado(self):
        if not self.tem_parado:
            return None
        from Xlib.ext import screensaver
        return screensaver.query_info(self.raiz).idle / 1000

    def fechar(self):
        self.d.close()


def Janelas():
    """As janelas da sessão aberta agora. No Wayland existe também um X11 (Xwayland), mas ele só conhece os programas antigos."""
    try:
        return JanelasWayland()
    except OSError as e:
        try:
            return JanelasX11()
        except Exception as x:
            raise OSError(f"{e}; {x}") from None


# ------------------------------------------------------------------ barras de progresso de verdade
_laco = []


def laco_glib():
    """O laço de eventos do GLib, um só para todos, em uma thread própria."""
    if not _laco:
        from gi.repository import GLib
        _laco.append(threading.Thread(target=GLib.MainLoop().run, daemon=True, name="glib"))
        _laco[0].start()


class BarrasDeProgresso:
    """Barras de progresso dentro das janelas (GTK, Qt...), pela acessibilidade (AT-SPI).

    Não varre a tela inteira (levaria segundos): programas GTK3/Qt avisam quando a barra anda;
    para os GTK4 olhamos só as janelas novas e a ativa, indicadas por interessar(). De passagem, lê as caixas de
    aviso novas, para achar as de erro.
    A libatspi não aceita várias threads: tudo aqui roda na thread do laço GLib."""
    EVENTO = "object:property-change:accessible-value"
    TEMPO_MAX = 0.4            # segundos por programa examinado

    def __init__(self, ignorar=()):
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi, GLib
        self.A, self.Erro = Atspi, GLib.Error
        self.ignorar = set(ignorar)
        self.trava = threading.Lock()
        self.pedidos = ([], [])    # janelas (novas, ativas) a examinar
        self.descanso = {}     # programa grande demais -> quando examinar de novo
        self.alertas = []      # caixas de aviso já lidas
        self.erros = self.concluidas = 0      # desde a última leitura
        self.vistas = {}       # barra -> dict(pct, inicio, mudou, subiu, estado)
        self.resultado = None
        Atspi.init()
        Atspi.set_timeout(300, 1000)      # programa travado não pode travar o display
        self.ouvinte = Atspi.EventListener.new(self._evento)
        self.ouvinte.register(self.EVENTO)
        GLib.timeout_add(700, self._acompanha)
        GLib.timeout_add(1000, self._examina)
        laco_glib()

    # ---- chamados por outras threads
    def interessar(self, novas, ativas=()):
        """Cada janela é (pid ou None, título, programa)."""
        with self.trava:
            self.pedidos = (list(novas), list(ativas))

    def acontecimentos(self):
        """(janelas de erro que apareceram, barras que chegaram a 100%) desde a última chamada."""
        with self.trava:
            r, self.erros, self.concluidas = (self.erros, self.concluidas), 0, 0
            return r

    def ler(self):
        with self.trava:
            return self.resultado

    # ---- daqui para baixo, só na thread do laço
    def _evento(self, evento):
        try:
            if evento.source and evento.source.get_role() == self.A.Role.PROGRESS_BAR:
                self._registra(evento.source)
        except self.Erro:
            pass

    @staticmethod
    def _e_daqui(app, janelas):
        """O programa é dono de alguma destas janelas?"""
        if not janelas:
            return False
        pid, nome, quadros = app.get_process_id(), (app.get_name() or "").lower(), None
        for p, titulo, classe in janelas:
            if p is not None:
                if p == pid:
                    return True
            elif classe and nome and classe.lower().rsplit(".", 1)[-1] == nome.rsplit(".", 1)[-1]:
                return True
            elif titulo:
                if quadros is None:
                    quadros = {q.get_name() for q in map(app.get_child_at_index, range(min(app.get_child_count(), 30))) if q}
                if titulo in quadros:
                    return True
        return False

    def _examina(self):
        with self.trava:
            (novas, ativas), self.pedidos = self.pedidos, ([], [])
        if novas or ativas:
            try:
                mesa, agora = self.A.get_desktop(0), time.monotonic()
                self.descanso = {a: t for a, t in self.descanso.items() if t > agora}
                for i in range(mesa.get_child_count()):
                    try:
                        app = mesa.get_child_at_index(i)
                        if not app:
                            continue
                        nova = self._e_daqui(app, novas)
                        if (nova or app not in self.descanso and self._e_daqui(app, ativas)) and not self._procura(app, nova):
                            self.descanso[app] = agora + 20       # um navegador cheio de abas não pode ocupar o processador
                    except self.Erro:
                        continue
            except self.Erro:
                pass
        return True

    def _procura(self, app, nova=False):
        """Procura barras, e caixas de aviso se a janela é nova. Devolve False se não deu tempo de ver tudo."""
        fila, fim = deque([app]), time.monotonic() + self.TEMPO_MAX
        while fila:
            if time.monotonic() > fim:
                return False
            no = fila.popleft()
            try:
                papel = no.get_role()
                if papel == self.A.Role.PROGRESS_BAR:
                    self._registra(no)
                    continue
                if papel != self.A.Role.APPLICATION and not no.get_state_set().contains(self.A.StateType.SHOWING):
                    continue
                if nova and papel in (self.A.Role.ALERT, self.A.Role.DIALOG) and no not in self.alertas:
                    self._le_aviso(no)
                for i in range(min(no.get_child_count(), 60)):   # listas enormes não escondem barras
                    filho = no.get_child_at_index(i)
                    if filho:
                        fila.append(filho)
            except self.Erro:
                continue
        return True

    def _le_aviso(self, caixa):
        self.alertas = self.alertas[-30:] + [caixa]
        textos, fila = [], deque([caixa])
        while fila and len(textos) < 40:
            no = fila.popleft()
            try:
                textos.append(no.get_name() or "")
                fila.extend(f for f in map(no.get_child_at_index, range(min(no.get_child_count(), 12))) if f)
            except self.Erro:
                continue
        junto = " | ".join(textos)
        if ERRO.search(junto) and not de_teste(junto):
            with self.trava:
                self.erros += 1

    def _percentual(self, barra):
        v = barra.get_value_iface()
        if not v:
            return 0
        lo, hi = v.get_minimum_value(), v.get_maximum_value()
        return max(0, min(100, int((v.get_current_value() - lo) * 100 / (hi - lo) + 0.5))) if hi > lo else 0

    def _textos(self, barra):
        """Título da janela e rótulos vizinhos, para saber se é instalação, cópia..."""
        nomes, no = [barra.get_name() or ""], barra.get_parent()
        if no:
            nomes += [f.get_name() or "" for f in map(no.get_child_at_index, range(min(no.get_child_count(), 8))) if f]
        for _ in range(20):
            if not no or no.get_role() == self.A.Role.APPLICATION:
                break
            nomes.append(no.get_name() or "")
            no = no.get_parent()
        return " | ".join(nomes)

    def _registra(self, barra):
        agora, pct = time.monotonic(), self._percentual(barra)
        b = self.vistas.get(barra)
        if not b:
            app = barra.get_application()
            if app and (app.get_name() or "") in self.ignorar:
                return
            b = self.vistas[barra] = {"pct": pct, "inicio": agora, "mudou": agora, "subiu": False, "estado": None,
                                       "passos": 0, "quedas": 0}
        elif pct != b["pct"]:
            # medidores (CPU, volume, bateria) sobem e descem; progresso só sobe, ou recomeça do zero
            subiu = pct > b["pct"]
            quedas = b["quedas"] + (not subiu and pct > max(5, b["pct"] // 3))
            b.update(pct=pct, mudou=agora, subiu=subiu, quedas=quedas, passos=b["passos"] + 1 if subiu else 0)
            if pct >= 100 and b["passos"] >= 3 and quedas < 2:
                with self.trava:
                    self.concluidas += 1
        else:
            return
        b["estado"] = estado_do_texto(self._textos(barra))
        self._publica()

    def _acompanha(self):
        for barra in list(self.vistas):
            try:
                barra.clear_cache_single() if hasattr(barra, "clear_cache_single") else barra.clear_cache()
                if not barra.get_state_set().contains(self.A.StateType.SHOWING):
                    del self.vistas[barra]
                else:
                    self._registra(barra)
            except self.Erro:              # a janela fechou
                self.vistas.pop(barra, None)
        self._publica()
        return True

    def _publica(self):
        agora, r, recente = time.monotonic(), None, -1.0
        for b in self.vistas.values():
            parado = agora - b["mudou"]
            if b["subiu"] and b["quedas"] < 2 and parado < (2 if b["pct"] >= 100 else 60):
                novo = (b["estado"] or "progresso", b["pct"])
            elif b["pct"] == 0 and b["estado"] and agora - b["inicio"] < 120:
                novo = (b["estado"], None)            # barra de vai-e-vem, sem percentual
            else:
                continue
            if b["mudou"] > recente:
                r, recente = novo, b["mudou"]
        with self.trava:
            self.resultado = r


# ------------------------------------------------------------------ temperatura do processador
class Temperatura:
    """Temperatura da CPU, em °C, pelos sensores do Linux. Não precisa do lm_sensors."""
    CHIPS = ("coretemp", "k10temp", "zenpower", "cpu_thermal")     # Intel, AMD, AMD, ARM
    ROTULOS = ("Package", "Tctl", "Tdie")                          # o processador inteiro, não um núcleo
    ZONAS = ("x86_pkg_temp", "cpu-thermal", "cpu_thermal", "acpitz")

    def __init__(self, alerta=80, hwmon="/sys/class/hwmon", thermal="/sys/class/thermal"):
        self.alerta, self.hwmon, self.thermal = alerta, Path(hwmon), Path(thermal)
        self.arquivo, self.valor = None, None
        self.quente, self.seguidas, self.procurar = False, 0, 0.0

    @staticmethod
    def _texto(arquivo):
        try:
            return arquivo.read_text().strip()
        except OSError:
            return ""

    def _procura(self):
        achados = []
        for chip in self.hwmon.glob("hwmon*"):
            nome = self._texto(chip / "name")
            if nome in self.CHIPS:
                for a in chip.glob("temp*_input"):
                    rotulo = self._texto(a.with_name(a.name.replace("_input", "_label")))
                    achados.append((self.CHIPS.index(nome), not rotulo.startswith(self.ROTULOS), a.name, a))
        if not achados:
            for zona in self.thermal.glob("thermal_zone*"):
                tipo = self._texto(zona / "type")
                if tipo in self.ZONAS:
                    achados.append((self.ZONAS.index(tipo), False, zona.name, zona / "temp"))
        return min(achados)[3] if achados else None

    def ler(self):
        """Graus inteiros (0 a 199) ou None. Atualiza também self.quente."""
        if self.arquivo is None and time.monotonic() >= self.procurar:
            self.procurar = time.monotonic() + 30
            self.arquivo = self._procura()
        if self.arquivo is None:
            return None
        try:
            c = int(self._texto(self.arquivo)) / 1000
        except ValueError:             # o sensor sumiu (suspensão, módulo recarregado): procura de novo
            self.arquivo = self.valor = None
            self.quente, self.seguidas = False, 0
            return None
        # só muda quando passa de verdade para outro grau: sem ficar pulando entre 41 e 42
        if self.valor is None or abs(c - self.valor) >= 0.8:
            self.valor = max(0, min(199, int(c + 0.5)))
        self.seguidas = self.seguidas + 1 if c >= self.alerta else 0
        self.quente = bool(self.alerta) and (self.seguidas >= 3 or self.quente and c > self.alerta - 5)
        return self.valor


# ------------------------------------------------------------------ processador
class Cpu:
    """Processador acima do limite por alguns segundos seguidos. Em 'uso', a porcentagem suavizada, para o display."""

    def __init__(self, limite=85, segundos=6):
        self.limite, self.segundos = limite, segundos
        self.ant, self.desde = self._ler(), None
        self.uso = None             # 0 a 100, média das últimas leituras (cada uma pula muito sozinha)

    @staticmethod
    def _ler():
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:9]]
        return sum(v), v[3] + v[4]

    def ler(self):
        t, o = self._ler()
        dt, do = t - self.ant[0], o - self.ant[1]
        if dt <= 0:
            return None
        self.ant = (t, o)
        agora = max(0.0, min(100.0, 100 * (dt - do) / dt))     # o contador de espera do disco pode voltar para trás
        self.uso = round(agora if self.uso is None else 0.6 * self.uso + 0.4 * agora)
        if agora < self.limite:
            self.desde = None
            return None
        self.desde = self.desde or time.monotonic()
        return ("trabalhando", None) if time.monotonic() - self.desde >= self.segundos else None


# ------------------------------------------------------------------ bateria do notebook
class Bateria:
    """A bateria do notebook (as de mouse e teclado sem fio ficam de fora). ler() devolve ("fraca" ou "critica", %) uma vez
    ao passar de cada limite, descarregando; ligar o carregador, ou ela subir de novo, prepara o próximo aviso."""
    FOLGA = 3                   # % acima do limite para avisar de novo: perto do limite a leitura oscila

    def __init__(self, fraca=15, critica=5, pasta="/sys/class/power_supply", a_cada=10):
        self.fraca, self.critica, self.pasta, self.a_cada = fraca, critica, Path(pasta), a_cada
        self.avisou, self.proxima = None, 0.0
        self.pct = None             # a última porcentagem lida (None: sem bateria)

    @staticmethod
    def _texto(arquivo):
        try:
            return arquivo.read_text().strip()
        except OSError:
            return ""

    def _ler(self):
        """(porcentagem média das baterias do sistema, descarregando?) ou None."""
        pcts, descarregando = [], False
        for b in sorted(self.pasta.glob("*")) if self.pasta.is_dir() else ():
            if self._texto(b / "type") != "Battery" or self._texto(b / "scope") == "Device":
                continue
            try:
                pcts.append(int(self._texto(b / "capacity")))
            except ValueError:
                continue
            descarregando |= self._texto(b / "status") == "Discharging"
        return (round(sum(pcts) / len(pcts)), descarregando) if pcts else None

    def ler(self):
        agora = time.monotonic()
        if agora < self.proxima:
            return None
        self.proxima = agora + self.a_cada
        lido = self._ler()
        self.pct = lido[0] if lido else None
        if not lido:
            return None
        pct, descarregando = lido
        if not descarregando or pct > self.fraca + self.FOLGA:
            self.avisou = None
        elif pct <= self.critica and self.avisou != "critica":
            self.avisou = "critica"
            return ("critica", pct)
        elif pct <= self.fraca and self.avisou is None:
            self.avisou = "fraca"
            return ("fraca", pct)
        return None
