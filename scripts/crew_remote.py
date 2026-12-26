import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import time

Fail = None
crew = None

SESSION = os.environ.get("CREW_REMOTE_SESSION", "time")
SESSAO_ANTIGA = "crew"
CREW_HOME = os.environ.get("CREW_REMOTE_HOME", "$HOME/.local/share/crew")
STATE_DIR = os.environ.get("CREW_REMOTE_DIR", "$HOME/crew-state")
BUSCAS = ("sync", "lavish")
GIT_TIMEOUT = os.environ.get("CREW_REMOTE_GIT_TIMEOUT", "120")
PANE_ON_HOST = re.compile(r"@([A-Za-z0-9_.@-]+):(?:([A-Za-z0-9_.-]+)/)?(\S+)")
PANE_VERBS = {"get", "run", "read", "send-text", "send-keys", "close"}
ASK_COMMAND = re.compile(r'python3? "[^"]*crew\.py" ask')
TELL_COMMAND = re.compile(r'python3? "[^"]*crew\.py" tell chief')
FORA_NA_VOLTA = None

ASK_SCRIPT = '''import argparse
import datetime
import json
import os
import sys

parser = argparse.ArgumentParser()
parser.add_argument("question")
parser.add_argument("--recommend")
parser.add_argument("--para", choices=["chief", "dono", "aviso"], default="chief")
parser.add_argument("--login-mudou", metavar="MOTIVO")
args = parser.parse_args()
if args.para != "aviso" and not args.recommend:
    parser.error("--recommend is required")
if args.login_mudou is not None and (args.para != "dono" or not args.login_mudou.strip()):
    parser.error("--login-mudou needs --para dono and the reason: what changed in the login (expired, revoked, replaced)")
state_file = os.environ.get("TIME_STATE_FILE") or os.environ.get("CREW_STATE_FILE")
if not state_file:
    print(json.dumps(dict(ok=False, step="ask", error="CREW_STATE_FILE is not set: run this from the worker's own pane")))
    sys.exit(1)
entry = dict(at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), question=args.question, recommend=args.recommend, para=args.para)
if args.login_mudou:
    entry["login_mudou"] = args.login_mudou
with open(os.path.join(os.path.dirname(state_file), "asks.jsonl"), "a+b") as f:
    if f.seek(0, os.SEEK_END):
        f.seek(-1, os.SEEK_END)
        if f.read(1) != b"\\n":
            f.write(b"\\n")
    f.write((json.dumps(entry, ensure_ascii=False) + "\\n").encode("utf-8"))
print(json.dumps(dict(ok=True, next="keep working on everything that does not depend on this; the answer arrives as a [chief] message")))
'''

PULL_SCRIPT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "crew_sessao.py"), encoding="utf-8").read() + '''
import sys

out = {}
for folder, worktree, started in zip(*[iter(sys.argv[2:])] * 3):
    item = {}
    for key, name in (("state", "state.json"), ("report", "report.md"), ("asks", "asks.jsonl")):
        try:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                item[key] = f.read()
        except OSError:
            item[key] = None
    item["session"] = json.dumps(resumo(sys.argv[1], worktree, started))
    out[folder] = item
print(json.dumps(out))
'''


def ssh_exe():
    git = shutil.which("git") if os.name == "nt" else None
    pasta = os.path.dirname(git) if git else None
    while pasta and pasta != os.path.dirname(pasta):
        candidato = os.path.join(pasta, "usr", "bin", "ssh.exe")
        if os.path.exists(candidato):
            return candidato
        pasta = os.path.dirname(pasta)
    return "ssh"


def ssh_argv(host, *extra):
    custom = os.environ.get("CREW_SSH")
    base = json.loads(custom) if custom and custom.startswith("[") else [custom or ssh_exe()]
    options = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3"]
    return base + options + list(extra) + [host]


def abrir_volta():
    global FORA_NA_VOLTA
    FORA_NA_VOLTA = {}


def fora(host):
    return FORA_NA_VOLTA is not None and host in FORA_NA_VOLTA


def cair(host, erro):
    if FORA_NA_VOLTA is not None:
        FORA_NA_VOLTA.setdefault(host, erro)
    return Fail("ssh", erro)


def prazo_de(step):
    return int(os.environ.get("CREW_REMOTE_SYNC_TIMEOUT") or 30) if step in BUSCAS else 180


