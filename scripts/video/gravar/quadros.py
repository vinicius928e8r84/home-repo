import json
import os
import re
import subprocess
import tempfile

import numpy

from scripts.video.gravar.base import LIMITES, ErroDaGravacao, certo, errado

TOMADA = LIMITES["tomada"]
LARGURA_DA_AMOSTRA, ALTURA_DA_AMOSTRA = 64, 36
PASSO_DA_AMOSTRA_S = 2
PRETO = re.compile(r"black_start:(\S+) black_end:(\S+) black_duration:(\S+)")
PARADO = re.compile(r"freeze_(start|end): (\S+)")


def sondar(arquivo):
    comando = [
        "nice", "-n", "19", "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,start_time,duration:format=duration", "-of", "json", arquivo,
    ]
    resposta = subprocess.run(comando, capture_output=True, text=True, check=False)
    try:
        dados = json.loads(resposta.stdout)
        return {"duracao": float(dados["format"]["duration"]), "faixas": dados["streams"]}
    except (ValueError, KeyError):
        raise ErroDaGravacao(f"o ffprobe não abriu {arquivo}: {resposta.stderr.strip() or 'arquivo sem duração'}") from None


def comando_da_varredura(arquivo, destino):
    c = TOMADA["camera_regiao"]
    recorte = f"crop=iw*{c['largura']}:ih*{c['altura']}:iw*{c['x']}:ih*{c['y']}"
    grafo = (
        f"[0:v]split=3[a][c][b];[a]blackdetect=d={TOMADA['preto_s']}:pix_th=0.1[x];"
        f"[c]{recorte},freezedetect=n=-60dB:d={TOMADA['parado_s']}[z];"
        f"[b]fps=1/{PASSO_DA_AMOSTRA_S},scale={LARGURA_DA_AMOSTRA}:{ALTURA_DA_AMOSTRA},format=gray[y]"
    )
    return [
        "nice", "-n", "19", "ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info", "-threads", "2",
        "-i", arquivo, "-filter_complex", grafo,
        "-map", "[x]", "-f", "null", "-", "-map", "[z]", "-f", "null", "-", "-map", "[y]", "-f", "rawvideo", "-pix_fmt", "gray", destino,
    ]


def trechos_parados(texto, duracao):
    trechos, inicio = [], None
    for tipo, valor in PARADO.findall(texto):
        if tipo == "start":
            inicio = float(valor)
        elif inicio is not None:
            trechos.append((inicio, float(valor) - inicio))
            inicio = None
    return trechos + ([(inicio, duracao - inicio)] if inicio is not None else [])


def varrer(arquivo, duracao):
    with tempfile.TemporaryDirectory(prefix="gravar-") as pasta:
        destino = os.path.join(pasta, "amostras.raw")
        resposta = subprocess.run(comando_da_varredura(arquivo, destino), capture_output=True, text=True, check=False)
        if resposta.returncode != 0 or not os.path.exists(destino):
            raise ErroDaGravacao(f"o ffmpeg não leu o vídeo de {arquivo}: {(resposta.stderr.strip().splitlines() or ['sem saída'])[-1]}")
        bruto = numpy.fromfile(destino, dtype=numpy.uint8)
    tamanho = LARGURA_DA_AMOSTRA * ALTURA_DA_AMOSTRA
    quadros = bruto[: len(bruto) // tamanho * tamanho].reshape(-1, ALTURA_DA_AMOSTRA, LARGURA_DA_AMOSTRA)
    pretos = [(float(i), float(d)) for i, _, d in PRETO.findall(resposta.stderr)]
    return {"pretos": pretos, "parados": trechos_parados(resposta.stderr, duracao), "amostras": quadros}


def sem_preto_nem_parado(varredura):
    pretos, parados = varredura["pretos"], varredura["parados"]
    if pretos:
        quando = ", ".join(f"{i:.1f} s por {d:.1f} s" for i, d in pretos[:3])
        return errado("preto", f"quadro preto em {quando}", "o OBS perdeu a fonte: confira a captura da janela e a câmera, e regrave")
    if parados:
        quando = ", ".join(f"{i:.1f} s por {d:.1f} s" for i, d in parados[:3])
        return errado("parado", f"câmera parada em {quando}", "a câmera travou ou o OBS congelou: reabra a fonte da câmera e regrave")
    return certo("imagem", "sem quadro preto nem imagem parada")


def faixas_de(sonda, tipo):
    return [f for f in sonda["faixas"] if f.get("codec_type") == tipo]


def numero(faixa, campo, padrao):
    try:
        return float(faixa[campo])
    except (KeyError, ValueError):
        return padrao


def sincronia(sonda, faixa_da_voz):
    videos, audios = faixas_de(sonda, "video"), faixas_de(sonda, "audio")
    if not videos or len(audios) <= faixa_da_voz:
        return errado("sincronia", "o arquivo não tem vídeo e a faixa da voz", "confira as faixas de áudio do OBS: a voz precisa estar na segunda")
    video, voz = videos[0], audios[faixa_da_voz]
    inicio = abs(numero(video, "start_time", 0.0) - numero(voz, "start_time", 0.0))
    fim = abs(numero(video, "duration", sonda["duracao"]) - numero(voz, "duration", sonda["duracao"]))
    if inicio <= TOMADA["sincronia_s"] and fim <= TOMADA["fim_das_faixas_s"]:
        return certo("sincronia", f"voz e imagem começam com {inicio * 1000:.0f} ms de diferença e acabam com {fim * 1000:.0f} ms")
    return errado("sincronia", f"voz e imagem começam com {inicio * 1000:.0f} ms de diferença e acabam com {fim * 1000:.0f} ms", "o OBS desalinhou as faixas: reinicie o OBS e regrave")


def referencia_em_cinza(caminho):
    from PIL import Image

    imagem = Image.open(caminho).convert("L").resize((LARGURA_DA_AMOSTRA, ALTURA_DA_AMOSTRA))
    return numpy.asarray(imagem, dtype=numpy.float32)


def correlacoes(amostras, referencia):
    base = referencia - referencia.mean()
    norma_base = numpy.sqrt((base ** 2).sum())
    achadas = []
    for quadro in amostras.astype(numpy.float32):
        centrado = quadro - quadro.mean()
        norma = numpy.sqrt((centrado ** 2).sum())
        achadas.append(float((centrado * base).sum() / (norma * norma_base)) if norma and norma_base else 0.0)
    return achadas


def tela_esperada(amostras, caminho_da_referencia):
    try:
        referencia = referencia_em_cinza(caminho_da_referencia)
    except OSError as erro:
        return errado("tela", f"não abri a tela de referência {caminho_da_referencia}: {erro}", "guarde a tela com checar-antes --guardar-tela")
    if len(amostras) == 0:
        return errado("tela", "nenhum quadro para comparar com a tela esperada", "o vídeo está vazio: regrave")
    boas = [c for c in correlacoes(amostras, referencia) if c >= TOMADA["tela_correlacao_minima"]]
    pct = 100 * len(boas) / len(amostras)
    if pct >= TOMADA["tela_quadros_minimos_pct"]:
        return certo("tela", f"a tela esperada aparece em {pct:.0f}% dos quadros")
    return errado("tela", f"a tela esperada aparece em só {pct:.0f}% dos quadros (o mínimo é {TOMADA['tela_quadros_minimos_pct']:g}%)", "o OBS gravou outra cena: volte para a cena da tomada e regrave")
