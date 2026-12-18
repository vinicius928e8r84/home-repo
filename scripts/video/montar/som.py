import wave

import numpy as np

from scripts.video.montar.audio import gerar_musica, gerar_whoosh, gravar_wav, ler_wav, lufs
from scripts.video.montar.base import FF, ErroDeMontagem, caminho_de, dizer, rodar
from scripts.video.montar.emenda import SILENCIO_DIGITAL, borda_da_cabeca, borda_do_tom, conferir_cabeca, conferir_recorte, rampa
from scripts.video.montar.plano import plano, quietos
from scripts.video.montar.tempo import inicio_das_cenas
from scripts.video.montar.velocidade import filtro_de_voz, saida, uniforme

def _microfones(P):
    sr = P.pd.quadro.amostragem
    mics = {}
    for nome, f in P.fontes.items():
        with wave.open(str(f.mic), "rb") as w:
            if not (w.getframerate() == sr and w.getnchannels() == 1 and w.getsampwidth() == 2):
                raise ErroDeMontagem(f"{f.mic}: o microfone precisa ser mono, 16 bits, {sr} Hz")
            nf = w.getnframes()
        mics[nome] = np.memmap(f.mic, dtype="<i2", mode="r", offset=f.mic.stat().st_size - nf * 2, shape=(nf,))
    return mics


def _nota_do_silencio(db, perto):
    def nota(q):
        return (round(float(db[int(round(q[0] * 100)):int(round(q[1] * 100))].max()) / 3), abs((q[0] + q[1]) / 2 - perto))
    return nota


def tom_de_sala(P, f, mic, trecho):
    perto, n = trecho
    sr, tz = P.pd.quadro.amostragem, P.pd.som.tom_de_sala
    dur = n / sr + tz.folga
    audivel = np.where(f.db > SILENCIO_DIGITAL, f.db, np.inf)
    for raio in tz.raios:
        janela = (max(0.0, perto - raio), perto + raio)
        qs = quietos(audivel, f.limiar, janela, dur)
        if qs:
            break
    if not qs:
        if quietos(f.db, f.limiar, janela, dur):
            raise ErroDeMontagem(f"{f.nome}: perto de {perto:.2f} s so ha silencio digital (abaixo de {SILENCIO_DIGITAL:.0f} dB), que nao serve de tom de sala")
        raise ErroDeMontagem(f"{f.nome}: nao ha {dur:.2f} s de silencio para servir de tom de sala")
    qa, qb = min(qs, key=_nota_do_silencio(f.db, perto))
    i = int(((qa + qb) / 2) * sr) - n // 2
    return np.array(mic[i:i + n], dtype=np.float32) / 32768


def _completar_com_tom(P, p, mic, x):
    i0, larg = borda_do_tom(P, p, len(x))
    if i0 >= len(x):
        return
    sala = tom_de_sala(P, P.fontes[p["fonte"]], mic, (p["tom"], larg + len(x) - i0))
    r = rampa(larg)
    x[i0 - larg:i0] = x[i0 - larg:i0] * (1 - r) + sala[:larg] * r
    x[i0:] = sala[larg:]


def _completar_cabeca(P, p, mic, x):
    i1, larg = borda_da_cabeca(P, p, len(x))
    if i1 <= 0:
        return
    sala = tom_de_sala(P, P.fontes[p["fonte"]], mic, (p["tom_ini"], i1 + larg))
    r = rampa(larg)
    x[i1:i1 + larg] = sala[i1:] * (1 - r) + x[i1:i1 + larg] * r
    x[:i1] = sala[:i1]


def _peca_de_voz(P, p, mic):
    q = P.pd.quadro
    sr, fps = q.amostragem, q.fps
    spf = sr // fps
    x = np.array(mic[p["f0"] * spf:(p["f0"] + p["n"]) * spf], dtype=np.float32) / 32768
    x = np.pad(x, (0, p["n"] * spf - len(x)))
    if "tom" in p:
        _completar_com_tom(P, p, mic, x)
    if "tom_ini" in p:
        _completar_cabeca(P, p, mic, x)
    ia = int(round((p["a"] - p["f0"] / fps) * sr)) if "a" in p else 0
    ib = max(int(round((p["b"] - p["f0"] / fps) * sr)), ia + 1) if "b" in p else len(x)
    k = np.arange(len(x))
    x *= np.clip((k - ia) / (P.pd.som.rampa_entra * sr), 0, 1) * np.clip((ib - k) / (P.pd.som.rampa_sai * sr), 0, 1)
    return x


