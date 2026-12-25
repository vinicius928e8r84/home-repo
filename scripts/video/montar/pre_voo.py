import json
import time
from types import SimpleNamespace
from datetime import datetime

from scripts.video.conferir import uma_fonte
from scripts.video.montar.base import ErroDeMontagem, dizer
from scripts.video.tela import nome as nome_na_tela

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


def avisos_do_som(P):
    from scripts.video.conferir import base, bordas, som

    voz = base.decodificar_som(P.trab / "som.wav").mean(axis=1)
    db = base.nivel_db(voz)
    c = SimpleNamespace(parte=P, voz=lambda: voz, db=lambda: db, rel=base.Relatorio())
    antes, depois, _ = bordas.medir_bordas(c)
    som.conferir_emendas(c)
    return {"folga antes": antes, "folga depois": depois, "emendas": c.rel.itens[0]["detalhes"]}


def pre_final(P):
    from scripts.video.montar import aceleracao

    avisos = {}
    try:
        avisos.update(avisos_do_som(P))
    except Exception as erro:
        avisos["som não medido"] = [str(erro)]
    try:
        from scripts.video.conferir.fala import cor_forte_do_modo, falas_e_destaques

        _, avisos["número sem destaque"] = falas_e_destaques(P.trab / "legendas.ass", cor_forte_do_modo(P))
    except Exception as erro:
        avisos["legenda não medida"] = [str(erro)]
    try:
        avisos["aceleração"] = aceleracao.julgar_a_parte(P, aceleracao.velocidades(P))
    except Exception as erro:
        avisos["aceleração não medida"] = [str(erro)]
    try:
        avisos["nome na tela"] = nome_na_tela.achados_da_parte(P)
    except Exception as erro:
        avisos["nome na tela não procurado"] = [nome_na_tela.motivo(erro)]
    for nome, lista in avisos.items():
        for item in lista:
            dizer(f"aviso pré-final ({nome}): {item}")
    try:
        (P.trab / "pre-final.json").write_text(json.dumps(avisos, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as erro:
        dizer(f"aviso pré-final: não consegui gravar pre-final.json: {erro}")
