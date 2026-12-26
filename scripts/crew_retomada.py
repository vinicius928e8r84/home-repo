import contextlib
import json
import os
import re

Fail = None
crew = None

CAUSA_DO_BRIDGE = "conversa quebrada no bridge"
SEM_CAUSA = "não registrada"
ESPERA_DA_RESPOSTA = 120
ESPERA_DO_FECHAMENTO = 5
SESSOES = "PI_CODING_AGENT_SESSION_DIR"
AGENTE = "PI_CODING_AGENT_DIR"


def sessao():
    return crew.module("crew_sessao")


def pi_dir(meta=None):
    return variavel_do_pi(meta, AGENTE, "agente") or os.path.join(os.path.expanduser("~"), ".pi", "agent")


def ler_ambiente(bruto):
    pares = (item.partition("=") for item in bruto.split("\0") if "=" in item)
    return {nome: valor for nome, _, valor in pares}


def ambiente_do_pi(pid):
    try:
        with open("/proc/%s/environ" % pid, encoding="utf-8", errors="replace") as f:
            return ler_ambiente(f.read())
    except OSError:
        return {}


def variavel_do_pi(meta, variavel, campo):
    visto = crew.file_state(meta.get("state_file") or "") if meta else {}
    return visto.get(campo) or ambiente_do_pi(visto.get("pid")).get(variavel) or os.environ.get(variavel)


def pasta_das_conversas(meta):
    plana = variavel_do_pi(meta, SESSOES, "sessoes")
    return plana or os.path.join(pi_dir(meta), "sessions", sessao().pasta_da_sessao(meta["worktree"]))


def conversas_do_worker(meta):
    pasta = pasta_das_conversas(meta)
    nomes = os.listdir(pasta) if os.path.isdir(pasta) else []
    dele = re.compile(r"%s(-\d+)?\.jsonl" % re.escape(meta["name"]))
    return [os.path.join(pasta, nome) for nome in nomes if dele.fullmatch(nome.partition("_")[2])]


def conversa_de(meta):
    return meta.get("conversa") or meta["name"]


def arquivo_da_conversa(meta, conversa):
    pasta = pasta_das_conversas(meta)
    nomes = os.listdir(pasta) if os.path.isdir(pasta) else []
    achados = sorted(nome for nome in nomes if nome.partition("_")[2] == conversa + ".jsonl")
    return os.path.join(pasta, achados[-1]) if achados else None


def proxima_conversa(meta):
    numero = 2
    while arquivo_da_conversa(meta, "%s-%d" % (meta["name"], numero)):
        numero += 1
    return "%s-%d" % (meta["name"], numero)


def copiar_conversa(meta):
    origem = arquivo_da_conversa(meta, conversa_de(meta))
    linhas = sessao().linhas_de(origem) if origem else []
    try:
        cabeca = json.loads(linhas[0])
    except (IndexError, ValueError):
        return None
    novo = proxima_conversa(meta)
    cabeca["id"] = novo
    destino = os.path.join(os.path.dirname(origem), "%s_%s.jsonl" % (os.path.basename(origem).partition("_")[0], novo))
    crew.write_text(destino, "\n".join([json.dumps(cabeca, ensure_ascii=False, separators=(",", ":"))] + linhas[1:]) + "\n")
    return novo, destino


def respostas(caminho):
    mensagens = [(evento.get("message") or {}) for evento in sessao().eventos([caminho])]
    return [mensagem for mensagem in mensagens if mensagem.get("role") == "assistant"]


def quebrou_de_novo(mensagem):
    desfecho = dict(type="error", message=mensagem.get("errorMessage"))
    return mensagem.get("stopReason") == "error" and crew.module("crew_causa").do_desfecho(desfecho) == CAUSA_DO_BRIDGE


def veredito_da_copia(caminho, ja):
    prazo = crew.time.time() + ESPERA_DA_RESPOSTA
    while crew.time.time() < prazo:
        novas = respostas(caminho)[ja:]
        if novas:
            return "quebrou" if quebrou_de_novo(novas[-1]) else "funcionou"
        crew.time.sleep(1)
    return "sem confirmação"


