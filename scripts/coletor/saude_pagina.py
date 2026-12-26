import importlib.util
import json
from datetime import UTC, datetime, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

ESTADO = Path(
    "~/video-dados/mapa-conteudo/painel-coletor/estado/estado.json"
).expanduser()
FORTALEZA = ZoneInfo("America/Fortaleza")
PARADO = timedelta(hours=1)
ARQUIVOS = {
    "/coletor/faixa.js": ("faixa.js", "text/javascript"),
    "/coletor/estilo.css": ("estilo.css", "text/css"),
    "/coletor/dia.js": ("dia.js", "text/javascript"),
    "/coletor/dia.css": ("dia.css", "text/css"),
}
CAMPOS = (
    ("Última rodada", "ultima_rodada"),
    ("Dado mais novo", "dado_mais_novo"),
    ("Entraram", "entraram"),
    ("Próxima rodada", "proxima_rodada"),
)


def _ler(caminho, agora):
    try:
        estado = json.loads(caminho.read_text(encoding="utf-8"))
        feito = datetime.fromisoformat(estado["atualizado"])
        idade = agora - feito
        completo = all(
            isinstance(estado[parte], list) for parte in ("fontes", "conversas")
        )
    except (OSError, ValueError, KeyError, TypeError):
        completo = False
    if not completo:
        return None, "O painel do coletor está sem leitura."
    if idade > PARADO:
        local = feito.astimezone(FORTALEZA)
        return (
            estado,
            f"O painel parou de atualizar em {local:%d/%m às %H:%M}: não confie nos sinais.",
        )
    return estado, ""


def _faixa(estado, falha):
    if falha:
        return {"cor": "vermelho", "texto": falha}
    problemas = [
        item for item in estado["fontes"] + estado["conversas"] if item["problema"]
    ]
    vermelhos = [item["nome"] for item in problemas if item["cor"] == "vermelho"]
    if vermelhos:
        return {
            "cor": "vermelho",
            "texto": f"Coletor com problema: {', '.join(vermelhos)}.",
        }
    if problemas:
        plural = "s" if len(problemas) > 1 else ""
        return {"cor": "amarelo", "texto": f"Coletor: {len(problemas)} aviso{plural}."}
    return {"cor": "verde", "texto": "Coletor: tudo certo."}


def _cartao(item):
    campos = "".join(
        f"<dt>{rotulo}</dt><dd>{escape(item[campo])}</dd>" for rotulo, campo in CAMPOS
    )
    return (
        f'<li class="{escape(item["cor"])}"><h3>{escape(item["nome"])} <span>{escape(item["cor"])}</span></h3>'
        f"<p>{escape(item['frase'])}</p><dl>{campos}</dl></li>"
    )


def _lista(itens):
    ordem = {"vermelho": 0, "amarelo": 1, "verde": 2}
    return (
        "<ul>"
        + "".join(
            _cartao(item) for item in sorted(itens, key=lambda item: ordem[item["cor"]])
        )
        + "</ul>"
    )


def _corpo(estado):
    if estado is None:
        return ""
    andando = [
        item for item in estado["conversas"] if item["proxima_rodada"] != "não roda"
    ]
    paradas = [
        item for item in estado["conversas"] if item["proxima_rodada"] == "não roda"
    ]
    partes = [
        f"<h2>Fontes</h2>{_lista(estado['fontes'])}<h2>WhatsApp</h2>{_lista(andando)}"
    ]
    if paradas:
        partes.append(
            f"<details><summary>Ainda não atualizam sozinhas ({len(paradas)})</summary>{_lista(paradas)}</details>"
        )
    return "".join(partes)


def _pagina(estado, falha, agora):
    faixa = _faixa(estado, falha)
    conferido = ""
    if estado and not falha:
        feito = datetime.fromisoformat(estado["atualizado"]).astimezone(FORTALEZA)
        conferido = f"<p>Conferido às {feito:%H:%M} (hora de Fortaleza).</p>"
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="refresh" content="300"><title>Coletor</title>'
        '<link rel="stylesheet" href="/coletor/estilo.css"></head><body>'
        f'<p><a href="/">Voltar</a></p><h1>Coletor</h1><p id="coletor-faixa" class="{faixa["cor"]}">{escape(faixa["texto"])}</p>'
        f'{conferido}{_corpo(estado)}<p><a href="/coletor/dia">Ver «Seu dia»</a></p></body></html>'
    )


def _seu_dia():
    caminho = Path(__file__).with_name("seu_dia_pagina.py")
    spec = importlib.util.spec_from_file_location("coletor_seu_dia_pagina", caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def agir(caminho, pedido):
    if caminho != "/coletor/dia/acao":
        return 404, "text/plain; charset=utf-8", "não existe".encode()
    return _seu_dia().agir(pedido)


def responder(caminho, arquivo=ESTADO, agora=None):
    agora = agora or datetime.now(UTC)
    if caminho == "/coletor/dia":
        modulo = _seu_dia()
        return modulo.responder(modulo.PASTA, agora)
    if caminho in ARQUIVOS:
        nome, tipo = ARQUIVOS[caminho]
        return (
            200,
            f"{tipo}; charset=utf-8",
            (Path(__file__).parent / "painel" / nome).read_bytes(),
        )
    estado, falha = _ler(arquivo, agora)
    if caminho == "/coletor/faixa.json":
        return (
            200,
            "application/json; charset=utf-8",
            json.dumps(_faixa(estado, falha), ensure_ascii=False).encode(),
        )
    if caminho == "/coletor":
        return 200, "text/html; charset=utf-8", _pagina(estado, falha, agora).encode()
    return 404, "text/plain; charset=utf-8", "não existe".encode()
