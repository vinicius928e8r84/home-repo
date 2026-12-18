import os

from scripts.video import acustica, audio

VALE_DB = 6.0
PASSO_S = acustica.PASSO_S


def energia_do_audio(caminho):
    with audio.pasta_de_trabalho() as pasta:
        wav = audio.extrair(caminho, os.path.join(pasta, "frase.wav"), faixa=0)
        intensidade = acustica.carregar_som(wav).to_intensity(minimum_pitch=acustica.TOM_MINIMO_HZ, time_step=PASSO_S)
        return list(intensidade.xs()), [float(v) for v in intensidade.values[0]]


def _meio(palavra):
    return (palavra["inicio"] + palavra["fim"]) / 2


def _db_em(tempos, db, t):
    return db[min(range(len(tempos)), key=lambda k: abs(tempos[k] - t))]


def cortes_em_voz(frase, tempos, db):
    palavras, cortes = frase["palavras"], frase["cortes"]
    em_voz = []
    for i in range(1, len(palavras)):
        entre = [v for t, v in zip(tempos, db) if _meio(palavras[i - 1]) <= t <= _meio(palavras[i])]
        if entre and _db_em(tempos, db, cortes[i]) > min(entre) + VALE_DB:
            em_voz.append(i)
    return em_voz
