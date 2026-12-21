import threading
from concurrent.futures import ThreadPoolExecutor

from scripts.video.montar import fases
from scripts.video.montar.andamento import Andamento
from scripts.video.montar.base import ErroDeMontagem, dizer, rodar
from scripts.video.montar.cobertura import gravar_cobertura
from scripts.video.montar.compor import gravar_mapa
from scripts.video.montar.filtro import clipe_de
from scripts.video.montar.geo import geo
from scripts.video.montar.imagem import quantos_quadros
from scripts.video.montar.motion_video import gravar_motion
from scripts.video.montar.paralelo import quantos_clipes, sob_teto_de_memoria
from scripts.video.montar.plano import plano
from scripts.video.montar.velocidade import saida


def na_janela(P, p, de, ate):
    fps = P.pd.quadro.fps
    return saida(P, p["t"]) < ate and saida(P, p["t"] + p["n"] / fps) > de


def _gravar_um(P, item):
    p, arq, cmd = item
    tmp = arq.with_suffix(".tmp.mp4")
    if p.get("cob") is not None:
        ok = gravar_cobertura(P, p, tmp)
    elif cmd is None:
        ok = gravar_mapa(P, p, tmp)
    elif p.get("mot"):
        ok = gravar_motion(P, p, cmd + [str(tmp)])
    else:
        ok = rodar(sob_teto_de_memoria(cmd + [str(tmp)], P.pd.codificacao.memoria_clipe_mb)).returncode == 0
    if ok and quantos_quadros(tmp) == p["n"]:
        tmp.rename(arq)
        return None
    return f"{arq.name} (trecho {p['k']}, peca {p['j']})"


def _fila(P, de=None, ate=None):
    segs, _ = plano(P)
    geo(P, falar=False)
    fila = []
    for p in segs:
        if de is not None and not na_janela(P, p, de, ate):
            continue
        arq, cmd = clipe_de(P, p)
        p["arq"] = arq
        if not arq.exists():
            fila.append((p, arq, cmd))
    return segs, fila


def quantos(P):
    segs, fila = _fila(P)
    dizer(f"{len(fila)} de {len(segs)} clipes a refazer", flush=True)
    return fila


def video(P, de=None, ate=None):
    P.clipes_dir.mkdir(parents=True, exist_ok=True)
    segs, fila = _fila(P, de, ate)
    dizer(f"{len(fila)} de {len(segs)} clipes a refazer", flush=True)
    fases.instalar(globals())
    fases.zerar()
    andamento, trava = Andamento(P, "clipes gravados", len(fila)), threading.Lock()

    def gravar(item):
        ruim = _gravar_um(P, item)
        with trava:
            andamento.um()
        return ruim

    c = P.pd.codificacao
    em_paralelo = quantos_clipes(c.fios, c.memoria_clipe_mb)
    dizer(f"{em_paralelo} clipes por vez ({c.fios} fios e ate {c.memoria_clipe_mb} MB cada)", flush=True)
    with ThreadPoolExecutor(em_paralelo) as ex:
        ruins = [r for r in ex.map(gravar, fila) if r]
    if ruins:
        raise ErroDeMontagem("clipes que falharam:\n  " + "\n  ".join(ruins))
    if tabela := fases.tabela():
        dizer(tabela, flush=True)
        with open(P.trab / "andamento.txt", "a", encoding="utf-8") as a:
            a.write(tabela + "\n")
    dizer(f"clipes prontos em {P.clipes_dir}")
