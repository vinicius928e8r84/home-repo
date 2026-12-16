import json
import os
import tempfile
from datetime import datetime

from scripts.video import roteiro, voz
from scripts.video.ensaio import config, corte, fatias, jeitos, som
from scripts.video.voz_marcas import chave

ARQUIVO = "fatias.json"


def trechos_do_roteiro(mapa_de_fala, entradas_de_prosodia):
    por_frase = {chave(e["frase"]): e for e in entradas_de_prosodia if isinstance(e, dict) and isinstance(e.get("frase"), str)}
    trechos = []
    for onde, ponto in voz.pontos_do_mapa(mapa_de_fala):
        frases = [(f, por_frase.get(chave(f), {})) for f in voz.frases_do_ponto(ponto)]
        trechos.append({"id": onde, "cena": int(onde[1:].split("-")[0]), "frases": frases, "ideia": ponto.get("ideia") or ""})
    return trechos


def palavras_do_alinhamento(marcas):
    return [m for m in marcas if roteiro.formas_do_texto(m[0])]


def falhas_do_alinhamento(trecho, palavras):
    esperadas = [f for texto, _ in trecho["frases"] for f in roteiro.formas_do_texto(texto)]
    ouvidas = [f for m in palavras for f in roteiro.formas_do_texto(m[0])]
    if esperadas == ouvidas:
        return []
    return [f"{trecho['id']}: as palavras do alinhamento ({len(ouvidas)}) não batem com as do roteiro ({len(esperadas)})"]


def frases_do_jeito(trecho, palavras, cortes):
    fonte = fatias.Fonte([m[0] for m in palavras], cortes)
    frases, falhas, deslocamento = [], [], 0
    for numero, entrada in enumerate(trecho["frases"], 1):
        resultado, mais = fatias.da_frase(entrada, fonte, deslocamento, f"{trecho['id']}-f{numero}")
        frases.append(resultado)
        falhas += mais
        deslocamento += len(roteiro.formas_do_texto(entrada[0]))
    return frases, falhas


def pontas_reprovadas(cortes, frases_n, onde):
    reprovadas = [(i, cortes[i]) for i in pontas_das_frases(frases_n) if not cortes[i]["ok"]]
    return [
        f"{onde}: a ponta de frase em {c['t']} s cairia dentro da fala: nível {c['nivel_db']} dB, só {c['fundo_db']} dB abaixo dos vizinhos"
        for _, c in reprovadas
    ]


def pontas_das_frases(tamanhos):
    pontos, soma = [0], 0
    for n in tamanhos:
        soma += n
        pontos.append(soma)
    return pontos


def preparar_jeito(trecho, jeito, contexto):
    pasta, sintetizar, trabalho = contexto
    nome = f"{trecho['id']}-{jeito}.mp3"
    texto = " ".join(t for t, _ in trecho["frases"])
    palavras = palavras_do_alinhamento(sintetizar(texto, jeito, os.path.join(pasta, "audio", nome)))
    falhas = falhas_do_alinhamento(trecho, palavras)
    if falhas or not palavras:
        return {"audio": nome, "conferida": False, "falhas": falhas or [f"{trecho['id']}: o alinhamento veio vazio"]}, None
    env = som.do_audio(os.path.join(pasta, "audio", nome), trabalho)
    cortes = corte.cortar(env, palavras)
    frases, falhas = frases_do_jeito(trecho, palavras, cortes)
    tamanhos = [len(roteiro.formas_do_texto(t)) for t, _ in trecho["frases"]]
    falhas += pontas_reprovadas(cortes, tamanhos, f"{trecho['id']} ({jeito})")
    medidas = jeitos.medidas_do_audio(env, cortes, env["wav"])
    return {"audio": nome, "cortes": cortes, "frases": frases, "ligadas": sum(not c["ok"] for c in cortes), "conferida": not falhas, "falhas": falhas}, medidas


def preparar_trecho(trecho, contexto):
    por_jeito, medidas = {}, {}
    for jeito in config.JEITOS:
        por_jeito[jeito], medidas[jeito] = preparar_jeito(trecho, jeito, contexto)
    medidas = {j: m for j, m in medidas.items() if m}
    falhas = [f for j in por_jeito.values() for f in j["falhas"]]
    return {"id": trecho["id"], "cena": trecho["cena"], "ideia": trecho["ideia"], "jeitos": por_jeito, "conferida": not falhas, "falhas": falhas}, medidas


def preparar(entradas, pasta, sintetizar, escolher=None):
    trechos = [t for t in trechos_do_roteiro(*entradas) if not escolher or t["id"] in escolher]
    prontos, medidas = [], []
    with tempfile.TemporaryDirectory(prefix="video-ensaio-") as trabalho:
        for trecho in trechos:
            pronto, medido = preparar_trecho(trecho, (pasta, sintetizar, trabalho))
            prontos.append(pronto)
            medidas.append(medido)
    resultado = {
        "gerado": datetime.now().astimezone().isoformat(timespec="seconds"), "limiares": config.LIMIARES,
        "conferida": bool(prontos) and all(t["conferida"] for t in prontos),
        "diferenca_entre_jeitos": jeitos.comparar(medidas), "trechos": prontos,
    }
    escrever(resultado, pasta)
    return resultado


def escrever(resultado, pasta):
    os.makedirs(pasta, exist_ok=True)
    with open(os.path.join(pasta, ARQUIVO), "w", encoding="utf-8") as arquivo:
        json.dump(resultado, arquivo, ensure_ascii=False, indent=1)
