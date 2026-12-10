#!/bin/bash
set -euo pipefail
python3 -m unittest scripts.test_secondmate_regras scripts.test_secondmates scripts.test_secondmate_vigia > "${TMPDIR:-/tmp}/lote-132-testes.txt" 2>&1 || { tail -n 20 "${TMPDIR:-/tmp}/lote-132-testes.txt"; exit 1; }
echo "1. testes do secondmate: $(grep -E '^Ran ' "${TMPDIR:-/tmp}/lote-132-testes.txt"), $(tail -n 1 "${TMPDIR:-/tmp}/lote-132-testes.txt")"
python3 - <<'PY'
import json
import subprocess
import sys

from scripts import secondmate_regras as regras

REPO = "cloakbrowser-perfis"
erros = []


def pr(numero):
    feito = subprocess.run(
        ["gh", "pr", "view", str(numero), "-R", f"vinicius928e8r84/{REPO}", "--json", "body,headRefOid,files"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(feito.stdout)


def confere(condicao, texto):
    print(("   ok: " if condicao else "   ERRO: ") + texto)
    if not condicao:
        erros.append(texto)


print("2. PRs reais da CloakBrowser lidas agora do GitHub (gh pr view --json body,files):")
for numero in (99, 101, 105):
    dados = pr(numero)
    confere(regras.toca_o_motor(dados), f"#{numero} ({len(dados['files'])} arquivos) toca o motor")
    confere(regras.falta_exigida_na_prova(REPO, dados) is None, f"#{numero} passa pela linha afirmativa com LIC_OFF=1")
dados = pr(109)
confere(not regras.toca_o_motor(dados), "#109 (" + ", ".join(a["path"] for a in dados["files"]) + ") não toca o motor")
confere(regras.falta_exigida_na_prova(REPO, dados) is None, "#109 passa sem a linha (só CI, README e testes)")
confere(regras.falta_exigida_na_prova(REPO, {**dados, "files": None}) is not None, "#109 sem a lista de arquivos é barrada")
print("3. frases e arquivos do pedido:")
for frase in ("Rodei sem-LIC_OFF=1.", "Nunca usei LIC_OFF=1.", "Rodei com LIC_OFF=10.", "Esta prova não foi feita com LIC_OFF=1."):
    confere(not regras.afirma(frase, "LIC_OFF=1"), f"\"{frase}\" não vale como afirmativa")
confere(regras.afirma("a corrida inteira foi feita com o gancho desligado (`LIC_OFF=1`) e o navegador oficial", "LIC_OFF=1"), "a frase da #105 vale")
for caminho in ("run.py", "app_entry.py", "Dockerfile", "entrypoint.sh", "packaging/manager.spec", "pyproject.toml", "scripts/prova/roteiro.py"):
    confere(regras.toca_o_motor({"files": [{"path": caminho}, {"path": "README.md"}]}), f"{caminho} com README.md exige a prova")
sys.exit(1 if erros else 0)
PY
