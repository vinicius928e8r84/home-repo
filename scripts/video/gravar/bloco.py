import dataclasses
import hashlib
import json
import os
import subprocess

import numpy

from scripts.video.audio import ErroDeAudio
from scripts.video.transcricao import ErroDeTranscricao
from scripts.video import audio, candidatas, candidatas_entrada, cobertura, fala, transcricao, transcricao_pc
from scripts.video.gravar import quadros
from scripts.video.gravar.base import OK, ErroDaGravacao, aviso, certo, errado

MODELO_LEVE = "small"
CACHE = "transcricao"
REGRAVAR = "regravar.md"


def carregar_leve(threads):
    try:
        from faster_whisper import WhisperModel

        return WhisperModel(MODELO_LEVE, device="cpu", compute_type="int8", cpu_threads=threads, local_files_only=True)
    except (ImportError, OSError, RuntimeError, ValueError) as erro:
        raise ErroDaGravacao(f"o modelo leve {MODELO_LEVE} não abriu: {erro}") from erro


def escolher_motor(threads):
    return transcricao.carregar_modelo(threads, "int8") if transcricao_pc.ligado() else carregar_leve(threads)


def transcrever(arquivo, faixa, motor):
    with audio.pasta_de_trabalho() as pasta:
        wav = audio.extrair(arquivo, os.path.join(pasta, "voz.wav"), faixa)
        return fala.sem_anuncio_de_tomada(transcricao.transcrever(motor, wav))


def caminho_do_cache(arquivo, saida, faixa):
    estado = os.stat(arquivo)
    selo = hashlib.sha256(f"{os.path.abspath(arquivo)}|{estado.st_size}|{estado.st_mtime_ns}|{faixa}".encode()).hexdigest()[:10]
    return os.path.join(saida, CACHE, f"{os.path.splitext(os.path.basename(arquivo))[0].replace(' ', '_')}-faixa{faixa}-{selo}.json")


def palavras_do_arquivo(arquivo, saida, faixa, abrir_motor):
    cache = caminho_do_cache(arquivo, saida, faixa)
    if os.path.isfile(cache):
        return candidatas_entrada.ler_palavras(cache)
    palavras = transcrever(arquivo, faixa, abrir_motor())
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    gravado = [{"s": p["inicio"], "e": p["fim"], "w": p["palavra"], "p": p.get("certeza")} for p in palavras]
    with open(cache, "w", encoding="utf-8") as destino:
        json.dump(gravado, destino, ensure_ascii=False)
    return palavras


def frases_do_bloco(roteiro, cenas, pasta_kit):
    do_roteiro = candidatas_entrada.ler_roteiro(roteiro)
    frases = []
    sem_frase = []
    for cena in cenas:
        if pasta_kit and os.path.isfile(os.path.join(pasta_kit, f"cena_{cena}.json")):
            achadas = [{"id": f["id"], "cena": cena, "frase": f["frase"]} for f in cobertura.kit_da_cena(cena, pasta_kit)[0]]
        else:
            achadas = [f for f in do_roteiro if f["cena"] == cena]
        frases += achadas
        if not achadas:
            sem_frase.append(cena)
    if sem_frase:
        raise ErroDaGravacao(f"o roteiro {roteiro} não tem frases para a(s) cena(s) {', '.join(map(str, sem_frase))}")
    return frases


def prontas_por_frase(frases, palavras_por_arquivo):
    prontas = {}
    for arquivo, palavras in palavras_por_arquivo.items():
        for cena in candidatas.encontrar(frases, palavras, arquivo)["cenas"]:
            boas = [t for t in cena["tentativas"] if t["completa"]]
            if boas:
                prontas.setdefault(cena["id"], (arquivo, boas[0]))
    return prontas


def cobertura_do_bloco(frases, prontas):
    faltam = [f for f in frases if f["id"] not in prontas]
    if not faltam:
        return certo("cobertura", f"as {len(frases)} frases do bloco têm uma tentativa completa")
    lista = "; ".join(f"{f['id']} “{f['frase']}”" for f in faltam)
    return errado("cobertura", f"{len(faltam)} de {len(frases)} frases sem tentativa completa: {lista}", f"regrave estas frases antes de desmontar o estúdio; a lista está em {REGRAVAR}")