def comando_do_pi(conversa, modelo=None):
    comando = 'pi --session-id %s --approve -e "%s"' % (conversa, crew.posix(crew.EXTENSION))
    return comando + (" --model " + modelo if modelo else "")


def abrir_painel(meta, comando):
    aba = crew.herdr("pane", "tab", "create", "--workspace", crew.crew_workspace(), "--cwd", os.path.normpath(meta["worktree"]), "--label", meta["name"], "--no-focus",
                     *crew.os_dois("STATE_FILE", meta["state_file"]), *crew.os_dois("AGENT_NAME", meta["name"]), *crew.passthrough())
    pane = crew.find(aba, ("pane_id",))
    if not pane:
        raise Fail("pane", "Herdr did not return a pane id")
    if not crew.module("crew_troca").anotar_painel(meta, pane):
        fechar_painel(dict(meta, pane=pane))
        raise fechado_no_meio(meta)
    crew.herdr("agent", "pane", "run", pane, comando)
    return pane


def recomecou(visto, antes):
    chave = "pid" if antes.get("pid") else "at"
    return visto.get("state") == "idle" and visto.get(chave) != antes.get(chave)


def subir(meta, comando, limite):
    antes = crew.file_state(meta["state_file"])
    pane = abrir_painel(meta, comando)
    prazo = crew.time.time() + limite
    while not recomecou(crew.file_state(meta["state_file"]), antes):
        if crew.time.time() > prazo:
            tela = crew.herdr("agent", "pane", "read", pane, "--source", "recent-unwrapped", "--lines", "15")
            ponta = " | ".join(linha.strip() for linha in str(tela).splitlines()[-6:] if linha.strip())
            raise Fail("agent", "Pi did not become ready in %ds; the pane shows: %s" % (limite, ponta))
        crew.time.sleep(1)


def fechar_painel(meta):
    with contextlib.suppress(Fail):
        crew.herdr("pane", "pane", "close", meta["pane"])
    prazo = crew.time.time() + ESPERA_DO_FECHAMENTO
    while crew.pane_alive(meta["pane"]):
        if crew.time.time() > prazo:
            raise Fail("retomar", "o Herdr não fechou o painel %s de %s; feche-o à mão e retome de novo" % (meta["pane"], meta["name"]))
        crew.time.sleep(1)


def fechado_no_meio(meta):
    return Fail("retomar", "worker %s was closed during the Retomada" % meta["name"])


def parar_se_fechado(meta):
    if crew.module("crew_troca").fechado(meta["name"]):
        fechar_painel(meta)
        raise fechado_no_meio(meta)


def gravar(meta):
    if not crew.module("crew_troca").anotar(meta):
        fechar_painel(meta)
        raise fechado_no_meio(meta)


def modelo_de(meta):
    return "%s:%s" % (meta["model"], meta["thinking"])


def modelo_do_evento(evento):
    if evento.get("type") == "model_change":
        return "%s/%s" % (evento.get("provider"), evento.get("modelId"))
    mensagem = evento.get("message") or {}
    if mensagem.get("role") == "assistant" and mensagem.get("model"):
        return "%s/%s" % (mensagem.get("provider"), mensagem["model"])
    return None


def modelo_em_uso(meta):
    caminho, modelo, nivel = arquivo_da_conversa(meta, conversa_de(meta)), None, None
    for linha in reversed(sessao().linhas_de(caminho) if caminho else []):
        evento = sessao().decodificar(linha)
        modelo, nivel = modelo or modelo_do_evento(evento), nivel or evento.get("thinkingLevel")
        if modelo and nivel:
            break
    return (modelo, nivel or meta.get("thinking")) if modelo else (meta.get("model") or "", meta.get("thinking"))


def trocar_vetado(meta):
    usado, nivel = modelo_em_uso(meta)
    pendente = meta.pop("trocou_de", None)
    if not crew.MODELO_VETADO.search(usado):
        if crew.MODELO_VETADO.search(meta.get("model") or ""):
            meta["model"], meta["thinking"] = usado, nivel
        return {}
    antes = pendente or "%s:%s" % (usado, nivel)
    rotas = crew.load("model_routing.json").get("routes", {})
    meta["model"], meta["thinking"] = crew.route_for(meta.get("type") if meta.get("type") in rotas else None, None)
    meta["trocou_de"] = antes
    return dict(troca=dict(antes=antes, agora=modelo_de(meta)))


