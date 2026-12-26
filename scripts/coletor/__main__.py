import argparse
import json
import re
import sys
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import (
    dia,
    filtro,
    github,
    guarda,
    ia,
    lavish,
    pessoa,
    segredo,
    whatsapp_entrada,
    whatsapp_lista,
    x,
    x_conta,
    x_leitura,
)

CASA = Path.home()
SESSOES = CASA / ".local/share/crew/pi-agent/sessions"
REPO_DA_CONVERSA = "-home-repo--"
ESTADOS_DO_LAVISH = (
    CASA / ".lavish-axi/state.json",
    CASA / "home-repo/state/crew/_mesa/lavish/state.json",
)
FONTES = ("ia", "lavish", "github", "x", "whatsapp")
MONTADAS = ("filtrado", "dia", "autoconhecimento")
DE_UM_DIA = re.compile(r"\d{4}-\d{2}-\d{2}\.(?:jsonl|md)")
FOLGA = timedelta(days=2)
PRIMEIRA_VEZ = timedelta(days=30)


def _desde(caminho, pedido):
    datas = [guarda.momento(registro["data"]).date() for registro in guarda.ler(caminho)]
    seguinte = max(datas) - FOLGA if datas else None
    if pedido and seguinte and pedido > seguinte:
        print(f"{caminho.stem}: sem coleta entre {seguinte} e {pedido}; para completar, use --desde {seguinte}")
    return pedido or seguinte or date.today() - PRIMEIRA_VEZ


def _sem_segredo(registro):
    regra = pessoa.sem_dado_de_pessoa if registro["fonte"] == "whatsapp" else segredo.sem_segredo
    return {**registro, "texto": regra(registro["texto"])}


def _partes(fonte, caminho, desde):
    if fonte == "ia":
        return [ia.coletar(SESSOES, REPO_DA_CONVERSA)]
    if fonte == "whatsapp":
        pasta = caminho.parent.parent
        print(f"whatsapp: {whatsapp_entrada.fora_da_lista(pasta)}")
        return whatsapp_entrada.partes(pasta)
    if fonte == "github":
        return [github.coletar(_desde(caminho, desde))]
    return [lavish.coletar(estado) for estado in ESTADOS_DO_LAVISH if estado.exists()]


def _ainda_dependem(pasta):
    depende = {}
    if not x_conta.ARQUIVO.exists():
        depende["x"] = "ainda sem login"
    if not (pasta / "entrada/whatsapp").exists():
        depende["whatsapp"] = "ainda sem exportação"
    return depende


def _guardar(caminho, parte):
    lidos = list(parte)
    registros = [_sem_segredo(registro) for registro in lidos if registro is not None]
    yield guarda.acrescentar(caminho, registros), len(lidos) - len(registros)


def _aviso(fonte, erro):
    detalhe = f": {erro}" if isinstance(erro, RuntimeError) else ""
    return f"{fonte}: falhou ({type(erro).__name__}{detalhe})"


def _tarefas(fonte, caminho, desde):
    if fonte == "x":
        caderno = x_leitura.Caderno(caminho.parent.parent)
        leitor = x_leitura.Leitor(x_conta.abrir(x_conta.ARQUIVO), caderno, datetime.now(UTC))
        return x_leitura.tarefas(leitor, desde or date.today() - PRIMEIRA_VEZ)
    return [partial(_guardar, caminho, parte) for parte in _partes(fonte, caminho, desde)]


def _coletar_fonte(fonte, caminho, desde):
    novos = ilegiveis = 0
    avisos = []
    for tarefa in _tarefas(fonte, caminho, desde):
        try:
            for entraram, estragados in tarefa():
                novos += entraram
                ilegiveis += estragados
        except Exception as erro:
            avisos.append(_aviso(fonte, erro))
    for aviso in dict.fromkeys(avisos):
        print(aviso)
    aviso = f", {ilegiveis} ilegíveis" if ilegiveis else ""
    print(f"{fonte}: {novos} novos, {len(guarda.ler(caminho))} no total{aviso}")
    return not avisos


def coletar(pasta, desde=None):
    falhas = []
    for fonte in FONTES:
        if fonte in (depende := _ainda_dependem(pasta)):
            print(f"{fonte}: {depende[fonte]}")
            continue
        try:
            inteira = _coletar_fonte(fonte, pasta / "bruto" / f"{fonte}.jsonl", desde)
        except Exception as erro:
            inteira = False
            print(_aviso(fonte, erro))
        if not inteira:
            falhas.append(fonte)
    return falhas


