import json
from datetime import datetime

from scripts.coletor import guarda

ARQUIVO = "ideias.jsonl"
PASTA_DA_TRANCA = "ideias"
CAMPOS = {"id", "criada_em", "assunto", "resumo", "fonte", "formato_sugerido", "privacidade", "estado"}
FORMATOS = ("post", "thread", "artigo")
PRIVACIDADES = ("publico", "perguntar")
SEGUINTES = {
    "nova": ("rascunho", "descartada"),
    "rascunho": ("nova", "usada", "descartada"),
    "usada": (),
    "descartada": (),
}


def _data_com_fuso(data):
    try:
        return datetime.fromisoformat(data).tzinfo is not None
    except ValueError:
        return False


def _erro(ideia):
    if not isinstance(ideia, dict) or set(ideia) != CAMPOS:
        return "campos"
    for campo in sorted(CAMPOS - {"fonte"}):
        if not isinstance(ideia[campo], str) or not ideia[campo].strip():
            return campo
    fonte = ideia["fonte"]
    certos = {
        "fonte": isinstance(fonte, list) and fonte and all(isinstance(item, str) and item for item in fonte),
        "criada_em": _data_com_fuso(ideia["criada_em"]),
        "formato_sugerido": ideia["formato_sugerido"] in FORMATOS,
        "privacidade": ideia["privacidade"] in PRIVACIDADES,
        "estado": ideia["estado"] in SEGUINTES,
    }
    return next((campo for campo, certo in certos.items() if not certo), "")


def ler(pasta):
    caminho = pasta / ARQUIVO
    guardadas = {}
    if not caminho.exists():
        return []
    for numero, linha in enumerate(caminho.read_bytes().splitlines(), 1):
        try:
            ideia = json.loads(linha.decode("utf-8"))
        except ValueError:
            ideia = None
        if _erro(ideia) or ideia["id"] in guardadas:
            raise ValueError(f"{ARQUIVO}, linha {numero}: ideia ilegível ou repetida; nada foi gravado")
        guardadas[ideia["id"]] = ideia
    return list(guardadas.values())


def _gravar(pasta, todas):
    guarda.trocar(pasta / ARQUIVO, "".join(json.dumps(ideia, ensure_ascii=False) + "\n" for ideia in todas))


def acrescentar(pasta, novas):
    for ideia in novas:
        erro = _erro(ideia) or ("" if ideia["estado"] == "nova" else "estado")
        if erro:
            raise ValueError(f"ideia com {erro} inválido")
    with guarda.tranca(pasta / PASTA_DA_TRANCA):
        guardadas = {ideia["id"]: ideia for ideia in ler(pasta)}
        entraram = {ideia["id"]: ideia for ideia in novas if ideia["id"] not in guardadas}
        if entraram:
            _gravar(pasta, (guardadas | entraram).values())
    return len(entraram)


def mudar_estado(pasta, numero, estado):
    with guarda.tranca(pasta / PASTA_DA_TRANCA):
        guardadas = {ideia["id"]: ideia for ideia in ler(pasta)}
        if numero not in guardadas:
            raise ValueError(f"não há ideia {numero}")
        antes = guardadas[numero]["estado"]
        if estado != antes and estado not in SEGUINTES[antes]:
            raise ValueError(f"a ideia {numero} está {antes} e não pode ir para {estado}")
        guardadas[numero]["estado"] = estado
        _gravar(pasta, guardadas.values())
    return guardadas[numero]
