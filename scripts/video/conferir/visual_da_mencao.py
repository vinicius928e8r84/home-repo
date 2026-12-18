from scripts.video import regras
from scripts.video.conferir import animacao_aprovada, area_da_peca, nada_some
from scripts.video.conferir.base import LIMITES, ErroDeConferencia, mmss
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.plano import plano
from scripts.video.montar.velocidade import saida
from scripts.video.montar.tempo import fim_das_cenas, inicio_das_cenas
from scripts.video.roteiro import formas_do_texto

GRUPO = "visuais"
TRAVA = "visual-da-mencao"
NOME = "visual da menção: a fala cita, e a peça aprovada entra na hora da deixa, fica o tempo mínimo e a área dela muda no vídeo"
TOLERANCIA_S = 0.01


def cenas_em_segundos(P):
    try:
        segs, _ = plano(P)
        inicio, fim = inicio_das_cenas(segs), fim_das_cenas(segs, P.pd.quadro.fps)
    except ErroDeMontagem as erro:
        raise ErroDeConferencia(f"não consegui montar o plano para achar as cenas: {erro}") from erro
    return {cena: (saida(P, inicio[cena]), saida(P, fim[cena])) for cena in inicio}


def cena_de(t, cenas):
    for cena, (a, b) in cenas.items():
        if a <= t <= b:
            return cena
    return None


def ocorrencias(alvo, fluxo):
    largura = len(alvo) + LIMITES["animacao"]["deixa_sobra_palavras"]
    minimo = LIMITES["nada_some"]["trios_minimos"]
    achadas, i = [], 0
    while i < len(fluxo.formas):
        posicoes = animacao_aprovada.palavras_na_ordem(alvo, fluxo.formas[i:i + largura])
        if posicoes and posicoes[0] == 0 and len(posicoes) / len(alvo) >= minimo:
            achadas.append(fluxo.inicios[i])
            i += len(alvo)
        else:
            i += 1
    return achadas


def exigidas(item, citacoes):
    quando = str(item.get("quando") or "").lower()
    if "toda" in quando:
        return citacoes
    vistas, primeiras = set(), []
    for t, cena in citacoes:
        if cena not in vistas:
            vistas.add(cena)
            primeiras.append((t, cena))
    return primeiras if "primeira" in quando else primeiras[:1]


def entrada_da_peca(peca):
    return min((e["t"] for e in peca["els"]), default=None)


def saida_da_peca(peca):
    return max((peca["b"] if e["fim"] is None else e["fim"] for e in peca["els"]), default=None)


def peca_da_citacao(t, pecas):
    return min(pecas, key=lambda p: abs((entrada_da_peca(p) if p["els"] else p["a"]) - t))


def achados_da_entrada(peca, t):
    folga = LIMITES["visual"]["entra_s"]
    entrada = entrada_da_peca(peca)
    if entrada is None:
        return [f"a peça “{peca['nome']}” não tem nenhum elemento desenhado: peça declarada e não desenhada"]
    if abs(entrada - t) > folga + TOLERANCIA_S:
        return [f"a peça “{peca['nome']}” entra em {mmss(entrada)}, a {abs(entrada - t):.1f} s da deixa (o limite é {folga:g} s)"]
    return []


def achados_da_permanencia(item, peca):
    minimo = item.get("min_s")
    entrada, saida = entrada_da_peca(peca), saida_da_peca(peca)
    if isinstance(minimo, bool) or not isinstance(minimo, (int, float)) or entrada is None:
        return []
    if saida - entrada + TOLERANCIA_S < minimo:
        return [f"a peça “{peca['nome']}” entra em {mmss(entrada)} e fica {saida - entrada:.1f} s na tela, menos que o mínimo de {minimo} s"]
    return []


def achados_da_area(c, peca):
    if not peca["els"]:
        return []
    mudaram, total = area_da_peca.elementos_que_mudaram(c.video, c.parte.raiz, peca)
    if mudaram / total >= LIMITES["animacao"]["elementos_minimos"]:
        return []
    return [f"a peça “{peca['nome']}” está na lista de cortes, mas a área dela não muda em metade dos {total} elementos (só {mudaram} vistos mudando) no vídeo: peça declarada e não desenhada"]


def achados_da_citacao(c, item, t, pecas):
    onde = f"a deixa em {mmss(t)}"
    if not pecas:
        return [f"{onde}: nenhuma peça da lista de cortes tem aprovado igual a visuais/{item.get('id')}"]
    peca = peca_da_citacao(t, pecas)
    achados = achados_da_entrada(peca, t) + achados_da_permanencia(item, peca) + achados_da_area(c, peca)
    return [f"{onde}: {a}" for a in achados]


def visual_na_tela(t, todas):
    return any(p["a"] <= t <= p["b"] for p in todas)


def achados_das_seguintes(item, citacoes, todas):
    por_cena = {}
    for t, cena in citacoes:
        por_cena.setdefault(cena, []).append(t)
    achados = []
    for cena, tempos in por_cena.items():
        seguintes = tempos[1:]
        if seguintes and not any(visual_na_tela(t, todas) for t in seguintes):
            achados.append(f"cena {cena}: {len(tempos)} citações e nenhuma depois da primeira ({', '.join(mmss(t) for t in seguintes)}) tem logo, demonstração ou animação na tela")
    return achados


def todas_as_pecas(declaradas):
    return [p for chave, pecas in declaradas.items() if chave.partition("/")[0] in ("animacoes", "visuais") for p in pecas if not p["revelacao"]]


def achados_do_item(c, item, citacoes, declaradas):
    if not citacoes:
        return ["a deixa não está no vídeo"]
    pecas, achados = declaradas.get(f"visuais/{item.get('id')}", []), []
    for t, _ in exigidas(item, citacoes):
        achados += achados_da_citacao(c, item, t, pecas)
    if "primeira" in str(item.get("quando") or "").lower():
        achados += achados_das_seguintes(item, citacoes, todas_as_pecas(declaradas))
    return achados


def rotulo(item):
    return f"visuais/{item.get('id')} (deixa “{item.get('deixa')}”)"


def experimental():
    return regras.experimental(TRAVA)


def conferir_visuais(c, ouvido, lido):
    if c.parte is None:
        c.rel.sem_medida(GRUPO, NOME, "sem a lista de cortes (--parte) não sei qual peça é de qual visual")
        return
    fluxo, removidos = nada_some.Fluxo.do_ouvido(ouvido), lido.removidos()
    declaradas = c.lembrar("pecas_aprovadas", lambda: animacao_aprovada.pecas_declaradas(c.parte))
    cenas = c.lembrar("cenas_em_segundos", lambda: cenas_em_segundos(c.parte))
    achados, conferidos = [], 0
    for item in lido.visuais:
        if f"visuais/{item.get('id')}" in removidos:
            continue
        conferidos += 1
        citacoes = [(t, cena_de(t, cenas)) for t in ocorrencias(formas_do_texto(str(item.get("deixa") or "")), fluxo)]
        achados += [f"{rotulo(item)}: {a}" for a in achados_do_item(c, item, citacoes, declaradas)]
    registrar = c.rel.trava_experimental if experimental() else c.rel.trava
    registrar(GRUPO, NOME, achados, f"os {conferidos} visuais aprovados têm a peça na tela na hora da deixa, pelo tempo mínimo, e a área dela muda quando entra")
