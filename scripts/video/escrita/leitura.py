import json
import re
from html.parser import HTMLParser
from typing import NamedTuple

from scripts.video import roteiro_cenas

EXCECAO = re.compile(r"<!--\s*escrita-ok\s+(?P<regra>[\w-]+)\s*(?::\s*(?P<motivo>.*?))?\s*-->")
EXCECAO_DO_PONTO = re.compile(r"^(?P<regra>[\w-]+)\s*(?::\s*(?P<motivo>.*?))?\s*$")
COMENTARIO = re.compile(r"<!--.*?-->", re.S)
FIM_DE_FRASE = re.compile(r"[.!?…]+[\"'”’)]*(?=\s+[\"'“‘(¿]?[A-ZÀ-Þ0-9])")
SINAL_DE_LISTA = re.compile(r"^\s*(?:>\s*)*(?:[-*+]\s+|\d+[.)]\s+|#{1,6}\s+)?(?:\[[ xX]\]\s+)?")
CABECALHO = re.compile(r"\A---\n(?:[\w-]+:.*\n|[ \t]+.*\n)+---\n")
CERCA = re.compile(r"^\s*(?:```|~~~)")
COMECA_BLOCO = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|#{1,6}\s|>|\|)")
DESCARTAVEL = re.compile(r"^\s*(?:\||\[[^\]]+\]:\s|!\[[^\]]*\]\([^)]*\)\s*$|-{3,}\s*$)")
IMAGEM = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
ETIQUETA = re.compile(r"</?[a-zA-Z][^>]*>")
DO_BLOCO = frozenset("p div li ul ol h1 h2 h3 h4 h5 h6 section article header footer main nav br td th tr button blockquote figcaption label summary dt dd a".split())
CORRIDO = frozenset({"p", "li", "dd", "td", "blockquote"})
SECAO = re.compile(r"^(?:\*\*(?P<nome>[^*]+)\*\*\s*$|#{1,6}\s)")
FALADAS = frozenset({"Fala", "Ponte"})
PEDIDO = frozenset({"Pedido ao agente"})
TITULO = re.compile(r"^#{1,6}\s+(.+?)\s*$")
TRADUCAO = re.compile(r"^\s+\*[^*].*\*\s*$")
SEM_TEXTO = frozenset({"title", "script", "style", "svg", "code", "pre", "template"})


class Frase(NamedTuple):
    onde: str
    texto: str
    excecoes: tuple = ()
    cena: str = ""


class Excecao(NamedTuple):
    onde: str
    regra: str
    motivo: str
    solta: bool = False


def _excecao(onde, achado):
    return Excecao(onde, achado["regra"], (achado["motivo"] or "").strip())


def _limpo(texto):
    return " ".join(texto.split())


def _pedacos(texto):
    inicio = 0
    for fim in FIM_DE_FRASE.finditer(texto):
        yield inicio, fim.end()
        inicio = fim.end()
    yield inicio, len(texto)


def separar(texto):
    return [texto[inicio:fim].strip() for inicio, fim in _pedacos(texto) if texto[inicio:fim].strip()]


def _frases_do_bloco(linha, texto, excecoes):
    for inicio, fim in _pedacos(texto):
        bruto = texto[inicio:fim]
        limpo = _limpo(bruto)
        if not re.search(r"\w", limpo):
            continue
        primeira = linha + texto[:inicio + len(bruto) - len(bruto.lstrip())].count("\n")
        ultima = primeira + bruto.strip().count("\n")
        suas = tuple(e for n in range(primeira, ultima + 1) for e in excecoes.get(n, ()))
        yield Frase(f"linha {primeira}", limpo, suas)


def excecoes_por_linha(texto):
    por_linha = {}
    for n, linha in enumerate(texto.split("\n"), 1):
        for achado in EXCECAO.finditer(linha):
            por_linha.setdefault(n, []).append(_excecao(f"linha {n}", achado))
    return por_linha


def sem_marcacao(linha):
    linha = LINK.sub(r"\1", IMAGEM.sub("", SINAL_DE_LISTA.sub("", linha, count=1)))
    return ETIQUETA.sub("", re.sub(r"\*\*|__|`", "", linha))


def _sem_cabecalho(texto):
    return CABECALHO.sub(lambda c: "\n" * c.group().count("\n"), texto, count=1)


def _sem_comentarios(texto):
    return COMENTARIO.sub(lambda c: "\n" * c.group().count("\n"), texto)


def blocos_do_markdown(texto, junta_linhas):
    atual, comeco, cerca = [], 0, False
    for n, linha in enumerate(_sem_comentarios(_sem_cabecalho(texto)).split("\n"), 1):
        abre = bool(CERCA.match(linha))
        fora = cerca or abre or not linha.strip() or DESCARTAVEL.match(linha)
        cerca = cerca != abre
        if atual and (fora or not junta_linhas or COMECA_BLOCO.match(linha)):
            yield comeco, "\n".join(atual)
            atual = []
        if fora:
            continue
        comeco = comeco if atual else n
        atual.append(sem_marcacao(linha))
    if atual:
        yield comeco, "\n".join(atual)


