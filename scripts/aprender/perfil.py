import difflib
import json
from datetime import date, timedelta

from scripts.aprender import regras
from scripts.coletor import guarda

SECAO = "## Regras aprendidas das revisões"
POR_SEMANA = 6
MAXIMO_NO_PERFIL = 25
SEMANA = timedelta(days=7)


def _proposta(pasta):
    arquivo = pasta / "proposta.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}


def _com_linhas(texto, linhas):
    antes, achou, depois = texto.partition(SECAO + "\n")
    if not achou:
        return f"{texto.rstrip()}\n\n{SECAO}\n\n" + "".join(f"{linha}\n" for linha in linhas)
    corpo, seguinte, resto = depois.partition("\n## ")
    atuais = corpo.strip("\n")
    novo = "\n".join([*([atuais] if atuais else []), *linhas])
    return f"{antes}{SECAO}\n\n{novo}\n" + (f"{seguinte}{resto}" if seguinte else "")


def diff(texto, linhas):
    mudado = _com_linhas(texto, linhas)
    partes = difflib.unified_diff(texto.splitlines(), mudado.splitlines(), "perfil.md", "perfil.md", n=1, lineterm="")
    return "\n".join(partes) + "\n"


def _no_perfil(texto):
    corpo = texto.partition(SECAO + "\n")[2].partition("\n## ")[0]
    return sum(linha.startswith("- ") for linha in corpo.splitlines())


def candidatas(guardadas, texto):
    livres = [
        r for r in guardadas
        if r["classe"] == "voz" and regras.estado(r) == "proposta" and not r.get("perfil") and r["texto"] not in texto
        and all(p["origem"] != "wispr" for p in r["provas"])
    ]
    livres.sort(key=lambda r: (len(r["grupos"]), r["vezes"]), reverse=True)
    return livres[: max(0, min(POR_SEMANA, MAXIMO_NO_PERFIL - _no_perfil(texto)))]


def propor(pasta, caminho, guardadas, hoje):
    anterior = _proposta(pasta)
    if anterior.get("estado") == "pendente":
        return "" if anterior.get("enviada") else (pasta / "proposta-perfil.diff").read_text(encoding="utf-8")
    cedo = anterior and hoje - date.fromisoformat(anterior["data"]) < SEMANA
    if cedo or not caminho.exists():
        return ""
    texto = caminho.read_text(encoding="utf-8")
    novas = candidatas(guardadas, texto)
    if not novas:
        return ""
    linhas = [f"- {regra['texto']}" for regra in novas]
    nova = {"data": str(hoje), "estado": "pendente", "ids": [r["id"] for r in novas], "linhas": linhas}
    guarda.trocar(pasta / "proposta.json", json.dumps(nova, ensure_ascii=False, indent=1))
    mudanca = diff(texto, linhas)
    guarda.trocar(pasta / "proposta-perfil.diff", mudanca)
    return mudanca


def acrescentar(caminho, regra):
    texto = caminho.read_text(encoding="utf-8")
    if f"- {regra}" in texto.split("\n"):
        return
    if _no_perfil(texto) >= MAXIMO_NO_PERFIL:
        raise ValueError(f"O perfil já tem {MAXIMO_NO_PERFIL} regras aprendidas.")
    guarda.trocar(caminho, _com_linhas(texto, [f"- {regra}"]))


def enviada(pasta):
    guarda.trocar(pasta / "proposta.json", json.dumps(_proposta(pasta) | {"enviada": True}, ensure_ascii=False, indent=1))


def decidir(pasta, caminho, aceitar):
    proposta = _proposta(pasta)
    if proposta.get("estado") != "pendente":
        return "não há proposta pendente"
    if aceitar:
        guarda.trocar(caminho, _com_linhas(caminho.read_text(encoding="utf-8"), proposta["linhas"]))
    marca = "aceita" if aceitar else "recusada"
    guardadas = regras.ler(pasta / "regras.jsonl")
    for regra in guardadas:
        if regra["id"] in proposta["ids"]:
            regra["perfil"] = marca
    regras.gravar(pasta / "regras.jsonl", guardadas)
    guarda.trocar(pasta / "proposta.json", json.dumps(proposta | {"estado": marca}, ensure_ascii=False, indent=1))
    return f"{len(proposta['linhas'])} regras: {marca}"