def _forca_da_peca(x, limiar):
    q = x[: len(x) // 480 * 480].reshape(-1, 480)
    e = (q ** 2).mean(axis=1)
    return e[10 * np.log10(e + 1e-12) > limiar + 8] if len(e) else e


def _cortar_o_microfone(P, segs):
    mics = _microfones(P)
    partes, forca = [], {}
    for p in segs:
        x = _peca_de_voz(P, p, mics[p["fonte"]])
        if "tom_ini" in p:
            m = conferir_cabeca(P, p, x, mics[p["fonte"]])
            dizer(f"recorte interno do trecho {p['k'] + 1}, cabeca: tom de sala em {m['tom']:.1f} dB, a sala em volta em {m['sala']:.1f} dB; "
                  f"maior degrau na emenda {m['emenda']:.4f}, aceito {m['aceito']:.4f}")
        if "tom" in p and (P.trechos[p["k"]].get("recorte") or P.trechos[p["k"]].get("cortar")):
            m = conferir_recorte(P, p, x, mics[p["fonte"]])
            dizer(f"recorte por dentro do trecho {p['k'] + 1}: tom de sala em {m['tom']:.1f} dB, a sala em volta em {m['sala']:.1f} dB; "
                  f"maior degrau na emenda {m['emenda']:.4f}, aceito {m['aceito']:.4f}")
        partes.append(x)
        fala = _forca_da_peca(x, P.fontes[p["fonte"]].limiar)
        a = forca.setdefault(p["k"], [0.0, 0])
        a[0] += float(fala.sum())
        a[1] += len(fala)
    return partes, forca


def _voz_cortada(P, segs, total):
    sm = P.pd.som
    partes, forca = _cortar_o_microfone(P, segs)
    ganhos = {k: float(np.clip(sm.nivel_alvo - 10 * np.log10(s / max(1, c) + 1e-12), sm.ganho_minimo, sm.ganho_maximo)) for k, (s, c) in forca.items()}
    voz = np.concatenate([x * 10 ** (ganhos[p["k"]] / 20) for x, p in zip(partes, segs)])
    if len(voz) != round(total * P.pd.quadro.amostragem):
        raise ErroDeMontagem(f"a voz cortada tem {len(voz)} amostras e o plano pede {total * P.pd.quadro.amostragem}")
    return voz, ganhos


def _tratar_e_acelerar(P, arquivos, segs, amostras):
    cortada, tratada = arquivos
    sm, sr, fios = P.pd.som, P.pd.quadro.amostragem, str(P.pd.codificacao.fios)
    u = uniforme(P)
    se = ["-af", f"{sm.tratar},atempo={u}"] if u is not None else ["-filter_complex", filtro_de_voz(P, segs, amostras), "-map", "[o]"]
    return rodar(FF + ["-y", "-threads", fios, "-i", str(cortada)] + se + ["-ar", str(sr), "-ac", "1", "-c:a", "pcm_f32le", str(tratada)]).returncode


def _voz_pronta(P, voz, n, segs):
    sm, sr, fios = P.pd.som, P.pd.quadro.amostragem, str(P.pd.codificacao.fios)
    cortada, tratada, pronta = P.trab / "voz-cortada.wav", P.trab / "voz-tratada.wav", P.trab / "voz-pronta.wav"
    gravar_wav(cortada, voz, sr)
    if _tratar_e_acelerar(P, (cortada, tratada), segs, len(voz)):
        raise ErroDeMontagem("falhou a voz")
    ganho = sm.lufs_antes_do_limite - lufs(tratada)
    if rodar(FF + ["-y", "-threads", fios, "-i", str(tratada), "-af", f"volume={ganho:.2f}dB,{sm.limite}", "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(pronta)]).returncode:
        raise ErroDeMontagem("falhou o limitador")
    tratada.unlink()
    v = ler_wav(pronta)[:, 0]
    return np.pad(v, (0, max(0, n - len(v))))[:n] * 10 ** ((sm.lufs_voz - lufs(pronta)) / 20)


def _musica(P, dur, n):
    sm, sr = P.pd.som, P.pd.quadro.amostragem
    ext = P.cfg.get("musica")
    mus = ler_wav(caminho_de(P.raiz, ext)) if ext else gerar_musica(dur, sr, sm.musica)
    if mus.shape[1] == 1:
        mus = np.repeat(mus, 2, axis=1)
    mus = np.pad(mus, ((0, max(0, n - len(mus))), (0, 0)))[:n]
    if ext:
        tt = np.arange(n) / sr
        mus = mus * (np.clip(tt / sm.musica.entra, 0, 1) * np.clip((dur - tt) / sm.musica.sai, 0, 1))[:, None]
    gravar_wav(P.trab / "musica.wav", mus, sr)
    return mus * 10 ** ((sm.lufs_musica - lufs(P.trab / "musica.wav")) / 20)


def _whooshes(P, segs, mix):
    sm, sr = P.pd.som, P.pd.quadro.amostragem
    wh = gerar_whoosh(sr) * sm.whoosh_pico
    ini = inicio_das_cenas(segs)
    trocas = [saida(P, ini[c]) for c in sorted(ini)[1:]]
    for t in trocas:
        i = max(0, int((t - sm.whoosh_antes) * sr))
        s = wh[: len(mix) - i]
        mix[i:i + len(s)] += s
    return trocas


def som(P):
    segs, total = plano(P)
    sm, sr = P.pd.som, P.pd.quadro.amostragem
    P.trab.mkdir(parents=True, exist_ok=True)
    dur = saida(P, total)
    n = int(round(dur * sr))
    voz, ganhos = _voz_cortada(P, segs, total)
    v = _voz_pronta(P, voz, n, segs)
    mus = _musica(P, dur, n)
    mix = np.stack([v, v], axis=1) * sm.voz_no_mix + mus
    trocas = _whooshes(P, segs, mix)
    arq = P.trab / "som.wav"
    gravar_wav(arq, mix, sr)
    mix *= 10 ** ((sm.lufs_final - lufs(arq)) / 20)
    pico = float(np.abs(mix).max())
    if not pico < sm.pico_maximo:
        raise ErroDeMontagem(f"pico {pico:.2f}: o limitador da voz nao segurou")
    gravar_wav(arq, mix, sr)
    dizer(f"{arq}: {dur:.2f} s, {len(trocas)} whooshes, pico {20 * np.log10(pico):.1f} dBFS, {lufs(arq)} LUFS; ganho por tomada de {min(ganhos.values()):+.1f} a {max(ganhos.values()):+.1f} dB")
