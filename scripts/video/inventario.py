import hashlib
import json
import math
import os
import subprocess
from datetime import datetime

from scripts.video.registro import FERRAMENTA

PREFIXO_DO_ORIGINAL = "sf-v3"
EXTENSAO_DO_ORIGINAL = ".mp4"
RESOLUCAO_DO_ORIGINAL = (1920, 1080)
BLOCO = 1024 * 1024
RAIZ_DA_SESSAO = "."


def sondar(caminho):
    resposta = subprocess.run(
        ["nice", "-n", "19", "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "format=duration:stream=width,height", "-of", "json", caminho],
        capture_output=True, text=True, check=False,
    )
    try:
        dados = json.loads(resposta.stdout)
        video = dados["streams"][0]
        return {"duracao_s": round(float(dados["format"]["duration"]), 3),
                "largura": int(video["width"]), "altura": int(video["height"]), "erro": None}
    except (ValueError, KeyError, IndexError):
        motivo = resposta.stderr.strip().splitlines()[-1:] or ["o ffprobe não devolveu duração e resolução do vídeo"]
        return {"duracao_s": None, "largura": None, "altura": None, "erro": motivo[0]}


def sha256(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for pedaco in iter(lambda: arquivo.read(BLOCO), b""):
            resumo.update(pedaco)
    return resumo.hexdigest()


def e_original(nome):
    base, extensao = os.path.splitext(nome.lower())
    return base.startswith(PREFIXO_DO_ORIGINAL) and extensao == EXTENSAO_DO_ORIGINAL


def listar(pasta):
    originais, ignorados = [], []
    for raiz, subpastas, nomes in os.walk(pasta):
        subpastas.sort()
        for nome in sorted(nomes):
            relativo = os.path.relpath(os.path.join(raiz, nome), pasta)
            (originais if e_original(nome) else ignorados).append(relativo)
    return originais, ignorados


def recusa_da_copia(caminho, original):
    if not os.path.isfile(caminho):
        return "o arquivo não existe na cópia"
    if os.path.getsize(caminho) != original["bytes"]:
        return "o tamanho da cópia é outro"
    if sondar(caminho)["duracao_s"] != original["duracao_s"]:
        return "a duração da cópia é outra"
    if sha256(caminho) != original["sha256"]:
        return "o sha256 da cópia é outro"
    return None


def confirmar_copia(relativo, pasta_da_copia, original):
    caminho = os.path.join(pasta_da_copia, relativo)
    motivo = recusa_da_copia(caminho, original)
    return {"caminho": caminho, "confirmada": motivo is None, "motivo": motivo}


def motivo_da_resolucao(sonda):
    if sonda["erro"]:
        return None
    if (sonda["largura"], sonda["altura"]) != RESOLUCAO_DO_ORIGINAL:
        achada = f"{sonda['largura']}x{sonda['altura']}"
        esperada = "x".join(str(n) for n in RESOLUCAO_DO_ORIGINAL)
        return f"o original precisa ter {esperada} e este tem {achada}"
    return None


def resolucao_de(sonda):
    return None if sonda["erro"] else f"{sonda['largura']}x{sonda['altura']}"


def inventariar_arquivo(pasta, relativo, pasta_da_copia):
    caminho = os.path.join(pasta, relativo)
    sonda = sondar(caminho)
    motivo = motivo_da_resolucao(sonda)
    if motivo:
        return {"arquivo": relativo, "resolucao": resolucao_de(sonda), "recusado": motivo}
    registro = {
        "arquivo": relativo,
        "onde": os.path.abspath(caminho),
        "bytes": os.path.getsize(caminho),
        "duracao_s": sonda["duracao_s"],
        "resolucao": resolucao_de(sonda),
        "sha256": sha256(caminho),
        "copia": None,
    }
    if sonda["erro"]:
        registro["erro"] = sonda["erro"]
    if pasta_da_copia:
        registro["copia"] = confirmar_copia(relativo, pasta_da_copia, registro)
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


def totais(sessoes, recusados=(), ignorados=()):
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
        "recusados": len(recusados),
        "ignorados": len(ignorados),
        "copias_confirmadas": sum(1 for c in copias if c["confirmada"]),
        "copias_conferidas": len(copias),
    }


def inventariar(pasta, pasta_da_copia=None):
    relativos, ignorados = listar(pasta)
    lidos = [inventariar_arquivo(pasta, rel, pasta_da_copia) for rel in relativos]
    recusados = [a for a in lidos if "recusado" in a]
    sessoes = agrupar([a for a in lidos if "recusado" not in a])
    return {
        "pasta": os.path.abspath(pasta),
        "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
        "ferramenta": FERRAMENTA,
        "totais": totais(sessoes, recusados, ignorados),
        "sessoes": sessoes,
        "recusados": recusados,
        "ignorados": ignorados,
    }


def tem_problema(inventario):
    t = inventario["totais"]
    return bool(t["sem_duracao"] or t["recusados"] or t["copias_confirmadas"] < t["copias_conferidas"])


def escrever(inventario, saida):
    os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
    with open(saida, "w", encoding="utf-8") as arquivo:
        json.dump(inventario, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")


def linhas_dos_problemas(inventario):
    t = inventario["totais"]
    linhas = [f"recusado: {r['arquivo']}: {r['recusado']}" for r in inventario["recusados"]]
    if t["sem_duracao"]:
        linhas.append(f"sem duração: {', '.join(t['sem_duracao'])}")
    for sessao in inventario["sessoes"]:
        for a in sessao["arquivos"]:
            if a["copia"] and not a["copia"]["confirmada"]:
                linhas.append(f"cópia não confirmada: {a['arquivo']}: {a['copia']['motivo']}")
    return linhas


def resumo(inventario):
    t = inventario["totais"]
    minutos = f"{t['duracao_min']:.1f}".replace(".", ",")
    inteiros, segundos = divmod(round(t["duracao_s"]), 60)
    linhas = [f"{t['sessoes']} sessões, {t['arquivos']} arquivos, {minutos} min ({inteiros} min {segundos} s)"]
    if t["ignorados"]:
        linhas.append(f"{t['ignorados']} arquivos ignorados (só entram os {PREFIXO_DO_ORIGINAL}*{EXTENSAO_DO_ORIGINAL})")
    if t["copias_conferidas"]:
        linhas.append(f"cópia confirmada em {t['copias_confirmadas']} de {t['copias_conferidas']} arquivos")
    return "\n".join(linhas + linhas_dos_problemas(inventario))
