import numpy as np

from scripts.video.montar.audio import gravar_wav, ler_musica, ler_wav, lufs, repetir, sem_silencio_no_fim

SR = 48000
FUSAO_S, ENTRADA_S, ALVO_LUFS = 8.0, 2.0, -14.0
AGUDO_HZ, GRAVE_HZ = 6000, 110
JANELA = SR // 100
ABAIXO_DA_FALA_DB, PISO_DB = 34.0, -60.0


def prateleira(x, f0, db, alta):
    from scipy.signal import sosfilt

    ganho, w = 10 ** (db / 40), 2 * np.pi * f0 / SR
    c, r = np.cos(w), np.sqrt(2 * ganho) * np.sin(w)
    s = 1 if alta else -1
    soma, resto = ganho + 1, ganho - 1
    b = [ganho * (soma + s * resto * c + r), -2 * s * ganho * (resto + s * soma * c), ganho * (soma + s * resto * c - r)]
    a = [soma - s * resto * c + r, 2 * s * (resto - s * soma * c), soma - s * resto * c - r]
    return sosfilt([[*(k / a[0] for k in b), *(k / a[0] for k in a)]], x, axis=0)


def no_tamanho(path, n):
    x = ler_wav(path)[:n].astype(np.float32)
    return np.pad(x, ((0, n - len(x)), (0, 0)))


def quanto_de_cada(som, musica, voz):
    def vezes(a, b):
        return float(np.einsum("i,i->", a, b, dtype=np.float64))

    cruzado = vezes(musica, voz)
    pares = [[vezes(musica, musica), cruzado], [cruzado, vezes(voz, voz)]]
    return np.linalg.lstsq(np.array(pares), np.array([vezes(musica, som), vezes(voz, som)]), rcond=None)[0]


def sem_a_musica(trab, n, timbre=None):
    som, musica, voz = (no_tamanho(trab / nome, n) for nome in ("som.wav", "musica.wav", "voz-pronta.wav"))
    voz = voz[:, :1]
    da_musica, da_voz = quanto_de_cada(som[:, 0], musica[:, 0], voz[:, 0])
    limpo = som - np.float32(da_musica) * musica
    if timbre:
        crua = np.float32(da_voz) * voz
        nova = prateleira(prateleira(crua, AGUDO_HZ, timbre[0], True), GRAVE_HZ, timbre[1], False)
        limpo = limpo + (nova - crua).astype(np.float32)
    return limpo, abs(da_musica) * float(np.sqrt((musica ** 2).mean())), voz[:, 0]


def nivel(voz):
    n = len(voz) // JANELA
    return 20 * np.log10(np.sqrt((voz[: n * JANELA].reshape(n, JANELA) ** 2).mean(axis=1)) + 1e-6)


def silencio_na_ponta(voz, no_fim):
    db = nivel(voz)
    fala = np.flatnonzero(db > max(float(np.percentile(db, 97)) - ABAIXO_DA_FALA_DB, PISO_DB))
    if not len(fala):
        return len(db) / 100
    return float(len(db) - 1 - fala[-1] if no_fim else fala[0]) / 100


def pausas(vozes):
    return [silencio_na_ponta(a, True) + silencio_na_ponta(b, False) for a, b in zip(vozes, vozes[1:])]


def musica_inteira(arquivo, total, adianta_s):
    adianta = round(adianta_s * SR)
    base = sem_silencio_no_fim(ler_musica(arquivo, SR, total / SR))
    if not len(base):
        raise ValueError(f"a musica {arquivo} esta vazia")
    return repetir(base, total + adianta, SR, FUSAO_S)[adianta:].astype(np.float32)


def misturar(limpos, volumes, musica, destino):
    tamanhos = [len(x) for x in limpos]
    total = sum(tamanhos)
    ganho = sum(v * n for v, n in zip(volumes, tamanhos)) / total / float(np.sqrt((musica ** 2).mean()))
    t = np.arange(total) / SR
    fades = (np.clip(t / ENTRADA_S, 0, 1) * np.clip((total / SR - t) / ENTRADA_S, 0, 1)).astype(np.float32)
    musica *= (np.float32(ganho) * fades)[:, None]
    mix = np.concatenate(limpos)
    mix += musica
    gravar_wav(destino, mix, SR)
    mix *= 10 ** ((ALVO_LUFS - lufs(destino)) / 20)
    gravar_wav(destino, mix, SR)
    return float(np.abs(mix).max())
