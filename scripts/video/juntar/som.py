import json
import wave
from typing import NamedTuple

import numpy as np

from scripts.video.montar.audio import amostras, lufs
from scripts.video.montar.padrao import ARQUIVO as PADRAO

SR = 48000
BLOCO = 10 * SR
FUSAO_S, ENTRADA_S, ALVO_LUFS = 8.0, 2.0, -14.0
AGUDO_HZ, GRAVE_HZ = 6000, 110
JANELA = SR // 100
ABAIXO_DA_FALA_DB, PISO_DB = 34.0, -60.0
MUDO = 0.002
FOLGA_QUADROS = 2
PECAS = ("som.wav", "musica.wav", "voz-pronta.wav")


class Parte(NamedTuple):
    trab: object
    n: int
    da_musica: float
    da_voz: float
    volume: float
    niveis: np.ndarray
    timbre: tuple | None


def prateleira(f0, db, alta):
    ganho, w = 10 ** (db / 40), 2 * np.pi * f0 / SR
    c, r = np.cos(w), np.sqrt(2 * ganho) * np.sin(w)
    s = 1 if alta else -1
    soma, resto = ganho + 1, ganho - 1
    b = [ganho * (soma + s * resto * c + r), -2 * s * ganho * (resto + s * soma * c), ganho * (soma + s * resto * c - r)]
    a = [soma - s * resto * c + r, 2 * s * (resto - s * soma * c), soma - s * resto * c - r]
    return [*(k / a[0] for k in b), *(k / a[0] for k in a)]


def ler(w, m):
    return np.frombuffer(w.readframes(m), dtype="<i2").astype(np.float32).reshape(-1, w.getnchannels()) / 32768


def blocos(path, n):
    with wave.open(str(path)) as w:
        for i in range(0, n, BLOCO):
            m = min(BLOCO, n - i)
            x = ler(w, m)
            yield np.pad(x, ((0, m - len(x)), (0, 0)))


def conferir_pecas(parte):
    n = round(parte["quadros"] * SR / parte["fps"])
    for nome in PECAS:
        with wave.open(str(parte["trab"] / nome)) as w:
            if w.getframerate() != SR or abs(w.getnframes() - n) > FOLGA_QUADROS * SR / parte["fps"]:
                raise ValueError(f"{parte['nome']}: o {nome} tem {w.getnframes() / w.getframerate():.2f} s a {w.getframerate()} Hz e o video tem {n / SR:.2f} s; monte a parte de novo")
    return n


def medir(trab, n, timbre=None):
    pares, com_som, musica_ao_quadrado, niveis = np.zeros((2, 2)), np.zeros(2), 0.0, []
    for som, musica, voz in zip(*(blocos(trab / nome, n) for nome in PECAS)):
        lados = np.stack([musica[:, 0], voz[:, 0]]).astype(np.float64)
        pares += lados @ lados.T
        com_som += lados @ som[:, 0].astype(np.float64)
        musica_ao_quadrado += float((musica.astype(np.float64) ** 2).sum()) / musica.shape[1]
        niveis.append(nivel(voz[:, 0]))
    da_musica, da_voz = np.linalg.lstsq(pares, com_som, rcond=None)[0]
    return Parte(trab, n, da_musica, da_voz, abs(da_musica) * (musica_ao_quadrado / n) ** 0.5, np.concatenate(niveis), timbre)


def sem_a_musica(parte):
    if parte.timbre:
        from scipy.signal import sosfilt

        filtro = np.array([prateleira(AGUDO_HZ, parte.timbre[0], True), prateleira(GRAVE_HZ, parte.timbre[1], False)])
        estado = np.zeros((len(filtro), 2, 1))
    for som, musica, voz in zip(*(blocos(parte.trab / nome, parte.n) for nome in PECAS)):
        limpo = som - np.float32(parte.da_musica) * musica
        if parte.timbre:
            crua = np.float32(parte.da_voz) * voz[:, :1]
            nova, estado = sosfilt(filtro, crua, axis=0, zi=estado)
            limpo = limpo + (nova - crua).astype(np.float32)
        yield limpo


