import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date

from scripts.pesquisa import amostras, baixados, coleta, estatistica, miniaturas, semana

SAIDA_PADRAO = os.path.expanduser("~/video-dados/canais-ia")
ENVOLTORIO = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=2G", "nice", "-n", "19"]
MARCA_DO_ENVOLTORIO = "PESQUISA_ENVOLVIDO"
USO = ("uso: python -m scripts.pesquisa.canais <url…> [--saida PASTA] [--atualizar] [--sem-amostras] [--com-video] [--outliers N] [--medianos N] [--baixados PASTA]\n"
       "  --baixados: analisa uma pasta já baixada (<canal>/<id>.vtt e <canal>/<id>.mp4), sem falar com o YouTube\n"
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
        estudo["amostras"] = amostras.estudar(estudo, os.path.join(pasta, "amostras"), (opcoes["outliers"], opcoes["medianos"]), opcoes["com_video"])
        estudo["legenda_bloqueada"] = amostras.bloqueadas(estudo["amostras"])
        amostras.gravar(os.path.join(pasta, "estudo.json"), estudo)
    diferenca = semana.comparar(antes, lista) if antes else None
    return {"canal": lista.get("channel"), "pasta": pasta, "n_longos": estudo["n_longos"], "diferenca": diferenca, "legenda_bloqueada": estudo.get("legenda_bloqueada", [])}


VALORES = {"--saida": ("saida", str), "--outliers": ("outliers", int), "--medianos": ("medianos", int), "--baixados": ("baixados", str)}
MARCAS = {"--atualizar": "atualizar", "--com-video": "com_video", "--sem-amostras": "sem_amostras"}


def ler_opcoes(argumentos):
    opcoes = {"saida": SAIDA_PADRAO, "atualizar": False, "sem_amostras": False, "com_video": False, "outliers": amostras.TOP_OUTLIERS, "medianos": amostras.MEDIANOS, "baixados": None, "urls": []}
    fila = list(argumentos)
    while fila:
        a = fila.pop(0)
        if a in VALORES:
            chave, tipo = VALORES[a]
            opcoes[chave] = tipo(fila.pop(0))
        elif a in MARCAS:
            opcoes[MARCAS[a]] = True
        elif a.startswith("-"):
            raise ValueError(f"opção desconhecida: {a}")
        else:
            opcoes["urls"].append(a)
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
    if not urls and not opcoes["baixados"]:
        escrever(USO)
        return 2
    codigo = envolver(argumentos)
    if codigo is not None:
        return codigo
    os.makedirs(opcoes["saida"], exist_ok=True)
    if opcoes["baixados"]:
        return analisar_baixados(opcoes)
    amostras.gravar(caminho_canais, sorted(set(registrados) | set(urls)))
    return estudar_todos(urls, opcoes)


def estudar_todos(urls, opcoes):
    relatorio, falhas, bloqueadas = [], [], {}
    for url in urls:
        try:
            resultado = estudar_canal(url, opcoes["saida"], opcoes)
        except coleta.ErroDeLista as erro:
            escrever(f"AVISO: {url} ficou de fora: {erro}")
            falhas.append(url)
            continue
        escrever(f"{resultado['canal']}: {resultado['n_longos']} vídeos longos em {resultado['pasta']}")
        if resultado["legenda_bloqueada"]:
            bloqueadas[resultado["canal"]] = resultado["legenda_bloqueada"]
            escrever(f"AVISO: legenda bloqueada pelo YouTube em {len(resultado['legenda_bloqueada'])} vídeos: {', '.join(resultado['legenda_bloqueada'])}")
        if resultado["diferenca"]:
            relatorio.append(semana.texto_da_semana(resultado["canal"], resultado["diferenca"]))
    bloqueios = semana.texto_dos_bloqueios(falhas, bloqueadas)
    if bloqueios:
        relatorio.append(bloqueios)
    if relatorio:
        with open(os.path.join(opcoes["saida"], f"semana-{date.today().isoformat()}.md"), "w", encoding="utf-8") as arquivo:
            arquivo.write("\n\n".join(relatorio) + "\n")
    if falhas:
        escrever(f"{len(falhas)} de {len(urls)} canais ficaram de fora: {', '.join(falhas)}")
    return 1 if len(falhas) == len(urls) else 0


def analisar_baixados(opcoes):
    if not os.path.isdir(opcoes["baixados"]):
        escrever(f"a pasta {opcoes['baixados']} não existe")
        return 2
    for item in baixados.analisar_pasta(opcoes["baixados"], opcoes["saida"]):
        escrever(f"{item['canal']}: {item['videos']} vídeos analisados da pasta baixada")
        if item["sem_legenda"]:
            escrever(f"AVISO: sem legenda em {len(item['sem_legenda'])} vídeos: {', '.join(item['sem_legenda'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
