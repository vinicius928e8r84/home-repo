from scripts.video import voz_regras as regras
from scripts.video.voz_texto import Achado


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

