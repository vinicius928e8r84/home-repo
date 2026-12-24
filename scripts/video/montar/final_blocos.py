import hashlib
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.video.montar import camada as camada_do_mapa
from scripts.video.montar import previa
from scripts.video import log_etapas
from scripts.video.montar.base import FF, ErroDeMontagem, dizer, final_video, rodar
from scripts.video.montar.compor import mascara_do_clipe
from scripts.video.montar.paralelo import quantos_clipes
from scripts.video.montar.imagem import quantos_quadros
from scripts.video.montar.velocidade import saida, velocidade_em

FONTES = Path(__file__).resolve().parent.parent / "fontes-tipo"


SEGUNDOS_MAXIMOS = 8


def _blocos(P, usar):
    blocos, k = [], None
    for p in usar:
        longo = blocos and saida(P, p["t"]) - saida(P, blocos[-1][0]["t"]) >= SEGUNDOS_MAXIMOS
        if blocos and p["k"] == k and not longo:
            blocos[-1].append(p)
        else:
            blocos.append([p])
        k = p["k"]
    return blocos


def _quadro(P, t):
    return int(round(saida(P, t) * P.pd.quadro.fps))


def _segundos(texto):
    h, m, s = texto.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _ass_do_bloco(ass, de, ate, fps):
    cabeca, falas = [], []
    for linha in ass.splitlines():
        campos = linha.split(",", 9)
        if not linha.startswith("Dialogue:"):
            cabeca.append(linha)
            continue
        a, b = _segundos(campos[1]), _segundos(campos[2])
        if a < ate / fps and b > de / fps:
            campos[1], campos[2] = f"{a - de / fps:.2f}", f"{b - de / fps:.2f}"
            falas.append(",".join(campos))
    return cabeca + falas


CODIGO = ("final_blocos.py", "final.py", "velocidade.py", "base.py")


def _codigo():
    aqui = Path(__file__).parent
    return hashlib.sha1(b"".join((aqui / nome).read_bytes() for nome in CODIGO)).hexdigest()


def _chave(P, bloco, quadros, ass):
    c, fps = P.pd.codificacao, P.pd.quadro.fps
    de, ate = quadros
    segs = [[p["arq"].name, p["n"], velocidade_em(P, p["t"]), round(saida(P, p["t"]) * fps - de, 3)] for p in bloco]
    corpo = [segs, ate - de, list(c.final_video), list(c.cor), fps, P.pd.quadro.largura, P.pd.quadro.altura,
             _ass_do_bloco(ass, de, ate, fps), _escala(P), _codigo()]
    if bloco[0].get("camada"):
        corpo += [bloco[0]["camada"].name, bloco[0].get("camada_de", de) - de]
    return hashlib.sha1(json.dumps(corpo, sort_keys=True).encode()).hexdigest()[:20]


def _fim_do_video(P, total):
    return math.floor(saida(P, total) * P.pd.quadro.fps + 1e-6)


def _limites(P, blocos, total):
    inicios = [_quadro(P, b[0]["t"]) for b in blocos] + [_fim_do_video(P, total)]
    return list(zip(inicios, inicios[1:]))


def camadas_dos_blocos(P, blocos_e_limites, ass, gerar):
    fps, janelas = P.pd.quadro.fps, {}
    for bloco, (de, ate) in blocos_e_limites:
        cena = P.trechos[bloco[0]["k"]]["cena"]
        if camada_do_mapa.config(P, cena):
            antes = janelas.get(cena, (de, ate))
            janelas[cena] = (min(antes[0], de), max(antes[1], ate))
    arqs = {}
    for cena, quadros in janelas.items():
        falas = _ass_do_bloco(ass, *quadros, fps)
        arqs[cena] = (camada_do_mapa.da_cena if gerar else camada_do_mapa.caminho_da_cena)(P, cena, quadros, falas)
    for bloco, _ in blocos_e_limites:
        cena = P.trechos[bloco[0]["k"]]["cena"]
        if cena in arqs:
            bloco[0]["camada"], bloco[0]["camada_de"] = arqs[cena], janelas[cena][0]


def _filtros(P, bloco, de):
    from scripts.video.montar.final import chaves_das_pecas, tempo_da
    return tempo_da(P, bloco), chaves_das_pecas(P, bloco, de)


def _mascaras(bloco, arq):
    lista = arq.with_suffix(".masc.txt")
    lista.write_text("".join(f"file '{mascara_do_clipe(p['arq'])}'\n" for p in bloco), encoding="utf-8")
    return ["-f", "concat", "-safe", "0", "-i", str(lista)]


def _escala(P):
    return previa.escala(P)


