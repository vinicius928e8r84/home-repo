"""crew: start, watch and talk to worker agents from the Home Repo.

Each worker is a Pi agent in its own Herdr tab, working in its own git
worktree, started with written instructions (the brief). Run this from the
chief's pane inside Herdr.

  python scripts/crew.py mesa                       the whole Time: the Mesa as text, each Frente too (`board` still works)
  python scripts/crew.py mesa --frente #26          the Quadro of one Frente
  python scripts/crew.py spawn <repo> <task> --type implement --request "..." --done "..."
  python scripts/crew.py spawn <repo> <task> --host vps ...   (the worker runs on that ssh host: scripts/crew_remote.py)
  python scripts/crew.py fila            (the Tarefas waiting for Folga; spawn queues a Tarefa instead of failing)
  python scripts/crew.py pesado [--prioridade dono] -- <command>   (a heavy run: waits for room by itself, then runs capped in memory)
  python scripts/crew.py avise --nome "what" -- <command>   (the chief never waits: runs in the background and a notice arrives when it ends)
  python scripts/crew.py mesclar PerpetualMiner#1205 <sha>   (the vigia merges it when every check is green, and tells the chief)
  python scripts/crew.py pronto --pr 582   (a worker asks for review: refuses with files left out, an old head or a red CI)
  python scripts/crew.py ask "question" --recommend "..." --para chief|dono   (a worker asks the chief or the owner)
  python scripts/crew.py answer D3 "the owner's answer"   (P3: the chief answers)
  python scripts/crew.py dono add "text" | done L1   (the owner's own list, on top of `mesa`; kept outside the repo)
  python scripts/crew.py status
  python scripts/crew.py events
  python scripts/crew.py tell <name> "message"
  python scripts/crew.py read <name>
  python scripts/crew.py close <name>     (also records the worker's numbers in state/crew/metricas.jsonl)
  python scripts/crew.py metricas [--por tarefa|tipo|categoria|repo|modelo] [--desde AAAA-MM-DD] [--abertos] [--recolher]
  python scripts/crew.py retomar <name>   (reopen a stopped worker in the same conversation and tell it why it stopped)
  python scripts/crew.py drill            (prove the Retomada with real Herdr and Pi, in a disposable Herdr session; run it on the VPS)
  python scripts/crew.py watch          (spawn starts it by itself, hidden)
  python scripts/crew.py guard          (the chief's turn-end hook runs it: no worker left unwatched)

Repos come from repos.json, models from model_routing.json. Every command
prints JSON; a failure prints {"ok": false, "step": ..., "error": ...} and
exits 1.
"""
import argparse
import concurrent.futures
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time

AMBIENTE = ("STATE_DIR", "STATE_FILE", "AGENT_NAME", "HOME", "REPOS", "CHIEF_AQUI", "CHIEF_EM", "CHIEF_CREW", "CHIEF_DIR", "HERDR_SESSION", "HERDR_BIN",
            "SSH", "LAVISH_HOSTS", "FROTA", "AVISO_MS", "REMOTE_SESSION", "REMOTE_HOME", "REMOTE_DIR", "REMOTE_GIT_TIMEOUT", "REMOTE_SYNC_TIMEOUT", "PESADO_MAX", "PESADO_MEM_GIB", "CHIEF_CWD", "DECISOES_TETO", "LAVISH_STATE")


def ler_o_time(ambiente):
    """TIME_X wins over CREW_X and is copied onto it, so the code that still reads CREW_X sees it (home-repo#50)."""
    for nome in AMBIENTE:
        if ambiente.get("TIME_" + nome):
            ambiente["CREW_" + nome] = ambiente["TIME_" + nome]
    return ambiente


def os_dois(nome, valor):
    return ["--env", "CREW_%s=%s" % (nome, valor), "--env", "TIME_%s=%s" % (nome, valor)]


def pasta_do_estado(raiz):
    time_ = os.path.join(raiz, "state", "time")
    return time_ if os.path.isdir(time_) else os.path.join(raiz, "state", "crew")


ler_o_time(os.environ)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ.get("CREW_STATE_DIR") or pasta_do_estado(ROOT)  # the override isolates tests
EVENTS = os.path.join(STATE, "events.jsonl")
CURSOR = os.path.join(STATE, "events.cursor")
HEARTBEAT = os.path.join(STATE, "watch.heartbeat")
DECISIONS = os.path.join(STATE, "decisions.jsonl")
NOTIFIED = os.path.join(STATE, "notify.cursor")
MODELO_VETADO = re.compile(r"(?<!\d)(?<!\d[.-])5[.-]5(?!\d)")
EXTENSION = os.path.join(ROOT, ".pi", "extensions", "crew-state.ts")
UNSTARTED_MINUTES = 4
SNAPSHOT_THREADS = 8  # ssh round trips overlap; sshd accepts 10 unauthenticated connections at once by default


class Fail(Exception):
    def __init__(self, step, error):
        super().__init__(error)
        self.step, self.error = step, error


class Namespace:
    def __getattr__(self, name):
        return globals()[name]


MODULES = {}


def module(name):
    if name not in MODULES:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".py")
        spec = importlib.util.spec_from_file_location(name, path)
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        loaded.Fail, loaded.crew = Fail, Namespace()
        MODULES[name] = loaded
    return MODULES[name]


def remote():
    return module("crew_remote")


def git_argv(meta):
    return remote().git_argv(meta) if meta.get("host") else ["git", "-C", meta["repo_path"]]


def host_fora(meta):
    return bool(meta.get("host")) and remote().fora(meta["host"])


