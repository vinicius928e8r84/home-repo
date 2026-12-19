import json
import re
import time
import urllib.request
from datetime import datetime
from html import unescape

CABECALHOS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
              "Accept-Language": "en-US,en;q=0.9", "Cookie": "CONSENT=YES+1"}
PAUSA_S = 2.0


def baixar(url):
    pedido = urllib.request.Request(url, headers=CABECALHOS)
    with urllib.request.urlopen(pedido, timeout=40) as resposta:
        corpo = resposta.read()
    time.sleep(PAUSA_S)
    return corpo


def dados_iniciais(html):
    achado = re.search(r"ytInitialData\s*=\s*(\{.*?\});\s*</script>", html, re.DOTALL)
    return json.loads(achado.group(1)) if achado else None


def percorrer(no, chave):
    if isinstance(no, dict):
        for k, v in no.items():
            if k == chave:
                yield v
            else:
                yield from percorrer(v, chave)
    elif isinstance(no, list):
        for item in no:
            yield from percorrer(item, chave)


def texto(no):
    if isinstance(no, dict):
        return no.get("simpleText") or "".join(r.get("text", "") for r in no.get("runs", []))
    return no or ""


def segundos(rotulo):
    partes = [int(p) for p in re.findall(r"\d+", rotulo or "")]
    total = 0
    for p in partes:
        total = total * 60 + p
    return total


def capitulos(dados):
    achados, vistos = [], set()
    for item in percorrer(dados, "macroMarkersListItemRenderer"):
        inicio = segundos(texto(item.get("timeDescription")))
        if inicio in vistos:
            continue
        vistos.add(inicio)
        achados.append({"inicio_s": inicio, "titulo": texto(item.get("title"))})
    return sorted(achados, key=lambda c: c["inicio_s"])


def numero(rotulo):
    achado = re.search(r"([\d,\.]+)\s*([KMB]?)", rotulo or "")
    if not achado:
        return None
    base = float(achado.group(1).replace(",", ""))
    return int(base * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[achado.group(2)])


def data_do_video(dados):
    for no in percorrer(dados, "dateText"):
        rotulo = texto(no)
        for formato in ("%b %d, %Y", "%d %b %Y"):
            try:
                return datetime.strptime(re.sub(r"^(Premiered|Streamed live on|Premiered on)\s+", "", rotulo), formato).strftime("%Y%m%d")
            except ValueError:
                continue
    return None


def views_do_video(dados):
    for no in percorrer(dados, "videoViewCountRenderer"):
        return numero(texto(no.get("viewCount")))
    for no in percorrer(dados, "viewCountFactoidRenderer"):
        return numero(texto(no.get("viewCountEntityKey") and no.get("value") or no.get("value")))
    return None


def descricao(dados):
    for no in percorrer(dados, "attributedDescription"):
        return no.get("content", "")[:3000]
    return ""


def ler(video_id):
    html = baixar(f"https://www.youtube.com/watch?v={video_id}").decode("utf-8", "replace")
    dados = dados_iniciais(html)
    if not dados:
        return None
    achado = re.search(r'<meta property="og:title" content="([^"]*)"', html)
    titulo = unescape(achado.group(1)) if achado else ""
    return {"id": video_id, "titulo": titulo, "views": views_do_video(dados), "data": data_do_video(dados), "capitulos": capitulos(dados),
            "descricao": descricao(dados)}