def _codificar(P, bloco, quadros, arq):
    camada = bloco[0].get("camada")
    fps, (de, ate) = P.pd.quadro.fps, quadros
    tempo, chaves = _filtros(P, bloco, de / fps)
    lista = arq.with_suffix(".txt")
    lista.write_text("".join(f"file '{p['arq']}'\n" for p in bloco), encoding="utf-8")
    inicio = f"[0:v]{tempo},fps={fps}" if not camada else camada_do_mapa.filtro(tempo, fps, bloco[0].get("camada_de", de))
    filtro = f"{inicio},ass=legendas.ass:fontsdir={FONTES}{_escala(P)},trim=start={(de - 0.5) / fps:.6f},setpts=PTS-STARTPTS[v]"
    tmp = arq.with_suffix(".tmp.mp4")
    mapa = ["-i", str(camada)] + _mascaras(bloco, arq) if camada else []
    cmd = FF + ["-y", "-f", "concat", "-safe", "0", "-i", str(lista)] + mapa + ["-filter_complex", filtro, "-map", "[v]", "-an", "-frames:v", str(ate - de)] + final_video(P.pd) + chaves
    if rodar(cmd + [str(tmp)], cwd=str(P.trab)).returncode or quantos_quadros(tmp) != ate - de:
        raise ErroDeMontagem(f"falhou o bloco {arq.name} (esperava {ate - de} quadros)")
    tmp.replace(arq)
    lista.unlink()
    arq.with_suffix(".masc.txt").unlink(missing_ok=True)


_AUDIO_EM_VOO = {}


def _chave_audio(P, pasta):
    return (Path(P.trab).resolve(), Path(pasta).resolve())


def adiantar_audio(P, pasta=None):
    pasta = pasta or previa.pasta_dos_blocos(P)
    chave = _chave_audio(P, pasta)
    ex = ThreadPoolExecutor(1)
    fut = ex.submit(_audio, P, pasta)
    _AUDIO_EM_VOO[chave] = (ex, fut)
    return fut


def _aguardar_audio_em_voo(P, pasta):
    item = _AUDIO_EM_VOO.pop(_chave_audio(P, pasta), None)
    if item is None:
        return None
    ex, fut = item
    try:
        return fut.result()
    finally:
        ex.shutdown(wait=True)


def _audio(P, pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    c = P.pd.codificacao
    chave = hashlib.sha1((P.trab / "som.wav").read_bytes() + json.dumps(list(c.final_audio)).encode()).hexdigest()[:20]
    dest = pasta / f"audio-{chave}.m4a"
    if not dest.exists():
        tmp = dest.with_suffix(".tmp.m4a")
        if rodar(FF + ["-y", "-i", "som.wav"] + list(c.final_audio) + [str(tmp)], cwd=str(P.trab)).returncode:
            raise ErroDeMontagem("falhou o audio do final")
        tmp.replace(dest)
    return dest


def _audio_do_final(P, pasta):
    pronto = _aguardar_audio_em_voo(P, pasta)
    return pronto if pronto is not None else _audio(P, pasta)


def final_por_blocos(P, usar, total, destino):
    pasta = previa.pasta_dos_blocos(P)
    pasta.mkdir(parents=True, exist_ok=True)
    ass = (P.trab / "legendas.ass").read_text(encoding="utf-8")
    blocos = _blocos(P, usar)
    limites = _limites(P, blocos, total)
    camadas_dos_blocos(P, list(zip(blocos, limites)), ass, True)
    arqs = [pasta / f"{_chave(P, b, q, ass)}.mp4" for b, q in zip(blocos, limites)]
    fila = list({a: (b, q, a) for b, q, a in zip(blocos, limites, arqs) if not a.exists()}.values())
    c = P.pd.codificacao
    simultaneos = quantos_clipes(c.fios_final, c.memoria_clipe_mb)
    log_etapas.anotar(refeitos=len(fila))
    dizer(f"final por blocos: {len(blocos)} blocos, {len(fila)} a codificar ({simultaneos} por vez), {len(blocos) - len(fila)} reaproveitados", flush=True)
    with ThreadPoolExecutor(1) as som, ThreadPoolExecutor(simultaneos) as ex:
        audio = som.submit(_audio_do_final, P, pasta)
        for f in [ex.submit(_codificar, P, *item) for item in fila]:
            f.result()
        audio = audio.result()
    lista = pasta / "junta.txt"
    lista.write_text("".join(f"file '{a}'\n" for a in arqs), encoding="utf-8")
    cmd = FF + ["-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c", "copy",
                "-movflags", "+faststart", "-t", f"{saida(P, total):.3f}", str(destino)]
    if rodar(cmd).returncode:
        raise ErroDeMontagem("falhou juntar os blocos")
