import glob
import math
import os
import re
import subprocess

import cv2
import numpy as np

FFMPEG_THREADS = "2"
INTERVALO_S = 10
LARGURA_DO_QUADRO = 320
LIMIAR_DE_CORTE = 0.3
ROSTO_GRANDE = 0.14
TAXA_DO_AUDIO = 8000
JANELA_DO_AUDIO_S = 0.25
FOLGA_DA_PAUSA_S = 0.4


def rodar_ffmpeg(argumentos, **extra):
    comando = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-nostdin", "-threads", FFMPEG_THREADS] + argumentos
    return subprocess.run(comando, check=False, **extra)


def extrair_quadros(video, pasta):
    os.makedirs(pasta, exist_ok=True)
    rodar_ffmpeg(["-i", video, "-vf", f"fps=1/{INTERVALO_S},scale={LARGURA_DO_QUADRO}:-2", "-q:v", "5", os.path.join(pasta, "q%04d.jpg")],
                 capture_output=True)
    return sorted(glob.glob(os.path.join(pasta, "q*.jpg")))


def contar_cortes(video, duracao_s):
    resposta = rodar_ffmpeg(["-i", video, "-an", "-vf", f"scale=160:-2,select='gt(scene,{LIMIAR_DE_CORTE})',showinfo", "-f", "null", "-"],
                            capture_output=True, text=True)
    tempos = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", resposta.stderr)]
    minutos = duracao_s / 60 if duracao_s else None
    return {"cortes": len(tempos), "cortes_por_min": round(len(tempos) / minutos, 1) if minutos else None, "tempos_s": [round(t, 1) for t in tempos[:400]]}


def detector_de_rosto():
    return cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))


def maior_rosto(imagem, detector):
    cinza = cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY)
    achados = detector.detectMultiScale(cinza, scaleFactor=1.15, minNeighbors=6, minSize=(18, 18))
    if len(achados) == 0:
        return 0.0
    return max(largura for _, _, largura, _ in achados) / imagem.shape[1]


def faixa_de_legenda(imagem):
    altura = imagem.shape[0]
    faixa = imagem[int(altura * 0.70): int(altura * 0.95)]
    claro = np.all(faixa > 225, axis=2).mean()
    escuro = np.all(faixa < 40, axis=2).mean()
    amarelo = ((faixa[:, :, 2] > 200) & (faixa[:, :, 1] > 180) & (faixa[:, :, 0] < 90)).mean()
    return claro, escuro, amarelo


def medir_quadros(quadros):
    detector = detector_de_rosto()
    rostos, legendas = [], []
    for caminho in quadros:
        imagem = cv2.imread(caminho)
        if imagem is None:
            continue
        imagem = cv2.resize(imagem, (LARGURA_DO_QUADRO, int(imagem.shape[0] * LARGURA_DO_QUADRO / imagem.shape[1])))
        rostos.append(maior_rosto(imagem, detector))
        claro, escuro, amarelo = faixa_de_legenda(imagem)
        legendas.append(0.004 < claro < 0.16 and 0.02 < escuro < 0.7 or amarelo > 0.004)
    n = len(rostos)
    if not n:
        return {"quadros": 0}
    grande = sum(1 for r in rostos if r >= ROSTO_GRANDE)
    pequeno = sum(1 for r in rostos if 0 < r < ROSTO_GRANDE)
    return {"quadros": n, "rosto_grande_pct": round(100 * grande / n), "rosto_pequeno_pct": round(100 * pequeno / n),
            "sem_rosto_pct": round(100 * (n - grande - pequeno) / n), "legenda_provavel_pct": round(100 * sum(legendas) / n)}


def decibeis(valor):
    return 20 * math.log10(valor) if valor > 1e-6 else -120.0


def energia_do_audio(video):
    comando = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-nostdin", "-threads", FFMPEG_THREADS, "-i", video, "-vn", "-ac", "1",
               "-ar", str(TAXA_DO_AUDIO), "-f", "s16le", "-"]
    janela = int(TAXA_DO_AUDIO * JANELA_DO_AUDIO_S)
    niveis, resto = [], b""
    with subprocess.Popen(comando, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as processo:
        while True:
            bloco = processo.stdout.read(janela * 2 * 400)
            if not bloco:
                break
            resto += bloco
            usaveis = len(resto) // (janela * 2) * (janela * 2)
            dados = np.frombuffer(resto[:usaveis], dtype=np.int16).astype(np.float32) / 32768
            resto = resto[usaveis:]
            if dados.size:
                niveis += [decibeis(float(np.sqrt(np.mean(f ** 2)))) for f in dados.reshape(-1, janela)]
    return niveis


def medir_fundo(niveis, palavras):
    if not niveis or not palavras:
        return {"fundo_db": None, "fala_db": None}
    tempos = np.array([p["t"] for p in palavras])
    na_fala, na_pausa = [], []
    for i, nivel in enumerate(niveis):
        t = i * JANELA_DO_AUDIO_S
        perto = np.any((tempos > t - FOLGA_DA_PAUSA_S) & (tempos < t + JANELA_DO_AUDIO_S + FOLGA_DA_PAUSA_S))
        (na_fala if perto else na_pausa).append(nivel)
    fundo = float(np.median(na_pausa)) if len(na_pausa) >= 8 else None
    fala = float(np.median(na_fala)) if na_fala else None
    saida = {"fundo_db": round(fundo, 1) if fundo is not None else None, "fala_db": round(fala, 1) if fala is not None else None,
             "janelas_de_pausa": len(na_pausa)}
    saida["fundo_menos_fala_db"] = round(fundo - fala, 1) if fundo is not None and fala is not None else None
    saida["musica_provavel"] = bool(saida["fundo_menos_fala_db"] is not None and saida["fundo_menos_fala_db"] > -32)
    return saida


def analisar(video, duracao_s, palavras, pasta_quadros):
    quadros = extrair_quadros(video, pasta_quadros)
    return {"cortes": contar_cortes(video, duracao_s), "imagem": medir_quadros(quadros), "audio": medir_fundo(energia_do_audio(video), palavras),
            "n_quadros": len(quadros)}
