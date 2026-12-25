import glob
import json
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

from scripts.video.montar.base import FF, ErroDeMontagem, dizer, rodar
from scripts.video.montar.fonte import Fonte
from scripts.video.tela import nome as nome_na_tela


def _todas_as_fontes(P):
    todas = dict(P.fontes)
    for g in P.cfg.get("gravacoes", []):
        for v in sorted(glob.glob(g)):
            todas.setdefault(Fonte(v, P.raiz).nome, Fonte(v, P.raiz))
    return todas


def _copiar_palavras(nome, pal, de):
    for cand in (nome, nome.removeprefix("sf-v3_")):
        if (Path(de) / cand / "palavras.json").exists():
            shutil.copy(Path(de) / cand / "palavras.json", pal)
            return


def _tirar_microfone(P, f):
    sr, fios = P.pd.quadro.amostragem, str(P.pd.codificacao.fios)
    tmp = f.pasta / "mic.tmp.wav"
    faixa = P.cfg.get("faixa_mic", 1)
    cmd = FF + ["-y", "-threads", fios, "-i", str(f.video), "-map", f"0:a:{faixa}", "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", str(tmp)]
    if rodar(cmd).returncode:
        raise ErroDeMontagem(f"nao consegui tirar o microfone de {f.video}")
    tmp.rename(f.mic)


def _nivel_a_cada_10ms(f):
    with wave.open(str(f.mic)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    n = len(x) // 480
    np.save(f.pasta / "db10ms.npy", (20 * np.log10(np.sqrt((x[:n * 480].reshape(n, 480) ** 2).mean(axis=1) + 1e-12))).astype(np.float32))


def _preparar_uma(P, f, de):
    f.pasta.mkdir(parents=True, exist_ok=True)
    pal = f.pasta / "palavras.json"
    if not pal.exists() and de:
        _copiar_palavras(f.nome, pal, de)
    if f.nome not in P.fontes and pal.exists():
        return False
    if not f.mic.exists():
        _tirar_microfone(P, f)
    if not (f.pasta / "db10ms.npy").exists():
        _nivel_a_cada_10ms(f)
    return not pal.exists()


def _audio_16k(caminho):
    feito = rodar(FF + ["-i", str(caminho), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], stdout=subprocess.PIPE)
    if feito.returncode != 0 or not feito.stdout:
        raise RuntimeError(f"o ffmpeg não leu o áudio de {caminho}")
    return np.frombuffer(feito.stdout, dtype=np.int16).astype(np.float32) / 32768


def _transcrever(P, falta):
    from faster_whisper import WhisperModel
    modelo = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=P.pd.codificacao.fios)
    for f in falta:
        segs, _ = modelo.transcribe(_audio_16k(f.mic), language="en", word_timestamps=True, vad_filter=True, condition_on_previous_text=False)
        ws = [{"s": round(w.start, 2), "e": round(w.end, 2), "w": w.word.strip(), "p": round(w.probability, 3)} for s in segs for w in s.words]
        (f.pasta / "palavras.json").write_text(json.dumps(ws, ensure_ascii=False), encoding="utf-8")
        dizer(f"{f.nome} {len(ws)} palavras", flush=True)


def preparar(P):
    de = P.cfg.get("palavras_de")
    todas = _todas_as_fontes(P)
    falta = [f for f in todas.values() if _preparar_uma(P, f, de)]
    if falta:
        _transcrever(P, falta)
    nome_na_tela.ler_as_que_chegaram(falta, dizer)
    dizer(f"{len(P.fontes)} originais da lista e {len(todas) - len(P.fontes)} outras gravacoes prontos em {P.raiz / 'trabalho' / 'fontes'} ({len(falta)} transcritos agora)")
