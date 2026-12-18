import difflib

from scripts.video import regras
from scripts.video.conferir import area_da_peca, nada_some
from scripts.video.conferir.base import LIMITES, ErroDeConferencia, mmss
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.plano import plano
from scripts.video.montar.revelacao import revelacoes
from scripts.video.montar.velocidade import saida
from scripts.video.montar.tempo import fim_das_cenas, inicio_das_cenas
from scripts.video.roteiro import formas_do_texto

GRUPO = "animacoes"
TRAVA = "animacao-aprovada"
NOME = "animação aprovada: está no vídeo na hora da deixa, com tempo de tela e a área da peça muda quando ela entra"
TOLERANCIA_S = 0.01


def elemento_em_segundos(e, P):
    return {"t": saida(P, e["t"]), "fim": None if e["fim"] is None else saida(P, e["fim"]), "dur": e["dur"], "e": e}


def peca_do_motion(m, P):
    return {"nome": m["nome"], "cena": m["cena"], "a": saida(P, m["a"]), "b": saida(P, m["b"]), "painel": m["painel"], "revelacao": False,
            "els": [elemento_em_segundos(e, P) for e in m["els"]]}


def peca_da_revelacao(cena, r, janela, P):
    return {"nome": f"revelação do mapa da cena {cena}", "cena": cena, "a": saida(P, janela[0]), "b": saida(P, janela[1]), "painel": None, "revelacao": True,
            "els": [{"t": saida(P, e["t"]), "fim": None, "dur": 0.0, "e": e} for e in r["els"]]}


def pecas_declaradas(P):
    try:
        segs, _ = plano(P)
        fps = P.pd.quadro.fps
        achadas = {}
        for m in P.motions:
            if m.get("aprovado"):
                achadas.setdefault(m["aprovado"], []).append(peca_do_motion(m, P))
        inicio, fim = inicio_das_cenas(segs), fim_das_cenas(segs, fps)
        for cena, r in revelacoes(P).items():
            if r.get("aprovado"):
                achadas.setdefault(r["aprovado"], []).append(peca_da_revelacao(cena, r, (inicio[cena], fim[cena]), P))
    except ErroDeMontagem as erro:
        raise ErroDeConferencia(f"não consegui montar o plano para achar as peças aprovadas: {erro}") from erro
    return achadas


def parecidas(a, b):
    return a == b or (min(len(a), len(b)) >= 3 and difflib.SequenceMatcher(None, a, b).ratio() >= LIMITES["animacao"]["parecida"])


def palavras_na_ordem(alvo, janela):
    achadas, posicao = [], 0
    for forma in alvo:
        for i in range(posicao, len(janela)):
            if parecidas(forma, janela[i]):
                achadas.append(i)
                posicao = i + 1
                break
    return achadas


def onde_esta(alvo, fluxo, a=None, b=None):
    if not alvo:
        return None
    largura = len(alvo) + LIMITES["animacao"]["deixa_sobra_palavras"]
    pares = [(f, t) for f, t in zip(fluxo.formas, fluxo.inicios) if (a is None or a <= t) and (b is None or t <= b)]
    formas = [f for f, _ in pares]
    for i in range(len(formas)):
        achadas = palavras_na_ordem(alvo, formas[i:i + largura])
        if achadas and achadas[0] == 0 and len(achadas) / len(alvo) >= LIMITES["nada_some"]["trios_minimos"]:
            return pares[i][1]
    return None


def rotulo(item):
    cena = f"cena {item['cena']}, " if item.get("cena") else ""
    return f"animacoes/{item.get('id')} ({cena}deixa “{item.get('deixa')}”)"


def onde_da_deixa(item, fluxo):
    t = onde_esta(formas_do_texto(str(item.get("deixa") or "")), fluxo)
    return f"a deixa está em {mmss(t)} no vídeo" if t is not None else "a deixa não está no vídeo"


