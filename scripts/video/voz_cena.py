from itertools import groupby

from scripts.video import voz_regras as regras
from scripts.video.roteiro_cenas import frases_do_texto
from scripts.video.voz_texto import Achado, palavras


def sem_pergunta(onde, frases):
    if any("?" in frase for frase in frases):
        return []
    return [Achado(onde, "conversa", "nenhuma pergunta na cena: o dono pergunta e responde")]


def sem_you(onde, frases):
    if any(regras.VOCE.search(frase) for frase in frases):
        return []
    return [Achado(onde, "conversa", "nenhum 'you' na cena: a fala é para quem assiste")]


def conversa_da_cena(onde, frases):
    return sem_pergunta(onde, frases) + sem_you(onde, frases)


def picada(onde, textos):
    frases = [frase for texto in textos for frase in frases_do_texto(texto)]
    grupos = [(curta, list(grupo)) for curta, grupo in groupby(frases, key=lambda f: len(palavras(f)) <= regras.PICADA_ATE)]
    corridas = [grupo for curta, grupo in grupos if curta and len(grupo) >= regras.PICADA_SEGUIDAS]
    parte = sum(map(len, corridas)) / len(frases) if frases else 0
    if parte <= regras.PICADA_DA_CENA:
        return []
    maior = " ".join(max(corridas, key=len)[:4])
    return [Achado(onde, "picada", f"{parte:.0%} das frases da cena são curtas e em sequência; ligue as ideias com so, because, and. A maior começa em: {maior}")]


def _texto(valor):
    return valor.strip() if isinstance(valor, str) else ""


def tela_da_frase(onde, frase, telas):
    if any(_texto(tela) for tela in telas):
        return []
    return [Achado(onde, "tela", f"sem a tela que a frase mostra (mapa, câmera ou terminal): {frase}")]


def duracao_estimada(n_palavras):
    return n_palavras / regras.PPM_MAXIMO, n_palavras / regras.PPM_MINIMO


def duracao_fora_da_meta(estimada, meta):
    menor, maior = estimada
    minimo, maximo = meta
    if menor >= minimo and maior <= maximo:
        return []
    return [
        Achado(
            "parte", "duracao",
            f"duração estimada de {menor:.1f} a {maior:.1f} min ({regras.PPM_MINIMO} a {regras.PPM_MAXIMO} ppm)"
            f" fora da meta de {minimo:g} a {maximo:g} min",
        )
    ]

