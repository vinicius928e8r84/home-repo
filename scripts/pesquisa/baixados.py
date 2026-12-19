import glob
import json
import os
import re
import shutil
import subprocess

from scripts.pesquisa import amostras, legenda, quadros

MARCAS_DE_TEMPO = re.compile(r"((?:\d+:)?\d+:\d+[.,]\d+)\s+-->\s+((?:\d+:)?\d+:\d+[.,]\d+)")
ETIQUETAS = re.compile(r"<[^>]+>")


def segundos(texto):
    total = 0.0
    for parte in texto.replace(",", ".").split(":"):
        total = total * 60 + float(parte)
    return total


def linhas_limpas(linhas):
    return [ETIQUETAS.sub("", linha).strip() for linha in linhas if ETIQUETAS.sub("", linha).strip()]


def ler_vtt(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        blocos = re.split(r"\n\s*\n", arquivo.read().replace("\r\n", "\n"))
    trechos, anteriores = [], set()
    for bloco in blocos:
        linhas = bloco.split("\n")
        indice = next((i for i, linha in enumerate(linhas) if MARCAS_DE_TEMPO.search(linha)), None)
        if indice is None:
            continue
        inicio, fim = (segundos(t) for t in MARCAS_DE_TEMPO.search(linhas[indice]).groups())
        texto = linhas_limpas(linhas[indice + 1:])
        novas = [linha for linha in texto if linha not in anteriores]
        anteriores = set(texto)
        if novas:
            trechos.append({"text": " ".join(novas), "start": inicio, "duration": max(0.1, fim - inicio)})
    return trechos


def duracao_do_video(caminho):
    resposta = subprocess.run(["nice", "-n", "19", "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", caminho],
                              capture_output=True, text=True, check=False)
    try:
        return float(resposta.stdout.strip())
    except ValueError:
        return None


def titulos_da_lista(pasta):
    nomes = sorted(glob.glob(os.path.join(pasta, "lista-*.json")))
    if not nomes:
        return {}
    with open(nomes[-1], encoding="utf-8") as arquivo:
        return {v["id"]: v.get("titulo") or v["id"] for v in json.load(arquivo)["videos"]}


def ids_da_pasta(pasta):
    return sorted({os.path.splitext(n)[0] for n in os.listdir(pasta) if n.endswith((".vtt", ".mp4"))})


def analisar_um(video_id, entrada, destino, titulo):
    vtt, mp4 = (os.path.join(entrada, video_id + ext) for ext in (".vtt", ".mp4"))
    duracao = duracao_do_video(mp4) if os.path.exists(mp4) else None
    trechos = ler_vtt(vtt) if os.path.exists(vtt) else []
    detalhes = {"titulo": titulo, "duracao_s": duracao, "capitulos": []}
    resultado = {"id": video_id, "origem": "baixados", "titulo": titulo, "duracao_s": duracao,
                 "legenda": legenda.analisar(trechos, detalhes) if trechos else {"erro": "sem legenda (.vtt) na pasta"}}
    pasta_quadros = os.path.join(destino, "quadros-do-video")
    if duracao:
        try:
            resultado["edicao"] = quadros.analisar(mp4, duracao, legenda.palavras_dos_trechos(trechos), pasta_quadros)
        finally:
            shutil.rmtree(pasta_quadros, ignore_errors=True)
    else:
        resultado["edicao"] = {"erro": "sem vídeo (.mp4) legível na pasta"}
    os.makedirs(destino, exist_ok=True)
    amostras.gravar(os.path.join(destino, "analise.json"), resultado)
    return resultado


def analisar_pasta(baixados, saida):
    resumo = []
    for canal in sorted(n for n in os.listdir(baixados) if os.path.isdir(os.path.join(baixados, n))):
        entrada = os.path.join(baixados, canal)
        titulos = titulos_da_lista(os.path.join(saida, canal))
        resultados = [analisar_um(i, entrada, os.path.join(saida, canal, "amostras", i), titulos.get(i, i)) for i in ids_da_pasta(entrada)]
        resumo.append({"canal": canal, "videos": len(resultados), "sem_legenda": [r["id"] for r in resultados if r["legenda"].get("erro")]})
    return resumo
