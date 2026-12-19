from scripts.video import candidatas, prosodia_texto, roteiro
from scripts.video.gravar.base import aviso, certo, errado

PROSODIA_SEM_MAPA = "sem o mapa de prosódia aprovado: passe --prosodia roteiro/prosodia.json"


def frases_da_cena(todas, cena):
    return [f for f in todas if f.get("cena") == cena]


def mapa_da_cena(mapa, frases):
    previstas = {tuple(roteiro.formas_do_texto(f["frase"])) for f in frases}
    return [e for e in mapa if isinstance(e, dict) and isinstance(e.get("frase"), str) and tuple(roteiro.formas_do_texto(e["frase"])) in previstas]


def cobertura(frases, palavras):
    achadas = candidatas.encontrar(frases, palavras)
    faltam = [c for c in achadas["cenas"] if not any(t["completa"] for t in c["tentativas"])]
    if not faltam:
        return certo("cobertura", f"as {len(frases)} frases da cena têm uma tentativa completa")
    lista = "; ".join(f"“{c['frase']}”" for c in faltam)
    return errado("cobertura", f"{len(faltam)} de {len(frases)} frases sem tentativa completa: {lista}", "diga as frases que faltam inteiras, ainda nesta tomada, ou regrave a cena")


def prosodia(medidas, erro_acustico, mapa):
    if not mapa:
        return errado("prosodia", PROSODIA_SEM_MAPA, "rode voz --aprovar no mapa e passe o prosodia.json da parte")
    if erro_acustico:
        return errado("prosodia", f"a medida acústica falhou: {erro_acustico}", "confira o áudio da faixa da voz e a instalação da parselmouth")
    vermelhas = [m for m in medidas if m["cor"] == "vermelha"]
    cores = {c: sum(1 for m in medidas if m["cor"] == c) for c in ("verde", "amarela", "vermelha")}
    resumo = f"{cores['verde']} verdes, {cores['amarela']} amarelas, {cores['vermelha']} vermelhas de {len(mapa)} frases do mapa"
    if not vermelhas:
        return certo("prosodia", resumo)
    detalhes = prosodia_texto.linhas_das_frases({"arquivos": [{"frases": vermelhas}]})
    lista = "\n".join(detalhes)
    return aviso("prosodia", f"{resumo}; regravar estas, ainda no clima:\n{lista}", "a prosódia não reprova a tomada: ela diz o que regravar")


def termos_da_cena(termos, previstas):
    return [t for t in termos if roteiro.posicoes_do_termo(previstas, roteiro.formas_do_texto(t))]


def articulacao(frases, palavras, termos):
    previstas = roteiro.formas_do_texto(" ".join(f["frase"] for f in frases))
    ditas = roteiro.formas_das_palavras(palavras)
    trocas = roteiro.trocas(previstas, [ditas])
    dos_termos = termos_da_cena(termos, previstas)
    achados = roteiro.termos(previstas, [ditas], dos_termos) if dos_termos else {}
    errados = {t: d for t, d in achados.items() if d != t}
    resumo = f"{trocas['n']} palavras trocadas (consoante final {len(trocas['consoante_final'])}, vogal {len(trocas['vogal'])}, terminação {len(trocas['terminacao'])})"
    if not errados:
        return certo("articulacao", f"{len(achados)} termos difíceis da cena ditos certos; {resumo}")
    ditos = "; ".join(f"{t!r} saiu {d!r}" if d else f"{t!r} não foi dito" for t, d in errados.items())
    return errado("articulacao", f"{ditos}; {resumo}", "repita o termo devagar, ou use a saída segura do mapa de fala")
