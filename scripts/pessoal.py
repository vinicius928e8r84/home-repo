import datetime
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
VARIAVEL = "HOME_PESSOAL"
USO = """O que é pessoal do dono mora num repositório privado à parte (pessoal.json; HOME_PESSOAL tem precedência).
  pessoal.py <nome>        caminho do arquivo pessoal, ou erro se faltar
  pessoal.py sincronizar   commita, puxa e envia, sem forçar; conflito para e avisa"""


class Falta(Exception):
    pass


def pasta():
    apontada = os.environ.get(VARIAVEL) or json.loads((RAIZ / "pessoal.json").read_text(encoding="utf-8"))["pasta"]
    return Path(apontada).expanduser()


def dado(chave, padrao=None):
    try:
        return json.loads((pasta() / "config.json").read_text(encoding="utf-8")).get(chave) or padrao
    except (OSError, ValueError):
        return padrao


def completar_remotos(repos):
    curtos = [repo for repo in repos.values() if "{dono}" in repo.get("remote", "")]
    if not curtos:
        return repos
    origem = git(RAIZ, "remote", "get-url", "origin").stdout.strip()
    achado = re.search(r"github\.com[:/]([^/]+)/", origem)
    if not achado:
        raise Falta(f"repos.json pede o dono e o origin de {RAIZ} não diz quem é no GitHub: {origem or 'sem origin'}")
    for repo in curtos:
        repo["remote"] = repo["remote"].replace("{dono}", achado[1])
    return repos


def caminho(nome, existe=Path.is_file):
    alvo = pasta() / nome
    if not existe(alvo):
        raise Falta(f"falta o arquivo pessoal {alvo}: ele mora fora do home-repo. Clone o repositório privado do dono em {pasta()} (`gh repo list --visibility private` mostra qual é) ou aponte {VARIAVEL} para onde ele está.")
    return alvo


def git(base, *args):
    ambiente = dict(os.environ, HOME_REPO=str(RAIZ))
    return subprocess.run(["git", "-C", str(base), *args], capture_output=True, text=True, env=ambiente, check=False)


def exigir(base, *args):
    feito = git(base, *args)
    if feito.returncode != 0:
        raise Falta(f"git {args[0]} falhou em {base}: {(feito.stdout + feito.stderr).strip()}")
    return feito.stdout


def puxar(base):
    ramo = exigir(base, "symbolic-ref", "--short", "HEAD").strip()
    if not exigir(base, "ls-remote", "--heads", "origin", ramo).strip():
        return ramo
    feito = git(base, "pull", "--no-rebase", "--no-edit", "origin", ramo)
    if feito.returncode != 0:
        git(base, "merge", "--abort")
        raise Falta(f"não consegui juntar o que está no remoto (conflito?): nada foi enviado. Resolva em {base}.\n{(feito.stdout + feito.stderr).strip()}")
    return ramo


def sincronizar(base, trava):
    if not (base / ".git").exists():
        raise Falta(f"{base} não é um clone do repositório privado")
    exigir(base, "config", "core.hooksPath", ".githooks")
    exigir(base, "add", "-A")
    if git(base, "diff", "--cached", "--quiet").returncode != 0:
        trava.exigir_limpo(base, "commit")
        exigir(base, "commit", "-q", "-m", f"sync {platform.node()} {datetime.date.today().isoformat()}")
    ramo = puxar(base)
    trava.exigir_limpo(base, "push")
    exigir(base, "push", "-q", "-u", "origin", ramo)
    return ramo


def rodar(argv):
    if argv == ["sincronizar"]:
        sys.path.insert(0, str(RAIZ))
        from scripts import pessoal_trava
        try:
            sincronizar(pasta(), pessoal_trava)
        except pessoal_trava.Barrado as erro:
            raise Falta(str(erro)) from erro
        print("sincronizado")
        return 0
    if len(argv) == 1 and not argv[0].startswith("-"):
        print(caminho(argv[0]))
        return 0
    print(USO, file=sys.stderr)
    return 2


def main(argv=None):
    try:
        return rodar(sys.argv[1:] if argv is None else argv)
    except Falta as erro:
        print(erro, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
