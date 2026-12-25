import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

PERMISSOES = {"admin", "maintain", "write"}
PROTEGIDOS = (".github/", "scripts/freios/", "scripts/fabrica/", ".githooks/", ".agents/skills/", ".git/", "AGENTS.md", "CLAUDE.md", "repos.json")
CABECALHO = re.compile(r"^diff --git (.+)$", re.M)
CAMINHO = re.compile(r"^a/(.+) b/(.+)$")
SIMBOLICO = re.compile(r"^(?:new file mode|old mode|new mode|deleted file mode) 120000$", re.M)
EVENTO_E_TIPO = {"issues": "implementar", "pull_request": "revisar"}


def decidir(evento, rotulo, rotulos, permissao, fork=False):
    tipo = EVENTO_E_TIPO.get(evento, "")
    if rotulo != rotulos.get(tipo) or permissao not in PERMISSOES or fork:
        return ""
    return tipo


def caminhos(patch):
    achados = []
    for texto in CABECALHO.findall(patch):
        par = CAMINHO.match(texto)
        achados += par.groups() if par else [texto]
    return achados


def proibidos(patch):
    ruins = [c for c in caminhos(patch) if c.startswith(('"', "/")) or ".." in c.split("/") or c.lower().startswith(tuple(p.lower() for p in PROTEGIDOS))]
    return ruins + (["(link simbólico)"] if SIMBOLICO.search(patch) else [])


def corpo_da_pr(issue, execucao):
    return (f"Feita por um agente a partir da issue #{issue}, na execução {execucao}.\n\n"
            "O texto da issue foi tratado como dado. O agente rodou sem token de escrita; esta PR foi aberta por um passo separado, "
            "depois de conferir que a mudança não toca as travas.\n\n"
            "O merge é de gente: nenhum agente aprova nem mescla.\n\nCloses #" + str(issue) + "\n")


def permissao_de(repo, usuario):
    feito = subprocess.run(["gh", "api", f"repos/{repo}/collaborators/{usuario}/permission", "--jq", ".permission"],
                           capture_output=True, text=True, check=False)
    return feito.stdout.strip() if feito.returncode == 0 else ""


def liberar(ambiente):
    rotulos = {"implementar": ambiente["ROTULO_AGENTE"], "revisar": ambiente["ROTULO_REVISAO"]}
    fork = ambiente.get("FORK") == "true"
    permissao = permissao_de(ambiente["REPO"], ambiente["SENDER"])
    tipo = decidir(ambiente["EVENTO"], ambiente["ROTULO"], rotulos, permissao, fork)
    print(f"tipo={tipo!r} permissão={permissao!r}")
    with open(ambiente["GITHUB_OUTPUT"], "a", encoding="utf-8") as saida:
        saida.write(f"tipo={tipo}\nnumero={ambiente['NUMERO']}\n")
    return 0


def conferir(caminho):
    patch = Path(caminho).read_text(encoding="utf-8", errors="replace")
    if not patch.strip():
        print("✗ o agente não mudou nada")
        return 1
    ruins = proibidos(patch)
    if ruins:
        print("✗ a mudança do agente toca o que ele não pode alterar: " + ", ".join(ruins))
    return 1 if ruins else 0


def main(argv=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.fabrica.agente")
    comandos = analisador.add_subparsers(dest="comando", required=True)
    comandos.add_parser("liberar")
    comandos.add_parser("conferir").add_argument("patch")
    comandos.add_parser("corpo").add_argument("issue")
    args = analisador.parse_args(argv)
    if args.comando == "liberar":
        return liberar(os.environ)
    if args.comando == "corpo":
        print(corpo_da_pr(args.issue, os.environ.get("EXECUCAO", "")))
        return 0
    return conferir(args.patch)


if __name__ == "__main__":
    sys.exit(main())
