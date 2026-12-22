import functools
import re
import sys
import wave

import numpy as np

from scripts.video.conferir import cache
from scripts.video.conferir.base import LIMITES, TAXA, fluxo, mmss, rodar
from scripts.video.conferir.memoria import identidade_da_parte, pasta_do_cache
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.montar.velocidade import velocidade_em

REGIAO = (1400, 640, 500, 360)
FPS = 30


def envelope(x):
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    i = np.arange(0, len(x) - 240, 48)
    return np.maximum(10 * np.log10((c[i + 240] - c[i]) / 240 + 1e-12), -34.0)


def ler_trecho(caminho, de, ate):
    with wave.open(str(caminho)) as w:
        sr = w.getframerate()
        w.setpos(max(0, int(de * sr)))
        bruto = w.readframes(max(0, int((ate - de) * sr)))
    return np.frombuffer(bruto, dtype="<i2").astype(np.float32) / 32768, sr


def quadros(video, t, n):
    x, y, w, h = REGIAO
    cmd = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "info", "-nostdin", "-threads", "2", "-ss", f"{max(t, 0):.4f}", "-copyts", "-i", str(video),
           "-an", "-frames:v", str(n), "-vf", f"showinfo,crop={w}:{h}:{x}:{y},format=gray", "-f", "rawvideo", "-"]
    r = rodar(cmd, capture_output=True)
    ids = [int(round(float(v) * FPS)) for v in re.findall(r"Parsed_showinfo.*?pts_time:([0-9.]+)", r.stderr.decode("utf-8", "replace"))][:n]
    dados = np.frombuffer(r.stdout, np.uint8)
    return ids, dados[: len(ids) * w * h].reshape(-1, h, w).astype(np.float32)


def correlacao_do_som(a, b, folga):
    a = a - a.mean()
    saida = []
    for lag in range(-folga, folga + 1):
        x = b[300 + lag:300 + lag + len(a)]
        x = x - x.mean()
        saida.append(float((a * x).sum() / (np.linalg.norm(a) * np.linalg.norm(x) + 1e-9)))
    j = int(np.argmax(saida))
    frac = 0.0
    if 0 < j < len(saida) - 1:
        y0, y1, y2 = saida[j - 1:j + 2]
        frac = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
    return j - folga + frac, max(saida)


def janela_do_som(q, vel):
    f0 = q["f0"] / FPS
    ini = max(q.get("a", f0), f0) + 0.05
    fim = min(q.get("tom", q.get("b", 1e9)), (q["f0"] + q["n"]) / FPS) - 0.05
    d = min(3.0, fim - ini)
    s0 = ini + (fim - ini - d) / 2
    T0 = q["v0"] + (s0 - f0) / vel
    if T0 < 0.35:
        s0 += (0.35 - T0) * vel
        d = min(d, fim - s0)
        T0 = 0.35
    return s0, d, T0


def envelope_da_fonte(c, fonte, s0, d):
    def fazer():
        mic, _ = ler_trecho(fonte.mic, s0 - 0.3, s0 + d + 0.3)
        return envelope(mic).tolist()
    return cache.lembrar_json(pasta_do_cache(c), identidade_da_fonte(fonte), ("sincronia_mic", s0, d, assinatura_do_modulo()), fazer)


def medir_som(c, q, fonte):
    vel = velocidade_em(c.parte, q["t"])
    s0, d, T0 = janela_do_som(q, vel)
    if d < 0.8:
        return None
    eo = np.array(envelope_da_fonte(c, fonte, s0, d))
    fim = c.voz()[int((T0 - 0.3) * TAXA):int((T0 + d / vel + 0.3) * TAXA)]
    ef = envelope(fim)
    k = np.arange(int(d / vel * 1000))
    if len(ef) < 300 + len(k) + 200 or len(eo) < int(300 + k[-1] * vel) + 2:
        return None
    return correlacao_do_som(eo[(300 + k * vel).astype(int)], ef, 200)


VAO_MAXIMO_S = 12.0


def primeiro_id(t):
    return int(np.ceil(t * FPS - 1e-6))


def quadros_dos_pedidos(video, pedidos):
    ini = min(t for t, _ in pedidos)
    fim = max(t + n / FPS for t, n in pedidos)
    if fim - ini > VAO_MAXIMO_S:
        return [quadros(video, t, n) for t, n in pedidos]
    ids, qs = quadros(video, ini, int(np.ceil((fim - ini) * FPS)) + 2)
    achados = []
    for t, n in pedidos:
        pos = [k for k, v in enumerate(ids) if v >= primeiro_id(t)][:n]
        achados.append(([ids[k] for k in pos], qs[pos]))
    return achados


def escolha_do_quadro(esperado, io, qo, qs):
    erro = [float(((x - qs[0]) ** 2).mean()) for x in qo]
    j = int(np.argmin(erro))
    ordem = sorted(erro)
    if ordem[1] >= 2.5 * ordem[0] + 1.0:
        return -(io[j] - esperado) / FPS
    return None


