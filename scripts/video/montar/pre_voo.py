import time
from datetime import datetime

from scripts.video.conferir import uma_fonte
from scripts.video.montar.base import ErroDeMontagem, dizer

COMANDOS = ("video", "tudo")


def achados(cfg, raiz):
    return {uma_fonte.NOME_FONTE: uma_fonte.achados_de_uma_fonte(cfg), uma_fonte.NOME_AVISO: uma_fonte.achados_do_aviso(cfg),
            uma_fonte.NOME_COBERTURA: uma_fonte.achados_de_cobertura_do_mapa(cfg, uma_fonte.trechos_da_lista(cfg, raiz))}


def pre_voo(P, motivo=None):
    if motivo is not None:
        if not motivo.strip():
            raise ErroDeMontagem("--sem-pre-voo pede o motivo por escrito: --sem-pre-voo \"por que pular\"")
        P.trab.mkdir(parents=True, exist_ok=True)
        with (P.trab / "pre-voo.log").open("a", encoding="utf-8") as log:
            log.write(f"{datetime.now().isoformat(timespec='seconds')} pre-voo pulado: {motivo.strip()}\n")
        dizer(f"pre-voo pulado (motivo no log): {motivo.strip()}")
        return
    t0 = time.perf_counter()
    ruins = {nome: lista for nome, lista in achados(P.cfg, P.raiz).items() if lista}
    if ruins:
        linhas = [f"{nome}:\n    " + "\n    ".join(lista) for nome, lista in ruins.items()]
        raise ErroDeMontagem("pre-voo: a lista de cortes tem defeito que o render so mostraria horas depois; conserte antes de renderizar:\n  " + "\n  ".join(linhas) + "\n(para pular, com motivo: --sem-pre-voo \"motivo\")")
    dizer(f"pre-voo ok em {time.perf_counter() - t0:.2f} s")
