import json
import os
import subprocess
import sys

Fail = None
crew = None

FROTA = {
    "pc": dict(ssh="windows-pc", crew="python %USERPROFILE%/home-repo/scripts/crew.py"),
    "mac": dict(ssh="fm-mac", crew="/usr/bin/python3 ~/home-repo/scripts/crew.py"),
}
APELIDOS = {"windows-pc": "pc", "fm-mac": "mac"}
REPASSADOS = ("spawn", "tell", "read", "close", "retomar", "answer")
ESPERA = 300
AMBIENTE_DO_VIGIA = ("CREW_STATE_DIR", "CREW_REPOS", "CREW_CHIEF_EM", "CREW_CHIEF_CREW", "CREW_HERDR_SESSION")


def frota():
    return json.loads(os.environ["CREW_FROTA"]) if os.environ.get("CREW_FROTA") else FROTA


def aqui():
    return crew.module("crew_recursos").aqui()


def chief_aqui():
    return os.environ.get("CREW_CHIEF_AQUI") == "1"


def maquina_do_host(host):
    maquina = APELIDOS.get(host, host)
    return maquina if maquina in frota() and maquina != aqui() else None


def local_se_aqui(host):
    return "local" if chief_aqui() and host and APELIDOS.get(host, host) == aqui() else host


def pasta(maquina):
    return crew.module("crew_maquinas").pasta(maquina)


def workers_de(maquina):
    return crew.file_state(os.path.join(pasta(maquina), "workers.json"))


def pedidos_de(maquina):
    return crew.file_state(os.path.join(pasta(maquina), "pedidos.json"))


def maquina_do_worker(nome):
    if not nome or nome == "chief" or os.path.isfile(crew.meta_path(nome)):
        return None
    return next((m for m in frota() if m != aqui() and nome in workers_de(m)), None)


def maquina_do_pedido(id_na_vps):
    return next(((m, local) for m in frota() for local, vps in pedidos_de(m).items() if vps == id_na_vps), (None, None))


def argv_do_spawn(a):
    pedido = a.request
    if a.request_file:
        with open(a.request_file, encoding="utf-8") as f:
            pedido = f.read()
    argv = ["spawn", "--host=local", "--start-timeout=%s" % a.start_timeout, "--prompt-timeout=%s" % a.prompt_timeout]
    for opcao, valor in (("--type", a.type), ("--model", a.model), ("--request", pedido), ("--done", a.done), ("--frente", a.frente)):
        argv += ["%s=%s" % (opcao, valor)] if valor else []
    argv += ["--context=%s" % item for item in a.context or []]
    return argv + (["--dry-run"] if a.dry_run else []) + ["--", a.repo, a.task]


def argv_de(a):
    if a.cmd == "spawn":
        return argv_do_spawn(a)
    if a.cmd == "tell":
        return ["tell", "--", a.name, a.message]
    if a.cmd == "read":
        return ["read", "--lines=%s" % a.lines, "--", a.name]
    if a.cmd == "close":
        return ["close"] + (["--force"] if a.force else []) + ["--", a.name]
    return ["retomar", "--start-timeout=%s" % a.start_timeout, "--prompt-timeout=%s" % a.prompt_timeout, "--", a.name]


def espera_de(a):
    return ESPERA + (a.start_timeout + a.prompt_timeout if a.cmd in ("spawn", "retomar") else 0)


def repassar(maquina, argv, espera=ESPERA):
    destino = frota()[maquina]
    comando = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", destino["ssh"], destino["crew"] + " pela-vps"]
    try:
        feito = subprocess.run(comando, input=json.dumps(dict(argv=argv), ensure_ascii=False), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=espera)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("frota", "%s: %s" % (maquina, e)) from None
    try:
        resposta = json.loads(feito.stdout)
    except ValueError:
        raise Fail("frota", "%s (ssh %s) saiu com %d: %s" % (maquina, destino["ssh"], feito.returncode, (feito.stderr or feito.stdout).strip()[-400:])) from None
    if isinstance(resposta, dict) and resposta.get("ok") is False:
        raise Fail(resposta.get("step", "frota"), "%s: %s" % (maquina, resposta.get("error")))
    return dict(resposta, maquina=maquina) if isinstance(resposta, dict) else resposta


def responder(a):
    entrada = crew.decisions().get(a.id.upper())
    maquina, local = maquina_do_pedido(a.id.upper())
    if not entrada or entrada.get("status") != "open":
        return a.fn(a)
    resposta = repassar(maquina, ["answer", "--", local, a.answer])
    crew.log_decision(dict(id=entrada["id"], status="answered", answered_at=crew.now(), answer=a.answer))
    crew.emit("decision_answered", entrada["worker"], id=entrada["id"], answer=a.answer)
    return dict(resposta, id=entrada["id"], na_maquina=local)


def roteador(a):
    if a.cmd not in REPASSADOS or not chief_aqui():
        return a.fn
    if a.cmd == "answer":
        return responder if maquina_do_pedido(a.id.upper())[0] else a.fn
    maquina = maquina_do_host(a.host) if a.cmd == "spawn" else maquina_do_worker(a.name)
    if not maquina:
        return a.fn
    return lambda a: ligar_o_vigia(a, repassar(maquina, argv_de(a), espera_de(a)))