class _Pagina(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocos, self.atual, self.comeco, self.mudo, self.corrido = [], "", 0, 0, 0

    def fechar(self):
        if self.atual.strip():
            self.blocos.append((self.comeco, self.atual))
        self.atual = ""

    def separa(self, tag):
        return tag in DO_BLOCO and not (tag == "a" and self.corrido)

    def handle_starttag(self, tag, attrs):
        self.mudo += tag in SEM_TEXTO
        self.corrido += tag in CORRIDO
        if self.separa(tag):
            self.fechar()

    def handle_endtag(self, tag):
        self.mudo -= tag in SEM_TEXTO and self.mudo > 0
        self.corrido -= tag in CORRIDO and self.corrido > 0
        if self.separa(tag):
            self.fechar()

    def handle_data(self, data):
        if self.mudo:
            return
        if not self.atual:
            self.comeco = self.getpos()[0]
        faltam = self.getpos()[0] - self.comeco - self.atual.count("\n")
        self.atual += re.sub(r"\s", lambda branco: "\n" * faltam + branco.group(), data, count=1) if faltam > 0 else data


def blocos_da_pagina(texto):
    pagina = _Pagina()
    pagina.feed(texto)
    pagina.close()
    pagina.fechar()
    return pagina.blocos


def _so_as_secoes(texto, nomes):
    linhas, dentro = [], False
    for linha in texto.split("\n"):
        nua = EXCECAO.sub("", linha)
        secao = SECAO.match(nua)
        if secao:
            dentro = secao["nome"] in nomes
        linhas.append(linha if dentro and not secao and not TRADUCAO.match(nua) else "")
    return "\n".join(linhas)


def _sem_o_pedido(texto):
    linhas, dentro, tem_pedido = [], False, False
    for linha in texto.split("\n"):
        secao = SECAO.match(EXCECAO.sub("", linha))
        if secao:
            dentro = secao["nome"] in PEDIDO
            tem_pedido = tem_pedido or dentro
        linhas.append("" if dentro or secao else linha)
    return "\n".join(linhas) if tem_pedido else texto


def so_a_fala(texto):
    fala = _so_as_secoes(texto, FALADAS)
    return fala if fala.strip("\n") else _sem_o_pedido(texto)


def dos_pedidos(texto):
    pedido = _so_as_secoes(texto, PEDIDO)
    excecoes = excecoes_por_linha(_sem_cercas(pedido))
    frases = [f for linha, bloco in blocos_do_markdown(pedido, True) for f in _frases_do_bloco(linha, bloco, excecoes)]
    return _com_as_soltas(frases, excecoes)


def _cena_da_linha(texto):
    cenas, atual = [""], ""
    for linha in _sem_cercas(texto).split("\n"):
        titulo = TITULO.match(linha)
        atual = titulo[1] if titulo else atual
        cenas.append(atual)
    return cenas


def _sem_cercas(texto):
    linhas, cerca = [], False
    for linha in texto.split("\n"):
        abre = bool(CERCA.match(linha))
        linhas.append("" if cerca or abre else linha)
        cerca = cerca != abre
    return "\n".join(linhas)


def _com_as_soltas(frases, excecoes):
    usadas = {e for f in frases for e in f.excecoes}
    soltas = tuple(e._replace(solta=True) for lista in excecoes.values() for e in lista if e not in usadas)
    return [frases[0]._replace(excecoes=frases[0].excecoes + soltas), *frases[1:]] if frases and soltas else frases


def do_texto(texto, formato="md", tipo="pagina"):
    excecoes = excecoes_por_linha(texto if formato == "html" else _sem_cercas(texto))
    cenas = _cena_da_linha(texto) if tipo == "roteiro" and formato == "md" else None
    if cenas:
        do_pedido = excecoes_por_linha(_so_as_secoes(texto, PEDIDO))
        excecoes = {n: lista for n, lista in excecoes.items() if n not in do_pedido}
        texto = so_a_fala(texto)
    blocos = blocos_da_pagina(texto) if formato == "html" else blocos_do_markdown(texto, tipo != "post")
    frases = [f for linha, bloco in blocos for f in _frases_do_bloco(linha, bloco, excecoes)]
    return _com_as_soltas([f._replace(cena=cenas[int(f.onde.split()[1])]) for f in frases] if cenas else frases, excecoes)


def _pontos_crus(dados):
    if roteiro_cenas.e_kit(dados):
        return {p["id"]: p for p in dados["pontos"]}
    if roteiro_cenas.e_roteiro(dados):
        return {f"c{c}-p{n}": p for c, cena in dados["cenas"].items() for n, p in enumerate(cena["falas"], 1)}
    return {f"c{cena['cena']}-p{n}": p for cena in dados for n, p in enumerate(cena["pontos"], 1)}


def _declaradas(ponto):
    campo = ponto.get("escrita_ok", [])
    return campo if isinstance(campo, list) else [campo]


def _do_ponto(onde, declarada):
    achado = EXCECAO_DO_PONTO.match(declarada) if isinstance(declarada, str) else None
    return _excecao(onde, achado) if achado else Excecao(onde, json.dumps(declarada, ensure_ascii=False), "")


def do_roteiro(dados):
    crus = _pontos_crus(dados)
    frases = []
    for cena in roteiro_cenas.das_cenas(dados):
        for ponto in cena.pontos:
            suas = tuple(_do_ponto(ponto.onde, d) for d in _declaradas(crus.get(ponto.onde, {})))
            frases += [Frase(ponto.onde, _limpo(texto), suas, cena.nome) for texto in ponto.frases]
    return frases


def ler_pedidos(caminho, tipo):
    if tipo != "roteiro" or not str(caminho).endswith((".md", ".txt")):
        return []
    with open(caminho, encoding="utf-8") as arquivo:
        return dos_pedidos(arquivo.read())


def ler(caminho, tipo):
    with open(caminho, encoding="utf-8") as arquivo:
        texto = arquivo.read()
    if str(caminho).endswith(".json"):
        try:
            return do_roteiro(json.loads(texto))
        except (KeyError, TypeError, AttributeError) as erro:
            raise ValueError("este .json não é roteiro, mapa de fala nem kit de gravação") from erro
    return do_texto(texto, "html" if str(caminho).endswith((".html", ".htm")) else "md", tipo)
