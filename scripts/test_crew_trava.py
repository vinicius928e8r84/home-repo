import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.crew_pasta import sem_o_time

ROOT = Path(__file__).resolve().parent.parent
HARNESS = """
const [raiz, conversa, chamadas] = process.argv.slice(1);
const handlers = {};
const { default: extensao } = await import("file:///" + raiz.replace(/\\\\/g, "/") + "/.pi/extensions/crew-trava.ts");
extensao({ on: (nome, fn) => { handlers[nome] = fn; } });
const ctx = { cwd: raiz, sessionManager: { getSessionId: () => conversa } };
const saida = [];
for (const evento of JSON.parse(chamadas)) {
  const feito = await handlers[evento.tipo ?? "tool_call"](evento, ctx);
  saida.push({ feito: feito ?? null, input: evento.input });
}
console.log(JSON.stringify(saida));
"""
ESPERAS = {
    "laço do CI (19/12, 06:19)": "cd ~/home-repo; for i in $(seq 1 60); do s=$(gh pr checks 257 | awk '{print $2}'); echo \"$s\" | grep -q pending || break; sleep 30; done; echo \"$s\"",
    "sleep solto": "sleep 40; python3 scripts/crew.py read home-x",
    "sleeps somados": "sleep 15; date; sleep 10",
    "sleep em minutos": "sleep 2m",
    "sleep de variável": "sleep $T; date",
    "laço curto sem fim": "until grep -q FIM /tmp/x.out; do sleep 3; done; cat /tmp/x.out",
    "acompanhar o CI": "gh run watch 50577023711 --exit-status >/dev/null 2>&1; echo rc=$?",
    "checks com watch": "gh pr checks 257 --watch",
    "tail -f": "tail -f /tmp/x.log",
    "tail --pid": "tail --pid=123 -f /dev/null",
    "mescla.sh": "bash /tmp/chief-scr/mescla.sh 403 1e60b3f",
    "escondido no bash -c": "bash -c 'while ! test -f /tmp/x; do sleep 10; done'",
    "escondido no ssh": "ssh vps \"sleep 60; uptime\"",
    "escondido no heredoc do bash": "bash <<'E'\nsleep 60\nE",
    "depois do avise": "python3 scripts/crew.py avise -- gh run watch 5; sleep 60",
    "fundo e depois espera": "sleep 5 & sleep 30",
    "tail com -f no fim": "tail -n 50 -f /tmp/x.log",
    "gh run watch com -R": "gh run -R dono/repo watch 5",
    "fundo e wait": "pytest > /tmp/x 2>&1 & wait",
    "sleep no limite": "sleep 20",
    "laço de sleep 5": "for i in 1 2 3; do date; sleep 5; done",
    "escondido no heredoc do ssh": "ssh vps <<'E'\nsleep 60\nE",
    "timeout longo": "timeout 90 tail -f /tmp/x.log",
    "systemd-run que segura": "systemd-run --user --scope bash -c 'sleep 60'",
}
LIVRES = {
    "comando comum": "git status --short | head",
    "sleep curto": "tmux send-keys -t tui Tab; sleep 1; tmux capture-pane -p -t tui",
    "laço de sleeps curtos": "for k in 1 2 3; do tmux send-keys -t tui Tab; sleep 0.5; done",
    "avise com laço": "python3 scripts/crew.py avise --nome 'CI da #257' -- bash -c 'until gh pr checks 257; do sleep 30; done'",
    "avise com o caminho entre aspas": "python \"/x/scripts/crew.py\" avise --nome \"merge\" -- bash /tmp/mescla.sh 257 abc; git log -1",
    "avise com redirecionamento": "python3 scripts/crew.py avise -- gh run watch 5 2>&1",
    "segundo plano": "(for i in $(seq 9); do sleep 30; done; echo fim) > /tmp/x.log 2>&1 &\necho ok",
    "nohup com mescla.sh": "for n in 1 2; do (setsid nohup /tmp/mescla.sh $n $(cat /tmp/h$n) > /tmp/m$n.log 2>&1 &); done",
    "nohup com bash -c": "(setsid nohup bash -c 'bash /tmp/mescla.sh 1 a; sleep 90' > /tmp/x 2>&1 &)\nsed -n 1,20p x.py",
    "systemd-run solto": "systemd-run --user -q bash -c 'while true; do sleep 10; done'",
    "texto que fala de sleep": "python3 scripts/crew.py tell home-x \"troque o sleep 30 por um evento; nada de gh run watch\"",
    "nota no heredoc": "cat >> notas.md <<'E'\no laço for x; do sleep 30; done prendeu o chief\nE",
    "matar um sleep": "for p in $(pgrep x); do pkill -P $p sleep 2>/dev/null; kill $p; done",
    "sleep logo abaixo do limite": "sleep 19",
    "tail curto por timeout": "timeout 5 tail -f /tmp/x.log",
    "copiar o mescla.sh": "cp /tmp/chief-scr/mescla.sh /tmp/x.sh; git add scripts/mescla.sh; head -5 mescla.sh",
    "sleep que é só texto": "echo sleep 30",
    "palavra wait no meio": "grep -n wait scripts/crew.py; echo wait",
    "ler o mescla.sh": "cat /tmp/chief-scr/mescla.sh",
    "procurar sleep no código": "grep -rn 'sleep 30' scripts",
}
ATALHOS = {
    "API do GitHub (PerpetualMiner #1205, 24/12, 15:56)": "S=c48322ea; R=dono/PerpetualMiner\ngh api -X PUT repos/$R/pulls/1205/merge -f merge_method=merge -f sha=$S 2>&1 | head -5",
    "--admin (PerpetualMiner #1083, 13/12, liberado pelo dono)": "R=dono/PerpetualMiner; gh pr merge 1083 -R $R --merge --admin --match-head-commit 560c64e2",
    "endereço entre aspas e método no fim": 'gh api "repos/$R/pulls/$n/merge" --method=PUT',
    "guardado numa variável": 'x="$(gh api -X PUT repos/$R/pulls/5/merge)"; echo "$x"',
    "dentro do avise": "python3 scripts/crew.py avise -- bash -c 'gh api -X PUT repos/a/b/pulls/5/merge'",
    "em segundo plano": "(setsid nohup gh pr merge 5 --admin --merge > /tmp/m.log 2>&1 &)",
    "num script": "cat > /tmp/m.sh <<'E'\ngh pr merge $1 --merge --admin\nE\nbash /tmp/m.sh 5",
    "em duas linhas": "gh pr merge 5 --merge \\\n  --admin",
    "-R antes do merge": "gh pr -R a/b merge 5 --admin",
    "bash -l -c": "bash -l -c 'gh pr merge 5 --admin'",
    "bash -euo pipefail -c": "bash -euo pipefail -c 'gh pr merge 5 --admin'",
    "eval": "eval 'gh pr merge 5 --admin'",
    "depois de um comentário": "bash -c 'date # hora'; gh pr merge 5 --admin",
    "número com cerquilha": "gh pr merge 5 -t '#12' --admin",
}
MERGES_LIVRES = {
    "merge comum": "gh pr merge 1214 -R dono/PerpetualMiner --merge --match-head-commit 8d0a13fa",
    "a fila de merge": "python3 scripts/crew.py mesclar PerpetualMiner#1205 c48322ea675c5b02f3ab1cc59467dc8a67de1c9b",
    "perguntar se já entrou": "gh api repos/$R/pulls/1205/merge --silent && echo entrou",
    "ler a proteção": "gh api repos/$R/branches/main/protection -q .enforce_admins.enabled",
    "nota sobre o erro": "cat >> notas.md <<'E'\nERRO MEU: juntei por `gh api -X PUT repos/x/pulls/1205/merge`\nE",
    "recado ao worker": 'python3 scripts/crew.py tell pm-x "junte com gh pr merge 1214 --merge. Sem --admin nem contorno"',
    "outra API com PUT": "gh api -X PUT repos/$R/pulls/5/update-branch",
    "comentário": "git status  # nunca gh pr merge 5 --admin",
    "script que só cita no comentário": "cat > /tmp/m.sh <<'E'\n# nunca gh pr merge $1 --admin\ngh pr view $1\nE",
}


