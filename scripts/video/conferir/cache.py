import ast
import functools
import importlib.metadata
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from scripts.video import medir

RAIZ = Path(__file__).resolve().parents[3]
DADOS = re.compile(r"[\"']([\w.-]+\.json)[\"']")
PACOTES = ("faster-whisper", "ctranslate2", "tokenizers", "numpy", "scipy", "opencv-python-headless")


def pasta_padrao():
    return os.environ.get("CONFERIR_CACHE") or str(Path.home() / ".cache" / "home-repo" / "conferir")


def ler(caminho):
    return Path(caminho).read_bytes()


def arquivo_do_modulo(nome):
    base = RAIZ / nome.replace(".", "/")
    for candidato in (base.with_suffix(".py"), base / "__init__.py"):
        if candidato.is_file():
            return candidato
    return None


def imports_do_repo(fonte):
    nomes = []
    for no in ast.walk(ast.parse(fonte)):
        if isinstance(no, ast.Import):
            nomes += [a.name for a in no.names]
        elif isinstance(no, ast.ImportFrom) and no.module:
            nomes += [no.module] + [f"{no.module}.{a.name}" for a in no.names]
    achados = (arquivo_do_modulo(n) for n in nomes if n.split(".")[0] == "scripts")
    return [a for a in achados if a]


def dados_do_modulo(caminho, fonte):
    achados = (caminho.with_name(n) for n in DADOS.findall(fonte))
    return [a for a in achados if a.is_file()]


def arquivos_do_codigo(*modulos):
    pilha = [Path(getattr(m, "__file__", m)).resolve() for m in modulos]
    vistos = set()
    while pilha:
        atual = pilha.pop()
        if atual in vistos:
            continue
        vistos.add(atual)
        if atual.suffix == ".py":
            fonte = ler(atual).decode("utf-8")
            pilha += [a.resolve() for a in imports_do_repo(fonte) + dados_do_modulo(atual, fonte)]
    return sorted(vistos)


def versao_do_pacote(nome):
    try:
        return importlib.metadata.version(nome)
    except importlib.metadata.PackageNotFoundError:
        return "ausente"


@functools.lru_cache(maxsize=1)
def versao_do_ffmpeg():
    try:
        feito = subprocess.run(["ffmpeg", "-version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    except FileNotFoundError:
        return "ffmpeg ausente"
    return feito.stdout.decode("utf-8", "replace").split("\n", 1)[0]


def versoes_das_ferramentas():
    return [versao_do_ffmpeg(), *(f"{p}={versao_do_pacote(p)}" for p in PACOTES)]


def assinatura_do_codigo(*modulos):
    h = hashlib.sha256()
    h.update(json.dumps(versoes_das_ferramentas()).encode("utf-8"))
    for arquivo in arquivos_do_codigo(*modulos):
        h.update(ler(arquivo))
    return h.hexdigest()


def identidade_do_arquivo(video):
    st = os.stat(video)
    return [str(Path(video).resolve()), st.st_size, st.st_mtime_ns]


def identidade_do_audio(video):
    cmd = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(video), "-map", "0:a:0", "-c", "copy", "-f", "md5", "-"]
    feito = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    resumo = feito.stdout.decode("utf-8", "replace").strip()
    if feito.returncode or not resumo.startswith("MD5="):
        return identidade_do_arquivo(video)
    return ["audio", resumo]


def chave(quem, dados):
    base = json.dumps([*quem, *dados], sort_keys=True, default=medir.nativo)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:32]


def caminho(pasta, nome, ch, sufixo):
    return Path(pasta) / f"{nome}-{ch}.{sufixo}"


def gravar_atomico(destino, escrever):
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=destino.parent, prefix=destino.name, suffix=".tmp")
    os.close(fd)
    try:
        escrever(tmp)
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def salvar_npz(destino, dados):
    with open(destino, "wb") as f:
        np.savez(f, **dados)


def lembrar_json(pasta, quem, dados, fazer):
    if not pasta:
        return fazer()
    try:
        destino = caminho(pasta, dados[0], chave(quem, dados), "json")
    except (OSError, TypeError):
        return fazer()
    if destino.is_file():
        return json.loads(destino.read_text(encoding="utf-8"))
    feito = fazer()
    texto = json.dumps(feito, ensure_ascii=False, default=medir.nativo)
    gravar_atomico(destino, lambda tmp: Path(tmp).write_text(texto, encoding="utf-8"))
    return json.loads(texto)


def lembrar_amostra(pasta, quem, dados, fazer):
    if not pasta:
        return fazer()
    try:
        destino = caminho(pasta, dados[0], chave(quem, dados), "npz")
    except (OSError, TypeError):
        return fazer()
    if destino.is_file():
        with np.load(destino, allow_pickle=False) as lido:
            return {k: (lido[k].tolist() if lido[k].dtype.kind in "US" else lido[k]) for k in lido.files if k != "taxa"} | {"taxa": lido["taxa"].item()}
    feito = fazer()
    guardar = {k: (np.array(v) if isinstance(v, list) else v) for k, v in feito.items()}
    gravar_atomico(destino, lambda tmp: salvar_npz(tmp, guardar))
    return feito
