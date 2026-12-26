import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import tempfile
import types
import unittest

from scripts.test_crew import CHIEF, CrewCase

HERDR_DE_MENTIRA = """#!/bin/bash
echo "$*" >> "$DRILL_LOG"
echo "$CREW_STATE_DIR|$CREW_REPOS|$CREW_HERDR_SESSION|$HERDR_PANE_ID|$HERDR_ENV|$XDG_CONFIG_HOME" >> "$DRILL_LOG.env"
socket="$XDG_CONFIG_HOME/herdr/sessions/$2"
shift 2
case "$1 $2" in
  "server ") mkdir -p "$socket"; touch "$socket/herdr.sock" "$DRILL_RODANDO"; while [ -e "$DRILL_RODANDO" ]; do sleep 0.2; done ;;
  "server stop") rm -f "$DRILL_RODANDO" ;;
  "workspace list") [ -e "$DRILL_RODANDO" ] && echo '{"result":{"workspaces":[]}}' ;;
  "workspace create") echo '{"result":{"root_pane":{"pane_id":"w1:p1"}}}' ;;
  "pane get") echo '{"result":{"pane":{"pane_id":"w1:p1"}}}' ;;
  *) echo "herdr de mentira: $*" >&2; exit 1 ;;
esac
"""
SEM_HERDR_DE_MENTIRA = unittest.skipIf(os.name == "nt", "o Herdr de mentira do drill é um script sh, que o Windows não executa: o drill se prova na VPS")


