import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.crew_pasta import pasta_temporaria, sem_o_time

EXTENSAO = Path(__file__).resolve().parent.parent / ".pi" / "extensions" / "crew-state.ts"
CREW = EXTENSAO.parents[2] / "scripts" / "crew.py"
HARNESS = """
const [arquivo, chamadas, mode] = process.argv.slice(1);
const handlers = {};
const { default: extensao } = await import("file:///" + arquivo.replace(/\\\\/g, "/"));
extensao({ on: (nome, fn) => { handlers[nome] = fn; } });
await handlers.session_start({}, { mode, cwd: "/", sessionManager: { getSessionId: () => "x" } });
const saida = [];
for (const evento of JSON.parse(chamadas)) saida.push((await handlers.tool_call(evento, {})) ?? null);
console.log(JSON.stringify(saida));
process.exit(0);
"""
VARREM = {
    "400 s em 24/12": "A=$(find / -path \"*/aqt/bin/python\" -not -path \"/proc/*\" 2>/dev/null | head -1); echo $A",
    "200 s, com profundidade 6": "find / -maxdepth 6 -type d -name anki 2>/dev/null | head",
    "pasta pessoal": "git status; find /home/factory -name 'voz*' -not -path '*/node_modules/*' | head",
    "pasta pessoal com til": "find ~/ -name report.md",
    "pasta pessoal por variável": "find \"$HOME\" -name x",
    "duas pastas, uma delas a raiz": "find /opt / -name x",
    "sem descer em outros discos": "find / -xdev \\( -name a -o -name b \\) 2>/dev/null",
    "limite de tempo longo": "timeout 60 find / -xdev -name x.md",
    "prioridade baixa": "nice -n 19 ionice -c3 find / -name x",
    "depois de um cd": "cd ~ && find . -name x",
    "sem pasta depois de um cd": "cd /; find -name x",
    "grep na pasta pessoal": "grep -rn token ~ | head",
    "grep com o padrão em -e": "grep -r -e token /home/factory",
    "rg na raiz": "rg -l segredo /",
    "fd na pasta pessoal": "fd voz /home/factory",
    "tamanho de tudo": "du -sh ~/* | sort -h",
    "ls de tudo": "ls -laR / | head",
    "dentro do bash -c": "bash -c 'find / -name x'",
    "dentro do ssh": "ssh vps \"find / -name x | head\"",
    "dentro de aspas": "echo \"achei: $(find / -name x)\"",
    "num laço": "for n in a b; do find / -name $n; done",
    "no heredoc do bash": "bash <<'E'\nfind / -name x\nE",
    "rg sem pasta depois do cd": "cd / && rg foo 2>/dev/null",
    "grep sem pasta depois do cd": "cd ~; grep -rn foo > /tmp/achados",
    "fd sem pasta depois do cd": "cd / && fd nome",
    "du sem pasta depois do cd": "cd ~ && du -sh",
    "ls sem pasta depois do cd": "cd / && ls -R",
    "depois de ou, que não é cano": "cd /; false || rg foo",
    "timeout longo com segunda chance": "timeout -k 5 300 find / -name x",
    "timeout longo com sinal": "timeout -s KILL 300 find / -name x",
    "timeout em minutos": "timeout 10m find / -name x",
    "padrão em -e e a raiz de pasta": "grep -rn -e / /",
    "opção com valor e a raiz de pasta": "rg -t py foo /",
    "extensão no fd": "fd -e md . ~",
    "pasta do Mac": "find /Users/$USER -name x",
}
LIVRES = {
    "numa pasta": "find /home/factory/projeto -name x",
    "na pasta do trabalho": "find . -name x; grep -rn x scripts; du -sh .",
    "até três níveis": "find ~ -maxdepth 3 -name x; fd -d 2 x ~",
    "limite de tempo curto": "timeout 20 find / -name x",
    "pela fila do que é pesado": "python3 scripts/crew.py pesado -- find / -name x",
    "volta do cd": "cd ~ && cd projeto && find . -name x",
    "pasta que outro comando diz": "cd $(git rev-parse --show-toplevel); grep -rn x .; find $(pasta) -name x; cd `pasta`; du -sh .",
    "grep de uma barra": "grep -rn / scripts; grep -n x /etc/hosts",
    "barra como padrão em -e": "grep -rn -e / src; grep -rne '~' src",
    "barra como padrão depois de opção com valor": "grep -rn -A 3 / src; grep -rn -m 1 '~' docs; rg -t py / src; rg -A 3 -g '*.py' / src",
    "timeout curto com segunda chance": "timeout -k 5 20 find / -name x; timeout -s KILL 10s du -sh ~",
    "rg no que chega pelo cano, com quebra": "cd ~; cat x 2>&1 |\n rg foo; (ls) | rg foo",
    "sem pasta, na pasta do trabalho": "rg foo; grep -rn foo 2>/dev/null; du -sh; ls -R; fd nome",
    "grep sem descer": "grep x ~/.bashrc; ls ~; ls /",
    "rg no que chega pelo cano": "cd ~; ls | rg x",
    "texto que fala disso": "python3 scripts/crew.py tell home-x \"nada de find / nem du -sh ~\"; echo 'find / -name x'",
    "nota no heredoc": "cat >> notas.md <<'E'\nfind / -name x\nE",
    "programa no heredoc": "python3 - <<'E'\nx = 1\nfind / 2\nE",
    "comentário": "ls  # find / demora",
    "arquivo por link": "ls -R ~/projeto | head; du -sh ~/projeto/*",
}