def texto_do_regravar(frases, prontas, cenas):
    linhas = [f"# Regravar (checar-bloco, cenas {', '.join(map(str, cenas))})", ""]
    linhas += [f"- {f['id']} (cena {f['cena']}): “{f['frase']}”" for f in frases if f["id"] not in prontas]
    return "\n".join(linhas + ([""] if len(linhas) > 2 else ["Nenhuma frase faltando.", ""]))


def amostras_da_janela(arquivo, inicio, fim):
    filtro = f"fps=1/{quadros.PASSO_DA_AMOSTRA_S},scale={quadros.LARGURA_DA_AMOSTRA}:{quadros.ALTURA_DA_AMOSTRA},format=gray"
    comando = ["nice", "-n", "19", "ffmpeg", "-nostdin", "-loglevel", "error", "-ss", str(inicio), "-to", str(max(fim, inicio + quadros.PASSO_DA_AMOSTRA_S)), "-i", arquivo, "-vf", filtro, "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    bruto = numpy.frombuffer(subprocess.run(comando, capture_output=True, check=False).stdout, dtype=numpy.uint8)
    tamanho = quadros.LARGURA_DA_AMOSTRA * quadros.ALTURA_DA_AMOSTRA
    return bruto[: len(bruto) // tamanho * tamanho].reshape(-1, quadros.ALTURA_DA_AMOSTRA, quadros.LARGURA_DA_AMOSTRA)


def janelas_das_cenas(frases, prontas):
    cena_de = {f["id"]: f["cena"] for f in frases}
    janelas = {}
    for id_, (arquivo, tentativa) in prontas.items():
        antes = janelas.get((cena_de[id_], arquivo), (tentativa["inicio"], tentativa["fim"]))
        janelas[(cena_de[id_], arquivo)] = (min(antes[0], tentativa["inicio"]), max(antes[1], tentativa["fim"]))
    return janelas


def tela_da_cena(cena, onde, referencia, esperada):
    arquivo, janela = onde
    nome = f"tela da cena {cena}"
    pedido = f"; o roteiro pede: {esperada}" if esperada else ""
    if not referencia:
        return aviso(nome, f"sem PNG de referência para a cena (--telas){pedido}")
    achado = quadros.tela_esperada(amostras_da_janela(arquivo, *janela), referencia)
    if achado.estado == OK:
        return dataclasses.replace(achado, nome=nome)
    return aviso(nome, f"{achado.detalhe} em {os.path.basename(arquivo)}{pedido}", achado.conserto)


def telas_do_bloco(frases, prontas, telas, esperadas):
    achados = []
    for (cena, arquivo), janela in sorted(janelas_das_cenas(frases, prontas).items()):
        achados.append(tela_da_cena(cena, (arquivo, janela), telas.get(str(cena)), esperadas.get(str(cena))))
    return achados


def telas_esperadas(roteiro):
    dados = candidatas_entrada.ler_json(roteiro)
    cenas = dados.get("cenas") if isinstance(dados, dict) else None
    return {str(n): c["tela"] for n, c in (cenas or {}).items() if isinstance(c, dict) and c.get("tela")}


def checar(pedido, abrir_motor):
    frases = frases_do_bloco(pedido["roteiro"], pedido["cenas"], pedido["kit"])
    motor = []
    abrir_uma_vez = lambda: motor[0] if motor else motor.append(abrir_motor()) or motor[0]
    palavras = {a: palavras_do_arquivo(a, pedido["saida"], pedido["faixa"], abrir_uma_vez) for a in pedido["arquivos"]}
    prontas = prontas_por_frase(frases, palavras)
    with open(os.path.join(pedido["saida"], REGRAVAR), "w", encoding="utf-8") as destino:
        destino.write(texto_do_regravar(frases, prontas, pedido["cenas"]))
    telas = telas_do_bloco(frases, prontas, pedido["telas"], telas_esperadas(pedido["roteiro"]))
    return [cobertura_do_bloco(frases, prontas)] + telas
