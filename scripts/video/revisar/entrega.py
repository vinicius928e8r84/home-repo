import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from scripts.video.conferir import entradas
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


def entradas_ignoradas(video, dados, raiz=None):
    raiz = raiz or video.parent
    parte = raiz / "partes" / f"{video.stem}.json"
    achadas = []
    for item in (dados.get("conferir") or {}).get("sem_entrada", []):
        arquivo = entradas.existente(raiz, parte, item["campo"])
        achadas.append((item["campo"], item["texto"], arquivo))
    return [a for a in achadas if a[2]]


def avisos_de_entrada(video, dados):
    achados = (dados.get("conferir") or {}).get("sem_entrada", [])
    return [f"{i['texto']} (a entrada não existe em lugar nenhum; fica sem medir)" for i in achados if not entradas.existente(video.parent, video.parent / "partes" / f"{video.stem}.json", i["campo"])]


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
    achados += [f"o conferir deixou um check sem medir ({texto}) e a entrada existe ({arquivo}): rode o conferir de novo para usá-la" for _, texto, arquivo in entradas_ignoradas(video, dados)]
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


def avisos(video, raiz="."):
    video = Path(video)
    try:
        dados = dados_da_pagina((Path(raiz) / ".lavish" / f"revisar-{video.stem}" / "index.html").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return avisos_de_entrada(video, dados) if isinstance(dados, dict) else []


def comando_das_experimentais(video, raiz="."):
    video = Path(video)
    pasta = video.parent / "trabalho" / video.stem
    parte = Path(raiz) / "partes" / f"{video.stem}.json"
    comando = ["nice", "-n", "19", sys.executable, "-m", "scripts.video", "conferir", str(video), "--experimentais", "--raiz", str(raiz),
               "--saida", str(pasta / "conferir-experimentais.json"), "--relatorio", str(pasta / "conferir-experimentais.md")]
    return comando + (["--parte", str(parte)] if parte.is_file() else [])


def disparar_experimentais(video, raiz="."):
    comando = comando_das_experimentais(video, raiz)
    pasta = Path(comando[comando.index("--saida") + 1]).parent
    pasta.mkdir(parents=True, exist_ok=True)
    with open(pasta / "conferir-experimentais.log", "w", encoding="utf-8") as log:
        return subprocess.Popen(comando, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)


def main(argv):
    p = argparse.ArgumentParser(prog=USO, description="Confere que a versão nova tem a página revisar certa antes de ir ao dono")
    p.add_argument("video", help="o mp4 da versão que vai ao dono")
    p.add_argument("--raiz", default=".", help="a pasta que tem o .lavish/ (padrão: a atual)")
    p.add_argument("--sem-experimentais", action="store_true", help="não dispara a rodada das travas experimentais em segundo plano")
    args = p.parse_args(argv)
    achados = problemas(args.video, args.raiz)
    for aviso in avisos(args.video, args.raiz):
        sys.stderr.write(f"entregar: aviso: {aviso}\n")
    for achado in achados:
        sys.stderr.write(f"entregar: {achado}\n")
    if achados:
        return 1
    sys.stdout.write(f"entregar: {Path(args.video).name} tem a página revisar certa; abra-a no servidor do chief e avise o dono\n")
    if not args.sem_experimentais:
        disparar_experimentais(args.video, args.raiz)
        sys.stdout.write("entregar: a rodada das travas experimentais corre em segundo plano (nice 19); o resultado fica em trabalho/<versão>/conferir-experimentais.md\n")
    return 0
