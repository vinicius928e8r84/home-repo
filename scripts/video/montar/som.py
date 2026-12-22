import wave

import numpy as np

from scripts.video.montar import corte_pausa
from scripts.video.montar.audio import gerar_musica, gerar_papel, gerar_whoosh, gravar_wav, ler_musica, ler_wav, lufs, repetir, sem_silencio_no_fim
from scripts.video.montar.base import FF, ErroDeMontagem, caminho_de, dizer, rodar
from scripts.video.montar.emenda import borda_do_tom, coladas, conferir_cabeca, conferir_recorte, rampa
from scripts.video.montar.plano import plano
from scripts.video.montar.sala import preencher_buracos, tom_de_sala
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


def _completar_com_tom(P, p, mic, x):
    i0, larg = borda_do_tom(P, p, len(x))
    if i0 >= len(x):
        return
    sala = tom_de_sala(P, P.fontes[p["fonte"]], mic, (p["tom"], larg + len(x) - i0))
    r = rampa(larg)
    x[i0 - larg:i0] = x[i0 - larg:i0] * (1 - r) + sala[:larg] * r
    x[i0:] = sala[larg:]


def _comecar_com_tom(P, p, mic, x):
    sr, fps = P.pd.quadro.amostragem, P.pd.quadro.fps
    i1 = min(len(x), max(0, int(round((p["tom_antes"] - p["f0"] / fps) * sr))))
    larg = min(int(P.pd.som.tom_de_sala.transicao * sr), i1)
    if i1 <= 0:
        return
    sala = tom_de_sala(P, P.fontes[p["fonte"]], mic, (p["tom_antes"], i1))
    r = rampa(larg)
    x[:i1 - larg] = sala[:i1 - larg]
    x[i1 - larg:i1] = sala[i1 - larg:] * (1 - r) + x[i1 - larg:i1] * r


def _peca_de_voz(P, p, mic):
    q = P.pd.quadro
    sr, fps = q.amostragem, q.fps
    spf = sr // fps
    x = np.array(mic[p["f0"] * spf:(p["f0"] + p["n"]) * spf], dtype=np.float32) / 32768
    x = np.pad(x, (0, p["n"] * spf - len(x)))
    if "tom" in p:
        _completar_com_tom(P, p, mic, x)
    if "tom_antes" in p:
        _comecar_com_tom(P, p, mic, x)
    preencher_buracos(P, p, mic, x)
    ia = int(round((p["a"] - p["f0"] / fps) * sr)) if "a" in p else 0
    ib = max(int(round((p["b"] - p["f0"] / fps) * sr)), ia + 1) if "b" in p else len(x)
    k = np.arange(len(x))
    antes, depois = p.get("colada", (False, False))
    entra = 1.0 if antes else np.clip((k - ia) / (P.pd.som.rampa_entra * sr), 0, 1)
    return x * entra * (1.0 if depois else np.clip((ib - k) / (P.pd.som.rampa_sai * sr), 0, 1))


def _forca_da_peca(x, limiar):
    q = x[: len(x) // 480 * 480].reshape(-1, 480)
    e = (q ** 2).mean(axis=1)
    return e[10 * np.log10(e + 1e-12) > limiar + 8] if len(e) else e


def _cortar_o_microfone(P, segs):
    mics = _microfones(P)
    partes, forca = [], {}
    for p, colada in zip(segs, coladas(segs, P.pd.quadro.fps)):
        colada = (colada[0] or p.get("cola_antes", False), colada[1] or p.get("cola_depois", False))
        x = _peca_de_voz(P, {**p, "colada": colada}, mics[p["fonte"]])
        if "tom_antes" in p and P.trechos[p["k"]].get("cortar"):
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
    corte_pausa.deslocar(P, segs, partes, mics)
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
    ext = P.cfg.get("musica") or (sm.musica_faixa if caminho_de(P.raiz, sm.musica_faixa).exists() else None)
    if ext and not P.cfg.get("musica"):
        dizer(f"musica: {ext}; credito para a descricao: {sm.musica_credito}")
    mus = ler_musica(caminho_de(P.raiz, ext), sr, dur) if ext else gerar_musica(dur, sr, sm.musica)
    if mus.shape[1] == 1:
        mus = np.repeat(mus, 2, axis=1)
    mus = repetir(sem_silencio_no_fim(mus), n, sr, sm.musica_fusao)
    if ext:
        tt = np.arange(n) / sr
        mus = mus * (np.clip(tt / sm.musica.entra, 0, 1) * np.clip((dur - tt) / sm.musica.sai, 0, 1))[:, None]
    gravar_wav(P.trab / "musica.wav", mus, sr)
    return mus * 10 ** ((sm.lufs_musica - lufs(P.trab / "musica.wav")) / 20)


def _whooshes(P, segs, mix):
    sm, sr = P.pd.som, P.pd.quadro.amostragem
    wh = gerar_papel(sr) * sm.papel_pico if sm.efeito_de_cena == "papel" else gerar_whoosh(sr) * sm.whoosh_pico
    ini = inicio_das_cenas(segs)
    trocas = [saida(P, ini[c]) for c in sorted(ini)[1:]]
    for t in trocas:
        i = max(0, int((t - (sm.papel_antes if sm.efeito_de_cena == "papel" else sm.whoosh_antes)) * sr))
        s = wh[: len(mix) - i]
        mix[i:i + len(s)] += s
    return trocas


def _efeitos(P, segs, mix, v):
    if not P.pd.som.efeitos.ativo:
        return _whooshes(P, segs, mix)
    from scripts.video.montar import chave_do_mapa, efeitos
    from scripts.video.montar.plano import palavras_no_corte
    pal = palavras_no_corte(P)
    chave_do_mapa.marcar(P, pal)
    trocas, pecas = efeitos.aplicar(P, segs, mix, (v, pal, [saida(P, t) for t in chave_do_mapa.entradas_do_mapa(P, segs)]))
    dizer(f"som A: {len(trocas)} trocas de cena e {len(pecas)} pecas do mapa com efeito")
    return trocas


def som(P):
    segs, total = plano(P)
    sm, sr = P.pd.som, P.pd.quadro.amostragem
    P.trab.mkdir(parents=True, exist_ok=True)
    dur = saida(P, total)
    n = int(round(dur * sr))
    voz, ganhos = _voz_cortada(P, segs, total)
    v = _voz_pronta(P, voz, n, segs)
    del voz
    mus = _musica(P, dur, n)
    mix = np.stack([v, v], axis=1).astype(mus.dtype, copy=False)
    mix *= sm.voz_no_mix
    mix += mus
    del mus
    trocas = _efeitos(P, segs, mix, v)
    del v
    arq = P.trab / "som.wav"
    gravar_wav(arq, mix, sr)
    mix *= 10 ** ((sm.lufs_final - lufs(arq)) / 20)
    pico = float(max(mix.max(), -mix.min()))
    if not pico < sm.pico_maximo:
        raise ErroDeMontagem(f"pico {pico:.2f}: o limitador da voz nao segurou")
    gravar_wav(arq, mix, sr)
    dizer(f"{arq}: {dur:.2f} s, {len(trocas)} whooshes, pico {20 * np.log10(pico):.1f} dBFS, {lufs(arq)} LUFS; ganho por tomada de {min(ganhos.values()):+.1f} a {max(ganhos.values()):+.1f} dB")
