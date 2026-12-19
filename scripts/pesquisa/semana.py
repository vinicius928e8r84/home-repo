import json
import os
from datetime import date

LIMITE_DE_CRESCIMENTO = 1.5


def indexar(lista):
    return {v["id"]: v for v in lista["videos"]}


def comparar(antes, depois, quantos=5):
    antigos, novos = indexar(antes), indexar(depois)
    inedit = [v for i, v in novos.items() if i not in antigos]
    ganhos = []
    for i, v in novos.items():
        velho = antigos.get(i)
        if velho and velho.get("views") and v.get("views"):
            ganhos.append({"id": i, "titulo": v["titulo"], "views_antes": velho["views"], "views_agora": v["views"], "fator": round(v["views"] / velho["views"], 2),
                           "ganho": v["views"] - velho["views"]})
    ganhos.sort(key=lambda g: g["ganho"], reverse=True)
    return {"novos": [{"id": v["id"], "titulo": v["titulo"], "views": v.get("views")} for v in inedit],
            "maiores_ganhos": ganhos[:quantos], "acelerando": [g for g in ganhos if g["fator"] >= LIMITE_DE_CRESCIMENTO and g["ganho"] > 1000][:quantos]}


def ultima_lista(pasta):
    nomes = sorted(n for n in os.listdir(pasta) if n.startswith("lista-") and n.endswith(".json"))
    if not nomes:
        return None
    with open(os.path.join(pasta, nomes[-1]), encoding="utf-8") as arquivo:
        return json.load(arquivo)


def guardar_lista(pasta, lista, hoje=None):
    caminho = os.path.join(pasta, f"lista-{(hoje or date.today()).isoformat()}.json")
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(lista, arquivo, ensure_ascii=False)
    return caminho


def texto_da_semana(canal, diferenca):
    linhas = [f"## {canal}", f"- vídeos novos: {len(diferenca['novos'])}"]
    linhas += [f"  - {v['titulo']} ({v['views']} views)" for v in diferenca["novos"][:5]]
    linhas += [f"- ganho: {g['titulo']} +{g['ganho']} views (x{g['fator']})" for g in diferenca["maiores_ganhos"][:3]]
    return "\n".join(linhas)


def texto_dos_bloqueios(falhas, legenda_bloqueada):
    linhas = []
    if falhas:
        linhas.append(f"## Bloqueios\n- canais bloqueados na lista: {len(falhas)}")
        linhas += [f"  - {url}" for url in falhas]
    if legenda_bloqueada:
        total = sum(len(ids) for ids in legenda_bloqueada.values())
        cabecalho = [] if linhas else ["## Bloqueios"]
        linhas += cabecalho + [f"- legendas bloqueadas: {total}"]
        linhas += [f"  - {canal}: {len(ids)}" for canal, ids in legenda_bloqueada.items()]
    return "\n".join(linhas)
