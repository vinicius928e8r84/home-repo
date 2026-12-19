import os
import sys
import sysconfig
import tempfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from scripts.freios import grafo

IGNORADOS_NO_REPOSITORIO = ("__pycache__", ".git", "node_modules", ".pytest_cache")
INICIALIZADORES_DA_MAQUINARIA = frozenset({"scripts/__init__.py", "scripts/freios/__init__.py", "scripts/freios/gravador.py"})


@dataclass
class Dados:
    arquivos: set = field(default_factory=set)
    pastas: set = field(default_factory=set)
    absolutos: set = field(default_factory=set)
    sempre: list = field(default_factory=list)
    ausentes: set = field(default_factory=set)

    def para_json(self):
        return {
            "arquivos": sorted(self.arquivos), "pastas": sorted(self.pastas), "absolutos": sorted(self.absolutos),
            "sempre": self.sempre, "ausentes": sorted(self.ausentes),
        }

    @classmethod
    def de_json(cls, dados):
        return cls(
            set(dados["arquivos"]), set(dados["pastas"]), set(dados["absolutos"]), list(dados["sempre"]),
            set(dados.get("ausentes", [])),
        )


def prefixos_do_sistema():
    pastas = {sys.prefix, sys.base_prefix, sys.exec_prefix, tempfile.gettempdir(), "/dev", "/proc", "/sys", "/etc", "/usr", "/lib", "/bin"}
    pastas.update(sysconfig.get_paths().values())
    pastas.add(str(Path.home() / ".cache" / "freios"))
    return tuple(sorted({os.path.realpath(p) for p in pastas if p}))


def _real(caminho):
    try:
        return os.path.realpath(caminho)
    except OSError:
        return os.path.abspath(caminho)


def relativo(raiz, caminho):
    real = _real(caminho)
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
    real = _real(caminho)
    if not _do_sistema(real, sistema):
        alvo["fora"].add(real)


def _executa_python(exe):
    return os.path.basename(exe).startswith("python") or os.path.realpath(exe) == os.path.realpath(sys.executable)


def _referencias_do_subprocesso(repo, raiz, evento, dados):
    exe, args, cwd = evento["exe"], evento["args"], evento["cwd"]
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


def _ruido(real, raiz):
    if real.endswith(".pyc") or "__pycache__" in real.split("/"):
        return True
    if relativo(raiz, real) is not None:
        return False
    casa = Path.home()
    pastas = {
        "/tmp", "/var/tmp", "/dev", "/proc", "/sys", os.path.realpath(tempfile.gettempdir()), str(casa / ".cache" / "freios"),
        str(casa / ".cache" / "Microsoft"), str(casa / ".npm"), str(casa / ".pki"),
    }
    return any(real == p or real.startswith(p + "/") for p in pastas)


def _guardar_arquivo(raiz, caminho, dados, sistema, forcar=False):
    real = _real(caminho)
    rel = relativo(raiz, real)
    if rel is not None:
        if rel != "." and _do_repositorio(rel):
            dados.arquivos.add(rel)
    elif forcar or not (_do_sistema(real, sistema) or _ruido(real, raiz)):
        dados.absolutos.add(real)


def _guardar_existencia(raiz, caminho, ok, eh_pasta, dados, sistema):
    real = _real(caminho)
    if ok and not eh_pasta:
        return _guardar_arquivo(raiz, caminho, dados, sistema)
    if ok or _ruido(real, raiz):
        return
    rel = relativo(raiz, real)
    if rel is not None and _do_repositorio(rel) or rel is None and not _do_sistema(real, sistema):
        dados.ausentes.add(caminho)


def _do_git(caminho, raiz):
    real = _real(caminho)
    return ".git" in real.split("/")[:-1] and not _ruido(real, raiz)


def aplicar_rastro(raiz, repo, eventos, dados, ignorar_rede=False):
    sistema = prefixos_do_sistema()
    for evento in eventos:
        tipo, caminho = evento[0], evento[1]
        if tipo in ("le", "lista", "existe") and _do_git(caminho, raiz):
            dados.sempre.append(f"subprocesso leu o estado do git: {caminho}")
        elif tipo == "sempre" and ignorar_rede and caminho.startswith("rede:"):
            continue
        elif tipo == "sempre":
            dados.sempre.append(f"subprocesso: {caminho}")
        elif tipo == "le":
            _guardar_arquivo(raiz, caminho, dados, sistema)
        elif tipo == "exec" and evento[2]:
            _guardar_arquivo(raiz, caminho, dados, sistema, forcar=True)
        elif tipo == "exec":
            dados.ausentes.add(caminho)
        elif tipo == "lista":
            rel = relativo(raiz, caminho)
            if rel is not None and rel in repo.pastas:
                dados.pastas.add(rel)
            elif rel is None and not (_do_sistema(_real(caminho), sistema) or _ruido(_real(caminho), raiz)):
                dados.absolutos.add(f"{_real(caminho)}/")
        elif tipo == "existe":
            _guardar_existencia(raiz, caminho, evento[2], evento[3], dados, sistema)
        elif tipo == "cria" and not _ruido(_real(caminho), raiz):
            dados.sempre.append(f"subprocesso criou ou removeu fora de tmp: {caminho}")


def dados_da_gravacao(raiz, repo, gravacao, fechamento, eventos=None, ignorar_rede=False):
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
    if gravacao["subprocessos"] and eventos is None:
        dados.sempre.append(f"subprocesso {os.path.basename(gravacao['subprocessos'][0]['exe'])} sem rastreio dos filhos (strace)")
    elif gravacao["subprocessos"]:
        aplicar_rastro(raiz, repo, eventos, dados, ignorar_rede)
    for evento in gravacao["subprocessos"]:
        _referencias_do_subprocesso(repo, raiz, evento, dados)
    dados.arquivos = _expandir(repo, dados.arquivos)
    return dados
