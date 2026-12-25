import glob
import json
import os
import sys
import time

CASA = os.path.expanduser("~")
PRESSAO_COM_FOLGA, MEMORIA_COM_FOLGA, PESADAS_JUNTAS = 35, 20e9, 8
TIQUE = os.sysconf("SC_CLK_TCK")


def processos():
    todos = {}
    for ficha in glob.glob("/proc/[0-9]*/stat"):
        try:
            with open(ficha, encoding="utf-8", errors="replace") as f:
                antes, depois = f.read().rsplit(")", 1)
        except OSError:
            continue
        campos = depois.split()
        todos[int(antes.split(" ", 1)[0])] = dict(pai=int(campos[1]), grupo=int(campos[2]), nome=antes.split("(", 1)[1], cpu=sum(int(n) for n in campos[11:15]) / TIQUE)
    return todos


def arvore(todos, raiz):
    achados, novos = [], [raiz]
    while novos:
        achados += novos
        novos = [p for p, dado in todos.items() if dado["pai"] in novos]
    return achados


def linha_de_comando(pid):
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as f:
            return f.read().replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return ""


def dono_do(pid):
    try:
        with open("/proc/%d/environ" % pid, "rb") as f:
            return next((v[16:].decode(errors="replace") for v in f.read().split(b"\0") if v.startswith(b"CREW_AGENT_NAME=")), "")
    except OSError:
        return ""


def pesadas():
    vivas = {}
    for ficha in glob.glob(CASA + "/home-repo/state/crew/_pesado/*.json"):
        try:
            with open(ficha, encoding="utf-8") as f:
                dado = json.load(f)
        except (OSError, ValueError):
            continue
        if os.path.exists("/proc/%s" % dado.get("pid")):
            vivas[ficha] = dado
    return vivas


def com_folga():
    with open("/proc/pressure/cpu", encoding="utf-8") as f:
        pressao = float(f.read().split("avg60=")[1].split()[0])
    with open("/sys/fs/cgroup/memory.stat", encoding="utf-8") as f:
        memoria = int(f.read().split("anon ", 1)[1].split()[0])
    return pressao < PRESSAO_COM_FOLGA and memoria < MEMORIA_COM_FOLGA


def dar_folga():
    todas = pesadas()
    rodando = sorted((dado["em"], ficha) for ficha, dado in todas.items() if dado["estado"] == "roda" and dado.get("filho"))
    andando = sum(dado["estado"] != "espera" for dado in todas.values())
    if len(rodando) < 4 or andando >= PESADAS_JUNTAS or andando == len(todas) or not com_folga():
        return 0
    ficha = rodando[0][1]
    with open(ficha + ".folga", "w", encoding="utf-8") as f:
        json.dump(dict(todas[ficha], estado="roda além do limite"), f)
    os.replace(ficha + ".folga", ficha)
    return 1


def sessao(worktree):
    pasta = os.path.join(CASA, ".local/share/crew/pi-agent/sessions", "-" + worktree.replace("/", "-") + "--")
    return max([os.path.getmtime(a) for a in glob.glob(pasta + "/*.jsonl")] or [0])


def olhar(worker, worktree, todos):
    pasta = os.path.join(CASA, "crew-state", worker)
    try:
        with open(pasta + "/state.json", encoding="utf-8") as f:
            estado = json.load(f)
    except (OSError, ValueError):
        return dict(estado="sem estado")
    pid = estado.get("pid")
    texto = ""
    if os.path.exists(pasta + "/report.md"):
        with open(pasta + "/report.md", encoding="utf-8", errors="replace") as f:
            texto = f.read()
    if pid not in todos:
        return dict(estado="caiu", relatorio=texto)
    familia = set(arvore(todos, pid)) | {p for p, dado in todos.items() if dado["dono"] == worker}
    return dict(estado=estado.get("state"), relatorio=texto if estado.get("state") == "idle" else "", cpu=round(sum(todos[p]["cpu"] for p in familia), 2),
                sessao=sessao(worktree), na_fila=any(dado["worker"] == worker for dado in pesadas().values()) or any("crew.py pesado" in linha_de_comando(p) for p in familia),
                comandos=[p for p in familia if todos[p]["pai"] == pid and todos[p]["nome"] in ("bash", "sh") and todos[p]["grupo"] == p])


def main():
    todos = processos()
    for pid, dado in todos.items():
        dado["dono"] = dono_do(pid)
    print(json.dumps(dict(agora=time.time(), folga=dar_folga(), workers={w: olhar(w, t, todos) for w, t in json.loads(sys.argv[1]).items()})))


if __name__ == "__main__":
    main()