def nivel(voz):
    n = len(voz) // JANELA
    return 20 * np.log10(np.sqrt((voz[: n * JANELA].reshape(n, JANELA) ** 2).mean(axis=1)) + 1e-6)


def silencio_na_ponta(db, no_fim):
    fala = np.flatnonzero(db > max(float(np.percentile(db, 97)) - ABAIXO_DA_FALA_DB, PISO_DB))
    if not len(fala):
        return len(db) / 100
    return float(len(db) - 1 - fala[-1] if no_fim else fala[0]) / 100


def pausas(partes):
    return [silencio_na_ponta(a.niveis, True) + silencio_na_ponta(b.niveis, False) for a, b in zip(partes, partes[1:])]


class Musica:
    def __init__(self, arquivo, precisa):
        self.w = wave.open(str(arquivo))
        self.tamanho = self.sem_silencio_no_fim(min(self.w.getnframes(), precisa))
        if not self.tamanho:
            self.w.close()
            raise ValueError("a musica esta vazia")
        self.fusao = min(int(FUSAO_S * SR), self.tamanho // 2) if self.tamanho < precisa else 0
        self.passo = self.tamanho - self.fusao
        self.ultima = max(0, -((self.tamanho - precisa) // self.passo))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.w.close()

    def trecho(self, de, m):
        self.w.setpos(de)
        return ler(self.w, m)

    def sem_silencio_no_fim(self, fim):
        while fim:
            de = max(0, fim - BLOCO)
            fortes = np.flatnonzero(np.abs(self.trecho(de, fim - de)).max(axis=1) > MUDO)
            if len(fortes):
                return de + int(fortes[-1]) + 1
            fim = de
        return 0

    def pega(self, de, m):
        saida, feito = [], 0
        while feito < m:
            volta = min((de + feito) // self.passo, self.ultima)
            onde = de + feito - volta * self.passo
            quantos = min((self.passo if volta < self.ultima else self.tamanho) - onde, m - feito)
            saida.append(self.com_fusao(onde, quantos) if volta else self.trecho(onde, quantos))
            feito += quantos
        return np.concatenate(saida)

    def com_fusao(self, onde, m):
        x = self.trecho(onde, m)
        q = min(self.fusao - onde, m)
        if q > 0:
            sobe = np.linspace(0.0, 1.0, self.fusao, dtype=np.float32)[onde:onde + q, None]
            x[:q] = self.trecho(self.passo + onde, q) * (1 - sobe) + x[:q] * sobe
        return x


def volume_da_musica(musica, total, adianta):
    soma = sum(float((musica.pega(adianta + i, min(BLOCO, total - i)).astype(np.float64) ** 2).sum()) for i in range(0, total, BLOCO))
    return (soma / 2 / total) ** 0.5


def misturar(partes, musica, adianta_s, destino):
    total, adianta = sum(p.n for p in partes), round(adianta_s * SR)
    ganho = np.float32(sum(p.volume * p.n for p in partes) / total / volume_da_musica(musica, total, adianta))

    def mistura(vezes):
        i = 0
        for parte in partes:
            for limpo in sem_a_musica(parte):
                t = np.arange(i, i + len(limpo)) / SR
                fades = (np.clip(t / ENTRADA_S, 0, 1) * np.clip((total / SR - t) / ENTRADA_S, 0, 1)).astype(np.float32)
                yield (limpo + musica.pega(adianta + i, len(limpo)) * (ganho * fades)[:, None]) * np.float32(vezes)
                i += len(limpo)

    pico = gravar(destino, mistura(1.0))
    ate_o_alvo = 10 ** ((ALVO_LUFS - lufs(destino)) / 20)
    pico, teto = pico * ate_o_alvo, json.loads(PADRAO.read_text(encoding="utf-8"))["som"]["pico_maximo"]
    if not pico < teto:
        raise ValueError(f"o som chega a pico {pico:.2f} em {ALVO_LUFS:g} LUFS e o teto e {teto}: procure um estalo no som das partes")
    gravar(destino, mistura(ate_o_alvo))
    return pico


def gravar(destino, pedacos):
    pico = 0.0
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        for x in pedacos:
            pico = max(pico, float(np.abs(x).max()))
            w.writeframes(amostras(x))
    return pico
