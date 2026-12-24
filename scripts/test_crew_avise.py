import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import time
import types
import unittest
from unittest import mock

from scripts import crew, crew_pasta
from scripts.test_crew import CHIEF, CrewCase

CREW = os.path.join(crew.ROOT, "scripts", "crew.py")
LIMITE = 30


class Avise(unittest.TestCase):
    def setUp(self):
        crew_pasta.ambiente_isolado(self)
        self.estado = crew_pasta.pasta_temporaria(self, "crew-avise-")
        self.antes = crew.STATE
        crew.STATE = self.estado
        self.addCleanup(setattr, crew, "STATE", self.antes)
        self.avise = crew.module("crew_avise")

    def pedir(self, *args, **ambiente):
        env = dict({n: v for n, v in os.environ.items() if n != "HERDR_PANE_ID"}, CREW_STATE_DIR=self.estado, **ambiente)
        feito = subprocess.run([sys.executable, CREW, "avise", *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=LIMITE)
        return feito.returncode, json.loads(feito.stdout)

    def caixa(self):
        try:
            with open(os.path.join(self.estado, "_chief", "chief.inbox"), encoding="utf-8") as f:
                return f.read().splitlines()
        except OSError:
            return []

    def esperar(self, pronto):
        fim = time.time() + LIMITE
        while not pronto():
            self.assertLess(time.time(), fim, "não aconteceu a tempo")
            time.sleep(0.05)

    def python(self, codigo):
        return ["--", sys.executable, "-c", codigo]

    def test_volta_na_hora_e_avisa_uma_vez_quando_acaba(self):
        porta = os.path.join(self.estado, "porta")
        codigo = "import os,time\nwhile not os.path.exists(%r): time.sleep(0.02)\nprint('42 testes ok')" % porta
        rc, dados = self.pedir("--nome", "suíte do vídeo", *self.python(codigo))
        self.assertEqual((rc, dados["ok"]), (0, True))
        self.assertEqual(self.caixa(), [])
        open(porta, "w").close()
        self.esperar(self.caixa)
        self.esperar(lambda: not self.avise.fichas())
        self.assertEqual(len(self.caixa()), 1)
        self.assertRegex(self.caixa()[0], r"^\[time\] suíte do vídeo: acabou, deu certo\. Log: /\S+$")
        self.assertNotIn("42 testes", self.caixa()[0])

    def test_falha_chega_com_o_codigo(self):
        self.pedir("--nome", "CI", *self.python("raise SystemExit(7)"))
        self.esperar(self.caixa)
        self.assertIn("CI: acabou, FALHOU (código 7)", self.caixa()[0])

    def test_comando_que_nao_existe_tambem_avisa(self):
        self.pedir("--nome", "x", "--", "comando-que-nao-existe")
        self.esperar(self.caixa)
        self.assertIn("x: não abriu", self.caixa()[0])

    def test_o_que_nao_acaba_e_cortado_com_os_filhos_e_avisado(self):
        neto = os.path.join(self.estado, "neto")
        codigo = "import subprocess,time\nn = subprocess.Popen(['sleep', '600'])\nopen(%r, 'w').write(str(n.pid))\ntime.sleep(600)" % neto
        self.pedir("--nome", "preso", "--limite", "0.1", *self.python(codigo))
        self.esperar(self.caixa)
        self.assertIn("preso: CORTADO no limite", self.caixa()[0])
        self.assertIn("Confira o que já foi feito", self.caixa()[0])
        self.esperar(lambda: self.avise.processo(int(self.ler(neto)))["nasceu"] is None)

    def soltar(self, codigo):
        _, dados = self.pedir("--nome", "merge da #12", *self.python(codigo))
        self.esperar(lambda: self.ficha().get("filho"))
        self.addCleanup(self.derrubar, self.ficha()["filho"]["pid"])
        self.avise.rodada()
        self.assertEqual(self.caixa(), [])
        self.derrubar(dados["pid"])
        return self.ficha()["filho"]["pid"]

    def ficha(self):
        return (self.avise.fichas() or [{}])[0]

    def derrubar(self, pid):
        visto = self.avise.processo(pid)
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        self.esperar(lambda: visto["nasceu"] is None or not self.avise.vivo(visto))

    def test_vigilante_morto_com_o_comando_rodando_nao_diz_morreu(self):
        filho = self.soltar("import time; time.sleep(600)")
        self.avise.rodada()
        self.avise.rodada()
        self.assertEqual(len(self.caixa()), 1)
        for trecho in ("não sei o resultado", "ainda roda (pid %d)" % filho, "Confira o que já foi feito antes de repetir"):
            self.assertIn(trecho, self.caixa()[0])
        self.assertNotIn("MORREU", self.caixa()[0])
        self.derrubar(filho)
        self.avise.rodada()
        self.avise.rodada()
        self.assertEqual(len(self.caixa()), 2)
        self.assertIn("MORREU ou acabou sem registrar o resultado", self.caixa()[1])
        self.assertIn("Confira o que já foi feito", self.caixa()[1])

    def test_numero_de_processo_reaproveitado_nao_conta_como_vivo(self):
        self.assertTrue(self.avise.vivo(self.avise.processo(os.getpid())))
        self.assertFalse(self.avise.vivo(dict(pid=os.getpid(), nasceu="1")))

    def test_processo_morto_e_nao_recolhido_nao_conta_como_vivo(self):
        filho = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        visto = self.avise.processo(filho.pid)
        self.assertTrue(self.avise.vivo(visto))
        filho.stdin.close()
        self.esperar(lambda: not self.avise.vivo(visto))
        self.assertIsNone(filho.returncode)
        filho.wait()

    def guardar_ficha(self, **campos):
        os.makedirs(self.avise.pasta(), exist_ok=True)
        ficha = dict(dict(id="a1", nome="CI", limite=90), **campos)
        self.avise.gravar(ficha)
        return ficha

    def test_o_que_nunca_abriu_avisa_depois_de_dois_minutos(self):
        self.guardar_ficha()
        self.avise.rodada()
        self.assertEqual(self.caixa(), [])
        os.utime(self.avise.caminho("a1", "json"), (0, 0))
        self.avise.rodada()
        self.assertIn("CI: não chegou a começar", self.caixa()[0])

    def test_queda_na_largada_nao_diz_que_morreu(self):
        self.guardar_ficha(vigilante=dict(pid=os.getpid(), nasceu="1"))
        self.avise.rodada()
        self.assertIn("não sei se o comando chegou a rodar", self.caixa()[0])

    def test_queda_depois_do_fim_conta_o_resultado_verdadeiro(self):
        self.guardar_ficha(vigilante=dict(pid=os.getpid(), nasceu="1"), desfecho="acabou, deu certo")
        self.avise.rodada()
        self.assertIn("CI: acabou, deu certo", self.caixa()[0])
        self.assertEqual(self.avise.fichas(), [])

    def test_quem_acabou_bem_no_meio_da_rodada_nao_vira_morte(self):
        ficha = self.guardar_ficha(vigilante=dict(pid=os.getpid(), nasceu="1"))
        os.remove(self.avise.caminho("a1", "json"))
        self.avise.conferir(ficha, time.time())
        self.assertEqual(self.caixa(), [])

    def test_caixa_sem_escrita_nao_derruba_a_rodada_nem_perde_o_aviso(self):
        self.guardar_ficha(vigilante=dict(pid=os.getpid(), nasceu="1"), desfecho="acabou, deu certo")
        with mock.patch.object(crew, "tell_chief", side_effect=OSError("caixa fora")):
            self.assertEqual(self.avise.rodada(), "caixa fora")
        self.assertIsNone(self.avise.rodada())
        self.assertEqual(len(self.caixa()), 1)

    def test_segredo_do_comando_e_da_saida_nao_chega_ao_aviso_nem_a_ficha(self):
        porta = os.path.join(self.estado, "porta")
        codigo = "import os,sys,time\nprint('token=' + sys.argv[1], flush=True)\nwhile not os.path.exists(%r): time.sleep(0.02)" % porta
        _, dados = self.pedir(*self.python(codigo), "SEGREDO123")
        self.esperar(lambda: self.ficha().get("filho") and self.ler(dados["log"]))
        self.assertIn("SEGREDO123", self.ler(dados["log"]))
        self.assertNotIn("SEGREDO", json.dumps(self.ficha()))
        self.assertEqual([oct(os.stat(p).st_mode & 0o777) for p in (self.avise.pasta(), dados["log"], self.avise.caminho(dados["id"], "json"))], ["0o700", "0o600", "0o600"])
        open(porta, "w").close()
        self.esperar(self.caixa)
        self.assertEqual(self.caixa(), ["[time] comando sem nome: acabou, deu certo. Log: %s" % dados["log"]])

    def test_pasta_que_ja_existia_aberta_e_fechada(self):
        os.makedirs(self.avise.pasta(), mode=0o775)
        self.pedir("--", "true")
        self.assertEqual(os.stat(self.avise.pasta()).st_mode & 0o777, 0o700)

    def ler(self, caminho):
        try:
            with open(caminho, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def test_mensagem_de_erro_fica_no_log(self):
        _, dados = self.pedir("--nome", "x", *self.python("raise SystemExit('quebrou aqui')"))
        self.esperar(self.caixa)
        self.assertIn("quebrou aqui", self.ler(dados["log"]))

    def test_log_de_uma_semana_sai_e_o_novo_ou_em_uso_fica(self):
        self.guardar_ficha(vigilante=self.avise.processo(os.getpid()))
        for nome, dias in (("velho", 8), ("novo", 6), ("a1", 30)):
            alvo = self.avise.caminho(nome, "log")
            open(alvo, "w").close()
            os.utime(alvo, (time.time() - dias * 86400,) * 2)
        self.avise.rodada()
        self.assertEqual(sorted(n for n in os.listdir(self.avise.pasta()) if n.endswith(".log")), ["a1.log", "novo.log"])

    def test_recusa_worker_e_pedido_vazio(self):
        self.assertEqual(self.pedir("--", "true", CREW_AGENT_NAME="home-x")[0], 1)
        self.assertEqual(self.pedir("--nome", "x")[0], 1)
        self.assertEqual(self.pedir("--limite", "0", "--", "true")[0], 1)
        self.assertEqual(self.avise.fichas(), [])


class SemWorkerAberto(CrewCase):
    def setUp(self):
        super().setUp()
        self.avise = self.crew.module("crew_avise")
        self.ligados = []
        self.crew.start_watcher = lambda painel, *a: self.ligados.append(painel) or 0
        os.environ["HERDR_PANE_ID"] = "w3:p3"

    def ficha(self):
        os.makedirs(self.avise.pasta(), exist_ok=True)
        self.avise.gravar(dict(id="a1", nome="CI", limite=90, vigilante=dict(pid=os.getpid(), nasceu="1")))

    def test_pedir_um_aviso_liga_o_vigia(self):
        self.crew.watcher_alive = lambda: False
        with mock.patch.object(self.avise, "abrir", lambda ident, cmd: 7):
            self.assertTrue(self.avise.comando(types.SimpleNamespace(executar=None, comando=["--", "true"], limite=1, nome="CI"))["ok"])
        self.assertEqual(self.ligados, ["w3:p3"])

    def test_status_e_guarda_religam_o_vigia_so_com_aviso_pendente(self):
        self.crew.watcher_alive = lambda: False
        guarda = self.crew.module("crew_coracao").guardar
        self.crew.ensure_watcher()
        guarda(0)
        self.assertEqual(self.ligados, [])
        self.ficha()
        self.crew.ensure_watcher()
        with self.assertRaises(self.crew.Fail):
            guarda(-1)
        self.assertEqual(self.ligados, ["w3:p3", "w3:p3"])

    def test_vigia_conta_a_queda_mesmo_sem_worker(self):
        self.ficha()
        self.watch()
        self.assertEqual(len([linha for linha in self.told_chief() if "não sei se o comando chegou a rodar" in linha]), 1)

    def dez_minutos(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.cmd_watch(types.SimpleNamespace(chief=CHIEF, every=700, stall=20, unstarted=4, rounds=2))

    def test_vigia_nao_vai_embora_com_aviso_pendente(self):
        self.avise.fichas = lambda: [dict(id="a1")]
        self.avise.rodada = lambda: None
        self.assertNotIn("no open workers", str(self.dez_minutos()))
        self.avise.fichas = lambda: []
        self.assertIn("no open workers", str(self.dez_minutos()))


if __name__ == "__main__":
    unittest.main()
