import json
import os
import tempfile

from scripts.video import medir, registro, roteiro, transcricao
from scripts.video.registro import CORES

CAMPOS_FIXOS = ("exercicio", "unidade", "jeito", "padrao", "variante", "trecho", "cena", "termo", "fatia")


def entrada_sintetica(fatia, mapa):
    formas = roteiro.formas_do_texto(fatia["t"])
    fortes = [t for t in mapa.get("forte") or [] if set(roteiro.formas_do_texto(t)) <= set(formas)]
    return {"frase": fatia["t"], "forte": fortes, "blocos": [fatia["t"]], "entonacao": None, "intencao": mapa.get("intencao")}


def alvo_da_unidade(unidade, fatia, frase):
    if unidade in ("frase", "palavras fortes", "paragrafo"):
        return {"frase": frase["texto"], **frase["mapa"]}
    return entrada_sintetica(fatia, frase["mapa"])


def cores_da_prosodia(frases):
    if not frases:
        return None
    return {c: sum(1 for f in frases if f.get("cor") == c) for c in CORES}


def medir_arquivo(arquivo, plano, motor):
    opcoes = medir.Opcoes(
        faixa=0, roteiro=plano["texto"], termos=tuple(plano.get("termos") or ()), prosodia=tuple(plano["mapa"]), threads=transcricao.THREADS,
    )
    with tempfile.TemporaryDirectory(prefix="video-ensaio-") as pasta:
        entrada = medir.processar_arquivo(arquivo, motor, opcoes, pasta)
        medidas = medir.medidas_de([entrada], opcoes)
    ouvido = " ".join(p["palavra"] for p in entrada["palavras"])
    return json.loads(json.dumps(medidas, default=medir.nativo)), cores_da_prosodia(entrada["frases"]), ouvido


def linha_da_tentativa(pasta_da_parte, quem, contexto, resultado):
    medidas, cores, ouvido = resultado
    dados = {c: contexto[c] for c in CAMPOS_FIXOS if contexto.get(c) not in (None, "")}
    dados.update({"medidas": medidas, "ouvido": ouvido})
    if cores:
        dados["prosodia"] = cores
    linha = registro.montar(pasta_da_parte, {"etapa": "ensaio", "tipo": "tentativa", "quem": quem}, dados)
    return linha, registro.anexar(pasta_da_parte, linha)


def gravar_bruto(corpo, pasta, extensao):
    caminho = os.path.join(pasta, "tentativa" + extensao)
    with open(caminho, "wb") as arquivo:
        arquivo.write(corpo)
    return caminho


def fatia_pedida(frase, unidade, indice):
    lista = frase.get({"palavra": "palavras", "tres palavras": "tres", "bloco": "blocos", "palavras fortes": "fortes"}.get(unidade, ""), [])
    if unidade == "frase":
        return frase["frase"]
    return lista[indice] if 0 <= indice < len(lista) else None


def plano_da_tentativa(trechos, consulta):
    ids = [i for i in consulta.get("trecho", "").split(",") if i]
    escolhidos = [t for i in ids for t in trechos if t["id"] == i]
    if len(escolhidos) != len(ids):
        raise ValueError("o trecho pedido não existe no ensaio")
    frases = [f for t in escolhidos for f in t["jeitos"]["neutra"]["frases"]]
    unidade = consulta.get("unidade", "")
    if not frases:
        return {"texto": "", "mapa": [], "fatia": None}
    if unidade in ("paragrafo", "") or len(frases) > 1 and not consulta.get("frase"):
        return {"texto": " ".join(f["texto"] for f in frases), "mapa": [alvo_da_unidade("frase", None, f) for f in frases], "fatia": None}
    frase = frases[int(consulta.get("frase") or 1) - 1]
    fatia = fatia_pedida(frase, unidade, int(consulta.get("indice") or 0))
    if fatia is None:
        raise ValueError("a fatia pedida não existe")
    texto = frase["texto"] if unidade in ("frase", "palavras fortes") else fatia["t"]
    termos = [fatia["t"]] if unidade == "palavra" else []
    return {"texto": texto, "mapa": [alvo_da_unidade(unidade, fatia, frase)], "termos": termos, "fatia": fatia}
