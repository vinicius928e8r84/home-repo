import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from scripts.freios import ambiente, chave, dados, executor, grafo, rastro, registro

PADRAO_DE_TESTE = "test"
SUBPROCESSOS = {"subprocess", "multiprocessing"}


@dataclass
class Decisao:
    modulo: str
    motivo: str = ""
    fechamento: object = None
    registro_anterior: dict = None


@dataclass
class Relatorio:
    do_cache: list = field(default_factory=list)
    rodados: list = field(default_factory=list)
    falhas: list = field(default_factory=list)
    nao_gravados: list = field(default_factory=list)


def arquivos_do_repositorio(raiz):
    saida = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=raiz, capture_output=True, check=True,
    ).stdout.decode("utf-8", errors="replace")
    return sorted(c for c in saida.split("\0") if c and os.path.isfile(os.path.join(raiz, c)))


def modulos_de_teste(raiz, arquivos):
    conjunto = set(arquivos)
    achados = []
    for caminho in arquivos:
        nome = os.path.basename(caminho)
        if not (caminho.endswith(".py") and nome.startswith(PADRAO_DE_TESTE)):
            continue
        pacotes = [f"{'/'.join(caminho.split('/')[:i])}/__init__.py" for i in range(1, caminho.count("/") + 1)]
        if all(p in conjunto for p in pacotes):
            achados.append(caminho)
    return achados


def ler_do_disco(raiz):
    def ler(caminho):
        try:
            return Path(raiz, caminho).read_bytes()
        except OSError:
            return None
    return ler


def motivo_de_incerteza(fechamento, anteriores):
    if fechamento.incertezas:
        return "fechamento incerto: " + fechamento.incertezas[0]
    if anteriores is not None and anteriores.sempre:
        return anteriores.sempre[0]
    return None


def montar_entrada(contexto, caminho, fechamento, anteriores):
    return chave.Entrada(contexto["digestor"], caminho, fechamento, anteriores or dados.Dados(), contexto["impressao"])


def motivo_para_rodar(contexto, caminho, fechamento, anterior):
    anteriores = dados.Dados.de_json(anterior["dados"]) if anterior else None
    incerteza = motivo_de_incerteza(fechamento, anteriores)
    if incerteza:
        return incerteza
    if anterior is None:
        return "sem registro de uma aprovação anterior"
    atual = chave.calcular(montar_entrada(contexto, caminho, fechamento, anteriores))
    return None if atual == anterior["chave"] else "o conteúdo mudou desde a última aprovação"


def decidir(contexto, caminhos):
    decisoes = []
    for caminho in caminhos:
        fechamento = contexto["repo"].fechamento(caminho)
        for arquivo in fechamento.arquivos:
            contexto["digestor"].arquivo(arquivo)
        anterior = contexto["registro"].ler(caminho, contexto["impressao"])
        motivo = motivo_para_rodar(contexto, caminho, fechamento, anterior)
        decisoes.append(Decisao(caminho, motivo or "", fechamento, anterior))
    return decisoes


def gravacao_do_resultado(resultado):
    try:
        return json.loads(Path(resultado.gravacao).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def registrar_aprovacao(contexto, resultado, fechamento):
    raiz = contexto["raiz"]
    gravacao = gravacao_do_resultado(resultado)
    if gravacao is None:
        return "sem gravação do que o teste leu"
    antes = {a: contexto["digestor"].arquivo(a) for a in fechamento.arquivos}
    eventos = rastro.ler(resultado.rastro, raiz) if resultado.rastreado else None
    if eventos is not None and executor.ignora_rede_do_ferramental(raiz, resultado.modulo):
        eventos = rastro.sem_rede(eventos)
    novos = dados.dados_da_gravacao(raiz, contexto["repo"], {**gravacao, "eventos": eventos}, fechamento)
    agora = chave.Digestor(raiz)
    if any(agora.arquivo(a) != h for a, h in antes.items()):
        return "um arquivo mudou durante a execução"
    entrada = chave.Entrada(agora, resultado.modulo, fechamento, novos, contexto["impressao"])
    aprovacao = {"chave": chave.calcular(entrada), "dados": novos.para_json(), "duracao": round(resultado.duracao, 2)}
    contexto["registro"].gravar_aprovado(resultado.modulo, contexto["impressao"], aprovacao)
    return novos.sempre[0] if novos.sempre else None


def usa_subprocesso(repo, fechamento):
    return any(m.split(".")[0] in SUBPROCESSOS for a in fechamento.arquivos if a.endswith(".py") for m in repo.analise(a).modulos)


def processar(contexto, decisoes, opcoes):
    relatorio = Relatorio(do_cache=[d.modulo for d in decisoes if not d.motivo])
    pendentes = {d.modulo: d for d in decisoes if d.motivo}
    suspeitos = {m for m, d in pendentes.items() if usa_subprocesso(contexto["repo"], d.fechamento)}
    opcoes = {**opcoes, "rastrear": suspeitos}
    for resultado in executor.rodar_todos(contexto["raiz"], list(pendentes), opcoes):
        relatorio.rodados.append(resultado.modulo)
        if resultado.passou:
            aviso = registrar_aprovacao(contexto, resultado, pendentes[resultado.modulo].fechamento)
            if aviso:
                relatorio.nao_gravados.append((resultado.modulo, aviso))
        else:
            relatorio.falhas.append(resultado)
        shutil.rmtree(os.path.dirname(resultado.gravacao), ignore_errors=True)
    return relatorio


def preparar(raiz, pasta_do_registro, versoes=None):
    arquivos = arquivos_do_repositorio(raiz)
    memoria = registro.MemoriaDeAnalises(pasta_do_registro)
    repo = grafo.Repositorio(arquivos, ler_do_disco(raiz), memoria)
    contexto = {
        "raiz": str(raiz), "repo": repo, "memoria": memoria, "registro": registro.Registro(pasta_do_registro),
        "digestor": chave.Digestor(str(raiz)), "impressao": ambiente.impressao(versoes, raiz=raiz, arquivos=arquivos),
    }
    return contexto, modulos_de_teste(raiz, arquivos)


def executar(raiz, opcoes, versoes=None):
    pasta = opcoes.get("pasta") or registro.pasta_padrao()
    contexto, caminhos = preparar(raiz, pasta, versoes)
    if opcoes.get("so"):
        caminhos = [c for c in caminhos if c in opcoes["so"]]
    decisoes = decidir(contexto, caminhos)
    relatorio = processar(contexto, decisoes, opcoes)
    contexto["memoria"].salvar()
    return relatorio, decisoes
