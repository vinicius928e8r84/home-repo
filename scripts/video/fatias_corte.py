import array
import difflib
import math
import os
import re
import statistics
import wave

from scripts.video import audio

JANELA_S = 0.03
BORDA_S = 0.04
ABAIXO_DA_FALA_DB = 25.0
ACHAR_FALA_DB = 12.0
PASSO_S = 0.005
MARGEM_S = 0.005
PISO_DB = -120.0


def sinal_do_audio(caminho):
    with audio.pasta_de_trabalho() as pasta:
        wav = audio.extrair(caminho, os.path.join(pasta, "frase.wav"), faixa=0)
        with wave.open(wav) as arquivo:
            amostras = array.array("h")
            amostras.frombytes(arquivo.readframes(arquivo.getnframes()))
            return amostras, arquivo.getframerate()


def rms_db(sinal, t, janela_s=JANELA_S):
    amostras, taxa = sinal
    de = max(0, int((t - janela_s / 2) * taxa))
    ate = min(len(amostras), int((t + janela_s / 2) * taxa))
    trecho = amostras[de:ate]
    if not trecho:
        return PISO_DB
    quadrado = sum(a * a for a in trecho) / len(trecho)
    return 20 * math.log10(math.sqrt(quadrado) / 32768) if quadrado else PISO_DB


def mediana_da_fala(sinal, whisper):
    medidas = []
    for palavra in whisper:
        t = palavra["inicio"]
        while t <= palavra["fim"]:
            medidas.append(rms_db(sinal, t))
            t += PASSO_S * 2
    return statistics.median(medidas) if medidas else None


def distancia_da_borda(whisper, t):
    for palavra in whisper:
        if palavra["inicio"] < t < palavra["fim"]:
            return min(t - palavra["inicio"], palavra["fim"] - t)
    return None


def defeitos_do_corte(whisper, sinal, mediana, t):
    defeitos = []
    fundo = distancia_da_borda(whisper, t)
    if fundo is not None and fundo > BORDA_S:
        defeitos.append(f"cai {fundo * 1000:.0f} ms dentro de uma palavra (o limite é {BORDA_S * 1000:.0f} ms)")
    nivel = rms_db(sinal, t)
    if nivel > mediana - ABAIXO_DA_FALA_DB:
        defeitos.append(f"está a {mediana - nivel:.1f} dB abaixo da fala, e o mínimo é {ABAIXO_DA_FALA_DB:.0f} dB")
    return defeitos


def cortes_em_voz(frase, sinal):
    whisper, cortes = frase.get("whisper") or [], frase["cortes"]
    mediana = mediana_da_fala(sinal, whisper)
    if mediana is None:
        return {}
    achados = {}
    for i, corte in enumerate(cortes):
        defeitos = defeitos_do_corte(whisper, sinal, mediana, corte)
        if defeitos:
            achados[i] = defeitos
    return achados


def _forma(texto):
    return re.sub(r"[^a-z0-9]", "", texto.lower())


def alinhar(palavras, whisper):
    de_cada = [None] * len(palavras)
    a, b = [_forma(p["t"]) for p in palavras], [_forma(p["t"]) for p in whisper]
    for tipo, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tipo not in ("equal", "replace"):
            continue
        for k in range(i1, i2):
            par = j1 + (k - i1) if i2 - i1 == j2 - j1 else None
            de_cada[k] = (par, par) if par is not None else (j1, j2 - 1)
    return de_cada


def _tempo(palavras, whisper, alinhadas, k):
    if alinhadas[k] is not None:
        return whisper[alinhadas[k][0]]["inicio"], whisper[alinhadas[k][1]]["fim"]
    return palavras[k]["inicio"], palavras[k]["fim"]


def _vao(palavras, whisper, alinhadas, i):
    fim_de_a = _tempo(palavras, whisper, alinhadas, i - 1)[1]
    inicio_de_b = _tempo(palavras, whisper, alinhadas, i)[0]
    return min(fim_de_a, inicio_de_b), max(fim_de_a, inicio_de_b)


def corte_no_vao(sinal, whisper, de, ate):
    meio = (de + ate) / 2
    passos = round((ate - de + 2 * (BORDA_S - MARGEM_S)) / PASSO_S)
    candidatos = [de - BORDA_S + MARGEM_S + k * PASSO_S for k in range(passos + 1)]
    candidatos = [t for t in candidatos if (distancia_da_borda(whisper, t) or 0) <= BORDA_S - MARGEM_S]
    return round(min(candidatos or [meio], key=lambda t: (round(rms_db(sinal, t), 2), abs(t - meio))), 3)


def cortes_do_vao(frase, sinal, folga_s, duracao):
    ps, whisper = frase["palavras"], frase.get("whisper") or []
    alinhadas = alinhar(ps, whisper)
    inicio = min([ps[0]["inicio"]] + [w["inicio"] for w in whisper[:1]])
    fim = max([ps[-1]["fim"]] + [w["fim"] for w in whisper[-1:]])
    cortes = [round(max(0.0, inicio - folga_s), 3)]
    for i in range(1, len(ps)):
        corte = corte_no_vao(sinal, whisper, *_vao(ps, whisper, alinhadas, i))
        cortes.append(max(corte, round(cortes[-1] + 0.001, 3)))
    cortes.append(round(min(duracao, fim + folga_s), 3))
    return cortes


def nivel_da_fala_do_audio(sinal):
    amostras, taxa = sinal
    medidas = [rms_db(sinal, k * PASSO_S * 2) for k in range(int(len(amostras) / taxa / (PASSO_S * 2)) + 1)]
    fala = [m for m in medidas if m > max(medidas) - ACHAR_FALA_DB]
    return statistics.median(fala)


def defeitos_do_audio_proprio(whisper, sinal):
    if not whisper:
        return ["o Whisper não ouviu palavra nenhuma neste áudio"]
    amostras, taxa = sinal
    duracao = len(amostras) / taxa
    nivel = nivel_da_fala_do_audio(sinal)
    defeitos = []
    for nome, t in (("começo", JANELA_S / 2), ("fim", duracao - JANELA_S / 2)):
        if rms_db(sinal, t) > nivel - ABAIXO_DA_FALA_DB:
            defeitos.append(f"o {nome} do áudio não está em silêncio (menos de {ABAIXO_DA_FALA_DB:.0f} dB abaixo da fala): palavra cortada")
    return defeitos
