from scripts.video import regras
from scripts.video.conferir import cache, conteudo, imagem as modulo_imagem, passada, passada_imagem
from scripts.video.conferir.base import LIMITES

GRUPO = "regras"
TRAVA = "bloco-trocado-na-pausa"
NOME = "bloco trocado entre passadas: no silêncio, com volume, tom de sala e enquadramento casados"


def registrar(c):
    return c.rel.trava_experimental if regras.experimental(TRAVA) else c.rel.trava


def rostos_das_emendas(c, imagem, emendas):
    achar = passada_imagem.detector()
    return [passada_imagem.enquadramento_da_emenda(c.video, imagem, e, achar) for e in emendas]


def rostos_guardados(c, imagem, emendas):
    pasta = getattr(getattr(c, "op", None), "cache", "")
    if not pasta:
        return rostos_das_emendas(c, imagem, emendas)
    assinatura = cache.assinatura_do_codigo(passada_imagem, modulo_imagem)
    dados = ("rostos", [e["t"] for e in emendas], list(imagem.get("classes", [])), assinatura)
    return cache.lembrar_json(pasta, conteudo.identidade_do_video(c.video), dados, lambda: rostos_das_emendas(c, imagem, emendas))


def juntar_imagem(c, imagem, emendas):
    for e, rosto in zip(emendas, rostos_guardados(c, imagem, emendas)):
        e["rosto"] = rosto
        e["achados"] = e["achados"] + (rosto or [])
    return emendas


def conferir_passadas(c, imagem):
    if not c.parte.trechos:
        return
    emendas = juntar_imagem(c, imagem, passada.conferir_emendas_de_passada(c))
    problemas = [f"{passada.linha(e)}: {a}" for e in emendas for a in e["achados"]]
    sem_rosto = sum(1 for e in emendas if e["rosto"] is None)
    sem_som = sum(1 for e in emendas if passada.nao_medidas(e["medidas"]))
    texto = (f"{len(emendas)} emendas entre passadas, todas no silêncio (ao menos {LIMITES['passada']['pausa_s']:.2f} s), com o volume e o tom de sala casados; "
             f"{sem_rosto} sem enquadramento a comparar (tela cheia ou sem rosto lido) e {sem_som} com volume ou tom de sala não medido")
    registrar(c)(GRUPO, NOME, problemas, texto)
