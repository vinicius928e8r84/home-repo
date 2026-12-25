import os
import shutil
import stat
import sys
import tempfile
import types

Fail = None
crew = None


def liberar(funcao, alvo, _):
    os.chmod(alvo, stat.S_IREAD | stat.S_IWRITE | stat.S_IEXEC)
    funcao(alvo)


def apagar(caminho, tolerante=False):
    if not os.path.lexists(caminho):
        return
    opcao = dict(onexc=liberar) if sys.version_info >= (3, 12) else dict(onerror=liberar)
    try:
        shutil.rmtree(caminho, **opcao)
    except OSError:
        if not tolerante:
            raise


def pasta_temporaria(caso, prefixo):
    pasta = tempfile.mkdtemp(prefix=prefixo)
    caso.addCleanup(apagar, pasta)
    return pasta


def sem_o_time(ambiente):
    return {nome: valor for nome, valor in ambiente.items() if not nome.startswith("TIME_")}


def ambiente_isolado(caso):
    guardado = dict(os.environ)
    caso.addCleanup(lambda: (os.environ.clear(), os.environ.update(guardado)))
    for nome in [nome for nome in os.environ if nome.startswith(("CREW_", "TIME_"))]:
        del os.environ[nome]


def sem_efeitos_de_fundo(crew):
    for nome in ("crew_recursos", "crew_gc"):
        fundo = crew.module(nome)
        fundo.disparar_original = fundo.disparar
        fundo.disparar = lambda: types.SimpleNamespace(poll=lambda: 0)
    triagem = crew.module("crew_triagem_pedido")
    triagem.conferir_original = triagem.conferir
    triagem.conferir = lambda a, nome, tipo: None
    crew.module("crew_main_vermelha").gh = lambda *args: "[]"
    crew.module("crew_autoatualiza").gh = lambda *args: (0, "[]")
    prs = crew.module("crew_prs")
    prs.buscar_original = prs.buscar
    prs.buscar = lambda caminho: []
    mesa = crew.module("crew_mesa")
    mesa.executar_original = mesa.executar
    mesa.executar = lambda argv, ambiente: ""
