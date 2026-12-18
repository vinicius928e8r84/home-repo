import json
import os
import re
from datetime import date
from pathlib import Path

from scripts.video.revisar import padrao
from scripts.video.revisar.entrada import ErroDeRevisao

ESTADO_PADRAO = "/home/factory/home-repo/state/crew/_mesa/lavish"
ETIQUETA = "video-review"
BLOCO = re.compile(r"```json\n(.*?)\n```", re.S)
SECOES = (("fix", "Concrete fixes (each becomes a mutant-proven check)"), ("taste", "Taste (prototype options, owner votes)"), ("praise", "Praise"))


def arquivo_de_estado():
    return Path(os.environ.get("LAVISH_AXI_STATE_DIR", ESTADO_PADRAO)) / "state.json"


def pedidos_da_pagina(nome, estado):
    fim = f"/revisar-{nome}/index.html"
    achados = []
    for sessao in estado.get("sessions", {}).values():
        if str(sessao.get("file", "")).replace("\\", "/").endswith(fim):
            achados += [p.get("prompt", "") for p in sessao.get("prompts", []) if p.get("tag") == ETIQUETA]
    return achados


def pacote_do_texto(texto):
    blocos = BLOCO.findall(texto or "")
    if not blocos:
        raise ErroDeRevisao("o texto das notas não tem o bloco json que a página manda")
    try:
        pacote = json.loads(blocos[-1])
    except json.JSONDecodeError as erro:
        raise ErroDeRevisao(f"o bloco json das notas não abre: {erro}") from erro
    if not isinstance(pacote, dict) or not isinstance(pacote.get("notes"), list):
        raise ErroDeRevisao("o bloco json das notas não tem a lista notes")
    return pacote


def hora(segundos):
    inteiro = int(segundos)
    return f"{inteiro // 60}:{inteiro % 60:02d}"


def quando(nota):
    if nota.get("time") is None:
        return ""
    fim = f"–{hora(nota['end'])}" if nota.get("end") is not None else ""
    return hora(nota["time"]) + fim + " "


def linha_da_nota(numero, nota, video):
    palavras = (nota.get("words") or {}).get("text")
    citado = f'"{palavras}": ' if palavras else ""
    extras = []
    if nota.get("frame") is not None:
        extras.append(f"frame {nota['frame']}")
    caixa = nota.get("box")
    if caixa:
        extras.append(f"spot x {caixa['x']}, y {caixa['y']}, w {caixa['w']}, h {caixa['h']}")
    if nota.get("video") and nota["video"] != video:
        extras.append(f"on {nota['video']}")
    cauda = f"\n   {' · '.join(extras)}" if extras else ""
    return f"{numero}. {quando(nota)}{citado}{nota['text']}{cauda}"


def markdown(pacote, parte, versao, hoje):
    video = pacote.get("video", "")
    linhas = [f"# Owner feedback on {parte} {versao} ({hoje:%d/%m}), file {video}",
              "Owner's notes sent through the review page (python -m scripts.video revisar), saved as sent.", ""]
    numero = 0
    for tipo, titulo in SECOES:
        do_tipo = [n for n in pacote["notes"] if n.get("kind", "fix") == tipo]
        if not do_tipo:
            continue
        linhas += [f"## {titulo}"]
        for nota in do_tipo:
            numero += 1
            linhas.append(linha_da_nota(numero, nota, video))
        linhas.append("")
    return "\n".join(linhas)


def destino_livre(parte, versao, hoje, corpo):
    pasta = padrao.pasta_das_notas()
    pasta.mkdir(parents=True, exist_ok=True)
    base = f"feedback-dono-{parte}-{versao}-{hoje:%d%m}"
    for sufixo in ("", *(f"-{i}" for i in range(2, 100))):
        alvo = pasta / f"{base}{sufixo}.md"
        if not alvo.exists() or alvo.read_text(encoding="utf-8") == corpo:
            return alvo
    raise ErroDeRevisao(f"notas demais no mesmo dia para {base}")


def guardar_texto(video, texto, hoje=None):
    hoje = hoje or date.today()
    parte, n = padrao.versao_de(video)
    versao = f"v{n}" if n is not None else "v1"
    corpo = markdown(pacote_do_texto(texto), parte, versao, hoje)
    alvo = destino_livre(parte, versao, hoje, corpo)
    alvo.write_text(corpo, encoding="utf-8")
    return alvo


def guardar(video, hoje=None):
    caminho = arquivo_de_estado()
    try:
        estado = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erro:
        raise ErroDeRevisao(f"não li o estado do Lavish em {caminho}: {erro}") from erro
    pedidos = pedidos_da_pagina(Path(video).stem, estado)
    if not pedidos:
        raise ErroDeRevisao(f"o Lavish não tem notas enviadas da página revisar-{Path(video).stem}")
    return guardar_texto(video, pedidos[-1], hoje)
