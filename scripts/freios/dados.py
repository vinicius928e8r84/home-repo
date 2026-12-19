import os
import sys
import sysconfig
import tempfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from scripts.freios import grafo

IGNORADOS_NO_REPOSITORIO = ("__pycache__", ".git", "node_modules", ".pytest_cache")
PROGRAMAS_QUE_LEEM_O_REPOSITORIO = {"git"}
INICIALIZADORES_DA_MAQUINARIA = frozenset({"scripts/__init__.py", "scripts/freios/__init__.py", "scripts/freios/gravador.py"})


@dataclass
class Dados:
    arquivos: set = field(default_factory=set)
    pastas: set = field(default_factory=set)
    absolutos: set = field(default_factory=set)
    sempre: list = field(default_factory=list)

    def para_json(self):
        return {
            "arquivos": sorted(self.arquivos), "pastas": sorted(self.pastas),
            "absolutos": sorted(self.absolutos), "sempre": self.sempre,
        }

    @classmethod
    def de_json(cls, dados):
        return cls(set(dados["arquivos"]), set(dados["pastas"]), set(dados["absolutos"]), list(dados["sempre"]))


def prefixos_do_sistema():
    pastas = {sys.prefix, sys.base_prefix, sys.exec_prefix, tempfile.gettempdir(), "/dev", "/proc", "/sys", "/etc", "/usr", "/lib", "/bin"}
    pastas.update(sysconfig.get_paths().values())
    pastas.add(str(Path.home() / ".cache" / "freios"))
    return tuple(sorted({os.path.realpath(p) for p in pastas if p}))


def relativo(raiz, caminho):
    real = os.path.realpath(caminho)
    try:
        return PurePosixPath(Path(real).relative_to(raiz)).as_posix()
    except ValueError:
        return None


def _do_repositorio(rel):
    return not any(parte in IGNORADOS_NO_REPOSITORIO for parte in rel.split("/"))


def _do_sistema(real, sistema):
    return any(real == p or real.startswith(p + os.sep) for p in sistema)


def _classificar(raiz, caminho, sistema, alvo):
    rel = relativo(raiz, caminho)
    if rel is not None:
        if rel != "." and _do_repositorio(rel):
            alvo["repo"].add(rel)
        return
    real = os.path.realpath(caminho)
    if not _do_sistema(real, sistema):
        alvo["fora"].add(real)


def _executa_python(exe):
    return os.path.basename(exe).startswith("python") or os.path.realpath(exe) == os.path.realpath(sys.executable)


def _pasta_efetiva(raiz, cwd, args):
    pasta = cwd or raiz
    for indice, argumento in enumerate(args[:-1]):
        if argumento == "-C":
            pasta = os.path.join(pasta, args[indice + 1])
    return pasta


def _subcomando_do_git(args):
    pulos = 0
    for indice, argumento in enumerate(args[1:], start=1):
        if pulos:
            pulos -= 1
        elif argumento in ("-C", "-c"):
            pulos = 1
        elif not argumento.startswith("-"):
            return indice
    return None


def _cria_repositorio_fora(raiz, args):
    indice = _subcomando_do_git(args)
    if indice is None or args[indice] not in ("init", "clone"):
        return False
    absolutos = [a for a in args[indice + 1:] if os.path.isabs(a)]
    destino = absolutos[-1:] if args[indice] == "clone" else absolutos
    return bool(destino) and all(relativo(raiz, a) is None for a in absolutos)


def _referencias_do_subprocesso(repo, raiz, evento, dados):
    exe, args, cwd = evento["exe"], evento["args"], evento["cwd"]
    nome = os.path.basename(exe)
    dentro = relativo(raiz, _pasta_efetiva(raiz, cwd, args)) is not None
    if dentro and nome == "git" and _cria_repositorio_fora(raiz, args):
        dentro = False
    if nome in PROGRAMAS_QUE_LEEM_O_REPOSITORIO and dentro:
        dados.sempre.append(f"subprocesso {nome} lê o estado do repositório (git)")
    for indice, argumento in enumerate(args):
        if _executa_python(exe) and args[indice - 1:indice] == ["-m"]:
            dados.arquivos.update(repo.arquivos_do_modulo(argumento))
        elif _executa_python(exe) and args[indice - 1:indice] == ["-c"]:
            dados.arquivos.update(_modulos_do_programa(repo, argumento))
        else:
            dados.arquivos.update(_arquivos_do_argumento(repo, raiz, argumento, cwd))


def _modulos_do_programa(repo, programa):
    analise = grafo.analisar("<programa>.py", programa)
    achados = []
    for nome in analise.modulos:
        achados += repo.arquivos_do_modulo(nome)
    return achados


def _arquivos_do_argumento(repo, raiz, argumento, cwd):
    if "\n" in argumento or len(argumento) > 300:
        return []
    candidatos = [argumento] if os.path.isabs(argumento) else [os.path.join(cwd or raiz, argumento)]
    achados = []
    for candidato in candidatos:
        rel = relativo(raiz, candidato)
        if rel is not None:
            achados += repo.arquivos_do_caminho(rel, "")
    return achados


def _expandir(repo, arquivos):
    todos = set(arquivos)
    for arquivo in list(arquivos):
        if arquivo.endswith(".py"):
            todos |= repo.fechamento(arquivo).arquivos
    return todos


def modulos_carregados(raiz, gravacao):
    achados = set()
    for caminho in gravacao.get("modulos", []):
        rel = relativo(raiz, caminho)
        if rel is not None and _do_repositorio(rel):
            achados.add(rel)
    return achados


def dados_da_gravacao(raiz, repo, gravacao, fechamento):
    sistema = prefixos_do_sistema()
    abertos = {"repo": set(), "fora": set()}
    listadas = {"repo": set(), "fora": set()}
    for caminho, so_escreveu in gravacao["abertos"].items():
        if not so_escreveu:
            _classificar(raiz, caminho, sistema, abertos)
    for caminho in gravacao["pastas"]:
        _classificar(raiz, caminho, sistema, listadas)
    dados = Dados()
    carregados = modulos_carregados(raiz, gravacao)
    de_fora = carregados - fechamento.arquivos - INICIALIZADORES_DA_MAQUINARIA
    if de_fora:
        dados.sempre.append(f"importou em tempo de execução, fora do grafo estático: {sorted(de_fora)[0]}")
    dados.arquivos = set(abertos["repo"]) - carregados
    dados.pastas = {p for p in listadas["repo"] if p in repo.pastas}
    dados.absolutos = abertos["fora"] | {f"{p}/" for p in listadas["fora"]}
    if gravacao["subprocessos"] and gravacao.get("filhos_conhecidos") is not True:
        dados.sempre.append(f"subprocesso {os.path.basename(gravacao['subprocessos'][0]['exe'])} lê o que a chave não enxerga")
    for evento in gravacao["subprocessos"]:
        _referencias_do_subprocesso(repo, raiz, evento, dados)
    dados.arquivos = _expandir(repo, dados.arquivos)
    return dados
