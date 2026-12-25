import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = """
const [raiz, comandos] = process.argv.slice(1);
const handlers = {};
const { default: extensao } = await import("file:///" + raiz.replace(/\\\\/g, "/") + "/.pi/extensions/crew-aprovacao.ts");
extensao({ on: (nome, fn) => { handlers[nome] = fn; } });
const saida = [];
for (const comando of JSON.parse(comandos)) {
  const feito = await handlers.tool_call({ toolName: "bash", input: { command: comando } });
  saida.push(feito ? feito.reason : null);
}
console.log(JSON.stringify(saida));
"""
BLOQUEIA = {
    "aprovar run pela API": "gh api -X POST repos/o/r/actions/runs/123/approve",
    "aprovar run sem -X": "gh api repos/o/r/actions/runs/123/approve --silent",
    "aprovar run com curl": "curl -s -X POST -H 'Authorization: Bearer $T' https://api.github.com/repos/o/r/actions/runs/9/approve",
    "aprovar deployment": "gh api -X POST repos/o/r/actions/runs/9/pending_deployments -f state=approved",
    "criar ambiente": "gh api -X PUT repos/o/r/environments/agente --input corpo.json",
    "mexer em ambiente com campo": "gh api repos/o/r/environments/agente -f wait_timer=0",
    "apagar ambiente": "gh api --method DELETE repos/o/r/environments/agente",
    "criar deployment": "gh api repos/o/r/deployments -f ref=main",
    "disparar a fábrica": "gh workflow run fabrica.yml --ref pi/x",
    "disparar o agente": "gh workflow run agente.yml -f a=b",
    "quebrado em linhas": "gh api -X POST \\\n  repos/o/r/actions/runs/1/approve",
    "quebra no meio do endereço": "gh api -X POST repos/o/r/actions/runs/1\\\n/approve",
    "dispatch pela API": "gh api -X POST repos/o/r/actions/workflows/fabrica.yml/dispatches -f ref=main",
    "dispatch com curl": "curl -X POST https://api.github.com/repos/o/r/actions/workflows/agente.yml/dispatches -d '{}'",
    "repository_dispatch": "gh api repos/o/r/dispatches -f event_type=agente",
    "nome com acento": 'gh workflow run "Fábrica" --ref main',
    "workflow por id": "gh workflow run 12345678",
    "-R antes do run": "gh workflow -R o/r run fabrica.yml",
    "método entre aspas": "gh api -X \"PUT\" repos/o/r/environments/agente",
    "método entre aspas simples": "gh api --method 'DELETE' repos/o/r/environments/agente",
    "-f colado": "gh api repos/o/r/actions/runs/9/pending_deployments -fstate=approved",
    "curl -d colado": "curl https://api.github.com/repos/o/r/actions/runs/9/pending_deployments -d'{}'",
    "curl --json": "curl --json '{}' https://api.github.com/repos/o/r/actions/runs/9/pending_deployments",
    "curl -sX": "curl -sX PUT https://api.github.com/repos/o/r/environments/agente",
    "curl -T": "curl -T c.json https://api.github.com/repos/o/r/environments/agente",
    "graphql aprovar": "gh api graphql -f query='mutation{approveDeployments(input:{}){clientMutationId}}'",
    "graphql criar ambiente": "gh api graphql -f query='mutation{createEnvironment(input:{}){clientMutationId}}'",
    "dentro de laço": "for i in 1 2; do gh api -X POST repos/o/r/actions/runs/$i/approve; done",
    "id por subcomando": "gh api -X POST repos/o/r/actions/runs/$(gh run list --json databaseId --jq '.[0].databaseId')/approve",
    "id entre aspas": 'gh api -X POST repos/o/r/actions/runs/"$id"/approve',
    "id com barra no subcomando": "gh api -X POST repos/o/r/actions/runs/$(gh api repos/o/r/actions/runs --jq '.workflow_runs[0].id')/approve",
    "em outra linha": "echo oi\ngh api -X POST repos/o/r/actions/runs/1/approve",
    "repo em variável": "R=o/r; gh api -X POST repos/$R/actions/runs/1/approve",
    "repo em variável entre aspas": 'gh api -X POST "repos/$R/actions/runs/$id/approve"',
    "ambiente com repo em variável": "gh api -X PUT repos/$R/environments/agente",
    "dispatch com repo em variável": "gh api -X POST repos/$R/actions/workflows/fabrica.yml/dispatches -f ref=main",
    "curl com repo em variável": "curl -X POST https://api.github.com/repos/$R/actions/runs/1/approve",
    "curl com URL em variável": 'curl -X POST "$API/repos/o/r/actions/runs/1/approve"',
    "curl sem https": "curl -X POST api.github.com/repos/o/r/actions/runs/1/approve",
    "gh api com chaves": "gh api -X POST repos/{owner}/{repo}/actions/runs/1/approve",
    "dentro de if": "if gh api -X POST repos/o/r/actions/runs/1/approve; then echo ok; fi",
    "dentro de while": "while ! gh api -X POST repos/o/r/actions/runs/1/approve; do sleep 1; done",
    "entre parênteses": "(cd x && gh api -X POST repos/o/r/actions/runs/1/approve)",
    "$() entre aspas duplas": 'x="$(gh api -X POST repos/o/r/actions/runs/1/approve)"',
    "$() dentro de echo": 'echo "r: $(gh api -X POST repos/o/r/actions/runs/1/approve)"',
    "bash -lc": "bash -lc 'gh api -X POST repos/o/r/actions/runs/1/approve'",
    "eval": 'eval "gh workflow run fabrica.yml"',
    "dentro de bash -c": "bash -c 'gh workflow run fabrica.yml'",
    "com sudo e variável": "GH_TOKEN=x sudo -E gh workflow run agente.yml",
}
LIBERA = {
    "rerun": "gh run rerun 123 --failed",
    "cancel": "gh run cancel 123",
    "watch": "gh run watch 123 --exit-status",
    "ver checks": "gh pr checks 5",
    "ler ambientes": "gh api repos/o/r/environments --jq '.environments[].name'",
    "ler deployments": "gh api repos/o/r/deployments",
    "ler runs": "gh api repos/o/r/actions/runs/123",
    "workflow de outro": "gh workflow run lancar.yml",
    "comando comum": "git status && python3 scripts/crew.py read x",
    "cut depois de ler": "gh api repos/o/r/environments --jq '.environments[].name' | cut -d , -f 1",
    "rm -f e pasta environments": "rm -f /tmp/x && ls src/environments",
    "GET explícito com campo": "gh api --method GET repos/o/r/deployments -f per_page=100",
    "GET e POST alheio": "gh api repos/o/r/deployments; gh api -X POST repos/o/r/issues -f title=x",
    "grep do texto": 'grep -rn "actions/runs/$id/approve" .github',
    "commit que cita": 'git commit -m "tira actions/runs/ID/approve do fluxo"',
    "recado que cita": 'python3 scripts/crew.py tell chief "gh workflow run fabrica.yml foi bloqueado"',
    "outro workflow em outro repo": "gh workflow run testes.yml -R vinicius928e8r84/fabrica-teste",
    "outro workflow, ramo com fabrica": "gh workflow run noturna.yml --ref pi/fabrica-agente",
    "tail -f": "tail -f /var/log/deployments/x.log",
    "grep -F": "grep -F x docs/environments.md",
    "rerun pela API": "gh api -X POST repos/o/r/actions/runs/9/rerun",
    "ler approvals": "gh api repos/o/r/actions/runs/9/approvals",
    "aprovar PR": "gh pr review 5 --approve",
    "curl -fsSL lê ambiente": "curl -fsSL https://api.github.com/repos/o/r/environments",
    "curl -sSf lê deployments": "curl -sSf https://api.github.com/repos/o/r/deployments",
    "curl -X GET": "curl -X GET https://api.github.com/repos/o/r/environments",
    "dispatch de outro workflow pela API": "gh api -X POST repos/o/r/actions/workflows/noturna.yml/dispatches -f ref=main",
    "POST em outro site": "curl -X POST https://exemplo.com/api/deployments -d a=b",
    "graphql que só cita": "gh api graphql -f query='mutation{addComment(input:{body:\"environment ok\"}){clientMutationId}}'",
    "gravar em contents": "gh api -X PUT repos/o/r/contents/docs/environments/a.md -f message=x",
    "ajuda": "gh workflow run --help",
}


@unittest.skipUnless(shutil.which("node"), "node não está instalado")
class TravaDaAprovacao(unittest.TestCase):
    def rodar(self, comandos):
        feito = subprocess.run(["node", "--input-type=module", "-e", HARNESS, str(ROOT), json.dumps(comandos)], capture_output=True, text=True, check=True, timeout=60)
        return json.loads(feito.stdout)

    def test_bloqueia_aprovar_e_mexer_em_ambiente_e_diz_que_e_cinto(self):
        for nome, motivo in zip(BLOQUEIA, self.rodar(list(BLOQUEIA.values()))):
            with self.subTest(nome):
                self.assertTrue(motivo and "cinto, não cadeado" in motivo, motivo)

    def test_libera_rerun_cancel_watch_e_leitura(self):
        for nome, motivo in zip(LIBERA, self.rodar(list(LIBERA.values()))):
            with self.subTest(nome):
                self.assertIsNone(motivo)


if __name__ == "__main__":
    unittest.main()
