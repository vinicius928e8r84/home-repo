import hashlib
import json
import re
import unicodedata
from pathlib import Path

SECOES = {"Fala": "fala", "Ponte": "ponte", "Tela": "tela", "Fazer": "fazer", "Pedido ao agente": "pedido"}
FALADAS = ("fala", "ponte")
PALAVRAS_POR_MINUTO = 157.5
TITULO = re.compile(r"^(?P<en>.*?)(?: \((?P<pt>[^()]*)\))?(?: · (?P<minutos>[\d.,]+) min)?$")
SECAO = re.compile(r"^\*\*([^*]+)\*\*$")
TRADUCAO = re.compile(r"^\s+\*(.+)\*$")
CODIGO = re.compile(r"(`[^`]*`)")
BRANCO = re.compile(r"\[[^\[\]]+\]")


class ErroDeRoteiro(ValueError):
    pass


def limpo(texto):
    return re.sub(r"\s+", " ", re.sub(r"\*\*|`", "", texto or "")).strip()


def apelido(texto):
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower().replace("'", "")).strip("-") or "cena"


def resumo_sha(valor):
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


class Leitor:
    def __init__(self):
        self.titulo = ""
        self.blocos = []
        self.cenas = []
        self.parte = None

    def cena(self):
        return self.cenas[-1] if self.cenas else None

    def por_bloco(self, texto):
        achou = TITULO.match(texto).groupdict()
        self.blocos.append({"en": achou["en"], "pt": achou["pt"], "minutos": achou["minutos"], "cenas": []})
        self.parte = None

    def por_cena(self, texto):
        if not self.blocos:
            raise ErroDeRoteiro(f"a cena {texto!r} veio antes do primeiro bloco (##)")
        achou = TITULO.match(texto).groupdict()
        base, ids = apelido(achou["en"]), {c["id"] for c in self.cenas}
        nome, n = base, 2
        while nome in ids:
            nome, n = f"{base}-{n}", n + 1
        self.cenas.append({"id": nome, "en": achou["en"], "pt": achou["pt"], "origem": None, "partes": []})
        self.blocos[-1]["cenas"].append(nome)
        self.parte = None

    def por_secao(self, nome):
        if nome not in SECOES:
            raise ErroDeRoteiro(f"não conheço a seção **{nome}**; as que existem: {', '.join(SECOES)}")
        self.parte = {"tipo": SECOES[nome], "itens": []}
        self.cena()["partes"].append(self.parte)

    def item(self, lingua, texto):
        self.parte["itens"].append({"en": None, "pt": None, lingua: texto})

    def traduzir(self, texto):
        itens = self.parte["itens"]
        if not itens or itens[-1]["pt"] is not None:
            raise ErroDeRoteiro("há uma tradução sem a frase em inglês em cima")
        itens[-1]["pt"] = texto

    def de_fala(self, linha):
        traducao = TRADUCAO.match(linha)
        if traducao:
            self.traduzir(traducao.group(1))
        elif linha.startswith("- "):
            self.item("en", linha[2:].strip())
        else:
            raise ErroDeRoteiro("numa fala cabe só '- frase em inglês' e, embaixo, '  *a tradução*'")

    def de_cena(self, linha):
        secao = SECAO.match(linha.strip())
        if secao:
            self.por_secao(secao.group(1))
        elif self.parte is None:
            if not linha.startswith("*Veio de:"):
                raise ErroDeRoteiro("há texto antes da primeira seção da cena")
            self.cena()["origem"] = linha.strip().strip("*").removeprefix("Veio de:").strip()
        elif self.parte["tipo"] in FALADAS:
            self.de_fala(linha)
        elif self.parte["tipo"] == "pedido":
            self.item("en", linha.removeprefix(">").strip())
        else:
            self.item("pt", linha.strip())

    def linha(self, linha):
        if linha.startswith("### "):
            self.por_cena(linha[4:].strip())
        elif linha.startswith("## "):
            self.por_bloco(linha[3:].strip())
        elif linha.startswith("# "):
            self.titulo = linha[2:].strip()
        elif linha.strip() and self.cenas:
            self.de_cena(linha)


def frases(cena, tipos=FALADAS):
    return [item for parte in cena["partes"] if parte["tipo"] in tipos for item in parte["itens"]]


def segundos(cena):
    palavras = sum(len(limpo(item["en"]).split()) for item in frases(cena))
    return round(palavras * 60 / PALAVRAS_POR_MINUTO)


def fechar(cena):
    if not frases(cena):
        raise ErroDeRoteiro(f"a cena {cena['en']!r} não tem fala")
    numero = 0
    for parte in cena["partes"]:
        for item in parte["itens"]:
            numero += 1
            item["id"] = f"{cena['id']}/{numero}"
    cena["segundos"] = segundos(cena)
    cena["sha"] = resumo_sha([[p["tipo"], [[i["en"], i["pt"]] for i in p["itens"]]] for p in cena["partes"]])


def brancos(cena):
    achados = []
    for item in (i for parte in cena["partes"] for i in parte["itens"]):
        for pedaco in CODIGO.split(item["en"] or item["pt"] or ""):
            miolo = pedaco.strip("`")
            if not pedaco.startswith("`") or BRANCO.fullmatch(miolo):
                achados += BRANCO.findall(miolo)
    return achados


def ler_texto(texto, nome="roteiro"):
    leitor = Leitor()
    for numero, linha in enumerate(texto.splitlines(), 1):
        try:
            leitor.linha(linha.rstrip())
        except ErroDeRoteiro as erro:
            raise ErroDeRoteiro(f"{nome}, linha {numero}: {erro}") from erro
    if not leitor.cenas:
        raise ErroDeRoteiro(f"{nome} não tem nenhuma cena (### Título em inglês (título em português))")
    for cena in leitor.cenas:
        fechar(cena)
    return {"titulo": leitor.titulo, "blocos": leitor.blocos, "cenas": leitor.cenas}


def ler(caminho):
    try:
        texto = Path(caminho).read_text(encoding="utf-8")
    except OSError as erro:
        raise ErroDeRoteiro(f"não li o roteiro {caminho}: {erro.strerror}") from erro
    return ler_texto(texto, Path(caminho).name)