def ssh(host, command, step="remote", stdin=None):
    if fora(host):
        raise Fail("ssh", "skipped: %s already failed this round (%s)" % (host, FORA_NA_VOLTA[host]))
    kwargs = dict(input=stdin.encode("utf-8")) if stdin is not None else dict(stdin=subprocess.DEVNULL)
    try:
        out = subprocess.run(ssh_argv(host) + [command], capture_output=True, timeout=prazo_de(step), **kwargs)
    except subprocess.TimeoutExpired as e:
        raise cair(host, "cannot reach %s: no answer in %d s" % (host, e.timeout)) from None
    except OSError as e:
        raise cair(host, "cannot run ssh to %s: %s" % (host, e)) from e
    text = out.stdout.decode("utf-8", "replace")
    error = out.stderr.decode("utf-8", "replace").strip()
    if out.returncode == 255:
        raise cair(host, "cannot reach %s: %s" % (host, error or "ssh exit 255"))
    if out.returncode != 0:
        raise Fail(step, error or text.strip() or "exit %d on %s" % (out.returncode, host))
    return text


def pane_on_host(args):
    args = list(args)
    if len(args) > 2 and args[0] == "pane" and args[1] in PANE_VERBS:
        found = PANE_ON_HOST.fullmatch(str(args[2]))
        if found:
            args[2] = found.group(3)
            return found.group(1), args
    return None, args


def no_host(host, sessao, painel):
    return "@%s:%s/%s" % (host, sessao, painel)


def sessao_de(painel):
    found = PANE_ON_HOST.fullmatch(str(painel))
    return (found and found.group(2)) or SESSAO_ANTIGA


def herdr(host, step, *args, sessao=SESSION):
    command = " ".join(['"%s/bin/herdr"' % CREW_HOME, "--session", shlex.quote(sessao)] + [shlex.quote(str(a)) for a in args])
    text = ssh(host, command, step)
    try:
        return json.loads(text)
    except ValueError:
        return text


def git_argv(meta):
    return ssh_argv(meta["host"], "-n") + ["timeout", GIT_TIMEOUT, "git", "-C", shlex.quote(meta["repo_path"])]


def path_exists(host, path, flag="-e"):
    try:
        ssh(host, "test %s %s" % (flag, shlex.quote(path)))
        return True
    except Fail as e:
        if e.step == "ssh":
            raise
        return False


def put(host, path, text):
    ssh(host, "mkdir -p %s && cat > %s" % (shlex.quote(os.path.dirname(path)), shlex.quote(path)), "upload", stdin=text)


def absolute(path, home):
    for prefix in ("$HOME", "~"):
        if path == prefix or path.startswith(prefix + "/"):
            return home + path[len(prefix):]
    return path


