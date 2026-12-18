from __future__ import annotations

import re

OUVIDO = re.compile(r"Heard as (.+?) (\d+) of (\d+) times(?: on Dec (\d+))?")
PESO = {"trocada": 3, "fraca": 1}
LETRAS_MINIMAS = 3
DIA = re.compile(r"\d{4}-(\d{2})-(\d{2})")
MESES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def forma(texto: str) -> str:
    return re.sub(r"[^a-z']", "", texto.lower().replace("’", "'"))


def _frases(cena: dict) -> list[dict]:
    return [f for p in cena["pontos"] for f in p["frases"]]


def _dia(quando: str) -> str:
    achado = DIA.match(quando)
    return f"{MESES[int(achado.group(1)) - 1]} {int(achado.group(2))}" if achado else ""


def _somar(item: dict, palavra: dict, quando: str) -> None:
    item["vezes"] += 1
    dia = _dia(quando)
    if dia and dia not in item["dias"]:
        item["dias"].append(dia)
    if palavra["estado"] in PESO:
        item[palavra["estado"]] += 1
    if palavra["estado"] == "trocada" and palavra.get("dito") and palavra["dito"] not in item["ditos"]:
        item["ditos"].append(palavra["dito"])


def _do_registro(cena: dict, tentativas: list[dict]) -> list[dict]:
    ids = {f["id"] for f in _frases(cena)}
    achados: dict[str, dict] = {}
    for t in (t for t in tentativas if t.get("frase") in ids):
        for p in t.get("palavras", []):
            chave = forma(p["t"])
            if len(chave) >= LETRAS_MINIMAS:
                _somar(achados.setdefault(chave, {"vezes": 0, "fraca": 0, "trocada": 0, "ditos": [], "dias": []}), p, t.get("quando", ""))
    saida = []
    for chave, item in achados.items():
        pontos = sum(PESO[e] * item[e] for e in PESO)
        if pontos:
            saida.append({"forma": chave, "pontos": pontos, "origem": "treino", **item})
    return saida


def _das_dicas(cena: dict) -> list[dict]:
    saida = []
    for p in cena["pontos"]:
        for d in p["dicas"]:
            achado = OUVIDO.search(d["tip"])
            if not achado:
                continue
            n, de = int(achado.group(2)), int(achado.group(3))
            saida.append(
                {
                    "forma": forma(d["word"]),
                    "origem": "gravacao",
                    "ditos": [achado.group(1)],
                    "trocada": n,
                    "vezes": de,
                    "dia": achado.group(4),
                }
            )
    return saida


def _ordem(cena: dict) -> dict[str, int]:
    ordem: dict[str, int] = {}
    for f in _frases(cena):
        for p in f["palavras"]:
            ordem.setdefault(forma(p["t"]), len(ordem))
    return ordem


def _dica(cena: dict, chave: str, extras: dict) -> dict:
    for p in cena["pontos"]:
        for d in p["dicas"]:
            if forma(d["word"]) == chave:
                frases = [f for f in re.split(r"(?<=\.) ", d["tip"]) if "Heard as" not in f]
                return {"respell": d["respell"], "tip": " ".join(frases).strip(" .")}
    return dict(extras.get(chave, {}))


def _som(cena: dict, chave: str) -> dict | None:
    for f in _frases(cena):
        for p in f["palavras"]:
            if forma(p["t"]) == chave:
                return {
                    "frase": f["id"],
                    "audio": f["audio"],
                    "ini": p["inicio"],
                    "fim": p["fim"],
                    "palavra": p["t"].strip(".,?!:;"),
                    "texto": f["texto"],
                }
    return None


def prova(item: dict) -> str:
    ditos = ", ".join(f"“{d}”" for d in item["ditos"])
    if item["origem"] == "gravacao":
        quando = f"recording of Dec {item['dia']}" if item.get("dia") else "practice log"
        return f"{quando}: heard as {ditos} in {item['trocada']} of {item['vezes']}"
    partes = []
    if item["trocada"]:
        partes.append(f"heard as {ditos} in {item['trocada']} of {item['vezes']}")
    if item["fraca"]:
        partes.append(f"unclear in {item['fraca']} of {item['vezes']}")
    dias = " and ".join(item.get("dias", []))
    return (f"practice of {dias}: " if dias else "practice: ") + "; ".join(partes)


def termos(cena: dict, tentativas: list[dict], extras: dict | None = None, limite: int = 3) -> list[dict]:
    ordem = _ordem(cena)

    def posicao(item: dict) -> int:
        return ordem.get(item["forma"], len(ordem))

    registro = sorted(_do_registro(cena, tentativas), key=lambda i: (-i["pontos"], posicao(i)))
    dicas = sorted(_das_dicas(cena), key=lambda i: (-i["trocada"] / max(i["vezes"], 1), posicao(i)))
    saida: list[dict] = []
    vistos: set[str] = set()
    for item in registro + dicas:
        if item["forma"] in vistos or len(saida) >= limite:
            continue
        som = _som(cena, item["forma"])
        if som is None:
            continue
        vistos.add(item["forma"])
        saida.append({**som, **_dica(cena, item["forma"], extras or {}), "prova": prova(item)})
    return saida
