import argparse
import json
import os
import re
import sys
from pathlib import Path

from scripts.video.revisar import padrao

DADOS = re.compile(r'<script type="application/json" id="dados">(.*?)</script>', re.S)
USO = "python -m scripts.video entregar"


def dados_da_pagina(html):
    achou = DADOS.search(html)
    return json.loads(achou.group(1)) if achou else None


def mesmo_arquivo(a, b):
    if not (a.is_file() and b.is_file()):
        return False
    return os.path.samefile(a, b) or (a.stat().st_size == b.stat().st_size and a.stat().st_mtime_ns == b.stat().st_mtime_ns)


def problemas_das_notas(video, antes, nome):
    if not nome:
        return []
    parte, numero = padrao.versao_de(antes if antes is not None else video)
    esperado = f"feedback-dono-{parte}-v{numero}-" if antes is not None else f"feedback-dono-{parte}-"
    if nome.startswith(esperado) and nome.endswith(".md"):
        return []
    return [f"as notas da página ({nome}) não são as do dono sobre {antes.name if antes is not None else video.name} (--notas {esperado}*.md)"]


def problemas_da_pagina(video, dados, pasta):
    achados = []
    if dados.get("arquivo") != video.name or not mesmo_arquivo(video, pasta / dados.get("video", {}).get("src", "?")):
        achados.append(f"a página é de outro arquivo ou de uma versão velha de {video.name}: gere de novo")
    antes = padrao.anterior(video)
    if antes is not None and (dados.get("antes") or {}).get("arquivo") != antes.name:
        achados.append(f"a página não compara com a versão anterior {antes.name} (--antes)")
    if padrao.notas_anteriores(video) is not None and not dados.get("notas"):
        achados.append("a página abriu sem as notas que o dono mandou na versão anterior (--notas)")
    if not dados.get("conferir"):
        achados.append(f"a página não mostra o conferir deste vídeo: rode python -m scripts.video conferir {video} --saida {video.parent / 'trabalho' / video.stem / 'conferir.json'} e gere a página de novo")
    for nao_medido in (dados.get("conferir") or {}).get("sem_entrada", []):
        achados.append(f"o conferir deixou um check sem medir por falta de entrada ({nao_medido}): passe a entrada (--prosodia, --soltas, --aprovado) e rode o conferir de novo")
    achados += problemas_das_notas(video, antes, dados.get("notas_arquivo"))
    return achados


def problemas(video, raiz="."):
    video = Path(video)
    pasta = Path(raiz) / ".lavish" / f"revisar-{video.stem}"
    if not video.is_file():
        return [f"o vídeo {video} não existe"]
    pagina = pasta / "index.html"
    if not pagina.is_file():
        return [f"{video.name} não tem página revisar em {pasta}; rode: {padrao.comando(video)}"]
    try:
        dados = dados_da_pagina(pagina.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        dados = None
    if not isinstance(dados, dict):
        return [f"a página {pagina} não tem os dados da revisão; gere de novo: {padrao.comando(video)}"]
    return [f"{p}; rode: {padrao.comando(video)}" for p in problemas_da_pagina(video, dados, pasta)]


def main(argv):
    p = argparse.ArgumentParser(prog=USO, description="Confere que a versão nova tem a página revisar certa antes de ir ao dono")
    p.add_argument("video", help="o mp4 da versão que vai ao dono")
    p.add_argument("--raiz", default=".", help="a pasta que tem o .lavish/ (padrão: a atual)")
    args = p.parse_args(argv)
    achados = problemas(args.video, args.raiz)
    for achado in achados:
        sys.stderr.write(f"entregar: {achado}\n")
    if achados:
        return 1
    sys.stdout.write(f"entregar: {Path(args.video).name} tem a página revisar certa; abra-a no servidor do chief e avise o dono\n")
    return 0
