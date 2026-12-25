import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import (
    audio,
    dia,
    filtro,
    github,
    guarda,
    ia,
    lavish,
    pessoa,
    saida,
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
REPO = Path(__file__).resolve().parents[2]
CREW = CASA / "home-repo/scripts/crew.py"
PYTHON_DA_VOZ = CASA / "video-venv/bin/python"
LIGADA = "rotina-ligada"
COMO_LIGAR = f"""a rotina diária vem desligada. Para ligar: crie o arquivo {LIGADA} na pasta privada e agende, uma vez por dia:
XDG_RUNTIME_DIR=/run/user/$(id -u) {PYTHON_DA_VOZ} -m scripts.coletor --rotina   (a partir de {CASA}/home-repo)"""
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
    mes = x_leitura.mes_de(datetime.now(UTC))
    caderno = x_leitura.Caderno(pasta)
    caderno.liberar(mes)
    print(f"x: liberado para mais {x_leitura.TETO_DA_RODADA} leituras; este mês já teve {caderno.gasto(mes)}")


def remover_post(pasta, post):
    estava = x_leitura.remover(pasta / "bruto", post)
    montar(pasta)
    if estava:
        print("x: post removido do bruto, do catálogo, das páginas e da saída")
    else:
        print("x: esse post não estava guardado; fica marcado para não entrar")


def _linhas(caminho):
    return caminho.read_text(encoding="utf-8").split("\n") if caminho.exists() else []


def _tirar_dias_que_sairam(pasta, dias):
    for nome in MONTADAS:
        for arquivo in (pasta / nome).glob("*"):
            if DE_UM_DIA.fullmatch(arquivo.name) and arquivo.stem not in dias:
                arquivo.unlink()


def _da_lista(pasta):
    lista = whatsapp_lista.Lista(pasta / "conversas.txt")
    brutos = [registro for fonte in (*FONTES, audio.BRUTO) for registro in guarda.ler(pasta / "bruto" / f"{fonte}.jsonl")]
    for aviso in lista.avisos(brutos):
        print(f"whatsapp: {aviso}")
    return list(lista.decidir(brutos)), lista.certa()


def montar(pasta):
    trocar = filtro.trocador(_linhas(pasta / "terceiros.txt"))
    fuso = next((ZoneInfo(linha.strip()) for linha in _linhas(pasta / "fuso.txt") if linha.strip()), None)
    x_leitura.expurgar(pasta / "bruto")
    brutos, lista_certa = _da_lista(pasta)
    dias = dia.por_dia(whatsapp_lista.com_os_vizinhos(dia.filtrar(brutos, trocar, fuso)))
    abertos = [registro for registros in dias.values() for registro in dia.separar(registros)[0]]
    proibidos = saida.usuarios_do_pc(brutos) | set(_linhas(pasta / saida.PROIBIDOS))
    passam, retidos = saida.do_dono(abertos, proibidos, (pasta / saida.COM_WHATSAPP).exists())
    saida.revisar(pasta, passam)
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
    return lista_certa, passam, retidos


def transcrever(pasta):
    ja_falharam = audio.falharam(pasta)
    if all((registro["id"], som) in ja_falharam for _, _, registro, som in audio.pendentes(pasta)):
        return True
    comando = [sys.executable, str(CREW), "pesado", "--"]
    comando += [str(PYTHON_DA_VOZ), "-m", "scripts.coletor.audio", str(pasta.resolve())]
    falhou = False
    while (codigo := subprocess.run(comando, cwd=REPO, check=False).returncode) in (audio.SOBRAM, audio.SOBRAM_COM_FALHA):
        falhou = falhou or codigo == audio.SOBRAM_COM_FALHA
    return codigo == 0 and not falhou


def _transcrever_sem_derrubar(pasta):
    try:
        inteira = transcrever(pasta)
    except Exception as erro:
        print(_aviso("audios", erro))
        return False
    if not inteira:
        print("audios: falhou, o que faltou fica para a próxima rodada")
    return inteira


def _avisar_o_chief(falhas):
    texto = f"coletor: a rotina diária falhou em {', '.join(falhas)}; o resto foi coletado. Detalhe na saída dela."
    subprocess.run([sys.executable, str(CREW), "tell", "chief", texto], check=False, timeout=60)


def _audios(opcoes):
    falhou = opcoes.audios and not _transcrever_sem_derrubar(opcoes.pasta)
    if opcoes.apagar_audio:
        apagados, estragados = audio.apagar(opcoes.pasta)
        print(f"audios: {apagados} já transcritos, apagados")
        if estragados:
            print(f"audios: {estragados} pacote(s) estragado(s) ficaram como estavam")
            falhou = True
    return ["audios"] if falhou else []


def rodar(opcoes):
    pasta, hoje = opcoes.pasta, date.today()
    if opcoes.limpar:
        limpar(pasta)
    if opcoes.liberar_x:
        liberar_x(pasta)
    falhas = coletar(pasta, opcoes.desde) + _audios(opcoes)
    lista_certa, passam, retidos = montar(pasta)
    if not lista_certa:
        falhas.append("conversas.txt")
    if opcoes.apagar_exportacao:
        print(f"whatsapp: {whatsapp_entrada.apagar_guardadas(pasta)} exportações já guardadas, apagadas")
    if opcoes.rotina:
        novos, fora = saida.escrever(pasta, hoje, (passam, retidos), falhas)
        print(f"saida: {novos} itens novos em {saida.arquivo(pasta, hoje)}, {fora} deixados de fora na dúvida")
        if falhas:
            _avisar_o_chief(falhas)
    return 1 if falhas else 0


def main(argumentos=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.coletor")
    analisador.add_argument("--pasta", type=Path, default=CASA / "video-dados/persona", help="fica só sua (700)")
    analisador.add_argument("--desde", type=date.fromisoformat, help="para o GitHub e a primeira vez do X: AAAA-MM-DD")
    analisador.add_argument("--limpar", action="store_true", help="aplica a regra de segredo ao que já está guardado")
    analisador.add_argument("--liberar-x", action="store_true", help="depois do teto de leituras: segue de onde parou")
    analisador.add_argument(
        "--apagar-exportacao", action="store_true", help="apaga de entrada/whatsapp o que já está inteiro no bruto"
    )
    analisador.add_argument("--audios", action="store_true", help="transcreve os áudios novos das conversas da lista")
    analisador.add_argument("--apagar-audio", action="store_true", help="tira do pacote o áudio já transcrito")
    analisador.add_argument("--rotina", action="store_true", help="a rodada do dia; só roda se estiver ligada")
    analisador.add_argument(
        "--remover-post", type=x_leitura.post_do_x, metavar="LINK_OU_ID", help="só apaga um post do X daqui, sem coletar"
    )
    opcoes = analisador.parse_args(argumentos)
    with guarda.tranca(opcoes.pasta):
        if opcoes.remover_post:
            remover_post(opcoes.pasta, opcoes.remover_post)
            return 0
        if opcoes.rotina and not (opcoes.pasta / LIGADA).exists():
            print(COMO_LIGAR)
            return 0
        if opcoes.rotina and saida.ja_rodou(opcoes.pasta, date.today()):
            print("a rotina de hoje já rodou")
            return 0
        return rodar(opcoes)


if __name__ == "__main__":
    sys.exit(main())
