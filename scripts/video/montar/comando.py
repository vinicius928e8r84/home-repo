import copy
import importlib
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.video import decisao
from scripts.video.montar.base import ErroDeMontagem, dizer

SEM_MATERIAL = ("preparar", "regras", "plano", "lista", "folha", "ritmo")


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


def _pulavel(P, nome, saidas, fazer):
    return lambda: _modulo("pular").etapa(P, nome, saidas, fazer)


def _copia_da_parte(P):
    arq = getattr(P, "arq", None)
    if not isinstance(arq, Path) or not arq.is_file():
        return P
    nova = _modulo("parte").Parte(arq, P.raiz)
    nova.pd = copy.deepcopy(P.pd)
    nova.trab, nova.clipes_dir, nova.saida, nova.geo_arq = P.trab, P.clipes_dir, P.saida, P.geo_arq
    if getattr(P, "rascunho", False):
        nova.rascunho = True
    return nova


def _etapas(P, p_leg=None, p_som=None):
    legendas = _pulavel(p_leg or P, "legendas", ("legendas.ass",), lambda: _modulo("ass").legendas(p_leg or P))
    som = _pulavel(p_som or P, "som", ("som.wav", "voz-pronta.wav", "voz-cortada.wav"), lambda: _modulo("som").som(p_som or P))
    return (("plano", lambda: _modulo("plano").plano(P, falar=True)), ("geo", lambda: _modulo("geo").geo(P)), ("video", lambda: _modulo("video").video(P)),
            ("legendas", legendas), ("som", som), ("final", lambda: _simples(P, "final")),
            ("lista", lambda: _modulo("relatorio").lista(P)), ("folha", lambda: _modulo("relatorio").folha(P)))


def _anunciar(n, total, nome, comeco):
    dizer(f"etapa {n} de {total}: {nome} ({_modulo('andamento').duracao_curta(time.monotonic() - comeco)} desde o comeco)", flush=True)


def _tudo(P, seguir):
    if _modulo("regras").regras(P) and not seguir:
        raise ErroDeMontagem("ha violacao das regras do dono: veja regras.md; para montar mesmo assim, --seguir")
    p_leg, p_som = _copia_da_parte(P), _copia_da_parte(P)
    etapas, comeco = dict(_etapas(P, p_leg, p_som)), time.monotonic()
    total = len(etapas)
    for n, nome in ((1, "plano"), (2, "geo")):
        _anunciar(n, total, nome, comeco)
        etapas[nome]()
    fb = _modulo("final_blocos")

    def som_e_audio():
        etapas["som"]()
        fb.adiantar_audio(p_som)

    falhou = False
    try:
        with ThreadPoolExecutor(2) as ex:
            _anunciar(4, total, "legendas", comeco)
            fut_leg = ex.submit(etapas["legendas"])
            _anunciar(5, total, "som", comeco)
            fut_som = ex.submit(som_e_audio)
            _anunciar(3, total, "video", comeco)
            etapas["video"]()
            fut_leg.result()
            fut_som.result()
        for n, nome in ((6, "final"), (7, "lista"), (8, "folha")):
            _anunciar(n, total, nome, comeco)
            etapas[nome]()
    except Exception:
        falhou = True
        raise
    finally:
        if falhou:
            try:
                fb._aguardar_audio_em_voo(p_som, _modulo("previa").pasta_dos_blocos(p_som))
            except Exception:
                pass
        else:
            fb._aguardar_audio_em_voo(p_som, _modulo("previa").pasta_dos_blocos(p_som))


def _folha(P, extras):
    arq = extras[0] if extras else None
    passo = float(extras[1]) if len(extras) > 1 else None
    _modulo("relatorio").folha(P, arq, passo)


def _simples(P, comando):
    if comando == "final":
        _modulo("pre_voo").pre_final(P)
    modulo, funcao = {"geo": ("geo", "geo"), "video": ("video", "video"), "legendas": ("ass", "legendas"), "som": ("som", "som"),
                      "final": ("final", "final"), "lista": ("relatorio", "lista")}[comando]
    getattr(_modulo(modulo), funcao)(P)


def _despachar(P, comando, extras, seguir):
    if comando == "regras":
        return 1 if _modulo("regras").regras(P) and not seguir else 0
    if comando == "plano":
        _modulo("plano").plano(P, falar=True)
    elif comando == "ritmo":
        return _modulo("ritmo").ritmo(P)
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


def _opcoes_validas(comando, opcoes):
    if comando is None and not opcoes.get("o_que_muda"):
        raise ErroDeMontagem("diga o comando (veja --help) ou use --o-que-muda")
    if opcoes.get("o_que_muda") and comando is not None:
        raise ErroDeMontagem("--o-que-muda nao leva comando: so lista o que seria refeito")
    if opcoes.get("quantos") and comando != "video":
        raise ErroDeMontagem("--quantos so vale com o comando video")


def _e_depois(P, comando, opcoes, saiu):
    if comando == "tudo" and not saiu and opcoes.get("depois") and not opcoes.get("rascunho"):
        _modulo("depois").disparar(P)
    return saiu


def _abrir(arq, raiz, opcoes):
    P = _modulo("parte").Parte(arq, raiz, opcoes.get("padrao"))
    if opcoes.get("rascunho"):
        _modulo("previa").aplicar(P)
    return P


def montar(parte, comando, extras=(), opcoes=None):
    opcoes = opcoes or {}
    raiz = Path(opcoes.get("raiz", ".")).resolve()
    arq = Path(parte)
    arq = arq if arq.exists() else raiz / arq
    if not arq.is_file():
        raise ErroDeMontagem(f"nao achei a lista de cortes {parte}")
    _opcoes_validas(comando, opcoes)
    if comando == "nova-versao":
        return _modulo("nova_versao").nova_versao(arq, extras[0] if extras else None)
    P = _abrir(arq, raiz, opcoes)
    if opcoes.get("o_que_muda"):
        _modulo("o_que_muda").o_que_muda(P)
        return 0
    if comando == "amostra" and len(extras) < 2:
        raise ErroDeMontagem("amostra precisa de A e B: os segundos da saida")
    if comando not in SEM_MATERIAL:
        exigir_material(P)
    if opcoes.get("quantos"):
        _modulo("video").quantos(P)
        return 0
    if comando in _modulo("pre_voo").COMANDOS:
        _modulo("pre_voo").pre_voo(P, opcoes.get("sem_pre_voo"))
    return _e_depois(P, comando, opcoes, executar(P, comando, list(extras), bool(opcoes.get("seguir"))))
