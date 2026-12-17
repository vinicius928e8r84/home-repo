import glob

from scripts.video import regras, soltas
from scripts.video.conferir import solta
from scripts.video.conferir.base import LIMITES
from scripts.video.conferir.cortes import trechos_no_video
from scripts.video.montar.fonte import Fonte
from scripts.video.montar.frases import frases_do_roteiro

GRUPO = "soltas"
TRAVA = "fala-solta-decidida"


def gravacoes(P):
    achadas = {}
    for padrao in P.cfg.get("gravacoes", []):
        for video in sorted(glob.glob(padrao)):
            fonte = Fonte(video, P.raiz)
            if (fonte.pasta / "palavras.json").exists():
                achadas[fonte.nome] = fonte
    return achadas


def soltas_da_parte(P):
    frases = [(cena, frase) for cena, _, frase in frases_do_roteiro(P)]
    vocab, cenas = soltas.vocabulario(frases), [cena for cena, _ in frases]
    achadas = []
    for nome, fonte in gravacoes(P).items():
        palavras = soltas.palavras_da_gravacao(fonte.palavras)
        achadas += [{**s, "fonte": nome} for s in soltas.listar(vocab, cenas, palavras, LIMITES["soltas"]["palavras_minimas"])]
    return achadas


def cobertura_minima(P):
    return float(P.cfg.get("cobertura_minima", P.pd.regras.cobertura_minima))


def arquivo_das_decisoes(c):
    pedido = c.op.soltas or c.parte.cfg.get("soltas")
    return str(c.parte.rel(pedido)) if pedido else None


def palavras_das_fontes(c):
    return {nome: fonte.palavras for nome, fonte in c.lembrar("fontes", lambda: gravacoes(c.parte)).items()}


def experimental():
    return regras.experimental(TRAVA)


def conferir_soltas(c):
    arquivo = arquivo_das_decisoes(c)
    if arquivo is None:
        sem_decisoes(c)
        return
    decisoes = solta.ler_decisoes(arquivo)
    achadas = c.lembrar("soltas", lambda: soltas_da_parte(c.parte))
    trava(c, "toda fala fora do roteiro tem decisão (fica ou sai, quem decidiu, motivo)", solta.defeitos_das_decisoes(decisoes) + solta.sem_decisao(achadas, decisoes),
                f"{len(achadas)} falas soltas ouvidas nas gravações, todas com decisão")
    minimo = cobertura_minima(c.parte)
    trava(c, "fala solta que fica está na lista de cortes", solta.fica_fora_da_lista(decisoes, c.parte.trechos, palavras_das_fontes(c), minimo),
                f"{len(solta.fica(decisoes))} falas marcadas para ficar, todas na lista de cortes")


def trava(c, nome, problemas, texto_ok):
    registrar = c.rel.trava_experimental if experimental() else c.rel.trava
    registrar(GRUPO, nome, problemas, texto_ok)


def janela_no_video(c, d, ouvido):
    folga = LIMITES["fala"]["janela_cena_folga_s"]
    P = c.parte
    dela = [t for t in trechos_no_video(P) if P.trechos[t["k"]]["fonte"] == d["fonte"] and P.trechos[t["k"]]["inicio"] < d["ate"] and P.trechos[t["k"]]["fim"] > d["de"]]
    if not dela:
        return []
    a, z = min(t["t0"] for t in dela) - folga, max(t["t1"] for t in dela) + folga
    return [p for p in ouvido["palavras"] if a <= p["inicio"] <= z]


def conferir_soltas_no_video(c, ouvido):
    arquivo = arquivo_das_decisoes(c)
    if arquivo is None:
        return
    fica = solta.fica(solta.ler_decisoes(arquivo))
    minimo = LIMITES["soltas"]["fica_no_video"]
    trava(c, "fala solta que fica é ouvida no vídeo pronto", solta.fica_fora_do_video([(d, janela_no_video(c, d, ouvido)) for d in fica], minimo),
                f"{len(fica)} falas marcadas para ficar, todas ouvidas no vídeo")


def sem_decisoes(c):
    c.rel.sem_medida(GRUPO, "toda fala fora do roteiro tem decisão", "a parte não aponta o arquivo das decisões: ponha \"soltas\" na lista de cortes ou passe --soltas")


def etapa_do_corte(c):
    if not c.quer(GRUPO):
        return
    if c.parte is None:
        sem_decisoes(c)
    else:
        conferir_soltas(c)


def etapa_do_video(c, ouvido):
    if c.quer(GRUPO) and c.parte is not None:
        conferir_soltas_no_video(c, ouvido)
