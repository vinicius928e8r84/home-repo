import json
from pathlib import Path

from scripts.video.montar.audio import lufs
from scripts.video.montar.base import FF, ErroDeMontagem, dizer, final_video, mmss, rodar
from scripts.video.montar.filtro import clipe_de
from scripts.video.montar import previa
from scripts.video.montar.plano import plano
from scripts.video.montar.velocidade import saida, setpts_da_saida, uniforme
from scripts.video.montar.video import na_janela
from scripts.video.revisar import padrao as revisar_padrao

FONTES = Path(__file__).resolve().parent.parent / "fontes-tipo"


def conferir(P, arq):
    r = rodar(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,bit_rate,sample_rate:format=duration,size", "-of", "json", str(arq)],
              capture_output=True, text=True)
    j = json.loads(r.stdout)
    v = next(s for s in j["streams"] if s["codec_name"] == "h264")
    a = next(s for s in j["streams"] if s["codec_name"] == "aac")
    dizer(f"{arq}: {v['width']}x{v['height']} {v['r_frame_rate']} h264 {int(v['bit_rate']) // 1000} kbps, aac {int(a['bit_rate']) // 1000} kbps, "
          f"{mmss(float(j['format']['duration']))}, {int(j['format']['size']) / 1e6:.1f} MB, {lufs(arq)} LUFS")
    esperado = (previa.LARGURA, previa.ALTURA) if getattr(P, "rascunho", False) else (P.pd.quadro.largura, P.pd.quadro.altura)
    if (v["width"], v["height"]) != esperado:
        raise ErroDeMontagem(f"o {'rascunho nao saiu em 720p' if getattr(P, 'rascunho', False) else 'final nao saiu em 1080p'}")


def _clipes_da_saida(P, segs, janela):
    de, ate = janela
    usar = segs if de is None else [p for p in segs if na_janela(P, p, de, ate)]
    for p in usar:
        p["arq"] = clipe_de(P, p)[0]
    falta = [p["arq"].name for p in usar if not p["arq"].exists()]
    if falta:
        raise ErroDeMontagem(f"faltam clipes (rode video): {falta[:5]}")
    return usar


def tempo_da(P, usar):
    t0, u = usar[0]["t"], uniforme(P)
    return f"setpts=(PTS+{t0:.6f}/TB)/{u}" if u is not None else setpts_da_saida(P, usar)


def _filtro_e_som(P, usar, total, janela):
    de, ate = janela
    pd = P.pd
    tempo = tempo_da(P, usar)
    filtro = f"[0:v]{tempo},fps={pd.quadro.fps},ass=legendas.ass:fontsdir={FONTES}{previa.escala(P)}"
    if de is None:
        return filtro, ["-i", "som.wav"], saida(P, total)
    filtro += f",trim=start={de:.3f}:end={ate:.3f},setpts=PTS-STARTPTS"
    return filtro, ["-ss", f"{de:.3f}", "-t", f"{ate - de:.3f}", "-i", "som.wav"], ate - de


def chaves_das_pecas(P, usar, de=None):
    meio = 0.5 / P.pd.quadro.fps
    t0 = de or 0.0
    tempos = sorted({round(max(saida(P, p["t"]) - t0 - meio, 0.0), 6) for p in usar})
    return ["-force_key_frames", ",".join(f"{t:.6f}" for t in tempos)]


def final(P, de=None, ate=None):
    segs, total = plano(P)
    usar = _clipes_da_saida(P, segs, (de, ate))
    if not (P.trab / "legendas.ass").exists() or not (P.trab / "som.wav").exists():
        raise ErroDeMontagem("rode antes: legendas e som")
    if de is None:
        from scripts.video.montar.final_blocos import final_por_blocos
        tmp = P.saida.with_name(P.saida.stem + ".tmp.mp4")
        P.saida.parent.mkdir(parents=True, exist_ok=True)
        final_por_blocos(P, usar, total, tmp)
        tmp.replace(P.saida)
        conferir(P, P.saida)
        dizer(revisar_padrao.aviso(P.saida))
        return P.saida
    lista = P.trab / ("clipes.txt" if de is None else "clipes-amostra.txt")
    lista.write_text("".join(f"file 'clipes/{p['arq'].name}'\n" for p in usar), encoding="utf-8")
    saida = P.saida if de is None else P.saida.with_name(P.saida.stem + "-amostra.mp4")
    saida.parent.mkdir(parents=True, exist_ok=True)
    tmp = saida.with_name(saida.stem + ".tmp.mp4")
    filtro, entrada_som, dur = _filtro_e_som(P, usar, total, (de, ate))
    cmd = (FF + ["-y", "-f", "concat", "-safe", "0", "-i", lista.name] + entrada_som +
           ["-filter_complex", filtro + "[v]", "-map", "[v]", "-map", "1:a:0"] + final_video(P.pd) + chaves_das_pecas(P, usar, de) + list(P.pd.codificacao.final_audio) +
           ["-movflags", "+faststart", "-t", f"{dur:.3f}", str(tmp)])
    if rodar(cmd, cwd=str(P.trab)).returncode:
        raise ErroDeMontagem("falhou o final")
    tmp.replace(saida)
    conferir(P, saida)
    if de is None:
        dizer(revisar_padrao.aviso(saida))
    return saida