def aviso_de_volta(causa, troca=None):
    trocou = " Modelo trocado de %(antes)s para %(agora)s, por ordem do dono." % troca if troca else ""
    return "[chief] Retomada: você foi reaberto na mesma conversa. Causa da parada: %s.%s Continue de onde parou; o brief já está na conversa." % (causa or SEM_CAUSA, trocou)


def aviso_de_recomeco(meta):
    return ("[chief] Leia o arquivo %s e siga-o. Esta é uma conversa nova: a anterior quebrou no bridge. "
            "O que você já fez está na branch %s; veja `git log` e `git status` antes de refazer qualquer coisa." % (meta["brief"], meta["branch"]))


def entregar(meta, texto, a):
    crew.deliver_brief(meta, meta["pane"], a.prompt_timeout, text=texto)


def recomecar(meta, a):
    meta["conversa"] = proxima_conversa(meta)
    subir(meta, comando_do_pi(meta["conversa"], modelo_de(meta)), a.start_timeout)
    entregar(meta, aviso_de_recomeco(meta), a)
    return dict(conversa=meta["conversa"], copia="caiu no recomeço")


def pela_copia(meta, causa, a, troca):
    copia = copiar_conversa(meta)
    if copia:
        meta["conversa"], caminho = copia
        ja = len(respostas(caminho))
        subir(meta, comando_do_pi(meta["conversa"], troca and troca["agora"]), a.start_timeout)
        entregar(meta, aviso_de_volta(causa, troca), a)
        veredito = veredito_da_copia(caminho, ja)
        if veredito != "quebrou":
            return dict(conversa=meta["conversa"], copia=veredito)
        fechar_painel(meta)
    return recomecar(meta, a)


def refazer(meta, causa, a, troca):
    fechar_painel(meta)
    parar_se_fechado(meta)
    if causa == CAUSA_DO_BRIDGE:
        return pela_copia(meta, causa, a, troca)
    subir(meta, comando_do_pi(conversa_de(meta), troca and troca["agora"]), a.start_timeout)
    entregar(meta, aviso_de_volta(causa, troca), a)
    return dict(conversa=conversa_de(meta), copia=None)


def recusar(meta):
    if meta.get("closed"):
        raise Fail("retomar", "worker %s is closed" % meta["name"])
    if meta.get("host"):
        raise Fail("retomar", "retomar does not cover a worker on another machine yet (%s runs on %s)" % (meta["name"], meta["host"]))


def retomar(a):
    antes = crew.read_meta(a.name)
    recusar(antes)
    with crew.module("crew_troca").trancado(a.name, "retomar") as minha:
        meta = crew.read_meta(a.name)
        recusar(meta)
        if not minha or meta.get("pane") != antes.get("pane"):
            return dict(ok=True, already_running=True, worker=meta["name"], pane=meta.get("pane"))
        causa = crew.module("crew_causa").da_parada(crew.file_state(meta["state_file"]))
        ja_avisado = meta.get("trocou_de")
        trocado = trocar_vetado(meta)
        gravar(meta)
        if trocado and not ja_avisado:
            crew.emit("modelo_trocado", meta["name"], **trocado["troca"])
        try:
            feito = refazer(meta, causa, a, trocado.get("troca"))
        except Fail:
            parar_se_fechado(meta)
            raise
        parar_se_fechado(meta)
        if meta.pop("trocou_de", None):
            gravar(meta)
    crew.emit("resumed", meta["name"], causa=causa, **feito)
    return dict(ok=True, worker=meta["name"], pane=meta["pane"], causa=causa, **feito, **trocado)


def registrar(sub):
    s = sub.add_parser("retomar", help="reopen a stopped worker in the same conversation and tell it why it stopped (a copy of the conversation when the bridge broke it)")
    s.add_argument("name")
    s.add_argument("--start-timeout", type=int, default=90, help="seconds to wait for Pi to be ready")
    s.add_argument("--prompt-timeout", type=int, default=20, help="seconds to wait, after each send, for Pi to start on the message")
    s.set_defaults(fn=retomar)
    crew.module("crew_chief").registrar(sub)
    crew.module("crew_drill_sozinha").registrar(sub)