def quadros_da_fonte(c, fonte, alvos):
    pasta, quem = pasta_do_cache(c), identidade_da_fonte(fonte)
    destinos = [cache.caminho(pasta, "sincronia_quadros", cache.chave(quem, ("sincronia_quadros", a, assinatura_do_modulo())), "npz") for a in alvos] if pasta else []
    achados = [None] * len(alvos)
    for i, d in enumerate(destinos):
        if d.is_file():
            with np.load(d, allow_pickle=False) as lido:
                achados[i] = (lido["ids"].tolist(), lido["qs"].astype(np.float32))
    faltam = [i for i, a in enumerate(achados) if a is None]
    for i, (ids, qs) in zip(faltam, quadros_dos_pedidos(fonte.video, [((alvos[i] - 4.5) / FPS, 9) for i in faltam]) if faltam else []):
        achados[i] = (ids, qs)
        if pasta:
            cache.gravar_atomico(destinos[i], lambda tmp, ids=ids, qs=qs: cache.salvar_npz(tmp, {"ids": np.array(ids, dtype=np.int64), "qs": qs.astype(np.uint8)}))
    return achados


def medir_imagem(c, q, fonte):
    vel = velocidade_em(c.parte, q["t"])
    N0s = [int(round((q["v0"] + q["n"] / FPS * fr / vel) * FPS)) for fr in (0.25, 0.5, 0.75)]
    do_video = quadros_dos_pedidos(c.video, [((N0 - 0.5) / FPS, 1) for N0 in N0s])
    vistos = [(ids, qs) for ids, qs in do_video if ids]
    esperados = [q["f0"] + (ids[0] / FPS - q["v0"]) * vel * FPS for ids, _ in vistos]
    if not vistos:
        return None
    da_fonte = quadros_da_fonte(c, fonte, [int(round(e)) for e in esperados])
    dvs = []
    for (_, qs), esperado, (io, qo) in zip(vistos, esperados, da_fonte):
        if len(io) < 5:
            continue
        passo = escolha_do_quadro(esperado, io, qo, qs)
        if passo is not None:
            dvs.append(passo / vel * 1000)
    return float(np.mean(dvs)) if dvs else None


@functools.lru_cache(maxsize=1)
def assinatura_do_modulo():
    return cache.assinatura_do_codigo(sys.modules[__name__])


def pecas_do_plano(c):
    dados = ("sincronia_plano", identidade_da_parte(c.parte), assinatura_do_modulo())
    return cache.lembrar_json(pasta_do_cache(c), [], dados, lambda: pecas_no_video(c.parte))


def escolher(c):
    segs = [s for s in pecas_do_plano(c) if s["n"] >= 60 and abs(s["zoom"] - 1.0) < 1e-6 and "cob" not in s]
    quantas = LIMITES["sincronia"]["pecas"]
    especiais = [s for s in segs if "tom" in s or "b" in s][:4]
    resto = [s for s in segs if s not in especiais]
    passo = max(1, len(resto) // max(1, quantas - len(especiais)))
    return sorted(especiais + resto[::passo][:quantas - len(especiais)], key=lambda s: s["t"])


def identidade_da_fonte(fonte):
    return [cache.identidade_do_arquivo(a) if a.is_file() else str(a) for a in (fonte.mic, fonte.video)]


def medir_pecas(c):
    saida = []
    for q in escolher(c):
        fonte = c.parte.fontes[q["fonte"]]
        som = medir_som(c, q, fonte)
        if som is None or som[1] < LIMITES["sincronia"]["correlacao_minima"]:
            continue
        saida.append({"t": q["v0"], "trecho": q["k"] + 1, "som": som[0], "corr": som[1], "imagem": medir_imagem(c, q, fonte)})
    return saida


def inicio_das_faixas(c):
    sonda = c.sonda()
    ini = {t: float((fluxo(sonda, t) or {}).get("start_time", 0.0)) for t in ("video", "audio")}
    return (ini["audio"] - ini["video"]) * 1000


def conferir_sincronia(c):
    lim = LIMITES["sincronia"]
    if c.parte is None:
        c.rel.sem_medida("sincronia", "som e imagem com menos de 40 ms de diferença", "sem a lista de cortes (--parte) não sei qual original cada peça veio")
        return
    atraso = inicio_das_faixas(c)
    c.rel.trava("sincronia", f"faixa de som começa junto com a de imagem (menos de {lim['maximo_ms']} ms)", [f"o som começa {atraso:+.0f} ms depois da imagem no arquivo (start_time das faixas)"] if abs(atraso) >= lim["maximo_ms"] else [], f"as duas faixas começam com {atraso:+.1f} ms de diferença")
    medidas = medir_pecas(c)
    diferencas = [(m, m["som"] - m["imagem"]) for m in medidas if m["imagem"] is not None]
    if not diferencas:
        c.rel.sem_medida("sincronia", "som e imagem com menos de 40 ms de diferença", "nenhuma peça deu imagem e som medidos juntos")
        return
    erros = [f"{mmss(m['t'])} (trecho {m['trecho']}): som {m['som']:+.1f} ms, imagem {m['imagem']:+.1f} ms, diferença {d:+.1f} ms" for m, d in diferencas if abs(d) >= lim["maximo_ms"]]
    maior = max(abs(d) for _, d in diferencas)
    c.rel.trava("sincronia", f"som e imagem com menos de {lim['maximo_ms']} ms de diferença", erros, f"{len(diferencas)} peças medidas contra o original, a maior diferença é {maior:.1f} ms")
