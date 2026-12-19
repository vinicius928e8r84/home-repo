import json
import re

from scripts.video.voz_texto import Achado

REGRA = "abrir-no-pc-completo"
SEM_GRAVAR = 0
TIPOS = (
    ("vscode", re.compile(r"vs ?code", re.I)),
    ("pr", re.compile(r"\bPR\b|pull request|github", re.I)),
    ("mapa", re.compile(r"mapa|map\b|quadro|frame|tldraw", re.I)),
)
APPS = {"vscode": re.compile(r"vs ?code", re.I), "pr": re.compile(r"chrome|navegador|browser", re.I), "mapa": re.compile(r"chrome|navegador|browser", re.I)}
ENDERECO = {"pr": re.compile(r"github\.com", re.I), "mapa": re.compile(r"tldraw", re.I)}


def tipo_da_tela(texto):
    return next((tipo for tipo, padrao in TIPOS if padrao.search(texto or "")), None)


def telas_do_bloco(mapa, cenas):
    achadas = {}
    for cena in mapa:
        if cena.get("cena") in cenas:
            for numero, ponto in enumerate(cena.get("pontos", []), 1):
                tela = ponto.get("tela") or cena.get("tela")
                achadas.setdefault(tela, f"c{cena['cena']}-p{numero}")
    return achadas


def tem_estado(janela, aba=None):
    alvo = aba if aba is not None else janela
    return bool(str(alvo.get("estado", "")).strip())


def janela_do_tipo(janelas, tipo):
    for janela in janelas:
        if not APPS[tipo].search(str(janela.get("app", ""))):
            continue
        if tipo == "vscode":
            if janela.get("pasta") and tem_estado(janela):
                return janela
            continue
        for aba in janela.get("abas", []):
            local = f"{aba.get('url', '')} {aba.get('arquivo', '')}"
            if ENDERECO[tipo].search(local) and tem_estado(janela, aba):
                return janela
    return None


def do_bloco(letra, bloco, mapa):
    janelas = bloco.get("janelas", [])
    achados = []
    for tela, onde in telas_do_bloco(mapa, set(bloco.get("cenas", []))).items():
        tipo = tipo_da_tela(tela)
        if tipo is None:
            achados.append(Achado(onde, REGRA, f"bloco {letra}: a tela '{tela}' não é de nenhum app que o abrir-no-pc conhece (VS Code, navegador no PR, mapa)"))
        elif janela_do_tipo(janelas, tipo) is None:
            achados.append(Achado(onde, REGRA, f"bloco {letra}: a tela '{tela}' não tem janela com app, URL ou arquivo e estado no abrir-no-pc"))
    return achados


def conferir(abrir, mapa):
    blocos = abrir.get("blocos", {})
    letras = sorted({c["bloco"] for c in mapa if c.get("cena") != SEM_GRAVAR and c.get("bloco")})
    achados = []
    for letra in letras:
        cenas = {c["cena"] for c in mapa if c.get("bloco") == letra and c.get("cena") != SEM_GRAVAR}
        if letra not in blocos:
            achados.append(Achado(f"bloco {letra}", REGRA, f"o abrir-no-pc não tem o bloco {letra} (cenas {sorted(cenas)})"))
            continue
        faltam = cenas - set(blocos[letra].get("cenas", []))
        if faltam:
            achados.append(Achado(f"bloco {letra}", REGRA, f"o bloco {letra} do abrir-no-pc não lista as cenas {sorted(faltam)}"))
        achados += do_bloco(letra, {**blocos[letra], "cenas": cenas}, mapa)
    return achados


def ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)
