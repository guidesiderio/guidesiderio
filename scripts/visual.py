"""Desenha os blocos do README como SVG, com as fontes embutidas.

O GitHub remove CSS e fontes do Markdown, então cada bloco vira uma imagem.
As fontes (Bricolage Grotesque e JetBrains Mono, licença OFL) ficam em fonts/
e entram em cada SVG reduzidas aos caracteres que ele usa.
"""

from __future__ import annotations

import base64
import io
from html import escape
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

RAIZ = Path(__file__).resolve().parent.parent
PASTA_FONTES = RAIZ / "fonts"

FONTES = {
    "display": ("Bricolage Grotesque", 800, "bricolage-grotesque-800-normal.woff2"),
    "titulo": ("Bricolage Grotesque", 700, "bricolage-grotesque-700-normal.woff2"),
    "texto": ("Bricolage Grotesque", 400, "bricolage-grotesque-400-normal.woff2"),
    "mono": ("JetBrains Mono", 400, "jetbrains-mono-400-normal.woff2"),
    "mono-forte": ("JetBrains Mono", 600, "jetbrains-mono-600-normal.woff2"),
}

COR = {
    "fundo": "#101214",
    "painel": "#15181B",
    "linha": "#262A2F",
    "ponto": "#2A2E33",
    "texto": "#ECE7DF",
    "suave": "#9A958E",
    "apagado": "#5F5B56",
    "ambar": "#FFB224",
    "ambar-fundo": "#E8890C",
}

CORES_LINGUAGEM = {
    "Python": "#3572A5", "HTML": "#E34C26", "CSS": "#8F6FD8", "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6", "Jupyter Notebook": "#DA5B0B", "Shell": "#89E051",
    "SQL": "#E38C00", "Java": "#B07219", "C": "#A8B9CC", "C++": "#F34B7D",
    "Go": "#00ADD8", "Rust": "#DEA584", "PowerShell": "#2E8FD8", "TeX": "#3D6117",
}

LARGURA = 840
MARGEM = 28                     # respiro interno dos painéis
INTERNA = LARGURA - 2 * MARGEM  # largura útil dentro do painel

_metricas: dict[str, tuple[dict, dict, int]] = {}


def _metrica(chave: str):
    if chave not in _metricas:
        fonte = TTFont(PASTA_FONTES / FONTES[chave][2])
        _metricas[chave] = (fonte.getBestCmap(), fonte["hmtx"].metrics, fonte["head"].unitsPerEm)
    return _metricas[chave]


def largura(texto: str, chave: str, tamanho: float, espaco: float = 0.0) -> float:
    cmap, hmtx, upm = _metrica(chave)
    total = 0
    for c in texto:
        glifo = cmap.get(ord(c))
        total += hmtx[glifo][0] if glifo else upm * 0.5
    return total / upm * tamanho + espaco * max(len(texto) - 1, 0)


def cortar(texto: str, chave: str, tamanho: float, maximo: float, espaco: float = 0.0) -> str:
    if largura(texto, chave, tamanho, espaco) <= maximo:
        return texto
    while texto and largura(texto + "...", chave, tamanho, espaco) > maximo:
        texto = texto[:-1]
    return texto.rstrip(" ,.;:") + "..."


def quebrar(texto: str, chave: str, tamanho: float, maximo: float, linhas_max: int) -> list[str]:
    palavras, linhas, atual = texto.split(), [], ""
    for i, palavra in enumerate(palavras):
        tentativa = f"{atual} {palavra}".strip()
        if largura(tentativa, chave, tamanho) <= maximo:
            atual = tentativa
            continue
        linhas.append(atual)
        atual = palavra
        if len(linhas) == linhas_max:
            resto = " ".join([linhas.pop()] + palavras[i:])
            linhas.append(cortar(resto, chave, tamanho, maximo))
            return linhas
    if atual:
        linhas.append(atual)
    return linhas


