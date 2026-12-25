import argparse
import os
import subprocess
import sys
from pathlib import Path

PERMISSOES = {"admin", "maintain", "write"}
PROTEGIDOS = (".github/", "scripts/freios/", "scripts/fabrica/", "scripts/crew", ".githooks/", ".agents/skills/", ".git/", ".pi/",
              ".claude/", ".gitmodules", ".gitattributes", "model_routing.json", "repos.json")
NOMES = ("agents.md", "claude.md")
MODOS_DE_LIGACAO = ("120000", "160000")


def decidir(evento, rotulo, rotulo_agente, permissao):
    return "implementar" if (evento, rotulo) == ("issues", rotulo_agente) and permissao in PERMISSOES else ""


def proibidos(bruto):
    campos = bruto.split("\0")
    ruins = []
    for cabecalho, caminho in zip(campos[::2], campos[1::2], strict=False):
        antes, depois = cabecalho.lstrip(":").split(" ")[:2]
        minusculo = caminho.lower()
        if (MODOS_DE_LIGACAO[0] in (antes, depois) or MODOS_DE_LIGACAO[1] in (antes, depois) or ".." in caminho.split("/")
                or minusculo.startswith(tuple(p.lower() for p in PROTEGIDOS)) or minusculo.rsplit("/", 1)[-1] in NOMES):
            ruins.append(caminho)
    return ruins


def permissao_de(repo, usuario):
    feito = subprocess.run(["gh", "api", f"repos/{repo}/collaborators/{usuario}/permission", "--jq", ".permission"],
                           capture_output=True, text=True, check=False)
    return feito.stdout.strip() if feito.returncode == 0 else ""


def liberar(ambiente):
    permissao = permissao_de(ambiente["REPO"], ambiente["SENDER"])
    tipo = decidir(ambiente["EVENTO"], ambiente["ROTULO"], ambiente["ROTULO_AGENTE"], permissao)
    print(f"tipo={tipo!r} permissão={permissao!r}")
    with open(ambiente["GITHUB_OUTPUT"], "a", encoding="utf-8") as saida:
        saida.write(f"tipo={tipo}\n")
    return 0


def conferir(caminho):
    bruto = Path(caminho).read_bytes().decode("utf-8", errors="replace")
    if not bruto.strip("\0"):
        print("✗ o agente não mudou nada")
        return 1
    ruins = proibidos(bruto)
    if ruins:
        print("✗ a mudança do agente toca o que ele não pode alterar: " + ", ".join(ruins))
    return 1 if ruins else 0


def main(argv=None):
    analisador = argparse.ArgumentParser(prog="python -m scripts.fabrica.agente")
    comandos = analisador.add_subparsers(dest="comando", required=True)
    comandos.add_parser("liberar")
    comandos.add_parser("conferir").add_argument("bruto")
    args = analisador.parse_args(argv)
    if args.comando == "liberar":
        return liberar(os.environ)
    return conferir(args.bruto)


if __name__ == "__main__":
    sys.exit(main())
