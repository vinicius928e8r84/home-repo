import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from scripts.video import medir

LIMITES = Path(__file__).with_name("limites.json")


def pasta_padrao():
    return os.environ.get("CONFERIR_CACHE") or str(Path.home() / ".cache" / "home-repo" / "conferir")


def assinatura_do_codigo(*modulos):
    h = hashlib.sha256(LIMITES.read_bytes())
    for m in modulos:
        h.update(Path(m.__file__).read_bytes())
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