@unittest.skipUnless(shutil.which("node"), "node não está instalado")
class SemVarrerODisco(unittest.TestCase):
    def rodar(self, *eventos, crew=True, modo="tui", extensao=EXTENSAO, casa=None):
        pasta = pasta_temporaria(self, "crew-varredura-")
        env = {k: v for k, v in sem_o_time(os.environ).items() if k not in ("CREW_STATE_FILE", "HERDR_ENV", "HERDR_PANE_ID")}
        env.update(TMPDIR=pasta, TEMP=pasta, TMP=pasta)
        if casa:
            env.update(HOME=casa, USERPROFILE=casa)
        if crew:
            env["CREW_STATE_FILE"] = os.path.join(pasta, "state.json")
        feito = subprocess.run(["node", "--input-type=module", "-e", HARNESS, str(extensao), json.dumps(eventos), modo],
                               capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        return json.loads(feito.stdout.strip().splitlines()[-1])

    def bash(self, comandos, **opcoes):
        return self.rodar(*[dict(toolName="bash", input=dict(command=c)) for c in comandos], **opcoes)

    def test_recusa_quem_varre_o_disco_e_diz_a_saida(self):
        for nome, feito in zip(VARREM, self.bash(VARREM.values()), strict=True):
            with self.subTest(nome):
                self.assertTrue((feito or {}).get("block"))
                self.assertIn("timeout 20", feito["reason"])
                self.assertIn(f"python3 {CREW} pesado", feito["reason"])

    def test_a_saida_indicada_serve_para_o_comando_recusado(self):
        du, ls, rg, find = (feito["reason"] for feito in self.bash(["du -d1 ~", "ls -R /", "rg foo ~", "find / -name x"]))
        self.assertIn("timeout 20 du", du)
        self.assertIn("df -h", du)
        self.assertIn("timeout 20 ls", ls)
        self.assertIn("timeout 20 rg", rg)
        self.assertIn("-maxdepth 3", find)
        for motivo in (du, ls, rg):
            self.assertNotIn("maxdepth", motivo)

    def test_sem_o_crew_por_perto_nao_indica_um_caminho_que_nao_existe(self):
        longe = Path(pasta_temporaria(self, "crew-varredura-longe-"))
        shutil.copytree(EXTENSAO.parent / "lib", longe / "lib")
        shutil.copy(EXTENSAO, longe)
        motivo = self.bash(["find / -name x"], extensao=longe / EXTENSAO.name, casa=str(longe))[0]["reason"]
        self.assertNotIn("crew.py", motivo)
        self.assertIn("timeout 20 find", motivo)

    def test_deixa_passar_busca_com_pasta_ou_limite(self):
        for nome, feito in zip(LIVRES, self.bash(LIVRES.values()), strict=True):
            with self.subTest(nome):
                self.assertIsNone(feito)

    def test_vale_tambem_no_subagente_que_roda_fora_da_tela(self):
        self.assertTrue((self.bash(["find / -name x"], modo="json")[0] or {}).get("block"))

    def test_so_vale_para_comando_de_agente_do_crew(self):
        varre = "find / -name x"
        self.assertEqual(self.bash([varre], crew=False), [None])
        self.assertEqual(self.rodar(dict(toolName="read", input=dict(path=varre)), dict(toolName="bash", input={})), [None, None])


if __name__ == "__main__":
    unittest.main()
