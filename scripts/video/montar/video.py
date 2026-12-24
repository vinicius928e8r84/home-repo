import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool

from scripts.video import log_etapas
from scripts.video.montar import fases, leve
from scripts.video.montar.andamento import Andamento
from scripts.video.montar.base import ErroDeMontagem, dizer, rodar, segurar_memoria
from scripts.video.montar.cobertura import gravar_cobertura
from scripts.video.montar.compor import gravar_mapa
from scripts.video.montar.filtro import clipe_de
from scripts.video.montar.geo import geo
from scripts.video.montar.imagem import quantos_quadros
from scripts.video.montar.motion_video import gravar_motion
from scripts.video.montar.paralelo import quantos_clipes, sob_teto_de_memoria
from scripts.video.montar.plano import plano
from scripts.video.montar.revelacao import revelacoes
from scripts.video.montar.velocidade import saida


def na_janela(P, p, de, ate):
    fps = P.pd.quadro.fps
    return saida(P, p["t"]) < ate and saida(P, p["t"] + p["n"] / fps) > de


def _gravar_um(P, item):
    p, arq, cmd = item
    tmp = arq.with_suffix(".tmp.mp4")
    if leve.vale(P):
        ok = leve.gravar(P, item, tmp)
    elif p.get("cob") is not None:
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


_DO_PROCESSO = {}


def _preparar_processo(P):
    segurar_memoria()
    fases.instalar(globals())
    _DO_PROCESSO["P"] = P


def _gravar_no_processo(item):
    ruim = _gravar_um(_DO_PROCESSO["P"], item)
    return ruim, fases.colher()


def _gravar_todos(P, fila, quantos_por_vez, feito):
    if any(cmd is None for _, _, cmd in fila):
        revelacoes(P)
    ruins, contexto = [], multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(min(quantos_por_vez, len(fila)), mp_context=contexto, initializer=_preparar_processo, initargs=(P,)) as ex:
        for f in as_completed([ex.submit(_gravar_no_processo, item) for item in sorted(fila, key=lambda i: -i[0]["n"])]):
            ruim, medido = f.result()
            fases.somar(medido)
            feito()
            if ruim:
                ruins.append(ruim)
    return ruins


def video(P, de=None, ate=None):
    P.clipes_dir.mkdir(parents=True, exist_ok=True)
    segs, fila = _fila(P, de, ate)
    log_etapas.anotar(clipes_reusados=len(segs) - len(fila), clipes_refeitos=0)
    dizer(f"{len(fila)} de {len(segs)} clipes a refazer", flush=True)
    fases.zerar()
    andamento = Andamento(P, "clipes gravados", len(fila))

    c = P.pd.codificacao
    fios, memoria = (leve.FIOS, leve.MEMORIA_MB) if leve.vale(P) else (c.fios, c.memoria_clipe_mb)
    em_paralelo = quantos_clipes(fios, memoria)
    dizer(f"{em_paralelo} clipes por vez ({fios} fios e ate {memoria} MB cada)", flush=True)
    try:
        ruins = _gravar_todos(P, fila, em_paralelo, andamento.um) if fila else []
    except BrokenProcessPool as erro:
        faltam = [arq.name for _, arq, _ in fila if not arq.exists()]
        raise ErroDeMontagem("um processo de clipe morreu (memoria?); rode de novo, faltam:\n  " + "\n  ".join(faltam)) from erro
    finally:
        log_etapas.anotar(clipes_refeitos=sum(arq.exists() for _, arq, _ in fila))
    if ruins:
        raise ErroDeMontagem("clipes que falharam:\n  " + "\n  ".join(ruins))
    if tabela := fases.tabela():
        dizer(tabela, flush=True)
        with open(P.trab / "andamento.txt", "a", encoding="utf-8") as a:
            a.write(tabela + "\n")
    dizer(f"clipes prontos em {P.clipes_dir}")
