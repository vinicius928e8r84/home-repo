import os
import subprocess
import time

Fail = None
crew = None

INTERVALO = 120
EVENTO = "autopull_falhou"
BASE = "origin/main"


def git(raiz, *args):
    try:
        feito = subprocess.run(["git", "-C", raiz] + list(args), capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return feito.returncode, (feito.stdout + feito.stderr).rstrip()


def arquivo():
    return os.path.join(crew.STATE, "autopull.json")


def rodada(raiz=None, agora=None):
    if raiz is None and os.environ.get("CREW_STATE_DIR"):
        return None
    raiz = raiz or crew.ROOT
    agora = time.time() if agora is None else agora
    estado = crew.file_state(arquivo())
    if agora - estado.get("t", 0) < INTERVALO:
        return None
    estado["t"] = agora
    resultado = atualizar(raiz, estado)
    os.makedirs(crew.STATE, exist_ok=True)
    crew.write_text(arquivo(), crew.json.dumps(estado))
    return resultado


def colisoes(raiz):
    sujos = {linha[3:].split(" -> ")[-1] for linha in git(raiz, "status", "--porcelain", "-uno")[1].splitlines()}
    return sorted(sujos & set(git(raiz, "diff", "--name-only", "HEAD", BASE)[1].splitlines()))


def atualizar(raiz, estado):
    if git(raiz, "fetch", "origin", "main")[0] != 0:
        return None
    if git(raiz, "symbolic-ref", "--short", "HEAD")[1] != "main":
        return None
    novo = git(raiz, "rev-parse", BASE)[1]
    if git(raiz, "merge-base", "--is-ancestor", BASE, "HEAD")[0] == 0:
        estado.pop("falhou", None)
        return None
    if estado.get("falhou") == novo:
        return None
    colidem = colisoes(raiz)
    codigo, saida = (1, "edições locais colidem com a base: " + ", ".join(colidem)) if colidem else git(raiz, "merge", "--ff-only", "--autostash", BASE)
    if codigo == 0:
        estado.pop("falhou", None)
        return "atualizado"
    estado["falhou"] = novo
    crew.emit(EVENTO, "home-repo", motivo=" ".join(saida.split())[-300:])
    return "falhou"
