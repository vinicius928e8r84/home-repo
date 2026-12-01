import os
import shutil
import stat
import sys
import tempfile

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