@unittest.skipUnless(shutil.which("node"), "node não está instalado")
class TravaDoChief(unittest.TestCase):
    def rodar(self, eventos, conversa="chief", worker=False):
        env = {k: v for k, v in sem_o_time(os.environ).items() if not k.startswith("CREW_")}
        env.update(HERDR_ENV="1", HERDR_PANE_ID="w3:p3")
        if worker:
            env["CREW_STATE_FILE"] = "/tmp/worker.json"
        feito = subprocess.run(["node", "--input-type=module", "-e", HARNESS, str(ROOT), conversa, json.dumps(eventos)],
                               capture_output=True, text=True, env=env, encoding="utf-8", timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        return json.loads(feito.stdout)

    def bash(self, *comandos, **opcoes):
        return self.rodar([dict(toolName="bash", input=dict(command=c)) for c in comandos], **opcoes)

    def test_recusa_cada_espera_e_diz_a_saida(self):
        for nome, saida in zip(ESPERAS, self.bash(*ESPERAS.values()), strict=True):
            with self.subTest(nome):
                self.assertTrue((saida["feito"] or {}).get("block"))
                self.assertIn("crew.py avise", saida["feito"]["reason"])

    def test_deixa_passar_o_que_nao_prende_o_chief(self):
        for nome, saida in zip(LIVRES, self.bash(*LIVRES.values()), strict=True):
            with self.subTest(nome):
                self.assertIsNone(saida["feito"])

    def test_so_o_superior_responde_ao_dono(self):
        responder = "python3 pagina/responder.py m-1 'feito'"
        frente, = self.bash(responder, conversa="chief-pm")
        self.assertIn("Só o superior fala com o dono", frente["feito"]["reason"])
        superior, = self.bash(responder)
        self.assertIsNone(superior["feito"])

    def test_frente_nao_junta_pr_pelo_gh(self):
        juntam = ("gh pr merge 7 --squash", "gh pr --repo dono/loja merge 7", "gh api -X PUT repos/dono/loja/pulls/7/merge")
        for comando, saida in zip(juntam, self.bash(*juntam, conversa="chief-pm"), strict=True):
            with self.subTest(comando):
                self.assertIn("Só o superior junta PR", (saida["feito"] or {}).get("reason", ""))
        fala, le = self.bash("python3 scripts/crew.py tell chief 'pronta: gh pr merge 7'", "gh pr view 7", conversa="chief-pm")
        self.assertEqual((fala["feito"], le["feito"], self.bash(juntam[0])[0]["feito"]), (None, None, None))

    def test_a_trava_vale_para_o_chief_de_frente(self):
        espera, = self.bash(ESPERAS["sleep solto"], conversa="chief-conteudo")
        self.assertTrue(espera["feito"]["block"])

    def test_recusa_juntar_pr_por_atalho(self):
        for nome, saida in zip(ATALHOS, self.bash(*ATALHOS.values()), strict=True):
            with self.subTest(nome):
                self.assertTrue((saida["feito"] or {}).get("block"))
                self.assertIn("crew.py mesclar", saida["feito"]["reason"])
        self.assertIsNone(self.bash(ATALHOS["em duas linhas"], worker=True)[0]["feito"])

    def test_deixa_passar_merge_comum_e_texto_sobre_atalho(self):
        for nome, saida in zip(MERGES_LIVRES, self.bash(*MERGES_LIVRES.values()), strict=True):
            with self.subTest(nome):
                self.assertIsNone(saida["feito"])

    def test_corta_em_dois_minutos_e_respeita_teto_menor(self):
        eventos = [dict(toolName="bash", input=dict(command="date", **extra)) for extra in ({}, dict(timeout=900), dict(timeout=30))]
        self.assertEqual([s["input"]["timeout"] for s in self.rodar(eventos)], [120, 120, 30])

    def test_nao_mexe_em_worker_nem_em_conversa_solta_nem_em_outra_ferramenta(self):
        for opcoes in (dict(worker=True), dict(conversa="teste-solto")):
            with self.subTest(opcoes):
                saida = self.bash("sleep 600", **opcoes)[0]
                self.assertIsNone(saida["feito"])
                self.assertNotIn("timeout", saida["input"])
        self.assertEqual(self.rodar([dict(toolName="read", input=dict(path="sleep 600"))])[0], dict(feito=None, input=dict(path="sleep 600")))

    def test_comando_cortado_ensina_a_saida(self):
        cortado = dict(tipo="tool_result", toolName="bash", isError=True, content=[dict(type="text", text="Command timed out after 120 seconds")])
        outro = dict(cortado, content=[dict(type="text", text="exit 1")])
        certo = dict(cortado, isError=False)
        com, sem, bom = self.rodar([cortado, outro, certo])
        self.assertIn("confira o que já foi feito", com["feito"]["content"][-1]["text"])
        self.assertIsNone(bom["feito"])
        self.assertIn("crew.py avise", com["feito"]["content"][-1]["text"])
        self.assertEqual(com["feito"]["content"][0], cortado["content"][0])
        self.assertIsNone(sem["feito"])


if __name__ == "__main__":
    unittest.main()
