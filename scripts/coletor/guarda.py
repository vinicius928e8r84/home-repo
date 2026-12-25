import fcntl
import json
import os
from contextlib import contextmanager
from datetime import datetime

CAMPOS = ("id", "fonte", "data", "texto")


def pasta_privada(caminho):
    caminho.mkdir(mode=0o700, parents=True, exist_ok=True)
    caminho.chmod(0o700)
    return caminho


@contextmanager
def tranca(pasta, esperar=True):
    with open(pasta_privada(pasta) / ".tranca", "w", opener=_so_do_dono) as arquivo:
        fcntl.flock(arquivo, fcntl.LOCK_EX if esperar else fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _falta(registro):
    if not isinstance(registro, dict):
        return "campos"
    faltam = [campo for campo in CAMPOS if not isinstance(registro.get(campo), str)]
    if faltam:
        return ", ".join(faltam)
    try:
        momento(registro["data"])
    except ValueError:
        return "data válida"
    return ""


def ler(caminho):
    if not caminho.exists():
        return []
    registros = []
    with open(caminho, "rb") as linhas:
        for linha in linhas:
            try:
                registro = json.loads(linha.decode("utf-8"))
            except ValueError:
                continue
            if not _falta(registro):
                registros.append(registro)
    return registros


def _termina_em_linha(caminho):
    if not caminho.exists() or caminho.stat().st_size == 0:
        return True
    with open(caminho, "rb") as arquivo:
        arquivo.seek(-1, os.SEEK_END)
        return arquivo.read(1) == b"\n"


def acrescentar(caminho, registros):
    vistos = {registro["id"] for registro in ler(caminho)}
    novos = []
    for registro in registros:
        falta = _falta(registro)
        if falta:
            raise ValueError(f"registro sem {falta}")
        if registro["id"] not in vistos:
            vistos.add(registro["id"])
            novos.append(registro)
    if novos:
        pasta_privada(caminho.parent)
        inicio = "" if _termina_em_linha(caminho) else "\n"
        linhas = "".join(json.dumps(novo, ensure_ascii=False) + "\n" for novo in novos)
        with open(caminho, "a", encoding="utf-8", opener=_so_do_dono) as arquivo:
            arquivo.write(inicio + linhas)
    return len(novos)


def _so_do_dono(caminho, modos):
    return os.open(caminho, modos, 0o600)


def trocar(caminho, texto):
    pasta_privada(caminho.parent)
    novo = caminho.with_name(caminho.name + ".novo")
    with open(novo, "w", encoding="utf-8", opener=_so_do_dono) as arquivo:
        arquivo.write(texto)
    os.replace(novo, caminho)


def momento(data, fuso=None):
    return datetime.fromisoformat(data.replace("Z", "+00:00")).astimezone(fuso)
