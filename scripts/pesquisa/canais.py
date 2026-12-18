import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date

from scripts.pesquisa import amostras, coleta, estatistica, miniaturas, semana

SAIDA_PADRAO = "/home/factory/video-dados/canais-ia"
ENVOLTORIO = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=2G", "nice", "-n", "19"]
MARCA_DO_ENVOLTORIO = "PESQUISA_ENVOLVIDO"
USO = ("uso: python -m scripts.pesquisa.canais <url…> [--saida PASTA] [--atualizar] [--sem-amostras] [--com-video] [--outliers N] [--medianos N]\n"
       "  sem url, com --atualizar: relê a lista canais.json da pasta de saída (a rotina semanal)\n")


def escrever(texto):
    sys.stdout.write(texto + "\n")


def apelido(nome):
    return re.sub(r"[^a-z0-9]+", "-", (nome or "canal").lower()).strip("-")


def envolver(argumentos):
    if os.environ.get(MARCA_DO_ENVOLTORIO) or not shutil.which("systemd-run"):
        return None
    ambiente = dict(os.environ, **{MARCA_DO_ENVOLTORIO: "1"})
    return subprocess.run(ENVOLTORIO + [sys.executable, "-m", "scripts.pesquisa.canais"] + argumentos, env=ambiente, check=False).returncode


def ler_json(caminho, padrao=None):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def estudar_canal(url, saida, opcoes):
    lista = coleta.listar_canal(url)
    pasta = os.path.join(saida, apelido(lista.get("channel") or url))
    os.makedirs(pasta, exist_ok=True)
    antes = semana.ultima_lista(pasta)
    coleta.completar_curtos(lista["videos"], semana.indexar(antes) if antes else {})
    semana.guardar_lista(pasta, lista)
    estudo = estatistica.estudar(lista)
    estudo["miniaturas"] = miniaturas.estudar(estudo, pasta)
    amostras.gravar(os.path.join(pasta, "estudo.json"), estudo)
    if not opcoes["sem_amostras"]:
        estudo["amostras"] = amostras.estudar(estudo, os.path.join(pasta, "amostras"), opcoes["outliers"], opcoes["medianos"], opcoes["com_video"])
        amostras.gravar(os.path.join(pasta, "estudo.json"), estudo)
    diferenca = semana.comparar(antes, lista) if antes else None
    return {"canal": lista.get("channel"), "pasta": pasta, "n_longos": estudo["n_longos"], "diferenca": diferenca}


def ler_opcoes(argumentos):
    opcoes = {"saida": SAIDA_PADRAO, "atualizar": False, "sem_amostras": False, "com_video": False, "outliers": amostras.TOP_OUTLIERS, "medianos": amostras.MEDIANOS, "urls": []}
    i = 0
    while i < len(argumentos):
        a = argumentos[i]
        if a == "--saida":
            opcoes["saida"], i = argumentos[i + 1], i + 1
        elif a == "--outliers":
            opcoes["outliers"], i = int(argumentos[i + 1]), i + 1
        elif a == "--medianos":
            opcoes["medianos"], i = int(argumentos[i + 1]), i + 1
        elif a == "--atualizar":
            opcoes["atualizar"] = True
        elif a == "--com-video":
            opcoes["com_video"] = True
        elif a == "--sem-amostras":
            opcoes["sem_amostras"] = True
        elif a.startswith("-"):
            raise ValueError(f"opção desconhecida: {a}")
        else:
            opcoes["urls"].append(a)
        i += 1
    return opcoes


def main(argumentos):
    try:
        opcoes = ler_opcoes(argumentos)
    except (ValueError, IndexError) as erro:
        escrever(str(erro) + "\n" + USO)
        return 2
    caminho_canais = os.path.join(opcoes["saida"], "canais.json")
    registrados = ler_json(caminho_canais, [])
    urls = opcoes["urls"] or (registrados if opcoes["atualizar"] else [])
    if not urls:
        escrever(USO)
        return 2
    codigo = envolver(argumentos)
    if codigo is not None:
        return codigo
    os.makedirs(opcoes["saida"], exist_ok=True)
    amostras.gravar(caminho_canais, sorted(set(registrados) | set(urls)))
    relatorio = []
    for url in urls:
        resultado = estudar_canal(url, opcoes["saida"], opcoes)
        escrever(f"{resultado['canal']}: {resultado['n_longos']} vídeos longos em {resultado['pasta']}")
        if resultado["diferenca"]:
            relatorio.append(semana.texto_da_semana(resultado["canal"], resultado["diferenca"]))
    if relatorio:
        with open(os.path.join(opcoes["saida"], f"semana-{date.today().isoformat()}.md"), "w", encoding="utf-8") as arquivo:
            arquivo.write("\n\n".join(relatorio) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