class Svg:
    """Acumula elementos e registra os caracteres de cada fonte usada."""

    def __init__(self, largura_svg: int, altura: int, titulo: str):
        self.largura, self.altura, self.titulo = largura_svg, altura, titulo
        self.partes: list[str] = []
        self.usados: dict[str, set[str]] = {}

    def texto(self, x, y, conteudo, chave, tamanho, cor, espaco=0.0, ancora="start", classe="", extra=""):
        self.usados.setdefault(chave, set()).update(conteudo)
        familia, peso, _ = FONTES[chave]
        atributos = [
            f'x="{x:.1f}"', f'y="{y:.1f}"', f'font-family="{familia}"', f'font-weight="{peso}"',
            f'font-size="{tamanho}"', f'fill="{cor}"',
        ]
        if espaco:
            atributos.append(f'letter-spacing="{espaco}"')
        if ancora != "start":
            atributos.append(f'text-anchor="{ancora}"')
        if classe:
            atributos.append(f'class="{classe}"')
        self.partes.append(f"<text {' '.join(atributos)}{extra}>{escape(conteudo)}</text>")

    def bruto(self, trecho: str):
        self.partes.append(trecho)

    def _fontes_css(self) -> str:
        regras = []
        for chave, caracteres in sorted(self.usados.items()):
            familia, peso, arquivo = FONTES[chave]
            fonte = TTFont(PASTA_FONTES / arquivo)
            opcoes = subset.Options()
            opcoes.flavor = "woff2"
            opcoes.layout_features = ["kern", "liga"]
            opcoes.name_IDs = []
            opcoes.notdef_outline = True
            sub = subset.Subsetter(opcoes)
            sub.populate(text="".join(sorted(caracteres | {" "})))
            sub.subset(fonte)
            fonte.flavor = "woff2"
            fonte.recalcTimestamp = False
            saida = io.BytesIO()
            fonte.save(saida)
            dados = base64.b64encode(saida.getvalue()).decode()
            regras.append(
                f"@font-face{{font-family:'{familia}';font-weight:{peso};"
                f"src:url(data:font/woff2;base64,{dados}) format('woff2');}}"
            )
        return "".join(regras)

    def salvar(self, caminho: Path, css_extra: str = ""):
        css = self._fontes_css() + css_extra + (
            "@media (prefers-reduced-motion: reduce){*{animation:none!important}}"
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.largura}" height="{self.altura}" '
            f'viewBox="0 0 {self.largura} {self.altura}" role="img" aria-label="{escape(self.titulo)}">'
            f"<title>{escape(self.titulo)}</title><style>{css}</style>"
            + "".join(self.partes) + "</svg>\n"
        )
        caminho.write_text(svg, encoding="utf-8", newline="\n")


# Peças repetidas -----------------------------------------------------------

def _grade_de_pontos(svg: Svg, ident: str, largura_svg: int, altura: int, raio=12):
    svg.bruto(
        f'<defs><pattern id="{ident}" width="18" height="18" patternUnits="userSpaceOnUse">'
        f'<circle cx="1.5" cy="1.5" r="1" fill="{COR["ponto"]}"/></pattern>'
        f'<clipPath id="{ident}-recorte"><rect width="{largura_svg}" height="{altura}" rx="{raio}"/></clipPath></defs>'
        f'<rect width="{largura_svg}" height="{altura}" rx="{raio}" fill="{COR["fundo"]}"/>'
        f'<rect width="{largura_svg}" height="{altura}" rx="{raio}" fill="url(#{ident})" opacity="0.9"/>'
    )


def _painel(svg: Svg, ident: str, altura: int):
    """Fundo grafite com grade de pontos e abre o grupo com a margem interna.

    Todo bloco tem fundo próprio para ficar legível no tema claro e no escuro.
    Fechar com svg.bruto("</g>").
    """
    _grade_de_pontos(svg, ident, LARGURA, altura, 14)
    svg.bruto(f'<g transform="translate({MARGEM} {MARGEM})">')