def worktree_present(meta):
    if meta.get("host"):
        return remote().path_exists(meta["host"], meta["worktree"], "-d")
    return os.path.isdir(meta["worktree"])


def sync_remote():
    behind_ssh = [m for m in workers() if m.get("host")]
    if behind_ssh:
        try:
            remote().sync(behind_ssh)
        except (Fail, OSError) as e:
            print("remote sync failed (%s): %s" % (getattr(e, "step", "io"), getattr(e, "error", e)), file=sys.stderr)


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def posix(path):
    return os.path.abspath(path).replace("\\", "/")


def load(name):
    path = os.environ.get("CREW_REPOS") if name == "repos.json" and os.environ.get("CREW_REPOS") else os.path.join(ROOT, name)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return pessoal().completar_remotos(data) if name == "repos.json" else data
    except Exception as e:
        raise Fail("config", "%s: %s" % (name, e))


def pessoal():
    spec = importlib.util.spec_from_file_location("pessoal", os.path.join(ROOT, "scripts", "pessoal.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(step, cmd, cwd=None):
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as e:
        raise Fail(step, "%s: %s" % (cmd[0], e))
    if out.returncode != 0:
        raise Fail(step, (out.stderr or out.stdout).strip() or "exit %d" % out.returncode)
    return out.stdout


def herdr(step, *args):
    """Run a Herdr command. CREW_HERDR_SESSION targets a named session from outside it (tests)."""
    if len(args) > 2 and str(args[2]).startswith("@"):
        host, plain = remote().pane_on_host(args)
        if host:
            return remote().herdr(host, step, *plain, sessao=remote().sessao_de(args[2]))
    session = os.environ.get("CREW_HERDR_SESSION")
    if not session and os.environ.get("HERDR_ENV") != "1":
        raise Fail(step, "not inside a Herdr pane (HERDR_ENV is not 1): open Herdr and run the chief from a pane")
    exe = shutil.which("herdr")
    if not exe:
        raise Fail(step, "`herdr` is not on PATH")
    text = run(step, [exe] + (["--session", session] if session else []) + list(args))
    try:
        return json.loads(text)
    except ValueError:
        return text


def tell_chief(pane, text):
    module("crew_chief").avisar(pane, " ".join(text.split()))


def passthrough():
    out = []
    for nome in ("STATE_DIR", "REPOS"):
        if os.environ.get("CREW_" + nome):
            out += os_dois(nome, os.environ["CREW_" + nome])
    return out


CREW_WORKSPACE = "time"
WORKSPACE_ANTIGO = "crew"


def workspace_da(sessao):
    return WORKSPACE_ANTIGO if sessao == WORKSPACE_ANTIGO else CREW_WORKSPACE


def crew_workspace():
    rotulo = workspace_da(os.environ.get("CREW_HERDR_SESSION") or os.environ.get("HERDR_SESSION"))
    listed = herdr("pane", "workspace", "list")
    for ws in (listed.get("result", {}).get("workspaces", []) if isinstance(listed, dict) else []):
        if ws.get("label") == rotulo:
            return ws["workspace_id"]
    made = herdr("pane", "workspace", "create", "--label", rotulo, "--cwd", ROOT, "--no-focus")
    ws = find(made, ("workspace_id",))
    if not ws:
        raise Fail("pane", "Herdr did not return the id of the `%s` workspace" % rotulo)
    return ws


def my_pane(step):
    pane = os.environ.get("HERDR_PANE_ID")
    if not pane:
        raise Fail(step, "HERDR_PANE_ID is not set: run this from a Herdr pane")
    return pane


def find(obj, keys, allowed=None):
    if isinstance(obj, dict):
        for k in keys:
            v = obj.get(k)
            if isinstance(v, str) and (allowed is None or v in allowed):
                return v
        for v in obj.values():
            r = find(v, keys, allowed)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find(v, keys, allowed)
            if r:
                return r
    return None


def pane_info(pane):
    try:
        reply = herdr("pane", "pane", "get", pane)
    except Fail as e:
        return {} if e.step == "ssh" else None
    info = reply.get("result", {}).get("pane") if isinstance(reply, dict) else None
    return info if isinstance(info, dict) else {}


def pane_alive(pane):
    return pane_info(pane) is not None


def file_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def worker_view(meta):
    state = file_state(meta.get("state_file", "")).get("state", "starting")
    inside = os.environ.get("HERDR_ENV") == "1" or os.environ.get("CREW_HERDR_SESSION") or meta.get("host")
    agent = None
    if state != "gone" and meta.get("pane") and inside:
        info = pane_info(meta["pane"])
        if info is None:
            return "gone", None
        agent = info.get("agent") if isinstance(info.get("agent"), str) else None
    return state, agent


def worker_state(meta):
    return worker_view(meta)[0]


def send(step, pane, text):
    herdr(step, "pane", "send-text", pane, " ".join(text.split()))
    time.sleep(0.5)
    herdr(step, "pane", "send-keys", pane, "enter")


def meta_path(name):
    return os.path.join(STATE, name, "meta.json")


def read_meta(name):
    path = meta_path(name)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise Fail("lookup", "no worker named %r (see `status`)" % name)
    except (OSError, ValueError) as e:
        raise Fail("lookup", "meta.json ilegível em %s: %s" % (path, e))


def write_meta(meta):
    write_text(meta_path(meta["name"]), json.dumps(meta, indent=2, ensure_ascii=False))


UNREADABLE_WARNED = set()


def scan_metas():
    """Every worker folder with a meta.json: the metas that read, and for the rest the folder name, the path and the error."""
    metas, unreadable = [], []
    for name in sorted(os.listdir(STATE)) if os.path.isdir(STATE) else []:
        if os.path.isfile(meta_path(name)):
            try:
                metas.append(read_meta(name))
            except Fail as e:
                if os.path.exists(meta_path(name)):
                    unreadable.append(dict(name=name, caminho=meta_path(name), ilegivel=e.error))
    return metas, unreadable


def workers(include_closed=False):
    """The workers whose meta.json reads; an unreadable one is skipped, with one warning per process on stderr."""
    metas, unreadable = scan_metas()
    for item in unreadable:
        if item["ilegivel"] not in UNREADABLE_WARNED:
            UNREADABLE_WARNED.add(item["ilegivel"])
            print(item["ilegivel"], file=sys.stderr, flush=True)
    return [m for m in metas if include_closed or not m.get("closed")]


def ilegiveis():
    """The worker folders whose meta.json does not read, for the Mesa, `time` and the board to show as needing attention."""
    return scan_metas()[1] + module("crew_registro").fila_ilegivel()


def emit(kind, name, **extra):
    event = dict(at=now(), kind=kind, worker=name, **extra)
    module("crew_registro").acrescentar(EVENTS, [event])
    return event


def route_for(task_type, model):
    escolhido, nivel = rota_pedida(task_type, model)
    if MODELO_VETADO.search(escolhido):
        raise Fail("route", "%s é um modelo 5.5, e o dono proibiu abrir agente nele: use claude-bridge/claude-opus-5-6:medium (ou :low)" % escolhido)
    return escolhido, nivel


def rota_pedida(task_type, model):
    routing = load("model_routing.json")
    if model and module("crew_agy").eh_agy(model):
        return model, "agy"
    if model:
        named = routing.get("on_request", {}).get(model)
        if named:
            return named["model"], named["thinking"]
        if not re.fullmatch(r"[\w.-]+/[\w.-]+:\w+", model):
            raise Fail("route", "--model must be an on_request name %s or provider/id:thinking" % sorted(routing.get("on_request", {})))
        spec, level = model.rsplit(":", 1)
        return spec, level
    task_type = task_type or routing.get("default")
    route = routing.get("routes", {}).get(task_type)
    if not route:
        raise Fail("route", "no route %r in model_routing.json (have %s)" % (task_type, sorted(routing.get("routes", {}))))
    return route["model"], route["thinking"]


def deliver_brief(meta, pane, wait, tries=3, text=None):
    for attempt in range(tries):
        if attempt == 1:
            herdr("prompt", "pane", "send-keys", pane, "enter")
        else:
            send("prompt", pane, text or "Leia o arquivo %s e siga-o." % meta["brief"])
        deadline = time.time() + wait
        while time.time() < deadline:
            seen = file_state(meta["state_file"])
            if seen.get("state") == "working" or seen.get("turns", 0) > 0:
                return attempt + 1
            time.sleep(1)
    raise Fail("prompt", "Pi did not start after %d sends of the brief (%ds each): the pane is open but idle" % (tries, wait))


def worker_name(a):
    repos = load("repos.json")
    repo = repos.get(a.repo)
    if not repo:
        raise Fail("repo", "no repo %r in repos.json (have %s)" % (a.repo, sorted(repos)))
    task = re.sub(r"[^a-z0-9-]+", "-", a.task.lower()).strip("-")
    name = ("%s-%s" % (repo.get("short", a.repo.lower()), task))[:32].rstrip("-")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
        raise Fail("name", "cannot build a Herdr agent name from %r" % name)
    return repo, task, name


def cmd_spawn(a):
    try:
        return abrir_worker(a)
    except BaseException:
        module("crew_uma_revisao").liberar(a, worker_name(a)[2])
        raise


def abrir_pi(meta, model, level, a):
    retomada = module("crew_retomada")
    pane = retomada.abrir_painel(meta, retomada.comando_do_pi(meta["name"], "%s:%s" % (model, level)))
    deadline = time.time() + a.start_timeout
    while file_state(meta["state_file"]).get("state") != "idle":
        if time.time() > deadline:
            screen = herdr("agent", "pane", "read", pane, "--source", "recent-unwrapped", "--lines", "15")
            tail = " | ".join(line.strip() for line in str(screen).splitlines()[-6:] if line.strip())
            raise Fail("agent", "Pi did not become ready in %ds; the pane shows: %s" % (a.start_timeout, tail))
        time.sleep(1)
    deliver_brief(meta, pane, a.prompt_timeout)


def abrir_worker(a):
    repo, task, name = worker_name(a)
    if os.path.exists(meta_path(name)) and not read_meta(name).get("closed"):
        raise Fail("name", "worker %r already exists; `close` it or pick another task name" % name)
    module("crew_frota").recusar_nome(name)
    model, level = route_for(a.type, a.model)
    request = a.request
    if a.request_file:
        with open(a.request_file, encoding="utf-8") as f:
            request = f.read().strip()
    if not request:
        raise Fail("request", "give --request or --request-file")
    if not a.done:
        raise Fail("done", "give --done: the checkable condition that tells the worker the task is finished")
    module("crew_voz").recusar_sem_a_voz(name, a.type, request, a.context)
    tipo = a.type or load("model_routing.json").get("default")
    parada = module("crew_triagem_pedido").conferir(a, name, tipo)
    if parada:
        return parada
    pedido = request
    request = module("crew_triagem_pedido").nota_no_pedido(a, module("crew_etapas").conferir(a, name, request))
    module("crew_uma_revisao").conferir(a, name, pedido)
    context_block = ""
    if a.context:
        context_block = "\n## Contexto\n\nLeia antes de começar:\n\n" + "\n".join("- " + item for item in a.context) + "\n"

    host, espera = module("crew_fila").escolher(a, repo, a.type or load("model_routing.json").get("default"))
    if espera:
        return module("crew_fila").entrar(a, name, request, espera)
    frente = getattr(a, "frente", None)
    host = module("crew_frota").local_se_aqui(host)
    if host and host != "local":
        job = dict(repo=repo, name=name, task=task, model=model, level=level, request=request,
                   context_block=context_block, host=host, frente=frente)
        return remote().spawn(a, job)

    path = os.path.expanduser(repo["path"])
    if not os.path.isdir(os.path.join(path, ".git")):
        raise Fail("repo", "%s is missing: git clone %s %s" % (path, repo["remote"], posix(path)))
    worktree = os.path.join(os.path.expanduser("~"), "worktrees", "%s-%s" % (a.repo, task))
    if os.path.exists(worktree):
        raise Fail("worktree", "%s already exists" % posix(worktree))
    branch = repo.get("branch", "{task}").format(task=task, date=datetime.date.today().strftime("%Y%m%d"))
    base = "origin/" + repo.get("default_branch", "main")
    folder = os.path.join(STATE, name)
    meta = dict(name=name, repo=a.repo, repo_path=posix(path), task=task, type=a.type or load("model_routing.json").get("default"),
                model=model, thinking=level, worktree=posix(worktree), branch=branch, base=base,
                brief=posix(os.path.join(folder, "brief.md")), report=posix(os.path.join(folder, "report.md")),
                state_file=posix(os.path.join(folder, "state.json")), started=now(),
                request=request, done_when=a.done)
    if frente:
        meta["frente"] = frente
    if a.dry_run:
        return dict(ok=True, dry_run=True, **meta)

    agy = module("crew_agy").eh_agy(model)
    aviso = None if agy else module("crew_compactacao").cuidar_do_spawn(model, load("model_routing.json"))
    if not module("crew_empurrar").destino():
        herdr("herdr", "pane", "get", my_pane("herdr"))
    run("fetch", ["git", "-C", path, "fetch", "--quiet", "origin"])
    meta["base_sha"] = module("crew_worktree").criar(path, branch, worktree, base)
    os.makedirs(folder, exist_ok=True)
    with open(meta["brief"], "w", encoding="utf-8") as f:
        f.write(BRIEF.format(home=posix(ROOT), context_block=context_block, **meta))
    write_meta(meta)
    try:
        if agy:
            module("crew_agy").subir(meta, context_block, a.start_timeout)
        else:
            abrir_pi(meta, model, level, a)
    except Fail as e:
        if getattr(a, "da_fila", False) and not meta.get("pane"):
            raise
        meta["error"] = dict(step=e.step, error=e.error)
        write_meta(meta)
        emit("spawn_failed", name, step=e.step, error=e.error)
        raise Fail(e.step, "%s (worktree %s and state kept; fix and `close %s` before retrying)" % (e.error, meta["worktree"], name))
    emit("spawned", name, repo=a.repo, type=meta["type"], model="%s:%s" % (model, level))
    if not watcher_alive():
        module("crew_frota").iniciar_vigia() if module("crew_empurrar").destino() else start_watcher(my_pane("watch"))
    return dict(ok=True, watching=True, **meta, **(dict(compactacao=aviso) if aviso else {}))


def minutes_since(stamp):
    try:
        then = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return 0
    return (datetime.datetime.now(then.tzinfo) - then).total_seconds() / 60


OWN_COMMIT = ("commit", "cherry-pick", "revert", "am")


def has_own_commit(meta):
    out = subprocess.run(git_argv(meta) + ["log", "-g", "--format=%gs", "refs/heads/" + meta["branch"]], capture_output=True, text=True, encoding="utf-8", errors="replace")
    entries = out.stdout.splitlines() if out.returncode == 0 else []
    return not entries or any(e.startswith(OWN_COMMIT) for e in entries)


def progress_mark(meta):
    return module("crew_alarmes").marca(meta)


def snapshot(meta, fetch, stall_minutes=0, unstarted_minutes=UNSTARTED_MINUTES):
    state, agent = worker_view(meta)
    seen = file_state(meta.get("state_file", ""))
    snap = dict(state=state, turns=seen.get("turns", 0), report=os.path.exists(meta["report"]), merged=False, stalled=False,
                agent=agent, not_pi=bool(agent and agent != "pi" and not module("crew_agy").eh_agy(meta["model"])))
    snap["cause"] = None if state == "gone" or meta.get("host") else module("crew_causa").da_parada(seen)
    before = file_state(os.path.join(STATE, meta["name"], "watch.json"))
    snap["had_turn"] = bool(snap["turns"] or before.get("turns") or before.get("had_turn"))
    snap["unstarted"] = module("crew_alarmes").nunca_comecou(meta, dict(seen, state=state), before, unstarted_minutes)
    if host_fora(meta):
        snap.update({k: before[k] for k in ("merged", "stalled", "progress") if k in before})
        return snap
    if fetch:
        subprocess.run(git_argv(meta) + ["fetch", "--quiet", "origin"], capture_output=True)
    head = subprocess.run(git_argv(meta) + ["rev-parse", meta["branch"]], capture_output=True, text=True).stdout.strip()
    if head and head != meta.get("base_sha") and has_own_commit(meta):
        merged = subprocess.run(git_argv(meta) + ["merge-base", "--is-ancestor", head, meta["base"]], capture_output=True)
        snap["merged"] = merged.returncode == 0
    if state in ("working", "idle") and stall_minutes and seen.get("at"):
        snap.update(module("crew_alarmes").avaliar(meta, seen, stall_minutes, snap))
    return snap


BASELINE = dict(state="starting", turns=0, report=False, merged=False, stalled=False, unstarted=False, agent=None, not_pi=False, cause=None)


WARNED = set()


def jsonl_entries(path, lines):
    """The readable entries of lines of a state .jsonl and how many were not: a line cut short (a full disk, two appends at once
    on Windows) is skipped and warned about on stderr once per command, so the good lines around it still count."""
    out, bad = [], 0
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            bad += bool(line.strip())
    if bad and path not in WARNED:
        WARNED.add(path)
        print("crew: skipped %d unreadable line(s) of %s" % (bad, path), file=sys.stderr)
    return out, bad


def jsonl_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.readlines()
    except FileNotFoundError:
        return []


def decisions():
    out = {}
    for entry in jsonl_entries(DECISIONS, jsonl_lines(DECISIONS))[0]:
        out.setdefault(entry["id"], {}).update(entry)
    return out


def log_decision(entry):
    module("crew_registro").acrescentar(DECISIONS, [entry])


def cmd_answer(a):
    return module("crew_conversa").answer(a)


def ago(stamp):
    try:
        then = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return "?"
    minutes = int((datetime.datetime.now(then.tzinfo) - then).total_seconds() // 60)
    if minutes < 60:
        return "há %d min" % minutes
    if minutes < 48 * 60:
        return "há %dh%02d" % (minutes // 60, minutes % 60)
    return "há %d dias" % (minutes // 1440)


def first_line(text):
    return " ".join((text or "").split())[:160]


def result_of(meta):
    try:
        with open(meta["report"], encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    found = re.search(r"\*\*Resultado\*\*\s*:?\s*(.+)", text) or re.search(r"Resultado\s*:\s*(.+)", text)
    return first_line(found.group(1) if found else text)


def cmd_mesa(a):
    saida = module("crew_quadro").mesa(a)
    if isinstance(saida, str):
        print(saida)
        return None
    return saida


def ensure_watcher(puxar=True):
    if puxar:
        sync_remote()
    if not watcher_alive() and os.environ.get("HERDR_PANE_ID") and module("crew_coracao").ha_trabalho():
        try:
            start_watcher(my_pane("watch"))
        except Fail:
            pass


def cmd_status(a):
    ensure_watcher()
    rows = []
    for meta in workers(a.all):
        snap = dict(state="closed") if meta.get("closed") else snapshot(meta, False)
        rows.append(dict(name=meta["name"], repo=meta["repo"], host=meta.get("host"), type=meta["type"], model=meta["model"], state=snap["state"],
                         report=meta["report"] if snap.get("report") else None, merged=snap.get("merged", False),
                         branch=meta["branch"], worktree=meta["worktree"], error=meta.get("error")))
    return dict(ok=True, workers=rows)


def cmd_time(a):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import crew_painel
    print(crew_painel.painel(workers(True) + ilegiveis(), decisions(), STATE, a.fechados))


def show(result):
    """A command that answers with text (a table) has it printed as is; the others answer JSON."""
    if isinstance(result, str):
        print(result)
        return None
    return result


def cmd_events(a):
    ensure_watcher()
    lines = jsonl_lines(EVENTS)
    if lines and not lines[-1].endswith("\n"):
        lines.pop()  # still being written: the cursor waits for its newline instead of skipping it for good
    start = 0
    if not a.all and os.path.exists(CURSOR):
        with open(CURSOR) as f:
            start = int(f.read().strip() or 0)
    events, bad = jsonl_entries(EVENTS, lines[start:])
    os.makedirs(STATE, exist_ok=True)
    write_text(CURSOR, str(len(lines)))
    return dict(ok=True, events=events, ilegiveis=bad)


def cmd_tell(a):
    if a.name == "chief":
        return module("crew_conversa").tell(a)
    meta = read_meta(a.name)
    aviso = module("crew_uma_revisao").conferir_recado(a, meta)
    try:
        send("prompt", meta["pane"], "[chief] " + a.message)
    except BaseException:
        module("crew_uma_revisao").liberar(a, meta["name"])
        raise
    campos = dict(liberada=getattr(a, "outra_revisao_do_dono", None), revisa=getattr(a, "revisa", None))
    emit("told", meta["name"], message=a.message, **{campo: valor for campo, valor in campos.items() if valor})
    return dict(ok=True, worker=meta["name"], state=worker_state(meta), **aviso)


def cmd_read(a):
    meta = read_meta(a.name)
    text = herdr("read", "pane", "read", meta["pane"], "--source", "recent-unwrapped", "--lines", str(a.lines))
    return dict(ok=True, worker=meta["name"], state=worker_state(meta), output=text)


def drop_folder(meta, notes):
    path, root = os.path.abspath(meta["worktree"]), os.path.abspath(os.path.join(os.path.expanduser("~"), "worktrees"))
    try:
        inside = path != root and os.path.commonpath([path, root]) == root
    except ValueError:
        inside = False
    if not inside:
        notes.append("pasta %s fica onde está: fora de %s" % (posix(path), posix(root)))
        return

    def writable(func, target, _exc):
        os.chmod(target, 0o700)
        func(target)

    try:
        shutil.rmtree(path, onerror=writable)
    except OSError:
        pass
    subprocess.run(["git", "-C", meta["repo_path"], "worktree", "prune"], capture_output=True)
    if os.path.exists(path):
        notes.append("pasta %s presa (algo a mantém aberta): apague à mão" % posix(path))


def cmd_close(a):
    meta = read_meta(a.name)
    module("crew_destino").recusar_fechar(meta, getattr(a, "herdeira", None))
    snap = snapshot(meta, True)
    if not snap["merged"] and not a.force:
        raise Fail("close", "branch %s is not merged into %s; merge it first or pass --force to drop the worktree anyway" % (meta["branch"], meta["base"]))
    meta, notes = module("crew_troca").derrubar(a.name, a.force)
    if snap["merged"]:
        module("crew_conversa").fechar_perguntas(meta["name"])
    notes += module("crew_metricas").no_close(meta, snap["merged"])
    emit("closed", meta["name"], merged=snap["merged"])
    return dict(ok=True, worker=meta["name"], merged=snap["merged"], branch_kept=meta["branch"], notes=notes)


def take_down(meta, force):
    notes = []
    if meta.get("pane"):
        try:
            herdr("pane", "pane", "close", meta["pane"])
        except Fail as e:
            notes.append("pane: " + e.error)
    if worktree_present(meta):
        cmd = git_argv(meta) + ["worktree", "remove", meta["worktree"]] + (["--force"] if force else [])
        try:
            run("worktree", cmd)
        except Fail as e:
            if not force and not meta.get("host") and not os.path.exists(os.path.join(meta["worktree"], ".git")):
                aviso = "pasta %s já não é um worktree: fica onde está e o worker conta como fechado" % posix(meta["worktree"])
                print(json.dumps(dict(ok=True, step="close", worker=meta["name"], aviso=aviso), ensure_ascii=False), file=sys.stderr, flush=True)
                return notes + [aviso]
            if not force or meta.get("host"):
                raise
            notes.append("worktree: " + e.error)
            drop_folder(meta, notes)
    return notes


def file_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


BRIEF = file_text(os.path.join(ROOT, "scripts", "crew-brief.md")) + "\n"


def write_text(path, text):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def read_events():
    out = []
    if os.path.exists(EVENTS):
        with open(EVENTS, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    out.append(None)
    return out


def notice_cursor(total):
    raw = file_text(NOTIFIED)
    if not raw.isdigit() or int(raw) > total:
        write_text(NOTIFIED, str(total))
        return total
    return int(raw)


def watcher_alive():
    return os.path.exists(HEARTBEAT) and time.time() - os.path.getmtime(HEARTBEAT) < 90


def watcher_holds_lock():
    """True when a live watcher holds watch.lock (the lock dies with its process, so it never outlives the watcher)."""
    os.makedirs(STATE, exist_ok=True)
    with open(os.path.join(STATE, "watch.lock"), "a+b") as lock:
        return not module("crew_fila").tentar_travar(lock)


def fetch_once_per_repo(open_workers):
    seen = {}
    for meta in open_workers:
        if not host_fora(meta):
            seen.setdefault(tuple(git_argv(meta)), meta)
    with concurrent.futures.ThreadPoolExecutor(SNAPSHOT_THREADS) as pool:
        list(pool.map(lambda meta: subprocess.run(git_argv(meta) + ["fetch", "--quiet", "origin"], capture_output=True), seen.values()))


def snapshots(open_workers, fetch, stall, unstarted):
    """The snapshots in the workers' order, taken in parallel: each worker on the VPS costs several ssh round trips, which queued up to minutes."""
    if fetch:
        fetch_once_per_repo(open_workers)
    for name in ("crew_causa", "crew_alarmes", "crew_remote"):
        module(name)
    with concurrent.futures.ThreadPoolExecutor(SNAPSHOT_THREADS) as pool:
        yield from pool.map(lambda meta: snapshot(meta, False, stall, unstarted), open_workers)


def start_watcher(chief, every=20, stall=20):
    """Start the watch loop as a hidden background process; it inherits this pane's Herdr environment."""
    os.makedirs(STATE, exist_ok=True)
    log = open(os.path.join(STATE, "watch.log"), "a", encoding="utf-8")
    cmd = [sys.executable, os.path.abspath(__file__), "watch", "--chief", chief, "--every", str(every), "--stall", str(stall)]
    extra = dict(creationflags=0x08000000 | 0x00000200) if os.name == "nt" else dict(start_new_session=True)
    try:
        proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **extra)
    except OSError as e:
        raise Fail("watch", "could not start the watcher: %s" % e)
    return proc.pid


def cmd_watch(a):
    if getattr(a, "servico", False):
        return module("crew_servico").servir(a)
    if not a.chief:
        chief = my_pane("watch")
        if watcher_alive():
            return dict(ok=True, already_running=True, chief=chief)
        return dict(ok=True, watcher_pid=start_watcher(chief, a.every, a.stall), chief=chief, log=posix(os.path.join(STATE, "watch.log")))
    os.makedirs(STATE, exist_ok=True)
    with open(os.path.join(STATE, "watch.lock"), "a+b") as trava_do_vigia:
        if not module("crew_fila").tentar_travar(trava_do_vigia):
            return dict(ok=True, already_running=True, chief=a.chief)
        with module("crew_coracao").Coracao(a.chief) as coracao:
            fim = watch_loop(a, coracao.bater, coracao.calar)
    if fim.get("reload"):
        maquina = module("crew_empurrar").destino()
        fim["watcher"] = module("crew_frota").iniciar_vigia() if maquina else start_watcher(fim["chief"], a.every, a.stall)
    return fim


def watch_loop(a, beat, calar):
    chief, maquina = a.chief, bool(module("crew_empurrar").destino())
    if not maquina:
        herdr("herdr", "pane", "get", chief)
    loops, quiet_since, codigo = 0, time.time(), module("crew_recarga").carimbos()
    notice_cursor(len(read_events()))
    print(json.dumps(dict(ok=True, watching=True, chief=chief, every=a.every, stall_minutes=a.stall)), flush=True)
    while True:
        beat(chief)
        chief = chief if maquina else module("crew_chief").seguir(chief)
        if not chief:
            print(json.dumps(dict(ok=True, stopped="the chief's pane is gone")), flush=True)
            calar()
            return dict(ok=True, stopped="chief gone")
        remote().abrir_volta()
        sync_remote()
        beat(chief)
        open_workers = workers()
        if open_workers or module("crew_avise").fichas() or module("crew_fila").pendentes() or module("crew_mesclar").pedidos() or module("crew_frota").abertos_nas_maquinas():
            quiet_since = time.time()
        elif time.time() - quiet_since > 600:
            calar()
            return dict(ok=True, stopped="no open workers for 10 minutes")
        for meta, snap in zip(open_workers, snapshots(open_workers, loops % 15 == 0, a.stall, a.unstarted)):
            beat(chief)
            name = meta["name"]
            seen_file = os.path.join(STATE, name, "watch.json")
            old = module("crew_visto").do_worker(name, seen_file)
            new = []
            if snap["turns"] > old["turns"]:
                new.append(emit("turn_ended", name, turns=snap["turns"]))
            if module("crew_troca").em_troca(name):
                snap = dict(snap, state=old["state"], cause=old["cause"])
            if snap["state"] == "gone" and old["state"] != "gone":
                new.append(emit("gone", name))
            if snap["report"] and not old["report"]:
                new.append(emit("report_written", name, report=meta["report"]))
            if snap["merged"] and not old["merged"]:
                new.append(emit("merged", name, branch=meta["branch"]))
            if snap["stalled"] and not old["stalled"]:
                new.append(emit("stalled", name, **module("crew_alarmes").dados_do_aviso(name, snap, a.stall)))
            if snap["not_pi"] and not old["not_pi"]:
                new.append(emit("not_pi", name, agent=snap["agent"]))
            if snap["cause"] and snap["cause"] != old["cause"]:
                new.append(emit("stopped", name, cause=snap["cause"]))
            if snap["unstarted"] and not old["unstarted"]:
                new.append(emit("never_started", name, minutes=a.unstarted))
            module("crew_visto").marcar(seen_file, snap)
            for event in new:
                print(json.dumps(event, ensure_ascii=False), flush=True)
        beat(chief)
        module("crew_autopull").rodada()
        module("crew_vigia").rodada(chief, getattr(a, "resumo", 30))
        loops += 1
        if a.rounds and loops >= a.rounds:
            return dict(ok=True, rounds=loops)
        if module("crew_recarga").carimbos() != codigo:
            return dict(ok=True, reload="the code changed", chief=chief, rounds=loops)
        time.sleep(a.every)


def cmd_guard(a):
    return module("crew_coracao").guardar(a.wait)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("entregar-avisos").set_defaults(fn=lambda _: print(module("crew_vigia").entregar(sys.stdin)))
    s = sub.add_parser("spawn", help="start a worker: worktree, brief, pane, agent")
    s.add_argument("repo", help="a key of repos.json")
    s.add_argument("task", help="short task name, used in the worker, worktree and branch names")
    s.add_argument("--type", help="a route of model_routing.json (default: its `default`)")
    s.add_argument("--triagem", help="obrigatória em implement, fix e prototype: \"<rota>: <por quê>\", rota em fazer|trava|nota|prototipo|grill|wayfinder; \"nao: <por quê>\" só registra o motivo e não abre worker")
    s.add_argument("--etapa", choices=["fix"], help="marca o spawn como o conserto de uma PR já revisada (exige --pr); o conserto dá push na PR original")
    s.add_argument("--pr", help="a PR (N ou URL) que um fix ou um merge trata")
    s.add_argument("--revisa", action="append", metavar="REPO#N", help="a PR que este worker revisa; repita para cada uma. Obrigatório em review: as PRs citadas no texto não contam")
    s.add_argument("--outra-revisao-do-dono", help="só o dono libera uma segunda revisão independente da mesma PR: as palavras dele, entre aspas; o chief nunca usa por conta própria")
    s.add_argument("--model", help="override: an on_request name (e.g. fable) or provider/id:thinking")
    s.add_argument("--request", help="what the worker must do, in the owner's own words")
    s.add_argument("--request-file", help="file holding the request")
    s.add_argument("--done", help="the checkable condition that makes the task finished (required)")
    s.add_argument("--context", action="append", help="a file, issue or commit the worker must read first; repeatable")
    s.add_argument("--frente", help="the Frente this Tarefa belongs to, as its issue (e.g. #66 or repo#66); without it the Tarefa is avulsa")
    s.add_argument("--host", help="ssh host to run the worker on, which pins the Tarefa to it (default: the repo's `host` in repos.json, else the VPS if it has Folga and the repo, else this machine; `local` pins this machine)")
    s.add_argument("--start-timeout", type=int, default=90, help="seconds to wait for Pi to be ready")
    s.add_argument("--prompt-timeout", type=int, default=20, help="seconds to wait, after each send, for Pi to start on the brief")
    s.add_argument("--dry-run", action="store_true", help="print the plan; create nothing")
    s.set_defaults(fn=cmd_spawn)
    module("crew_quadro").registrar(sub)
    module("crew_etapas").registrar(sub)
    module("crew_retomada").registrar(sub)
    module("crew_drill").registrar(sub)
    module("crew_fila").registrar(sub)
    module("crew_rascunhos").registrar(sub)
    module("crew_pesado").registrar(sub)
    module("crew_avise").registrar(sub)
    module("crew_mesclar").registrar(sub)
    module("crew_pronto").registrar(sub)
    module("crew_maquinas").registrar(sub)
    module("crew_frota").registrar(sub)
    module("crew_doctor").registrar(sub)
    module("crew_metricas").registrar(sub)
    module("crew_log").registrar(sub)
    module("crew_migrar").registrar(sub)
    s = sub.add_parser("ask", help="a worker asks the chief (default) or records a decision for the owner (--para dono), and keeps working")
    s.add_argument("question")
    s.add_argument("--recommend", required=True, help="what the worker would do, and why")
    s.add_argument("--para", choices=("chief", "dono"), help="who answers: chief (default) or dono; the chief's own asks are dono")
    s.add_argument("--login-mudou", metavar="MOTIVO", help="with --para dono: the login the Time already has changed (expired, revoked, replaced), so the ask is not blocked by the \"já existe\" brake; the reason is recorded in the decision")
    s.add_argument("--worker", help="default: this pane's worker")
    s.add_argument("--repo", help="for a decision the chief itself needs, with no worker: the repo (or `geral`) it is about")
    module("crew_decisoes").argumentos(s)
    s.set_defaults(fn=lambda a: module("crew_conversa").ask(a))
    s = sub.add_parser("answer", help="record the owner's answer to a decision and deliver it to the worker")
    s.add_argument("id")
    s.add_argument("answer")
    s.set_defaults(fn=cmd_answer)
    s = sub.add_parser("decisoes", help="what the owner's decision page shows now, what waits for tomorrow and what left the list, with the reason")
    s.add_argument("id", nargs="?", help="one decision, whole")
    s.add_argument("--servir", action="store_true", help="serve the page on 127.0.0.1 and deliver each answer to its agent and to the chief")
    s.add_argument("--porta", type=int, default=4390)
    s.add_argument("--origem", action="append", help="the address the page opens at (https://machine:port); any other is refused")
    s.add_argument("--conversa", metavar="PY", help="the module that serves the chat with the chief and checks that a send comes from the owner")
    module("crew_decisoes").argumentos_do_comando(s)
    s.set_defaults(fn=lambda a: module("crew_decisoes").comando(a))
    s = sub.add_parser("dono", help="the list of what only the owner can do, shown first on `mesa`: `dono add \"text\"` adds an item, `dono done <id>` marks it done")
    s.add_argument("acao", choices=("add", "done"))
    s.add_argument("valor", help="the text of the item (add) or its id (done)")
    s.set_defaults(fn=lambda a: module("crew_dono").comando(a))
    s = sub.add_parser("recursos", help="read memory, disk and processor of the PC, the VPS and the Mac, apply the Folga rule and write one file per machine (state/crew/_recursos-<machine>.json), with who holds the e2e and Mac locks")
    s.set_defaults(fn=lambda a: module("crew_recursos").comando(a))
    s = sub.add_parser("status", help="every open worker, with live state, report and merge")
    s.add_argument("--all", action="store_true", help="include closed workers")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("time", help="the team in one look: a line per worker, those needing attention first")
    s.add_argument("--fechados", action="store_true", help="also the workers closed more than 12 hours ago")
    s.set_defaults(fn=cmd_time)
    s = sub.add_parser("events", help="what changed since the last call")
    s.add_argument("--all", action="store_true", help="the whole log")
    s.set_defaults(fn=cmd_events)
    s = sub.add_parser("tell", help="send a message to a worker as a prompt, mid-run included; `tell chief` goes to the chief's inbox")
    s.add_argument("name")
    s.add_argument("message")
    s.add_argument("--revisa", action="append", metavar="REPO#N", help="soma esta PR à revisão do worker; repita para cada uma. Sem isto, um texto que parece pedido de revisão só gera um aviso")
    s.add_argument("--outra-revisao-do-dono", help="com --revisa: libera uma nova rodada de um revisor que já entregou o relatório: as palavras do dono, entre aspas")
    s.set_defaults(fn=cmd_tell)
    s = sub.add_parser("read", help="a worker's recent terminal output")
    s.add_argument("name")
    s.add_argument("--lines", type=int, default=80)
    s.set_defaults(fn=cmd_read)
    module("crew_destino").argumentos(sub, cmd_close)
    s = sub.add_parser("watch", help="the hidden background watcher: logs what happens and wakes the chief only for errors, stalls, requests, PRs ready for review or merge and merged branches; the rest goes to state/crew/resumo.md. spawn starts it")
    s.add_argument("--chief", help="pane to notify; given, the watch loop runs in this process")
    s.add_argument("--servico", action="store_true", help="what the systemd service runs: no Herdr pane needed, waits for its turn and reopens the chief")
    s.add_argument("--every", type=int, default=20, help="seconds between checks")
    s.add_argument("--stall", type=int, default=20, help="minutes without progress (same screen, same commits) before a working worker counts as stalled")
    s.add_argument("--resumo", type=int, default=30, help="minutes between lines of state/crew/resumo.md (what did not wake the chief)")
    s.add_argument("--unstarted", type=int, default=UNSTARTED_MINUTES, help="minutes a worker may sit at 0 turns before it counts as never started")
    s.add_argument("--rounds", type=int, default=0, help=argparse.SUPPRESS)
    s.set_defaults(fn=cmd_watch)
    s = sub.add_parser("guard", help="restart the watcher when a worker is open and it is dead; the chief's turn-end hook runs this")
    s.add_argument("--wait", type=int, default=15, help="seconds to wait for the restarted watcher's first heartbeat")
    s.set_defaults(fn=cmd_guard)
    a = p.parse_args()
    try:
        result = module("crew_frota").roteador(a)(a)
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except Fail as e:
        print(json.dumps(dict(ok=False, step=e.step, error=e.error), indent=2, ensure_ascii=False))
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
