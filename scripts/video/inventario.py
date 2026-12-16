import hashlib
import json
import math
import os
import subprocess
from datetime import datetime

from scripts.video.registro import FERRAMENTA

EXTENSOES = {".mp4", ".mkv", ".mov", ".webm", ".wav", ".m4a", ".mp3", ".flac"}
BLOCO = 1024 * 1024
RAIZ_DA_SESSAO = "."


def duracao_s(caminho):
    resposta = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", caminho],
        capture_output=True, text=True, check=False,
    )
    try:
        return round(float(resposta.stdout.strip()), 3), None
    except ValueError:
        motivo = resposta.stderr.strip().splitlines()[-1:] or ["o ffprobe não devolveu a duração"]
        return None, motivo[0]


def sha256(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for pedaco in iter(lambda: arquivo.read(BLOCO), b""):
            resumo.update(pedaco)
    return resumo.hexdigest()


def listar(pasta):
    achados = []
    for raiz, subpastas, nomes in os.walk(pasta):
        subpastas.sort()
        for nome in sorted(nomes):
            if os.path.splitext(nome)[1].lower() in EXTENSOES:
                achados.append(os.path.relpath(os.path.join(raiz, nome), pasta))
    return achados


def confirmar_copia(relativo, pasta_da_copia, resumo, bytes_):
    caminho = os.path.join(pasta_da_copia, relativo)
    if not os.path.isfile(caminho):
        return {"caminho": caminho, "confirmada": False, "motivo": "o arquivo não existe na cópia"}
    if os.path.getsize(caminho) != bytes_:
        return {"caminho": caminho, "confirmada": False, "motivo": "o tamanho da cópia é outro"}
    if sha256(caminho) != resumo:
        return {"caminho": caminho, "confirmada": False, "motivo": "o sha256 da cópia é outro"}
    return {"caminho": caminho, "confirmada": True, "motivo": None}


def inventariar_arquivo(pasta, relativo, pasta_da_copia):
    caminho = os.path.join(pasta, relativo)
    duracao, motivo = duracao_s(caminho)
    registro = {
        "arquivo": relativo,
        "onde": os.path.abspath(caminho),
        "bytes": os.path.getsize(caminho),
        "duracao_s": duracao,
        "sha256": sha256(caminho),
        "copia": None,
    }
    if motivo:
        registro["erro"] = motivo
    if pasta_da_copia:
        registro["copia"] = confirmar_copia(relativo, pasta_da_copia, registro["sha256"], registro["bytes"])
    return registro


def duracao_da_sessao(arquivos):
    duracoes = [a["duracao_s"] for a in arquivos if a["duracao_s"] is not None]
    return max(duracoes) if duracoes else None


def agrupar(arquivos):
    grupos = {}
    for arquivo in arquivos:
        nome = os.path.dirname(arquivo["arquivo"]) or RAIZ_DA_SESSAO
        grupos.setdefault(nome, []).append(arquivo)
    return [
        {"sessao": nome, "duracao_s": duracao_da_sessao(lista), "arquivos": lista}
        for nome, lista in sorted(grupos.items())
    ]


def totais(sessoes):
    arquivos = [a for s in sessoes for a in s["arquivos"]]
    segundos = sum(s["duracao_s"] or 0 for s in sessoes)
    copias = [a["copia"] for a in arquivos if a["copia"]]
    return {
        "sessoes": len(sessoes),
        "arquivos": len(arquivos),
        "bytes": sum(a["bytes"] for a in arquivos),
        "duracao_s": round(segundos, 3),
        "duracao_min": math.floor(segundos / 6) / 10,
        "sem_duracao": [a["arquivo"] for a in arquivos if a["duracao_s"] is None],
        "copias_confirmadas": sum(1 for c in copias if c["confirmada"]),
        "copias_conferidas": len(copias),
    }


def inventariar(pasta, pasta_da_copia=None):
    arquivos = [inventariar_arquivo(pasta, rel, pasta_da_copia) for rel in listar(pasta)]
    sessoes = agrupar(arquivos)
    return {
        "pasta": os.path.abspath(pasta),
        "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
        "ferramenta": FERRAMENTA,
        "totais": totais(sessoes),
        "sessoes": sessoes,
    }


def escrever(inventario, saida):
    os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
    with open(saida, "w", encoding="utf-8") as arquivo:
        json.dump(inventario, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")


def resumo(inventario):
    t = inventario["totais"]
    minutos = f"{t['duracao_min']:.1f}".replace(".", ",")
    inteiros, segundos = divmod(round(t["duracao_s"]), 60)
    linhas = [f"{t['sessoes']} sessões, {t['arquivos']} arquivos, {minutos} min ({inteiros} min {segundos} s)"]
    if t["copias_conferidas"]:
        linhas.append(f"cópia confirmada em {t['copias_confirmadas']} de {t['copias_conferidas']} arquivos")
    if t["sem_duracao"]:
        linhas.append(f"sem duração: {', '.join(t['sem_duracao'])}")
    return "\n".join(linhas)
