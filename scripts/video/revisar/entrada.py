import json
import re
import subprocess
from pathlib import Path

ETIQUETA = re.compile(r"\{[^}]*\}")
NUMERO_DA_CENA = re.compile(r"^(\d+)\s*[·/]\s*")
ABERTURA = "Opening"


class ErroDeRevisao(Exception):
    pass


def ler_json(caminho):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erro:
        raise ErroDeRevisao(f"não consegui ler {caminho}: {erro}") from erro


def palavra_normal(bruta):
    texto = bruta.get("w", bruta.get("palavra"))
    inicio = bruta.get("s", bruta.get("inicio"))
    fim = bruta.get("e", bruta.get("fim"))
    if not isinstance(texto, str) or not all(isinstance(v, (int, float)) for v in (inicio, fim)):
        raise ErroDeRevisao(f"palavra sem texto ou sem tempo: {json.dumps(bruta, ensure_ascii=False)[:80]}")
    return {"w": texto.strip(), "s": round(float(inicio), 2), "e": round(float(fim), 2)}


def ler_palavras(caminho):
    dados = ler_json(caminho)
    lista = dados.get("palavras") if isinstance(dados, dict) else dados
    if not isinstance(lista, list) or not all(isinstance(p, dict) for p in lista):
        raise ErroDeRevisao(f"{caminho} não é a transcrição por palavra (a lista de palavras, ou o JSON do conferir --ouvido)")
    palavras = [palavra_normal(p) for p in lista]
    return sorted((p for p in palavras if p["w"]), key=lambda p: p["s"])


def segundos(marca):
    horas, minutos, resto = marca.strip().split(":")
    return int(horas) * 3600 + int(minutos) * 60 + float(resto)


def ler_legendas(caminho):
    try:
        linhas = Path(caminho).read_text(encoding="utf-8").splitlines()
    except OSError as erro:
        raise ErroDeRevisao(f"não consegui ler {caminho}: {erro}") from erro
    blocos = []
    for linha in linhas:
        if not linha.startswith("Dialogue:"):
            continue
        campos = linha.split(",", 9)
        if len(campos) < 10:
            continue
        texto = ETIQUETA.sub("", campos[9]).replace("\\N", " ").strip()
        blocos.append({"ini": segundos(campos[1]), "fim": segundos(campos[2]), "estilo": campos[3], "texto": texto})
    return sorted(blocos, key=lambda b: b["ini"])


def cena_do_bloco(bloco):
    numero = NUMERO_DA_CENA.match(bloco["texto"])
    nome = NUMERO_DA_CENA.sub("", bloco["texto"]).strip().capitalize()
    return {"t": round(bloco["ini"], 2), "n": numero.group(1) if numero else "", "nome": nome}


def cenas_das_legendas(blocos):
    cenas = [cena_do_bloco(b) for b in blocos if b["estilo"] == "Cena" or (b["estilo"] == "Rodape" and NUMERO_DA_CENA.match(b["texto"]))]
    if not cenas or cenas[0]["t"] > 0.5:
        cenas.insert(0, {"t": 0.0, "n": "", "nome": ABERTURA})
    return cenas


def palavras_do_bloco(bloco):
    textos = bloco["texto"].split()
    letras = sum(len(t) for t in textos) or 1
    passo = (bloco["fim"] - bloco["ini"]) / letras
    palavras, agora = [], bloco["ini"]
    for texto in textos:
        fim = agora + passo * len(texto)
        palavras.append({"w": texto, "s": round(agora, 2), "e": round(fim, 2)})
        agora = fim
    return palavras


def blocos_de_fala(blocos):
    juntos = []
    for b in (b for b in blocos if b["estilo"].startswith("Fala")):
        anterior = juntos[-1] if juntos else None
        if anterior and anterior["texto"] == b["texto"] and abs(anterior["fim"] - b["ini"]) < 0.02:
            anterior["fim"] = max(anterior["fim"], b["fim"])
        else:
            juntos.append(dict(b))
    return juntos


def palavras_das_legendas(blocos):
    return [p for b in blocos_de_fala(blocos) for p in palavras_do_bloco(b)]


def taxa(fracao):
    cima, _, baixo = fracao.partition("/")
    return float(cima) / float(baixo or 1)


def sondar(video):
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,nb_frames:format=duration", "-of", "json", str(video)]
    try:
        feito = subprocess.run(cmd, capture_output=True, check=False)
        dados = json.loads(feito.stdout.decode("utf-8", "replace") or "{}")
        faixa = dados["streams"][0]
        fps = taxa(faixa["r_frame_rate"])
        duracao = float(dados["format"]["duration"])
    except (OSError, KeyError, IndexError, ValueError, ZeroDivisionError) as erro:
        raise ErroDeRevisao(f"o ffprobe não leu {video}: {erro!r}") from erro
    quadros = faixa.get("nb_frames")
    return {"fps": round(fps, 3), "largura": int(faixa["width"]), "altura": int(faixa["height"]), "duracao": round(duracao, 3),
            "quadros": int(quadros) if str(quadros).isdigit() else round(duracao * fps)}
