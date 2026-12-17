import json

from scripts.video import aprovado

ROTEIRO_ESPERADO = "o roteiro precisa ser o mapa_fala.json (lista de cenas com pontos) ou um objeto com cenas, falas e texto"
PALAVRAS_ESPERADAS = "as palavras precisam ser a lista {s, e, w, p} da transcrição ou o resultado de medir --saida"


def ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except (OSError, ValueError) as erro:
        raise ValueError(f"não consegui ler {caminho}: {erro}") from erro


def frases_do_mapa(cenas):
    achadas = []
    for cena in cenas:
        for ponto in cena["pontos"]:
            textos = list(ponto["modelo"]) + ([ponto["ponte"]] if ponto.get("ponte") else [])
            achadas += [{"cena": cena["cena"], "titulo": cena.get("titulo", ""), "frase": t} for t in textos]
    return achadas


def frases_das_falas(cenas):
    achadas = []
    for numero, cena in sorted(cenas.items(), key=lambda par: int(par[0])):
        achadas += [{"cena": int(numero), "titulo": cena.get("nome", ""), "frase": f["texto"]} for f in cena["falas"]]
    return achadas


def numerar(achadas):
    return [{"id": i, **frase} for i, frase in enumerate(achadas, 1)]


def ler_roteiro(caminho):
    dados = ler_json(caminho)
    try:
        if isinstance(dados, list):
            return numerar(frases_do_mapa(dados))
        return numerar(frases_das_falas(dados["cenas"]))
    except (KeyError, TypeError, ValueError, AttributeError) as erro:
        raise ValueError(f"{caminho}: {ROTEIRO_ESPERADO}") from erro


def palavra_do_medir(p):
    return {"inicio": p["inicio"], "fim": p["fim"], "palavra": p["palavra"], "certeza": p.get("certeza")}


def palavra_da_transcricao(p):
    return {"inicio": p["s"], "fim": p["e"], "palavra": p["w"], "certeza": p.get("p")}


def ler_palavras(caminho):
    dados = ler_json(caminho)
    try:
        if isinstance(dados, list):
            return [palavra_da_transcricao(p) for p in dados]
        if len(dados["arquivos"]) != 1:
            raise ValueError(f"{caminho} tem {len(dados['arquivos'])} gravações; passe o resultado de uma só")
        return [palavra_do_medir(p) for p in dados["arquivos"][0]["palavras"]]
    except (KeyError, TypeError, AttributeError) as erro:
        raise ValueError(f"{caminho}: {PALAVRAS_ESPERADAS}") from erro


def juntar_soltas(frases, caminho):
    lido = aprovado.ler(caminho)
    if lido.problemas_de("soltas"):
        raise ValueError(f"{caminho}: {lido.problemas_de('soltas')[0]}")
    soltas = [{"cena": s.get("cena"), "titulo": f"solta {s.get('id')}", "frase": s["texto"]} for s in lido.soltas]
    return numerar([{k: v for k, v in f.items() if k != "id"} for f in frases] + soltas)
