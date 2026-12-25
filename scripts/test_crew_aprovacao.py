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
