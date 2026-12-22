import argparse
import datetime
import functools
import importlib.util
import json
import os
import shlex
import subprocess

Fail = None
crew = None

POR = ("tarefa", "tipo", "categoria", "repo", "modelo")
ATENCOES = {"baixa": "BAIXA", "media": "MÉDIA", "alta": "ALTA"}
COLUNAS = (("workers", "workers"), ("minutos", "minutos"), ("turnos", "turnos"), ("entrada", "entrada"), ("saida", "saída"),
           ("cache_lido", "cache lido"), ("cache_escrito", "cache escrito"), ("compactacoes", "compactações"))
BURACO_MINUTOS = 20
CHIEF_ZERO = dict(turnos=0, entrada=0, saida=0, cache_lido=0, cache_escrito=0, buracos=0)
SEM_PR = dict(pr=None, categoria=None, atencao=None)
AQUI = os.path.dirname(os.path.abspath(__file__))
FALHAS = (OSError, ValueError, subprocess.TimeoutExpired)


def arquivo():
    return os.path.join(crew.STATE, "metricas.jsonl")


@functools.lru_cache(maxsize=None)
def texto_da_pr():
    spec = importlib.util.spec_from_file_location("registro_texto", os.path.join(AQUI, "freios", "registro_texto.py"))
    carregado = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(carregado)
    return carregado


def script_do_host():
    fontes = [crew.file_text(os.path.join(AQUI, nome + ".py")) for nome in ("crew_sessao", "crew_medida")]
    fim = "import sys\ncaminhos = sessoes_do_worker(*sys.argv[1:4])\nprint(json.dumps(medir(caminhos) if caminhos else None))\n"
    return "\n".join(fontes + [fim])


def medida_no_host(meta):
    remoto = crew.remote()
    argumentos = " ".join(shlex.quote(parte) for parte in (meta["worktree"], meta.get("started") or ""))
    resposta = remoto.ssh(meta["host"], 'python3 - "%s/pi-agent" %s' % (remoto.CREW_HOME, argumentos), "metricas", stdin=script_do_host())
    return json.loads(resposta.strip().splitlines()[-1])


def medida(meta):
    if meta.get("host"):
        return medida_no_host(meta)
    pi_dir = crew.module("crew_retomada").pi_dir(meta)
    caminhos = crew.module("crew_sessao").sessoes_do_worker(pi_dir, meta["worktree"], meta.get("started"))
    return crew.module("crew_medida").medir(caminhos) if caminhos else None


def campo(corpo, nome):
    texto = texto_da_pr()
    valores = texto.valores_de([linha.texto for linha in texto.linhas_que_valem(corpo)], nome)
    return valores[0] if valores else None


def campos_da_pr(pr):
    categoria, atencao = campo(pr.get("body"), "Categoria"), campo(pr.get("body"), "Atenção")
    if atencao:
        atencao = ATENCOES.get(texto_da_pr().sem_caixa_nem_acento(atencao), atencao)
    return dict(pr=pr["number"], categoria=categoria.lower() if categoria else None, atencao=atencao, mesclada=pr.get("state") == "MERGED")