def _seta(x: float, y: float, tamanho: float, cor: str) -> str:
    """Seta diagonal (nordeste), desenhada porque as fontes não têm o glifo."""
    t = tamanho
    return (
        f'<path d="M{x:.1f} {y + t:.1f} L{x + t:.1f} {y:.1f} M{x + t * 0.3:.1f} {y:.1f} L{x + t:.1f} {y:.1f} '
        f'L{x + t:.1f} {y + t * 0.7:.1f}" stroke="{cor}" stroke-width="1.6" fill="none" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def _cabecalho_de_secao(svg: Svg, y: float, numero: str, titulo: str, largura_svg: int, x0: float = 0):
    rotulo = f"{numero} / {titulo.upper()}"
    svg.texto(x0, y, numero, "mono-forte", 12, COR["ambar"], 1.6)
    resto = f" / {titulo.upper()}"
    x_resto = x0 + largura(numero, "mono-forte", 12, 1.6) + 1.6
    svg.texto(x_resto, y, resto, "mono", 12, COR["suave"], 1.6)
    fim = x0 + largura(rotulo, "mono", 12, 1.6) + 16
    svg.bruto(f'<line x1="{fim:.1f}" y1="{y - 4:.1f}" x2="{largura_svg}" y2="{y - 4:.1f}" stroke="{COR["linha"]}"/>')


# Sem animação de entrada: se ela não rodar (app do GitHub, prévia de link, aba em
# segundo plano), o conteúdo ficaria invisível. Só o cabeçalho tem movimento, e
# nada nele some.
ANIMACAO = ""


# Blocos --------------------------------------------------------------------

def cabecalho(destino: Path, nome: str, bio: str, detalhes: list[str]):
    altura = 300
    svg = Svg(LARGURA, altura, f"{nome}. {bio}")
    _grade_de_pontos(svg, "g-cab", LARGURA, altura, 16)

    # O sol de Teresina: disco âmbar no canto, com anéis que pulsam devagar.
    svg.bruto(
        '<defs><radialGradient id="sol" cx="50%" cy="50%" r="50%">'
        f'<stop offset="0%" stop-color="{COR["ambar"]}"/><stop offset="55%" stop-color="{COR["ambar-fundo"]}"/>'
        f'<stop offset="100%" stop-color="{COR["ambar-fundo"]}" stop-opacity="0"/></radialGradient></defs>'
        '<g clip-path="url(#g-cab-recorte)">'
        f'<circle cx="760" cy="36" r="260" fill="none" stroke="{COR["ambar"]}" stroke-opacity=".10" class="anel a3"/>'
        f'<circle cx="760" cy="36" r="196" fill="none" stroke="{COR["ambar"]}" stroke-opacity=".16" class="anel a2"/>'
        f'<circle cx="760" cy="36" r="138" fill="none" stroke="{COR["ambar"]}" stroke-opacity=".26" stroke-dasharray="2 6" class="anel a1"/>'
        '<circle cx="760" cy="36" r="104" fill="url(#sol)" opacity=".55"/>'
        f'<circle cx="760" cy="36" r="72" fill="{COR["ambar"]}"/>'
        "</g>"
    )

    svg.bruto(f'<rect x="40" y="38" width="8" height="8" fill="{COR["ambar"]}"/>')
    svg.texto(58, 46, "README.md / PERFIL", "mono", 11.5, COR["suave"], 1.8)

    tamanho_nome = 62
    while largura(nome, "display", tamanho_nome) > 640 and tamanho_nome > 36:
        tamanho_nome -= 2
    svg.texto(38, 138, nome, "display", tamanho_nome, COR["texto"], -1.2, classe="sobe")

    y = 180
    for linha in quebrar(bio, "texto", 18, 600, 3):
        svg.texto(40, y, linha, "texto", 18, COR["suave"], classe="sobe", extra=' style="animation-delay:.12s"')
        y += 26

    x = 40
    for i, item in enumerate(d.upper() for d in detalhes):
        if i:
            svg.bruto(f'<circle cx="{x + 9:.1f}" cy="257" r="2" fill="{COR["apagado"]}"/>')
            x += 22
        svg.texto(x, 261, item, "mono", 11.5, COR["suave"], 1.4)
        x += largura(item, "mono", 11.5, 1.4)

    aviso = "ATUALIZA SOZINHO, TODO DIA"
    xa = LARGURA - 40 - largura(aviso, "mono", 11.5, 1.4)
    svg.bruto(f'<circle cx="{xa - 14:.1f}" cy="257" r="4" fill="{COR["ambar"]}" class="pulso"/>')
    svg.texto(xa, 261, aviso, "mono", 11.5, COR["apagado"], 1.4)

    svg.salvar(destino, ANIMACAO + (
        "@keyframes respira{0%,100%{opacity:1}50%{opacity:.25}}"
        ".pulso{animation:respira 2.4s ease-in-out infinite}"
        "@keyframes anel{0%,100%{transform:scale(1)}50%{transform:scale(1.04)}}"
        ".anel{transform-origin:760px 36px;animation:anel 6s ease-in-out infinite}"
        ".a2{animation-delay:.6s}.a3{animation-delay:1.2s}"
    ))


def botao(destino: Path, rotulo: str):
    texto = rotulo.upper()
    largura_texto = largura(texto, "mono-forte", 12.5, 1.6)
    largura_svg = int(largura_texto + 64)
    svg = Svg(largura_svg, 44, rotulo)
    svg.bruto(
        f'<rect x=".5" y=".5" width="{largura_svg - 1}" height="43" rx="8" fill="{COR["fundo"]}" '
        f'stroke="{COR["ambar"]}" stroke-opacity=".55"/>'
    )
    svg.texto(20, 26.5, texto, "mono-forte", 12.5, COR["ambar"], 1.6)
    svg.bruto(_seta(largura_svg - 32, 16.5, 10, COR["ambar"]))
    svg.salvar(destino)


def secao(destino: Path, numero: str, titulo: str):
    altura = 58
    svg = Svg(LARGURA, altura, titulo)
    _grade_de_pontos(svg, "g-sec", LARGURA, altura, 14)
    _cabecalho_de_secao(svg, 34, numero, titulo, LARGURA - MARGEM, MARGEM)
    svg.salvar(destino)


def projeto(destino: Path, indice: int, nome: str, descricao: str, linguagem: str, atualizado: str):
    larg, altura = 412, 214
    svg = Svg(larg, altura, f"{nome}: {descricao}")
    svg.bruto(
        f'<g class="sobe" style="animation-delay:{indice * 0.08:.2f}s">'
        f'<rect x=".5" y=".5" width="{larg - 1}" height="{altura - 1}" rx="12" fill="{COR["painel"]}" stroke="{COR["linha"]}"/>'
        f'<rect x="0" y="22" width="3" height="28" rx="1.5" fill="{COR["ambar"]}"/>'
    )
    if linguagem:
        cor = CORES_LINGUAGEM.get(linguagem, COR["suave"])
        svg.bruto(f'<circle cx="28" cy="36" r="4.5" fill="{cor}"/>')
        svg.texto(40, 40, linguagem.upper(), "mono", 11, COR["suave"], 1.4)
    svg.texto(larg - 24, 40, atualizado.upper(), "mono", 11, COR["apagado"], 1.4, ancora="end")
    svg.texto(24, 80, cortar(nome, "titulo", 23, larg - 48), "titulo", 23, COR["texto"], -0.3)
    y = 110
    for linha in quebrar(descricao or "Sem descrição.", "texto", 14.5, larg - 48, 3):
        svg.texto(24, y, linha, "texto", 14.5, COR["suave"])
        y += 21
    svg.texto(24, altura - 22, "VER REPOSITÓRIO", "mono-forte", 11, COR["ambar"], 1.6)
    xs = 24 + largura("VER REPOSITÓRIO", "mono-forte", 11, 1.6) + 10
    svg.bruto(_seta(xs, altura - 31, 8, COR["ambar"]))
    svg.bruto("</g>")
    svg.salvar(destino, ANIMACAO)


def tecnologias(destino: Path, numero: str, linguagens: list[str], ferramentas: list[str]):
    margem, altura_chip, folga = 0, 34, 10
    grupos = [("Linguagens", linguagens, True), ("Bibliotecas e ferramentas", ferramentas, False)]

    def posicionar(itens, x0, y0):
        posicoes, x, y = [], x0, y0
        for item in itens:
            w = largura(item, "mono", 13, 0.4) + 30
            if x + w > INTERNA and x > x0:
                x, y = x0, y + altura_chip + folga
            posicoes.append((item, x, y, w))
            x += w + folga
        return posicoes, y + altura_chip

    y = 70
    desenhos = []
    for rotulo, itens, cheio in grupos:
        if not itens:
            continue
        posicoes, fim = posicionar(itens, margem, y + 16)
        desenhos.append((rotulo, cheio, y, posicoes))
        y = fim + 30
    altura = int(y - 50 + 2 * MARGEM)  # -30 do último respiro, -20 do deslocamento abaixo

    svg = Svg(LARGURA, altura, "Tecnologias: " + ", ".join(linguagens + ferramentas))
    _painel(svg, "g-tec", altura)
    _cabecalho_de_secao(svg, 10, numero, "Tecnologias nos meus repositórios", INTERNA)
    svg.bruto('<g transform="translate(0 -20)">')
    contador = 0
    for rotulo, cheio, y_rotulo, posicoes in desenhos:
        svg.texto(0, y_rotulo, rotulo.upper(), "mono", 11, COR["apagado"], 1.6)
        for item, x, yc, w in posicoes:
            atraso = f' style="animation-delay:{contador * 0.03:.2f}s"'
            contador += 1
            if cheio:
                svg.bruto(f'<g class="sobe"{atraso}><rect x="{x:.1f}" y="{yc:.1f}" width="{w:.1f}" height="{altura_chip}" rx="17" fill="{COR["ambar"]}"/>')
                svg.texto(x + 15, yc + 21.5, item, "mono", 13, COR["fundo"], 0.4)
            else:
                svg.bruto(
                    f'<g class="sobe"{atraso}><rect x="{x + .5:.1f}" y="{yc + .5:.1f}" width="{w - 1:.1f}" height="{altura_chip - 1}" '
                    f'rx="16.5" fill="{COR["painel"]}" stroke="{COR["linha"]}"/>'
                )
                svg.texto(x + 15, yc + 21.5, item, "mono", 13, COR["texto"], 0.4)
            svg.bruto("</g>")
    svg.bruto("</g></g>")
    svg.salvar(destino, ANIMACAO)


def commits(destino: Path, numero: str, itens: list[dict]):
    linha_altura = 46
    altura = 2 * MARGEM + 66 + linha_altura * (len(itens) - 1)
    svg = Svg(LARGURA, altura, "Últimos commits: " + "; ".join(f"{c['repo']}: {c['mensagem']}" for c in itens))
    _painel(svg, "g-com", altura)
    _cabecalho_de_secao(svg, 10, numero, "Últimos commits públicos", INTERNA)
    x_linha = 122
    if itens:
        svg.bruto(
            f'<line x1="{x_linha}" y1="48" x2="{x_linha}" y2="{48 + linha_altura * (len(itens) - 1) + 16}" '
            f'stroke="{COR["linha"]}" stroke-width="2"/>'
        )
    for i, c in enumerate(itens):
        y = 56 + i * linha_altura
        atraso = f' style="animation-delay:{i * 0.07:.2f}s"'
        svg.bruto(f'<g class="sobe"{atraso}>')
        svg.texto(0, y + 4, c["data"], "mono", 12, COR["apagado"], 0.6)
        cor_ponto = COR["ambar"] if i == 0 else COR["fundo"]
        svg.bruto(
            f'<circle cx="{x_linha}" cy="{y}" r="5.5" fill="{cor_ponto}" stroke="{COR["ambar"]}" stroke-width="2"/>'
        )
        repo = c["repo"]
        svg.texto(x_linha + 22, y + 4.5, repo, "mono-forte", 12.5, COR["ambar"], 0.3)
        x_msg = x_linha + 22 + largura(repo, "mono-forte", 12.5, 0.3) + 14
        svg.texto(x_msg, y + 5, cortar(c["mensagem"], "texto", 15.5, INTERNA - x_msg), "texto", 15.5, COR["texto"])
        svg.bruto("</g>")
    svg.bruto("</g>")
    svg.salvar(destino, ANIMACAO)


def numeros(destino: Path, numero: str, valores: list[tuple[str, str]]):
    altura = 2 * MARGEM + 112
    svg = Svg(LARGURA, altura, "Números: " + ", ".join(f"{v} {r}" for v, r in valores))
    _painel(svg, "g-num", altura)
    _cabecalho_de_secao(svg, 10, numero, "Em números", INTERNA)
    coluna = INTERNA / max(len(valores), 1)
    for i, (valor, rotulo) in enumerate(valores):
        x = i * coluna + (18 if i else 0)
        if i:
            svg.bruto(f'<line x1="{i * coluna:.1f}" y1="44" x2="{i * coluna:.1f}" y2="112" stroke="{COR["linha"]}"/>')
        svg.texto(x, 88, valor, "display", 46, COR["ambar"] if i == 0 else COR["texto"], -1)
        rotulo = cortar(rotulo.upper(), "mono", 10.5, coluna - 20, 1.1)
        svg.texto(x + 2, 110, rotulo, "mono", 10.5, COR["suave"], 1.1)
    svg.bruto("</g>")
    svg.salvar(destino, ANIMACAO)
