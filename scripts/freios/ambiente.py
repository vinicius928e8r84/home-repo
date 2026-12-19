import hashlib
import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
ARQUIVOS_DA_MAQUINARIA = ("ambiente.py", "chave.py", "dados.py", "executor.py", "grafo.py", "gravador.py", "rapido.py", "rastro.py", "registro.py")
PREFIXOS_DE_RUIDO = ("SSH_", "TMUX", "GIT_", "XDG_SESSION_", "TERM_", "ITERM_", "VTE_", "WT_")
NOMES_DE_RUIDO = frozenset({
    "TERM", "PWD", "OLDPWD", "SHLVL", "_", "DISPLAY", "WINDOWID", "COLORTERM", "LINES", "COLUMNS", "STY",
    "DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "INVOCATION_ID", "JOURNAL_STREAM", "MANAGERPID", "SYSTEMD_EXEC_PID",
})


def variaveis_da_chave(ambiente=None):
    atual = os.environ if ambiente is None else ambiente
    return {
        nome: valor for nome, valor in sorted(atual.items())
        if nome not in NOMES_DE_RUIDO and not nome.startswith(PREFIXOS_DE_RUIDO)
    }


def versao_do_programa(nome, argumento):
    caminho = shutil.which(nome)
    if not caminho:
        return f"{nome}:ausente"
    try:
        saida = subprocess.run([caminho, argumento], capture_output=True, timeout=15, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return f"{nome}:ilegivel"
    return f"{nome}:{os.path.realpath(caminho)}:{hashlib.sha256(saida).hexdigest()}"


def travas_do_node(raiz, arquivos):
    resumo = hashlib.sha256()
    for arquivo in sorted(a for a in arquivos if os.path.basename(a) == "package-lock.json"):
        pasta = os.path.dirname(arquivo)
        for lock in (arquivo, os.path.join(pasta, "node_modules", ".package-lock.json")):
            try:
                conteudo = Path(raiz, lock).read_bytes()
            except OSError:
                conteudo = b"-"
            resumo.update(lock.encode() + b"\0" + conteudo + b"\0")
    return resumo.hexdigest()


def ferramentas(raiz, arquivos):
    return [versao_do_programa("node", "--version"), versao_do_programa("ffmpeg", "-version"), travas_do_node(raiz, arquivos)]


def versoes_instaladas():
    pares = set()
    for distribuicao in importlib.metadata.distributions():
        nome = distribuicao.metadata["Name"]
        if nome:
            pares.add(f"{nome.lower()}=={distribuicao.version}")
    return sorted(pares)


def hash_da_maquinaria():
    resumo = hashlib.sha256()
    for nome in ARQUIVOS_DA_MAQUINARIA:
        caminho = PASTA / nome
        resumo.update(nome.encode() + b"\0" + (caminho.read_bytes() if caminho.exists() else b"-") + b"\0")
    return resumo.hexdigest()


def impressao(versoes=None, externas=None, raiz=None, arquivos=()):
    partes = [
        sys.version,
        str(Path(sys.executable).resolve()),
        platform.platform(),
        hash_da_maquinaria(),
        *(externas if externas is not None else ferramentas(raiz or PASTA.parents[1], arquivos)),
        *(versoes() if versoes else versoes_instaladas()),
    ]
    return hashlib.sha256("\n".join(partes).encode()).hexdigest()
