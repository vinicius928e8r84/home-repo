import importlib
from pathlib import Path

from scripts.video import decisao
from scripts.video.montar.base import ErroDeMontagem, dizer

SEM_MATERIAL = ("preparar", "regras", "plano", "lista", "folha")


def _modulo(nome):
    return importlib.import_module(f"scripts.video.montar.{nome}")


def _amostra(P, de, ate):
    _modulo("geo").geo(P, falar=False)
    _modulo("video").video(P, de, ate)
    _modulo("ass").legendas(P)
    _modulo("som").som(P)
    saida = _modulo("final").final(P, de, ate)
    _modulo("relatorio").folha(P, saida, 2.0)


def _decisoes(P, seguir):
    para, linhas = decisao.portao(str(P.raiz / decisao.PASTA_DAS_DECISOES / P.nome), seguir)
    for linha in linhas:
        dizer(linha)
    if para:
        raise ErroDeMontagem("ha pergunta aberta para o dono: veja acima e grave a decisao dele; para montar mesmo assim, --seguir")


def _tudo(P, seguir):
    if _modulo("regras").regras(P) and not seguir:
        raise ErroDeMontagem("ha violacao das regras do dono: veja regras.md; para montar mesmo assim, --seguir")
    _modulo("plano").plano(P, falar=True)
    _modulo("geo").geo(P)
    _modulo("video").video(P)
    _modulo("ass").legendas(P)
    _modulo("som").som(P)
    aquecimento = _modulo("aquecimento").iniciar(P)
    try:
        _modulo("final").final(P)
    except BaseException:
        _modulo("aquecimento").parar(aquecimento)
        raise
    _modulo("aquecimento").esperar(aquecimento)
    _modulo("relatorio").lista(P)
    _modulo("relatorio").folha(P)


def _folha(P, extras):
    arq = extras[0] if extras else None
    passo = float(extras[1]) if len(extras) > 1 else None
    _modulo("relatorio").folha(P, arq, passo)


def _simples(P, comando):
    modulo, funcao = {"geo": ("geo", "geo"), "video": ("video", "video"), "legendas": ("ass", "legendas"), "som": ("som", "som"),
                      "final": ("final", "final"), "lista": ("relatorio", "lista")}[comando]
    getattr(_modulo(modulo), funcao)(P)


def _despachar(P, comando, extras, seguir):
    if comando == "regras":
        return 1 if _modulo("regras").regras(P) and not seguir else 0
    if comando == "plano":
        _modulo("plano").plano(P, falar=True)
    elif comando == "folha":
        _folha(P, extras)
    elif comando == "amostra":
        _amostra(P, float(extras[0]), float(extras[1]))
    elif comando == "tudo":
        _tudo(P, seguir)
    else:
        _simples(P, comando)
    return 0


def executar(P, comando, extras, seguir=False):
    if comando == "preparar":
        _modulo("preparar").preparar(P)
        return 0
    falta = [f.nome for f in P.fontes.values() if not (f.pasta / "palavras.json").exists()]
    if falta:
        raise ErroDeMontagem(f"rode antes: preparar (faltam {len(falta)} originais, o primeiro e {falta[0]})")
    if comando == "tudo":
        _decisoes(P, seguir)
    return _despachar(P, comando, extras, seguir)


def exigir_material(P):
    material = importlib.import_module("scripts.video.material")
    try:
        achados = material.achados_da_parte(P)
    except ValueError as erro:
        raise ErroDeMontagem(f"material-presente: {erro}") from erro
    if achados:
        raise ErroDeMontagem("material-presente: o montar parou antes de montar; falta material e não há substituição:\n  " + "\n  ".join(achados))


def montar(parte, comando, extras=(), opcoes=None):
    opcoes = opcoes or {}
    raiz = Path(opcoes.get("raiz", ".")).resolve()
    arq = Path(parte)
    arq = arq if arq.exists() else raiz / arq
    if not arq.is_file():
        raise ErroDeMontagem(f"nao achei a lista de cortes {parte}")
    P = _modulo("parte").Parte(arq, raiz, opcoes.get("padrao"))
    if comando == "amostra" and len(extras) < 2:
        raise ErroDeMontagem("amostra precisa de A e B: os segundos da saida")
    if comando not in SEM_MATERIAL:
        exigir_material(P)
    return executar(P, comando, list(extras), bool(opcoes.get("seguir")))
