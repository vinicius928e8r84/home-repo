import hashlib
import json
import os

import numpy as np

from scripts.video import transcricao, transcricao_trechos
from scripts.video.conferir import sincronia
from scripts.video.conferir.base import LIMITES
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.conferir.vocabulario_da_fonte import com_vocabulario, formas_do_vocabulario
from scripts.video.montar.fala_final import fluxo
from scripts.video.montar.velocidade import saida, velocidade_em

TAXA = 16000
JANELA = TAXA // 200
PASSO = TAXA // 1000
MARGEM_MS = 300
FOLGA_MS = 200
CURTA_S = 0.8
COLADA_S = 0.05
SILENCIO_S = 1.0
NUCLEO_S = 0.6
BORDA_JANELA_S = 0.2
BORDA_S = 0.5
BORDA_MIN = 0.5
BORDA_VARIA_DB = 3.0


def envelope(x):
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    i = np.arange(0, len(x) - JANELA, PASSO)
    return np.maximum(10 * np.log10((c[i + JANELA] - c[i]) / JANELA + 1e-12), -34.0)


def da_fonte(fonte, de, ate):
    x, sr = sincronia.ler_trecho(fonte.mic, de, ate)
    f = sr // TAXA
    return x[: len(x) // f * f].reshape(-1, f).mean(axis=1) if f > 1 else x


def janela(q, vel):
    f0 = q["f0"] / sincronia.FPS
    ini = max(q.get("a", f0), f0) + 0.05
    fim = min(q.get("tom", q.get("b", 1e9)), (q["f0"] + q["n"]) / sincronia.FPS) - 0.05
    T0 = q["v0"] + (ini - f0) / vel
    if T0 < 0.35:
        ini += (0.35 - T0) * vel
        T0 = 0.35
    return ini, fim - ini, T0


def borda_confere(fonte, final):
    if fonte.std() < BORDA_VARIA_DB:
        return True
    return float(np.corrcoef(fonte, final)[0, 1]) >= BORDA_MIN if final.std() > 0 else False


def casa(P, peca, voz):
    vel = velocidade_em(P, peca["t"])
    s0, d, T0 = janela(peca, vel)
    if d < CURTA_S or s0 < MARGEM_MS / 1000:
        return None
    mic = da_fonte(P.fontes[peca["fonte"]], s0 - MARGEM_MS / 1000, s0 + d + MARGEM_MS / 1000)
    fim = voz[int((T0 - MARGEM_MS / 1000) * TAXA):int((T0 + d / vel + MARGEM_MS / 1000) * TAXA)]
    eo, ef = envelope(mic), envelope(fim)
    k = np.arange(int(d / vel * 1000))
    if len(ef) < MARGEM_MS + len(k) + FOLGA_MS or len(eo) < int(MARGEM_MS + k[-1] * vel) + 2:
        return None
    da_fonte_ = eo[(MARGEM_MS + k * vel).astype(int)]
    atraso, corr = sincronia.correlacao_do_som(da_fonte_, ef, FOLGA_MS)
    if corr < LIMITES["sincronia"]["correlacao_minima"] or abs(atraso) >= LIMITES["sincronia"]["maximo_ms"]:
        return False
    do_final = ef[MARGEM_MS + int(round(atraso)):][:len(k)]
    n = int(BORDA_S * 1000)
    return borda_confere(da_fonte_[:n], do_final[:n]) and borda_confere(da_fonte_[-n:], do_final[-n:])


def palavras_mapeadas(P, pecas):
    certezas = {(f.nome, w["s"], w["e"]): w.get("p") for f in P.fontes.values() for w in f.palavras}
    fps, mapeadas = P.pd.quadro.fps, []
    for w in fluxo(P, pecas):
        s = pecas[w["peca"]]
        fim_da_peca = (s["f0"] + s["n"]) / fps
        if s.get("tom") is not None:
            fim_da_peca = min(s["tom"], fim_da_peca)
        fim = max(w["t"], s["t"] + min(w["e"], fim_da_peca) - s["f0"] / fps)
        dita = {"inicio": round(saida(P, w["t"]), 3), "fim": round(saida(P, fim), 3), "palavra": w["w"], "certeza": certezas.get((s["fonte"], w["s"], w["e"]))}
        mapeadas.append((w["peca"], dita))
    return mapeadas


def pecas_que_caem(P, pecas, mapeadas, voz):
    vereditos = {i: casa(P, pecas[i], voz) for i in sorted({i for i, _ in mapeadas})}
    caem = [i for i, v in vereditos.items() if v is not True]
    contagem = {"casaram": len(vereditos) - len(caem), "whisper": len(caem), "sem_medida": sum(v is None for v in vereditos.values())}
    return caem, contagem


def identidade(P):
    palavras = {n: f.palavras for n, f in sorted(P.fontes.items())}
    texto = json.dumps([P.cfg, P.trechos, repr(P.pd), palavras], sort_keys=True, default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def trechos_a_refazer(pecas, caem):
    trechos = []
    for i in caem:
        if trechos and pecas[i]["v0"] - trechos[-1][1] < COLADA_S:
            trechos[-1][1] = pecas[i]["v1"]
        else:
            trechos.append([pecas[i]["v0"], pecas[i]["v1"]])
    return trechos


def nucleos_dos_cortes(pecas):
    cortes = [q["v0"] for p, q in zip(pecas, pecas[1:]) if p["fonte"] != q["fonte"] or abs(q["f0"] - (p["f0"] + p["n"])) > 1]
    return [[t - NUCLEO_S, t + NUCLEO_S] for t in cortes]


def unir(intervalos):
    uniao = []
    for ini, fim in sorted(intervalos):
        if uniao and ini - uniao[-1][1] < COLADA_S:
            uniao[-1][1] = max(uniao[-1][1], fim)
        else:
            uniao.append([ini, fim])
    return uniao


def dentro(palavra, nucleos):
    meio = (palavra["inicio"] + palavra["fim"]) / 2
    return any(ini <= meio < fim for ini, fim in nucleos)


def ditas_pela_fonte(P, wav, pasta, carregar_motor):
    try:
        pecas = pecas_no_video(P)
        mapeadas = palavras_mapeadas(P, pecas)
    except (OSError, ValueError, KeyError):
        return None
    if not mapeadas:
        return None
    voz = transcricao.ler_wav(wav)
    caem, contagem = pecas_que_caem(P, pecas, mapeadas, voz)
    refazer = trechos_a_refazer(pecas, caem)
    cortes = nucleos_dos_cortes(pecas)
    nucleos = refazer + cortes
    ditas = com_vocabulario([p for i, p in mapeadas if i not in caem and not dentro(p, nucleos)], formas_do_vocabulario(P))
    janelas = unir(refazer + [[max(0.0, ini - BORDA_JANELA_S), min(len(voz) / TAXA, fim + BORDA_JANELA_S)] for ini, fim in cortes])
    if janelas:
        ditas += [p for p in transcrever_juntos(carregar_motor(), voz, janelas, os.path.join(pasta, "pecas.wav")) if dentro(p, nucleos)]
    return sorted(ditas, key=lambda p: p["inicio"]), {**contagem, "cortes": len(cortes)}


def transcrever_juntos(motor, voz, trechos, caminho):
    pedacos, inicios, atual = [], [], 0.0
    silencio = np.zeros(int(SILENCIO_S * TAXA), np.float32)
    for ini, fim in trechos:
        x = voz[int(ini * TAXA):int(fim * TAXA)]
        inicios.append((atual, atual + len(x) / TAXA, ini))
        pedacos += [x, silencio]
        atual += len(x) / TAXA + SILENCIO_S
    transcricao_trechos.gravar_wav(caminho, np.concatenate(pedacos))
    ditas = []
    for p in transcricao.transcrever(motor, caminho, 0.0):
        meio = (p["inicio"] + p["fim"]) / 2
        de, ate, ini = next(((d, a, i) for d, a, i in inicios if meio < a + SILENCIO_S / 2), inicios[-1])
        ditas.append({**p, "inicio": round(p["inicio"] - de + ini, 3), "fim": round(p["fim"] - de + ini, 3)})
    return ditas
