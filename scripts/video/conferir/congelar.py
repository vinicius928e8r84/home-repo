import json
import os
import re

from scripts.video import aprovado as leitor
from scripts.video.conferir import ouvir
from scripts.video.conferir.base import LIMITES, ErroDeConferencia
from scripts.video.roteiro import formas_do_texto

FIM_DE_FRASE = (".", "?", "!")


def frases_do_ouvido(palavras):
    pausa, maximo = LIMITES["nada_some"]["pausa_s"], LIMITES["nada_some"]["frase_maxima"]
    frases, atual = [], []
    for p in palavras:
        if atual and (p["inicio"] - atual[-1]["fim"] >= pausa or len(atual) >= maximo):
            frases.append(atual)
            atual = []
        atual.append(p)
        if p["palavra"].endswith(FIM_DE_FRASE):
            frases.append(atual)
            atual = []
    return frases + ([atual] if atual else [])


def falas_do_ouvido(palavras):
    falas = []
    for frase in frases_do_ouvido(palavras):
        if formas_do_texto(" ".join(p["palavra"] for p in frase)):
            falas.append({"n": len(falas) + 1, "texto": " ".join(p["palavra"] for p in frase), "de": frase[0]["inicio"], "ate": frase[-1]["fim"]})
    return falas


def segundos_de(tempo):
    if isinstance(tempo, (int, float)):
        return float(tempo)
    achado = re.fullmatch(r"(\d+):(\d+(?:[.,]\d+)?)", str(tempo or "").strip())
    return int(achado.group(1)) * 60 + float(achado.group(2).replace(",", ".")) if achado else None


def soltas_ouvidas(palavras, soltas):
    folga = LIMITES["nada_some"]["ouvida_folga_s"]
    ouvidas = {}
    for solta in soltas:
        de, original = segundos_de(solta.get("no_corte_3")), solta.get("original") or {}
        if de is None or not isinstance(original.get("de"), (int, float)) or not isinstance(original.get("ate"), (int, float)):
            continue
        ate = de + original["ate"] - original["de"]
        dentro = [p for p in palavras if de - folga <= (p["inicio"] + p["fim"]) / 2 <= ate + folga]
        texto = " ".join(p["palavra"] for p in dentro)
        if formas_do_texto(texto):
            ouvidas[str(solta.get("id"))] = {"texto": texto, "de": dentro[0]["inicio"], "ate": dentro[-1]["fim"]}
    return ouvidas


def destino_das_falas(ap, pasta):
    nome = ap.edicao.get("falas")
    if not isinstance(nome, str) or not nome.endswith(".json"):
        raise ErroDeConferencia(f"edicao_aprovada.falas precisa ser o nome do arquivo onde as falas ficam (por exemplo {leitor.FALAS_PADRAO}); só o dono muda o aprovado.json")
    return os.path.join(pasta, nome)


def video_da_edicao(ap):
    video, esperado = os.path.expanduser(ap.edicao.get("arquivo") or ""), ap.edicao.get("sha256")
    if not video or not os.path.isfile(video):
        raise ErroDeConferencia(f"a edição aprovada {video} não está nesta máquina; as falas só se congelam a partir dela")
    if not esperado or leitor.sha256_do_arquivo(video) != esperado:
        raise ErroDeConferencia(f"{video} não tem o sha256 gravado em edicao_aprovada.sha256; não congelei as falas de um vídeo que o dono não aprovou")
    return video, esperado


def congelar(caminho, threads, cache=None):
    try:
        ap = leitor.ler(caminho)
    except ValueError as erro:
        raise ErroDeConferencia(str(erro)) from erro
    pasta = os.path.dirname(os.path.abspath(caminho))
    destino = destino_das_falas(ap, pasta)
    if os.path.exists(destino):
        if ap.falas:
            return destino, len(ap.falas), False
        raise ErroDeConferencia(f"{destino} já existe mas não vale para esta edição; só o dono manda apagar falas congeladas")
    video, sha = video_da_edicao(ap)
    ouvido = ouvir.ouvido(video, (), threads, cache)
    falas = falas_do_ouvido(ouvido["palavras"])
    with open(destino, "w", encoding="utf-8") as arquivo:
        json.dump({"arquivo": video, "sha256": sha, "falas": falas, "soltas": soltas_ouvidas(ouvido["palavras"], ap.soltas)}, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")
    return destino, len(falas), True