def limpar(pasta):
    for caminho in sorted((pasta / "bruto").glob("*.jsonl")):
        antigos = guarda.ler(caminho)
        limpos = [_sem_segredo(registro) for registro in antigos]
        mudaram = sum(antigo != limpo for antigo, limpo in zip(antigos, limpos))
        if mudaram:
            guarda.trocar(caminho, "".join(json.dumps(limpo, ensure_ascii=False) + "\n" for limpo in limpos))
        print(f"{caminho.stem}: {mudaram} limpos")


def liberar_x(pasta):
    ciclo = x_leitura.ciclo_de(datetime.now(UTC))
    caderno = x_leitura.Caderno(pasta)
    caderno.liberar(ciclo)
    print(f"x: liberado para mais {x_leitura.TETO_DA_RODADA} leituras; este ciclo já teve {caderno.gasto(ciclo)}")


def _linhas(caminho):
    return caminho.read_text(encoding="utf-8").split("\n") if caminho.exists() else []


def _tirar_dias_que_sairam(pasta, dias):
    for nome in MONTADAS:
        for arquivo in (pasta / nome).glob("*"):
            if DE_UM_DIA.fullmatch(arquivo.name) and arquivo.stem not in dias:
                arquivo.unlink()


def _da_lista(pasta):
    lista = whatsapp_lista.Lista(pasta / "conversas.txt")
    brutos = [registro for fonte in FONTES for registro in guarda.ler(pasta / "bruto" / f"{fonte}.jsonl")]
    for aviso in lista.avisos(brutos):
        print(f"whatsapp: {aviso}")
    return list(lista.decidir(brutos)), lista.certa()


def montar(pasta):
    trocar = filtro.trocador(_linhas(pasta / "terceiros.txt"))
    fuso = next((ZoneInfo(linha.strip()) for linha in _linhas(pasta / "fuso.txt") if linha.strip()), None)
    brutos, lista_certa = _da_lista(pasta)
    dias = dia.por_dia(whatsapp_lista.com_os_vizinhos(dia.filtrar(brutos, trocar, fuso)))
    for data, registros in dias.items():
        abertos, intimos = dia.separar(registros)
        linhas = "".join(json.dumps(registro, ensure_ascii=False) + "\n" for registro in abertos)
        guarda.trocar(pasta / "filtrado" / f"{data}.jsonl", linhas)
        guarda.trocar(pasta / "dia" / f"{data}.md", dia.pagina(data, registros))
        guarda.trocar(pasta / "autoconhecimento" / f"{data}.md", dia.pagina_intima(data, intimos))
    posts = [registro for registro in brutos if registro["fonte"] == "x" and registro["tipo"] != "mencao"]
    fichas = x.catalogo(posts, guarda.ler(pasta / "bruto/x-medicoes.jsonl"), trocar)
    linhas = "".join(json.dumps(ficha, ensure_ascii=False) + "\n" for ficha in fichas)
    guarda.trocar(pasta / "catalogo.jsonl", linhas)
    _tirar_dias_que_sairam(pasta, dias)
    print(f"{len(dias)} dias montados")
    return lista_certa


def main(argumentos=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor")
    analisador.add_argument("--pasta", type=Path, default=CASA / "video-dados/persona", help="fica só sua (700)")
    analisador.add_argument("--desde", type=date.fromisoformat, help="para o GitHub e a primeira vez do X: AAAA-MM-DD")
    analisador.add_argument("--limpar", action="store_true", help="aplica a regra de segredo ao que já está guardado")
    analisador.add_argument("--liberar-x", action="store_true", help="depois do teto de leituras: segue de onde parou")
    analisador.add_argument(
        "--apagar-exportacao", action="store_true", help="apaga de entrada/whatsapp o que já está inteiro no bruto"
    )
    opcoes = analisador.parse_args(argumentos)
    with guarda.tranca(opcoes.pasta):
        if opcoes.limpar:
            limpar(opcoes.pasta)
        if opcoes.liberar_x:
            liberar_x(opcoes.pasta)
        falhas = coletar(opcoes.pasta, opcoes.desde)
        lista_certa = montar(opcoes.pasta)
        if opcoes.apagar_exportacao:
            print(f"whatsapp: {whatsapp_entrada.apagar_guardadas(opcoes.pasta)} exportações já guardadas, apagadas")
    return 1 if falhas or not lista_certa else 0


if __name__ == "__main__":
    sys.exit(main())