def achados_da_deixa(item, pecas, fluxo):
    alvo = formas_do_texto(str(item.get("deixa") or ""))
    a = min(p["a"] for p in pecas) - LIMITES["animacao"]["deixa_folga_s"]
    b = max(p["b"] for p in pecas) + LIMITES["animacao"]["deixa_folga_s"]
    if onde_esta(alvo, fluxo, a, b) is not None:
        return []
    return [f"{onde_da_deixa(item, fluxo)}, mas não dentro do tempo da peça ({mmss(max(a, 0))} a {mmss(b)})"]


def achados_da_duracao(item, pecas):
    minimo = item.get("min_s")
    if isinstance(minimo, bool) or not isinstance(minimo, (int, float)):
        return []
    a, b = min(p["a"] for p in pecas), max(p["b"] for p in pecas)
    if b - a + TOLERANCIA_S < minimo:
        return [f"fica {b - a:.1f} s na tela ({mmss(a)} a {mmss(b)}), menos que o mínimo de {minimo} s"]
    return []


def achados_do_assento(item, pecas):
    pedido = item.get("assenta_s")
    pedido = pedido if isinstance(pedido, (int, float)) and not isinstance(pedido, bool) else 0
    minimo = max(float(pedido), LIMITES["animacao"]["assenta_minimo_s"])
    ultima = max(((p, e) for p in pecas for e in p["els"]), key=lambda par: par[1]["t"], default=None)
    if ultima is None:
        return [f"a peça {pecas[0]['nome']} não tem nenhum elemento desenhado"]
    peca, e = ultima
    saida = e["fim"] if e["fim"] is not None else peca["b"]
    if saida - e["t"] + TOLERANCIA_S < minimo:
        return [f"a última peça entra em {mmss(e['t'])} e sai em {mmss(saida)}: fica {saida - e['t']:.1f} s, menos que {minimo:g} s"]
    return []


def achados_da_contagem(item, pecas):
    pedidas = item.get("pecas")
    if isinstance(pedidas, bool) or not isinstance(pedidas, int):
        return []
    reveladas = sum(len(p["els"]) for p in pecas if p["revelacao"])
    return [f"a revelação do mapa tem {reveladas} peças, e o aprovado pede {pedidas}"] if reveladas < pedidas else []


def achados_da_area(c, pecas):
    achados, minimo = [], LIMITES["animacao"]["elementos_minimos"]
    for p in pecas:
        if p["revelacao"] or not p["els"]:
            continue
        mudaram, total = area_da_peca.elementos_que_mudaram(c.video, c.parte.raiz, p)
        if mudaram / total < minimo:
            achados.append(f"a peça “{p['nome']}” está na lista de cortes ({mmss(p['a'])} a {mmss(p['b'])}), mas a área dela não muda em metade dos {total} elementos (só {mudaram} vistos mudando) no vídeo: peça declarada e não desenhada")
    return achados


def achados_do_item(c, item, pecas, fluxo):
    if not pecas:
        return [f"nenhuma peça da lista de cortes tem aprovado igual a animacoes/{item.get('id')}; {onde_da_deixa(item, fluxo)}"]
    return (achados_da_deixa(item, pecas, fluxo) + achados_da_duracao(item, pecas) + achados_do_assento(item, pecas)
            + achados_da_contagem(item, pecas) + achados_da_area(c, pecas))


def experimental():
    return regras.experimental(TRAVA)


def conferir_animacoes(c, ouvido, lido):
    if c.parte is None:
        c.rel.sem_medida(GRUPO, NOME, "sem a lista de cortes (--parte) não sei qual peça é de qual animação")
        return
    fluxo, removidos = nada_some.Fluxo.do_ouvido(ouvido), lido.removidos()
    declaradas = c.lembrar("pecas_aprovadas", lambda: pecas_declaradas(c.parte))
    achados, conferidas = [], 0
    for item in lido.animacoes:
        if f"animacoes/{item.get('id')}" in removidos:
            continue
        conferidas += 1
        achados += [f"{rotulo(item)}: {a}" for a in achados_do_item(c, item, declaradas.get(f"animacoes/{item.get('id')}", []), fluxo)]
    registrar = c.rel.trava_experimental if experimental() else c.rel.trava
    registrar(GRUPO, NOME, achados, f"as {conferidas} animações aprovadas estão na lista de cortes, na hora da deixa, com o tempo de tela e a área da peça muda quando entra")
