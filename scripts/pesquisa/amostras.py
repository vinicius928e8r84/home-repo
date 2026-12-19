import json
import os
import shutil

from scripts.pesquisa import coleta, folha, legenda, pagina, quadros

TOP_OUTLIERS = 5
MEDIANOS = 3
DURACAO_MAXIMA_S = 3 * 3600


def escolher(estudo, quantos_outliers=TOP_OUTLIERS, quantos_medianos=MEDIANOS):
    fortes = [dict(v, papel="outlier") for v in estudo["melhores"][:quantos_outliers]]
    usados = {v["id"] for v in fortes}
    medios = [dict(v, papel="mediano") for v in estudo["medianos"] if v["id"] not in usados][:quantos_medianos]
    return fortes + medios


def bloqueadas(resultados):
    return [r["id"] for r in resultados if str((r.get("legenda") or {}).get("erro") or "").startswith("RequestBlocked")]


def gravar(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)


def edicao_com_video(video, destino, duracao_s, palavras):
    arquivo_video, motivo = coleta.baixar_video_pequeno(video["id"], destino)
    if not arquivo_video:
        return {"erro": motivo}
    pasta_quadros = os.path.join(destino, "quadros-do-video")
    try:
        return quadros.analisar(arquivo_video, duracao_s, palavras, pasta_quadros)
    finally:
        os.remove(arquivo_video)
        shutil.rmtree(pasta_quadros, ignore_errors=True)


def estudar_um(video, pasta, com_video=False):
    destino = os.path.join(pasta, video["id"])
    arquivo = os.path.join(destino, "analise.json")
    if os.path.exists(arquivo):
        with open(arquivo, encoding="utf-8") as lido:
            guardado = json.load(lido)
        if not (guardado.get("legenda") or {}).get("erro"):
            return guardado
        trechos, motivo = coleta.legenda_do_video(video["id"])
        if trechos:
            guardado["legenda"] = legenda.analisar(trechos, {"titulo": guardado["titulo"], "duracao_s": guardado["duracao_s"], "capitulos": guardado["capitulos"]})
            gravar(arquivo, guardado)
        return guardado
    os.makedirs(destino, exist_ok=True)
    try:
        info = pagina.ler(video["id"])
    except OSError as erro:
        return {"id": video["id"], "erro": type(erro).__name__}
    if not info:
        return {"id": video["id"], "erro": "a página do vídeo não trouxe os dados"}
    info["duracao_s"] = video.get("duracao_s")
    resultado = {"id": video["id"], "papel": video.get("papel"), "titulo": video.get("titulo") or info["titulo"], "views": info["views"] or video.get("views"),
                 "relativo": video.get("relativo"), "duracao_s": info["duracao_s"], "data": info["data"], "capitulos": info["capitulos"]}
    trechos, motivo = coleta.legenda_do_video(video["id"])
    resultado["legenda"] = legenda.analisar(trechos, dict(info, titulo=resultado["titulo"])) if trechos else {"erro": motivo}
    quadros_yt = coleta.baixar_quadros_do_youtube(video["id"], os.path.join(destino, "quadros"))
    resultado["imagem"] = quadros.medir_quadros(quadros_yt) if quadros_yt else None
    resultado["quadros"] = [os.path.relpath(c, pasta) for c in quadros_yt]
    if com_video and info["duracao_s"] and info["duracao_s"] <= DURACAO_MAXIMA_S:
        palavras = legenda.palavras_dos_trechos(trechos) if trechos else []
        resultado["edicao"] = edicao_com_video(video, destino, info["duracao_s"], palavras)
    else:
        resultado["edicao"] = None
    gravar(arquivo, resultado)
    return resultado


def estudar(estudo, pasta, quantos=(TOP_OUTLIERS, MEDIANOS), com_video=False):
    resultados = [estudar_um(v, pasta, com_video) for v in escolher(estudo, *quantos)]
    folha.folha_de_amostras(resultados, pasta, os.path.join(os.path.dirname(pasta), "folha-de-quadros.jpg"))
    return resultados
