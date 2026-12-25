import argparse
import os
import re
import shlex
import subprocess
import sys
import time
import uuid

import base

PRAZO_SEGUNDOS = 3600
NAO_DEU = 75
AJUDA = "roda um comando pesado num pod, com o código do seu worktree (commits e mudanças em arquivos que o git já conhece), e devolve a saída e o código de retorno"
NO_POD = r"""
. "$HOME/.sem-segredo"
set -u
cd "$HOME/{repo}"
pasta="$HOME/rodadas/{ficha}"
fim() {{ cd "$HOME/{repo}"; git worktree remove --force "$pasta"; git update-ref -d refs/rodar/{ficha}; }}
trap fim EXIT
trap 'exit 143' TERM INT HUP
git worktree add --quiet --detach "$pasta" refs/rodar/{ficha} || exit 75
cd "$pasta"
for trava in $(git ls-files '*package-lock.json'); do
  onde="$(dirname "$trava")"
  guarda="$HOME/pacotes/$(sha256sum "$trava" | cut -c1-20)"
  mkdir -p "$guarda"
  (flock 9; [ -e "$guarda/pronto" ] || {{ cp "$onde/package.json" "$trava" "$guarda/" && npm ci --ignore-scripts --silent --prefix "$guarda" >&2 && touch "$guarda/pronto"; }}) 9>"$guarda/trava" || exit 75
  cp -al "$guarda/node_modules" "$onde/node_modules"
done
cd {dentro}
timeout -k 20 {prazo} python3 "$HOME/home-repo/scripts/crew.py" pesado --prioridade dono -- bash -c {comando}
"""


def git(raiz, *args, **extra):
    return subprocess.run(["git", "-C", raiz, *args], capture_output=True, text=True, errors="replace", check=False, **extra)


def recusa(raiz, ponta):
    comum = git(raiz, "merge-base", "origin/main", ponta).stdout.strip()
    mudou, historia = git(raiz, "diff", "--text", comum, ponta), git(raiz, "log", "-p", "--text", "--no-ext-diff", "%s..%s" % (comum, ponta))
    if not comum or mudou.returncode or historia.returncode:
        return "não consegui comparar com a origin/main"
    if base.FORMA_DO_SEGREDO.search(mudou.stdout + historia.stdout):
        return "há um segredo no que mudou"
    return None


def escolher():
    prontos = {n: p for n, p in base.vivos(base.ler()).items() if p.get("instalado") and p.get("ip")}
    for nome in sorted(prontos, key=lambda n: prontos[n].get("medida", {}).get("pressao", 100)):
        if base.deu_certo(nome, "true", 20):
            return nome
    return None


def rodar(a):
    comando = a.comando[1:] if a.comando[:1] == ["--"] else a.comando
    if not comando:
        raise SystemExit("dê o comando depois de `--`: pods rodar -- <comando>")
    raiz = git(os.getcwd(), "rev-parse", "--show-toplevel").stdout.strip()
    repo = re.sub(r"\.git$", "", git(raiz or ".", "remote", "get-url", "origin").stdout.strip()).rpartition("/")[2]
    if repo not in base.REPOS:
        raise SystemExit("recusado: só %s vão a um pod" % " e ".join(base.REPOS))
    ponta = git(raiz, "stash", "create").stdout.strip() or git(raiz, "rev-parse", "HEAD").stdout.strip()
    motivo = recusa(raiz, ponta)
    if motivo:
        raise SystemExit("recusado: " + motivo)
    nome = escolher()
    if not nome:
        print("nenhum pod no ar: rode aqui com `crew.py pesado -- <comando>`", file=sys.stderr)
        sys.exit(NAO_DEU)
    ficha = uuid.uuid4().hex[:12]
    ambiente = dict(os.environ, GIT_SSH_COMMAND="ssh -F %s -o BatchMode=yes" % shlex.quote(base.caminho("ssh.config")))
    levou = git(raiz, "push", "--quiet", "--no-verify", "%s:%s" % (nome, repo), "%s:refs/rodar/%s" % (ponta, ficha), env=ambiente)
    if levou.returncode:
        raise SystemExit("não levei o código ao %s: %s" % (nome, levou.stderr[-300:]))
    solto = git(raiz, "ls-files", "--others", "--exclude-standard").stdout.split("\n")[:-1]
    print("%s: %s em %s%s" % (nome, repo, ponta[:8], "; NÃO foram %d arquivo(s) novos fora do git" % len(solto) if solto else ""), file=sys.stderr, flush=True)
    dentro = os.path.relpath(os.getcwd(), raiz)
    linha = comando[0] if len(comando) == 1 else shlex.join(comando)
    roteiro = NO_POD.format(repo=repo, ficha=ficha, dentro=shlex.quote(dentro), prazo=a.prazo, comando=shlex.quote(linha))
    comeco = time.time()
    feito = subprocess.run(base.ssh_argv(nome, "-o", "BatchMode=yes") + ["bash -c " + shlex.quote(roteiro)], stdin=subprocess.DEVNULL, check=False)
    print("%s: terminou em %d s, código %d" % (nome, time.time() - comeco, feito.returncode), file=sys.stderr)
    sys.exit(feito.returncode)


def registrar(sub):
    s = sub.add_parser("rodar", help=AJUDA)
    s.add_argument("--prazo", type=int, default=PRAZO_SEGUNDOS, help="segundos até parar (padrão: 1 h)")
    s.add_argument("comando", nargs=argparse.REMAINDER, help="depois de `--`: o comando")
    s.set_defaults(fn=rodar)


if __name__ == "__main__":
    analisador = argparse.ArgumentParser(description=AJUDA)
    registrar(analisador.add_subparsers(required=True))
    pedido = analisador.parse_args()
    pedido.fn(pedido)