@SEM_HERDR_DE_MENTIRA
class Drill(CrewCase):

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.log = os.path.join(self.tmp, "herdr.log")
        herdr = os.path.join(self.bin, "herdr")
        with open(herdr, "w", encoding="utf-8") as f:
            f.write(HERDR_DE_MENTIRA)
        os.chmod(herdr, os.stat(herdr).st_mode | stat.S_IEXEC)
        pi = os.path.join(self.bin, "pi")
        with open(pi, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(pi, os.stat(pi).st_mode | stat.S_IEXEC)
        os.environ.update(PATH=self.bin + os.pathsep + os.environ["PATH"], DRILL_LOG=self.log, DRILL_RODANDO=os.path.join(self.tmp, "rodando"),
                          HERDR_ENV="1", HERDR_PANE_ID=CHIEF)

    def rodar(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.module("crew_drill").drill(types.SimpleNamespace(model="x/y:low"))

    def linhas(self, sufixo=""):
        with open(self.log + sufixo, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_o_ensaio_le_o_texto_da_resposta_do_worker(self):
        conversa = os.path.join(self.tmp, "conversa.jsonl")
        resposta = dict(role="assistant", stopReason="stop", content=[dict(type="text", text="girassol")])
        with open(conversa, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(dict(type="message", message=m), separators=(",", ":")) + "\n" for m in (dict(role="user", content=[]), resposta))
        ensaio = self.crew.module("crew_drill")
        drill = ensaio.Drill.__new__(ensaio.Drill)
        drill.meta = lambda: dict(name="t-job")
        self.crew.module("crew_retomada").arquivo_da_conversa = lambda *_: conversa
        self.assertEqual([ensaio.texto_da(m) for m in drill.respostas()], ["girassol"])

    def test_a_drill_that_cannot_open_the_test_worker_says_which_step_failed(self):
        relatorio = self.rodar()
        self.assertFalse(relatorio["ok"])
        self.assertEqual([p["nome"] for p in relatorio["passos"] if not p["ok"]], ["abrir o Worker de teste"])
        self.assertIn("a Fila não abriu a Tarefa: não abriu (", relatorio["passos"][-1]["detalhe"])

    def test_the_command_fails_with_the_failed_step_in_the_error(self):
        with self.assertRaises(self.crew.Fail) as caught:
            with contextlib.redirect_stdout(io.StringIO()):
                self.crew.module("crew_drill").comando(types.SimpleNamespace(model="x/y:low"))
        self.assertEqual(caught.exception.step, "drill")
        self.assertIn("preparar a sessão descartável: ok; abrir o Worker de teste:", caught.exception.error)

    def test_it_only_talks_to_its_own_disposable_herdr_session(self):
        relatorio = self.rodar()
        sessoes = {linha.split()[1] for linha in self.linhas()}
        self.assertEqual(sessoes, {relatorio["sessao"]})
        self.assertNotIn(relatorio["sessao"], {"default", "crew", "vps"})
        self.assertTrue(relatorio["sessao"].startswith("drill-"))

    def test_it_never_reuses_the_real_state_repos_or_chief_pane(self):
        self.rodar()
        for estado, repos, sessao, pane, _, xdg in (linha.split("|") for linha in self.linhas(".env")):
            self.assertEqual(os.path.dirname(xdg), os.path.dirname(estado))
            self.assertNotEqual(estado, self.state)
            self.assertTrue(estado.startswith(tempfile.gettempdir()))
            self.assertNotEqual(repos, os.environ["CREW_REPOS"])
            self.assertTrue(sessao.startswith("drill-"))
            self.assertNotEqual(pane, CHIEF)

    def test_it_leaves_nothing_behind(self):
        self.rodar()
        estado = self.linhas(".env")[0].split("|")[0]
        self.assertFalse(os.path.exists(estado))
        self.assertFalse(os.path.exists(os.environ["DRILL_RODANDO"]))
        self.assertEqual(os.listdir(os.path.join(self.home, "worktrees")) if os.path.isdir(os.path.join(self.home, "worktrees")) else [], [])
        self.assertTrue(any(" server stop" in " " + linha for linha in self.linhas()))

    def test_its_herdr_server_lives_in_its_own_temporary_folder_and_panes_get_the_real_config_back(self):
        self.rodar()
        xdg = self.linhas(".env")[0].split("|")[5]
        self.assertTrue(xdg.startswith(tempfile.gettempdir()))
        self.assertNotEqual(xdg, os.path.join(os.path.expanduser("~"), ".config"))


class QuebraDoBridge(CrewCase):
    ERRO = dict(role="assistant", stopReason="error", content=[], errorMessage="Session boundary 35adfb56 is absent from the transcript")
    RESPOSTA = dict(role="assistant", stopReason="stop", content=[dict(type="text", text="sigo aqui")])

    def quebrar(self, depois_da_quebra, copia="funcionou"):
        modulo = self.crew.module("crew_drill")
        prova = object.__new__(modulo.Drill)
        prova.nome, prova.copia, self.feito, self.conversa = "dr-x", None, [], [self.RESPOSTA]
        prova.meta = lambda: dict(worktree=self.tmp, pane="w1:p2")
        prova.estado_do_worker = lambda: dict(state="idle", pid=None)
        prova.herdr = lambda *args: self.feito.append("fechou")
        prova.esperar = lambda condicao, limite, o_que: None
        prova.perder_a_ponta = lambda: self.feito.append("estragou")
        prova.lembra_da_palavra = lambda: self.feito.append("perguntou")
        prova.respostas = lambda: self.conversa

        def crew_py(*args):
            self.feito.append("retomar com texto fixo" if os.path.exists(self.extensao()) else "retomar")
            if "estragou" in self.feito:
                self.conversa = self.conversa + [depois_da_quebra]
            return dict(causa="conversa quebrada no bridge" if self.ERRO in self.conversa else None, conversa="dr-x-2", copia=copia)

        prova.crew_py = crew_py
        return prova.quebrar_bridge()

    def extensao(self):
        return os.path.join(self.tmp, ".pi", "extensions", "drill-texto-fixo.ts")

    def test_faz_um_turno_com_o_texto_fixo_antes_de_quebrar(self):
        self.assertIn("Session boundary 35adfb56", self.quebrar(self.ERRO))
        self.assertEqual(self.feito[:5], ["retomar com texto fixo", "perguntou", "fechou", "estragou", "retomar com texto fixo"])

    def test_falha_quando_o_worker_responde_em_vez_de_quebrar(self):
        with self.assertRaises(self.crew.Fail) as caught:
            self.quebrar(self.RESPOSTA)
        self.assertIn("o bridge não quebrou: o Worker respondeu 'sigo aqui'", caught.exception.error)

    def test_falha_quando_a_conversa_se_perde_ou_ninguem_confirma_a_copia(self):
        for copia in ("caiu no recomeço", "sem confirmação"):
            with self.subTest(copia=copia), self.assertRaises(self.crew.Fail) as caught:
                self.quebrar(self.ERRO, copia)
            self.assertIn("a cópia da conversa dr-x-2 não serviu: " + copia, caught.exception.error)

    def test_falha_quando_o_erro_nao_e_do_bridge(self):
        with self.assertRaises(self.crew.Fail) as caught:
            self.quebrar(dict(self.ERRO, errorMessage="API Error: 529 overloaded"))
        self.assertIn("529 overloaded", caught.exception.error)

    @unittest.skipUnless(shutil.which("node"), "precisa do node")
    def test_o_texto_de_sistema_nao_depende_do_que_o_pi_montou(self):
        self.quebrar(self.ERRO)
        codigo = """const m = await import(process.argv[1]); let f; m.default({ on: (e, g) => { if (e === "before_agent_start") f = g; } });
            console.log(JSON.stringify([await f({ systemPrompt: "conectando" }), await f({ systemPrompt: "conectado" })]));"""
        feito = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", codigo, self.extensao()], capture_output=True, text=True, encoding="utf-8", check=True)
        um, outro = json.loads(feito.stdout)
        self.assertTrue(um["systemPrompt"])
        self.assertEqual(um, outro)


if __name__ == "__main__":
    unittest.main()