def mirror(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".part"
    with open(temp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(temp, path)


def register_ask(meta, line, number):
    ask = json.loads(line)
    conversa = crew.module("crew_conversa")
    if ask.get("para") == "aviso":
        conversa.notice(meta["name"], ask["question"])
        return
    para, motivo = ask.get("para", "dono"), ask.get("login_mudou")
    try:
        conversa.freio(para, ask["question"], motivo)
    except Fail as e:
        crew.send("prompt", meta["pane"], "[chief] Pedido recusado (%s): %s" % (ask["question"], e.error))
        return
    origem = crew.module("crew_visto").origem(meta["name"], meta.get("started"), number, line)
    conversa.register(meta["name"], meta["repo"], dict(question=ask["question"], recommend=ask.get("recommend"), login_mudou=motivo, origem=origem), para)


def register_asks(meta, text):
    lines = [line for line in (text or "").rpartition("\n")[0].splitlines() if line.strip()]
    seen_path = os.path.join(crew.STATE, meta["name"], "asks.seen")
    seen = int(crew.file_text(seen_path) or 0)
    broken = []
    for number, line in enumerate(lines[seen:], seen + 1):
        try:
            register_ask(meta, line, number)
        except (ValueError, KeyError, TypeError, AttributeError):
            broken.append(line[:80])
        crew.write_text(seen_path, str(number))
    if broken:
        raise Fail("sync", "%s: asks.jsonl on %s has %d line(s) that are not a decision and were skipped: %r" % (meta["name"], meta["host"], len(broken), broken))


def pull(host, group):
    folders = " ".join(shlex.quote(word) for m in group for word in (m["remote_dir"], m["worktree"], m["started"]))
    pulled = json.loads(ssh(host, 'python3 - "%s/pi-agent" %s' % (CREW_HOME, folders), "sync", stdin=PULL_SCRIPT))
    if not isinstance(pulled, dict):
        raise ValueError("not an object")
    return pulled


def mirror_worker(meta, item):
    if item.get("state") is not None:
        mirror(meta["state_file"], item["state"])
    if item.get("report") is not None:
        mirror(meta["report"], item["report"])
    if item.get("session") is not None:
        mirror(os.path.join(crew.STATE, meta["name"], "session.json"), item["session"])
    register_asks(meta, item.get("asks"))


def mirror_host(group, pulled, error):
    if error:
        return [error]
    problems = []
    for meta in group:
        try:
            mirror_worker(meta, pulled.get(meta["remote_dir"], {}))
        except Fail as e:
            problems.append(e.error)
    return problems


def sync(metas):
    by_host = {}
    for meta in metas:
        by_host.setdefault(meta["host"], []).append(meta)
    lidos = crew.module("crew_busca").estados(by_host)
    problems = sorted(problem for host, pulled, error in lidos for problem in mirror_host(by_host[host], pulled, error))
    if problems:
        raise Fail("sync", "; ".join(problems))


def describe(a, job, home):
    repo, task = job["repo"], job["task"]
    remote_dir = absolute(STATE_DIR, home) + "/" + job["name"]
    folder = os.path.join(crew.STATE, job["name"])
    return dict(name=job["name"], repo=a.repo, host=job["host"], session=SESSION, repo_path=absolute(repo["path"], home), task=task,
                type=a.type or crew.load("model_routing.json").get("default"), model=job["model"], thinking=job["level"],
                worktree="%s/worktrees/%s-%s" % (home, a.repo, task),
                branch=repo.get("branch", "{task}").format(task=task, date=datetime.date.today().strftime("%Y%m%d")),
                base="origin/" + repo.get("default_branch", "main"), brief=remote_dir + "/brief.md",
                report=crew.posix(os.path.join(folder, "report.md")), remote_report=remote_dir + "/report.md",
                state_file=crew.posix(os.path.join(folder, "state.json")), remote_state_file=remote_dir + "/state.json",
                remote_dir=remote_dir, started=crew.now(), request=job["request"], done_when=a.done)


def create_worktree(repo, meta):
    host, repo_path, worktree = meta["host"], meta["repo_path"], meta["worktree"]
    if not path_exists(host, repo_path + "/.git"):
        raise Fail("repo", "%s:%s is missing: run scripts/vps-setup.sh, or git clone %s %s on %s" % (host, repo_path, repo["remote"], repo_path, host))
    if path_exists(host, worktree):
        raise Fail("worktree", "%s:%s already exists" % (host, worktree))
    ssh(host, "git -C %s fetch --quiet origin" % shlex.quote(repo_path), "fetch")
    ssh(host, "git -C %s worktree add -b %s %s %s" % (shlex.quote(repo_path), shlex.quote(meta["branch"]), shlex.quote(worktree), shlex.quote(meta["base"])), "worktree")
    meta["base_sha"] = ssh(host, "git -C %s rev-parse HEAD" % shlex.quote(worktree), "worktree").strip()


def upload(meta, home, context_block):
    host, folder = meta["host"], os.path.join(crew.STATE, meta["name"])
    os.makedirs(folder, exist_ok=True)
    brief = crew.BRIEF.format(home=home + "/home-repo", context_block=context_block, **dict(meta, report=meta["remote_report"]))
    brief = ASK_COMMAND.sub('python3 "%s/ask.py"' % meta["remote_dir"], brief)
    brief = TELL_COMMAND.sub('python3 "%s/ask.py" --para aviso' % meta["remote_dir"], brief)
    crew.write_text(os.path.join(folder, "brief.md"), brief)
    put(host, meta["brief"], brief)
    put(host, meta["remote_dir"] + "/ask.py", ASK_SCRIPT)
    extension = absolute(STATE_DIR, home) + "/crew-state.ts"
    put(host, extension, crew.file_text(crew.EXTENSION))
    for name in re.findall(r'from "\./([^"]+)"', crew.file_text(crew.EXTENSION)):
        put(host, os.path.dirname(extension) + "/" + name, crew.file_text(os.path.join(os.path.dirname(crew.EXTENSION), name)))
    return extension


def wait_idle(meta, pane, timeout):
    host, deadline = meta["host"], time.time() + timeout
    while True:
        text = ssh(host, "cat %s 2>/dev/null || true" % shlex.quote(meta["remote_state_file"]))
        if text.strip():
            mirror(meta["state_file"], text)
        if crew.file_state(meta["state_file"]).get("state") == "idle":
            return
        if time.time() > deadline:
            screen = crew.herdr("agent", "pane", "read", pane, "--source", "recent-unwrapped", "--lines", "15")
            tail = " | ".join(line.strip() for line in str(screen).splitlines()[-6:] if line.strip())
            raise Fail("agent", "Pi on %s did not become ready in %ds; the pane shows: %s" % (host, timeout, tail))
        time.sleep(2)


def start_pi(a, meta, home, extension):
    host, crew_home = meta["host"], absolute(CREW_HOME, home)
    pane = crew.find(workspace_tab(host, home, meta, crew_home + "/bin/herdr"), ("pane_id",))
    if not pane:
        raise Fail("pane", "Herdr on %s did not return a pane id" % host)
    pane = no_host(host, meta["session"], pane)
    meta["pane"] = pane
    crew.write_meta(meta)
    launch = 'export PATH="%s/bin:$PATH" && "%s/bin/pi" --session-id %s --approve -e "%s" --model %s:%s'
    crew.herdr("agent", "pane", "run", pane, launch % (crew_home, crew_home, meta["name"], extension, meta["model"], meta["thinking"]))
    wait_idle(meta, pane, a.start_timeout)
    crew.send("prompt", pane, "Leia o arquivo %s e siga-o." % meta["brief"])


def spawn(a, job):
    host, name = job["host"], job["name"]
    home = ssh(host, 'printf %s "$HOME"', "host").strip()
    meta = describe(a, job, home)
    if job.get("frente"):
        meta["frente"] = job["frente"]
    if a.dry_run:
        return dict(ok=True, dry_run=True, **meta)

    aviso = cuidar_da_compactacao(host, home, job)
    create_worktree(job["repo"], meta)
    extension = upload(meta, home, job["context_block"])
    crew.write_meta(meta)
    try:
        start_pi(a, meta, home, extension)
    except Fail as e:
        if getattr(a, "da_fila", False) and not meta.get("pane"):
            raise
        meta["error"] = dict(step=e.step, error=e.error)
        crew.write_meta(meta)
        crew.emit("spawn_failed", name, step=e.step, error=e.error)
        raise Fail(e.step, "%s (worktree %s:%s and state kept; fix and `close %s` before retrying)" % (e.error, host, meta["worktree"], name)) from e
    crew.emit("spawned", name, repo=a.repo, type=meta["type"], model="%s:%s" % (job["model"], job["level"]), host=host)
    if not crew.watcher_alive() and os.environ.get("HERDR_PANE_ID"):
        crew.start_watcher(crew.my_pane("watch"))
    return dict(ok=True, watching=bool(os.environ.get("HERDR_PANE_ID")), **meta, **(dict(compactacao=aviso) if aviso else {}))


def cuidar_da_compactacao(host, home, job):
    compactacao = crew.module("crew_compactacao")
    corrige = job["model"] in compactacao.modelos_do_roteamento(crew.load("model_routing.json"))
    crew_home = absolute(CREW_HOME, home)
    comando = 'python3 - --pi "%s/bin/pi" --cuidar "%s/pi-agent" %s %d' % (crew_home, crew_home, shlex.quote(job["model"]), corrige)
    resposta = ssh(host, comando, "compactacao", stdin=crew.file_text(compactacao.__file__))
    resultado = json.loads(resposta.strip().splitlines()[-1])
    return compactacao.mensagem(resultado, job["model"])


def workspace_tab(host, home, meta, herdr_bin):
    sessao = meta["session"]
    rotulo = crew.workspace_da(sessao)
    listed = herdr(host, "pane", "workspace", "list", sessao=sessao)
    workspace = None
    for ws in (listed.get("result", {}).get("workspaces", []) if isinstance(listed, dict) else []):
        if ws.get("label") == rotulo:
            workspace = ws["workspace_id"]
    if not workspace:
        made = herdr(host, "pane", "workspace", "create", "--label", rotulo, "--cwd", home, "--no-focus", sessao=sessao)
        workspace = crew.find(made, ("workspace_id",))
    if not workspace:
        raise Fail("pane", "Herdr on %s did not return the id of the `%s` workspace" % (host, rotulo))
    return herdr(host, "pane", "tab", "create", "--workspace", workspace, "--cwd", meta["worktree"], "--label", meta["name"], "--no-focus",
                 *crew.os_dois("STATE_FILE", meta["remote_state_file"]), *crew.os_dois("AGENT_NAME", meta["name"]),
                 *crew.os_dois("HERDR_BIN", herdr_bin), sessao=sessao)
