from scripts.video import acustica, enfase, prosodia, roteiro
from scripts.video import prosodia_medidas as medidas
from scripts.video.fala import FUNCIONAIS, normalizar
from scripts.video.limiares import LIMIARES
from scripts.video.prosodia_alinhar import Casada
from scripts.video.prototipo_treino import config, curva, divergencia

PAUSA_S = LIMIARES["pausas"]["entre_blocos_s"]


class ErroDeReferencia(Exception):
    pass


def palavras_do_texto(texto, marcas):
    pedacos = texto.split()
    formas = [normalizar(p) for p in pedacos]
    if "" in formas or formas != roteiro.formas_do_texto(texto):
        raise ErroDeReferencia(f"a frase tem um pedaço que não é palavra: {texto}")
    if [normalizar(m["t"]).strip("'") for m in marcas] != [f.strip("'") for f in formas]:
        raise ErroDeReferencia(f"as marcas da voz modelo não batem com as palavras da frase: {texto}")
    return [
        {"t": pedaco, "palavra": pedaco, "forma": forma, "inicio": m["ini"], "fim": m["fim"]}
        for pedaco, forma, m in zip(pedacos, formas, marcas)
    ]


def vale(curvas, de, ate, alvo):
    quadros = [(db, abs(t - alvo), t) for t, db in zip(curvas["energia_t"], curvas["energia_db"]) if de <= t <= ate]
    return round(float(min(quadros)[2]), 3) if quadros else round(alvo, 3)


def cortes(curvas, palavras, duracao):
    def meio(p):
        return (p["inicio"] + p["fim"]) / 2

    pontos = [round(max(0.0, palavras[0]["inicio"] - config.FOLGA_DO_TRECHO_S), 3)]
    for a, b in zip(palavras, palavras[1:]):
        pontos.append(vale(curvas, meio(a), meio(b), (a["fim"] + b["inicio"]) / 2))
    return [*pontos, round(min(duracao, palavras[-1]["fim"] + config.FOLGA_DO_TRECHO_S), 3)]


def pausas(palavras):
    return [i for i, (a, b) in enumerate(zip(palavras, palavras[1:])) if b["inicio"] - a["fim"] >= PAUSA_S]


def blocos(palavras):
    fins = [i + 1 for i in pausas(palavras)]
    return [" ".join(p["t"] for p in palavras[a:b]) for a, b in zip([0, *fins], [*fins, len(palavras)])]


def fortes(palavras):
    achadas = []
    for i, p in enumerate(palavras):
        if p["forma"] not in FUNCIONAIS | config.PALAVRAS_DE_APOIO and enfase.saiu_forte(palavras, i):
            achadas.append((enfase.proeminencias(palavras, i)["altura"], i))
    return sorted(i for _, i in sorted(achadas, reverse=True)[: config.FORTES_POR_FRASE])


def inteira(palavras):
    return Casada(palavras, list(range(len(palavras))), 1.0)


def mapa(texto, palavras):
    direcao = medidas.direcao_do_fim(inteira(palavras))
    return {
        "frase": texto,
        "forte": [palavras[i]["forma"] for i in fortes(palavras)],
        "blocos": blocos(palavras),
        "entonacao": direcao if direcao in ("sobe", "desce") else None,
    }


def limpa(palavra):
    return {c: (round(float(v), 3) if isinstance(v, float) else v) for c, v in palavra.items() if c != "palavra"}


def com_forca(palavras):
    marcas = [(enfase.saiu_forte(palavras, i), divergencia.proeminencia(palavras, i)) for i in range(len(palavras))]
    for palavra, (forte, proeminencia) in zip(palavras, marcas):
        palavra.update(saiu_forte=forte, proeminencia=proeminencia)


def medir(texto, marcas, wav):
    palavras = palavras_do_texto(texto, marcas)
    som = acustica.carregar_som(wav)
    curvas = acustica.curvas(som)
    for p in palavras:
        p.update(acustica.medir_palavra(curvas, p["inicio"], p["fim"]))
    base = curva.anexar(curvas, palavras)
    entrada = mapa(texto, palavras)
    avaliada = prosodia.avaliar_frase(palavras, entrada)
    fortes_i = fortes(palavras)
    com_forca(palavras)
    return {
        "texto": texto,
        "duracao": round(float(som.duration), 3),
        "tom_base_hz": base,
        "mapa": entrada,
        "fortes": fortes_i,
        "pausas": pausas(palavras),
        "cortes": cortes(curvas, palavras, float(som.duration)),
        "medidas": {c: avaliada[c] for c in ("forte", "pausas", "contorno", "tom_faixa_st", "ppm")},
        "fim": medidas.direcao_do_fim(inteira(palavras)),
        "contorno": curva.contorno(curvas, base)["pontos"],
        "palavras": [limpa(p) for p in palavras],
    }