def prs_da_branch(meta):
    caminho = crew.module("crew_prs").clone_local(meta)
    if not caminho:
        raise Fail("gh", "sem clone local de %s para perguntar a PR ao GitHub" % meta["repo"])
    comando = ["gh", "pr", "list", "--head", meta["branch"], "--state", "all", "--limit", "20", "--json", "number,state,body"]
    feito = subprocess.run(comando, cwd=caminho, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    if feito.returncode != 0:
        raise Fail("gh", (feito.stderr or feito.stdout).strip() or "gh saiu com %d" % feito.returncode)
    return json.loads(feito.stdout)


def pr_de(meta, mesclada):
    prs = prs_da_branch(meta)
    if not prs:
        return dict(SEM_PR, mesclada=mesclada)
    return campos_da_pr(max(prs, key=lambda pr: (pr.get("state") == "MERGED", pr["number"])))


def linha_de(meta, mesclada=None):
    medido = medida(meta)
    if medido is None:
        return None, []
    notas = []
    try:
        pr = pr_de(meta, mesclada)
    except (Fail, *FALHAS) as e:
        pr = dict(SEM_PR, mesclada=mesclada)
        notas.append("PR sem leitura: %s" % getattr(e, "error", e))
    quem = dict(worker=meta["name"], repo=meta["repo"], tarefa=meta.get("task"), tipo=meta.get("type"), modelo=meta.get("model"),
                esforco=meta.get("thinking"), aberto=meta.get("started"), fechado=meta.get("closed"))
    return dict(quem, **medido, **pr), notas


def gravar(linha):
    os.makedirs(crew.STATE, exist_ok=True)
    with open(arquivo(), "a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


def no_close(meta, mesclada):
    try:
        linha, notas = linha_de(meta, mesclada)
    except (Fail, *FALHAS) as e:
        return ["métricas não gravadas (%s); `metricas --recolher` grava depois, se a sessão continuar no disco" % getattr(e, "error", e)]
    if linha is None:
        return ["métricas não gravadas: a sessão do Pi não está no disco"]
    gravar(linha)
    return ["métricas: " + nota for nota in notas]


def gravadas():
    linhas = []
    for bruta in crew.file_text(arquivo()).splitlines():
        try:
            linhas.append(json.loads(bruta))
        except ValueError:
            continue
    return [linha for linha in linhas if isinstance(linha, dict)]


def recolher_um(meta, resultado):
    try:
        linha, notas = linha_de(meta)
    except (Fail, *FALHAS) as e:
        resultado["falhas"].append("%s: %s" % (meta["name"], getattr(e, "error", e)))
        return
    if linha is None:
        resultado["sem_sessao"].append(meta["name"])
        return
    gravar(linha)
    resultado["gravados"].append(meta["name"])
    resultado["falhas"] += ["%s: %s" % (meta["name"], nota) for nota in notas]


def recolher():
    feitos = {(linha.get("worker"), linha.get("aberto")) for linha in gravadas()}
    resultado = dict(ok=True, gravados=[], sem_sessao=[], falhas=[])
    for meta in crew.workers(True):
        if meta.get("closed") and (meta["name"], meta.get("started")) not in feitos:
            recolher_um(meta, resultado)
    return resultado


def abertas():
    linhas = []
    for meta in crew.workers():
        try:
            linha = linha_de(meta)[0]
        except (Fail, *FALHAS):
            linha = None
        linhas += [linha] if linha else []
    return linhas


def chave(linha, por):
    if not por:
        return linha["worker"] + ("" if linha.get("fechado") else " (aberto)")
    return str(linha.get(por) or "sem %s" % por)


def somar(linhas):
    soma = {nome: 0 for nome, _ in COLUNAS}
    for linha in linhas:
        soma["workers"] += 1
        soma["compactacoes"] += len(linha.get("compactacoes") or [])
        for nome, _ in COLUNAS[1:-1]:
            soma[nome] += int(linha.get(nome) or 0)
    return soma


def tabela(linhas, por):
    grupos = {}
    for linha in linhas:
        grupos.setdefault(chave(linha, por), []).append(linha)
    corpo = [[nome] + [str(soma[c]) for c, _ in COLUNAS] for nome, soma in ((nome, somar(grupo)) for nome, grupo in sorted(grupos.items()))]
    total = ["total"] + [str(somar(linhas)[c]) for c, _ in COLUNAS]
    titulos = [por or "worker"] + [titulo for _, titulo in COLUNAS]
    largura = [max(len(fila[i]) for fila in [titulos, total] + corpo) for i in range(len(titulos))]
    alinhar = lambda fila: "  ".join([fila[0].ljust(largura[0])] + [v.rjust(largura[i]) for i, v in enumerate(fila) if i])
    return "\n".join([alinhar(titulos)] + [alinhar(fila) for fila in corpo] + [alinhar(total)])


def sessoes_do_chief():
    pasta = os.path.join(crew.module("crew_retomada").pi_dir(), "sessions", crew.module("crew_sessao").pasta_da_sessao(os.environ.get("CREW_CHIEF_CWD") or crew.ROOT))
    return sorted(os.path.join(pasta, nome) for nome in os.listdir(pasta) if nome.endswith(".jsonl")) if os.path.isdir(pasta) else []


def numero(valor):
    return int(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) else 0


def turno_da_linha(bruta, medida):
    try:
        entrada = json.loads(bruta)
    except ValueError:
        return None
    papel = medida.papel_de(entrada) if isinstance(entrada, dict) else None
    quando = medida.instante(entrada.get("timestamp")) if papel in medida.DO_TURNO else None
    if not quando:
        return None
    uso = entrada["message"].get("usage")
    uso = uso if papel == "assistant" and isinstance(uso, dict) else {}
    return quando, papel, {nome: numero(uso.get(campo)) for nome, campo in medida.TOKENS}


def turnos_do_arquivo(caminho):
    medida = crew.module("crew_medida")
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            for bruta in f:
                turno = turno_da_linha(bruta, medida)
                if turno:
                    yield turno
    except OSError:
        return


def chief_por_dia(caminhos, desde=None):
    turnos = sorted((par for caminho in caminhos for par in turnos_do_arquivo(caminho)), key=lambda par: par[0])
    dias, anterior = {}, None
    for quando, papel, tokens in turnos:
        if anterior and quando - anterior[0] > datetime.timedelta(minutes=BURACO_MINUTOS):
            dias.setdefault(anterior[1], dict(CHIEF_ZERO))["buracos"] += 1
        dia = quando.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d")
        anterior = (quando, dia)
        soma = dias.setdefault(dia, dict(CHIEF_ZERO))
        soma["turnos"] += papel == "user"
        for nome, valor in tokens.items():
            soma[nome] += valor
    return {dia: soma for dia, soma in sorted(dias.items()) if not desde or dia >= desde}


def tabela_do_chief(dias):
    titulos = ["dia (UTC)", "turnos", "entrada", "saída", "cache lido", "cache escrito", "buracos>%dmin" % BURACO_MINUTOS]
    corpo = [[dia] + [str(soma[c]) for c in CHIEF_ZERO] for dia, soma in dias.items()]
    largura = [max(len(fila[i]) for fila in [titulos] + corpo) for i in range(len(titulos))]
    return "\n".join("  ".join(v.rjust(largura[i]) for i, v in enumerate(fila)) for fila in [titulos] + corpo)


def comando(a):
    if a.chief:
        dias = chief_por_dia(sessoes_do_chief(), a.desde)
        return tabela_do_chief(dias) if dias else "nenhuma sessão do chief no disco"
    if a.recolher:
        return recolher()
    linhas = gravadas() + (abertas() if a.abertos else [])
    linhas = [linha for linha in linhas if not a.desde or (linha.get("aberto") or "")[:10] >= a.desde]
    return tabela(linhas, a.por) if linhas else "nenhuma métrica: os workers gravam a linha deles no close (`metricas --recolher` grava os já fechados)"


def data(texto):
    try:
        return datetime.date.fromisoformat(texto).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("use AAAA-MM-DD, como 2026-12-01") from None


def registrar(sub):
    s = sub.add_parser("metricas", help="the numbers of each worker, recorded on close in state/crew/metricas.jsonl: a table with the total")
    s.add_argument("--por", choices=POR, help="one row per task, type, PR category, repo or model (default: one per worker)")
    s.add_argument("--desde", type=data, help="only the workers opened on or after this day (AAAA-MM-DD)")
    s.add_argument("--abertos", action="store_true", help="also the open workers, measured now (not recorded)")
    s.add_argument("--chief", action="store_true", help="the chief's own session, per day: turns, tokens and gaps with no turn for over 20 minutes (numbers only)")
    s.add_argument("--recolher", action="store_true", help="record the closed workers that have no line yet and whose Pi session is still on disk")
    s.set_defaults(fn=lambda a: crew.show(comando(a)))
