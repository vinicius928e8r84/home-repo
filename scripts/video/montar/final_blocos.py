import hashlib
import json
import math
from pathlib import Path

from scripts.video.montar import camada as camada_do_mapa
from scripts.video.montar import previa
from scripts.video import log_etapas
from scripts.video.montar.base import FF, ErroDeMontagem, dizer, final_video, rodar
from scripts.video.montar.compor import mascara_do_clipe
from scripts.video.montar.imagem import quantos_quadros
from scripts.video.montar.velocidade import saida, velocidade_em

FONTES = Path(__file__).resolve().parent.parent / "fontes-tipo"


def _cenas(P, usar):
    blocos = []
    for p in usar:
        cena = P.trechos[p["k"]]["cena"]
        if blocos and blocos[-1][0] == cena:
            blocos[-1][1].append(p)
        else:
            blocos.append((cena, [p]))
    return [b for _, b in blocos]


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
             _ass_do_bloco(ass, de, ate, fps), _escala(P), _codigo(), (bloco[0].get("camada") or Path()).name]
    return hashlib.sha1(json.dumps(corpo, sort_keys=True).encode()).hexdigest()[:20]


def _fim_do_video(P, total):
    return math.floor(saida(P, total) * P.pd.quadro.fps + 1e-6)


def _limites(P, blocos, total):
    inicios = [_quadro(P, b[0]["t"]) for b in blocos] + [_fim_do_video(P, total)]
    return list(zip(inicios, inicios[1:]))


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
    inicio = f"[0:v]{tempo},fps={fps}" if not camada else camada_do_mapa.filtro(tempo, fps, de)
    filtro = f"{inicio},ass=legendas.ass:fontsdir={FONTES}{_escala(P)},trim=start={(de - 0.5) / fps:.6f},setpts=PTS-STARTPTS[v]"
    tmp = arq.with_suffix(".tmp.mp4")
    mapa = ["-i", str(camada)] + _mascaras(bloco, arq) if camada else []
    cmd = FF + ["-y", "-f", "concat", "-safe", "0", "-i", str(lista)] + mapa + ["-filter_complex", filtro, "-map", "[v]", "-an", "-frames:v", str(ate - de)] + final_video(P.pd) + chaves
    if rodar(cmd + [str(tmp)], cwd=str(P.trab)).returncode or quantos_quadros(tmp) != ate - de:
        raise ErroDeMontagem(f"falhou o bloco {arq.name} (esperava {ate - de} quadros)")
    tmp.replace(arq)
    lista.unlink()
    arq.with_suffix(".masc.txt").unlink(missing_ok=True)


def _audio(P, pasta):
    c = P.pd.codificacao
    chave = hashlib.sha1((P.trab / "som.wav").read_bytes() + json.dumps(list(c.final_audio)).encode()).hexdigest()[:20]
    dest = pasta / f"audio-{chave}.m4a"
    if not dest.exists():
        tmp = dest.with_suffix(".tmp.m4a")
        if rodar(FF + ["-y", "-i", "som.wav"] + list(c.final_audio) + [str(tmp)], cwd=str(P.trab)).returncode:
            raise ErroDeMontagem("falhou o audio do final")
        tmp.replace(dest)
    return dest


def final_por_blocos(P, usar, total, destino):
    pasta = previa.pasta_dos_blocos(P)
    pasta.mkdir(parents=True, exist_ok=True)
    ass = (P.trab / "legendas.ass").read_text(encoding="utf-8")
    blocos = _cenas(P, usar)
    limites = _limites(P, blocos, total)
    feitos, reusados, arqs = 0, 0, []
    for bloco, quadros in zip(blocos, limites):
        bloco[0]["camada"] = camada_do_mapa.da_cena(P, P.trechos[bloco[0]["k"]]["cena"], quadros, _ass_do_bloco(ass, *quadros, P.pd.quadro.fps))
        arq = pasta / f"{_chave(P, bloco, quadros, ass)}.mp4"
        arqs.append(arq)
        if arq.exists():
            reusados += 1
            continue
        _codificar(P, bloco, quadros, arq)
        feitos += 1
    log_etapas.anotar(refeitos=feitos)
    dizer(f"final por blocos: {len(blocos)} cenas, {feitos} codificadas, {reusados} reaproveitadas", flush=True)
    audio, lista = _audio(P, pasta), pasta / "junta.txt"
    lista.write_text("".join(f"file '{a}'\n" for a in arqs), encoding="utf-8")
    cmd = FF + ["-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c", "copy",
                "-movflags", "+faststart", "-t", f"{saida(P, total):.3f}", str(destino)]
    if rodar(cmd).returncode:
        raise ErroDeMontagem("falhou juntar os blocos")