def ligar_o_vigia(a, resposta):
    if a.cmd == "spawn" and not a.dry_run and not crew.watcher_alive() and os.environ.get("HERDR_PANE_ID"):
        crew.start_watcher(crew.my_pane("watch"))
    return resposta


def abertos_nas_maquinas():
    if not chief_aqui():
        return []
    maquinas = crew.module("crew_maquinas")
    return [nome for m in frota() if m != aqui() for nome in maquinas.ficha_de(m).get("abertos") or []]


def pela_vps(a):
    bruto = sys.stdin.buffer.read().decode("utf-8") if hasattr(sys.stdin, "buffer") else sys.stdin.read()
    pedido = json.loads(bruto or "{}")
    argv = pedido.get("argv") if isinstance(pedido, dict) else None
    if not isinstance(argv, list) or not argv or argv[0] not in REPASSADOS or not all(isinstance(p, str) for p in argv):
        raise Fail("pela-vps", "o pedido precisa de argv com um destes comandos: %s" % ", ".join(REPASSADOS))
    ambiente = dict(os.environ, CREW_CHIEF_EM=os.environ.get("CREW_CHIEF_EM") or "vps", CREW_HERDR_SESSION=os.environ.get("CREW_HERDR_SESSION") or "crew")
    feito = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "crew.py")] + argv, env=ambiente, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(feito.stdout)
    except ValueError:
        return dict(ok=feito.returncode == 0, saida=feito.stdout.strip()[-4000:], erro=feito.stderr.strip()[-2000:])


def receber_pedidos(maquina, pedidos):
    mapa = pedidos_de(maquina)
    conversa = crew.module("crew_conversa")
    for pedido in pedidos if isinstance(pedidos, list) else []:
        if not isinstance(pedido, dict) or not pedido.get("id") or pedido["id"] in mapa or pedido.get("para") not in ("chief", "dono"):
            continue
        pergunta = "[%s] %s" % (maquina, pedido.get("question", ""))
        entrada = conversa.register(pedido.get("worker", "?"), pedido.get("repo", "?"), dict(question=pergunta, recommend=pedido.get("recommend")), pedido["para"])
        mapa[pedido["id"]] = entrada["id"]
        crew.write_text(os.path.join(pasta(maquina), "pedidos.json"), json.dumps(mapa))


def receber_avisos(maquina, eventos):
    conversa, chief = crew.module("crew_conversa"), crew.module("crew_chief")
    for evento in eventos:
        if evento.get("kind") == "told_chief":
            chief.avisar(conversa.chief_pane(), "[crew] %s (%s) avisa o chief: %s" % (evento.get("worker"), maquina, evento.get("message", "")))


def linha_do_board(nome, dados, maquina):
    meta, visto = dados.get("meta") or {}, dados.get("state") or {}
    causa = dados.get("causa")
    estado = "parou, causa: %s" % causa if causa else "trabalhando" if visto.get("state") == "working" else visto.get("state") or "?"
    resposta = (dados.get("relatorio") or "").strip().splitlines()
    ultima = resposta[0][:160] if resposta else "sem relatório"
    return "- **%s** [%s · %s] %s; %s" % (nome, meta.get("repo", "?"), maquina, estado, ultima)


def linhas_do_board():
    linhas = []
    for maquina in frota():
        ficha = crew.module("crew_maquinas").ficha_de(maquina)
        if maquina == aqui() or not ficha or not chief_aqui():
            continue
        silencio = " (MUDA: sem estado novo)" if ficha.get("muda") else ""
        linhas.append("## %s: estado de %s%s" % (maquina.upper(), crew.ago(ficha.get("em")), silencio))
        workers = workers_de(maquina)
        linhas += [linha_do_board(n, d, maquina) for n, d in sorted(workers.items())] or ["- nenhum worker aberto."]
        linhas.append("")
    return linhas


def iniciar_vigia():
    if os.name != "nt":
        return crew.start_watcher("maquina")
    ambiente = []
    for chave in AMBIENTE_DO_VIGIA:
        ambiente += ["--env", "%s=%s" % (chave, os.environ[chave])] if os.environ.get(chave) else []
    aba = crew.herdr("vigia", "tab", "create", "--workspace", crew.crew_workspace(), "--cwd", crew.ROOT, "--label", "vigia-da-maquina", "--no-focus", *ambiente)
    painel = crew.find(aba, ("pane_id",))
    if not painel:
        raise Fail("vigia", "Herdr did not return a pane id for the watcher")
    crew_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "crew.py")
    crew.herdr("vigia", "pane", "run", painel, "%s %s watch --chief maquina" % (crew.posix(sys.executable), crew.posix(crew_py)))
    return painel


def registrar(sub):
    s = sub.add_parser("pela-vps", help="on the PC or the Mac: run a spawn, tell, read, close, retomar or answer the chief on the VPS sends over ssh, as JSON on stdin ({\"argv\": [...]})")
    s.set_defaults(fn=pela_vps)
