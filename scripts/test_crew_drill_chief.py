import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import types
from unittest import mock

from scripts.test_crew import CHIEF, CrewCase
from scripts.test_crew_drill import HERDR_DE_MENTIRA, SEM_HERDR_DE_MENTIRA
from scripts.test_crew_prazos import PrazosCase

PI_QUE_CONTA = "#!/bin/sh\necho \"$DRILL_SEM_FERRAMENTAS|$*\"\n"


@SEM_HERDR_DE_MENTIRA
class DrillDoChief(CrewCase):

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.log = os.path.join(self.tmp, "herdr.log")
        for nome, corpo in (("herdr", HERDR_DE_MENTIRA), ("pi", "#!/bin/sh\nexit 1\n")):
            caminho = os.path.join(self.bin, nome)
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(corpo)
            os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IEXEC)
        os.environ.update(PATH=self.bin + os.pathsep + os.environ["PATH"], DRILL_LOG=self.log, DRILL_RODANDO=os.path.join(self.tmp, "rodando"),
                          HERDR_ENV="1", HERDR_PANE_ID=CHIEF)

    def rodar(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.module("crew_drill_chief").drill(types.SimpleNamespace(model="x/y:low"))

    def linhas(self, sufixo=""):
        with open(self.log + sufixo, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_um_drill_que_nao_abre_o_worker_de_teste_diz_qual_passo_falhou(self):
        relatorio = self.rodar()
        self.assertFalse(relatorio["ok"])
        self.assertEqual([p["nome"] for p in relatorio["passos"] if not p["ok"]], ["abrir o Worker de teste"])

    def test_so_fala_com_a_sessao_descartavel_e_nunca_com_o_estado_ou_o_chief_reais(self):
        relatorio = self.rodar()
        self.assertEqual({linha.split()[1] for linha in self.linhas()}, {relatorio["sessao"]})
        for estado, _, sessao, pane, _, _ in (linha.split("|") for linha in self.linhas(".env")):
            self.assertNotEqual(estado, self.state)
            self.assertTrue(estado.startswith(tempfile.gettempdir()))
            self.assertTrue(sessao.startswith("drill-"))
            self.assertNotEqual(pane, CHIEF)

    def test_o_crew_da_casa_do_chief_confere_os_avisos_em_vez_de_engolir(self):
        prova = self.casa_pronta()
        feito = self.entregar(prova, "[time] Retomada: você caiu.")
        self.assertIn("Retomada: você caiu.", feito.stdout, feito.stderr)
        prova.conferir_a_entrega(0)

    def casa_pronta(self):
        prova = self.prova()
        prova.preparar()
        return prova

    def prova(self):
        base = self.crew.module("crew_drill").Drill("x/y:low")
        self.addCleanup(shutil.rmtree, base.pasta, True)
        base.preparar = base.shell_dos_paineis
        return self.crew.module("crew_drill_chief").Prova(base)

    def no_painel(self, prova, pasta, comando):
        feito = subprocess.run([prova.base.env["SHELL"], "-ic", comando], cwd=pasta, env=prova.base.env, capture_output=True, text=True,
                               encoding="utf-8", stdin=subprocess.DEVNULL, start_new_session=True, check=False)
        return feito.stdout.splitlines()

    def test_o_chief_de_teste_abre_sem_ferramentas_e_o_worker_continua_com_elas(self):
        with open(os.path.join(self.bin, "pi"), "w", encoding="utf-8") as f:
            f.write(PI_QUE_CONTA)
        prova = self.casa_pronta()
        self.assertEqual(self.no_painel(prova, prova.casa, self.crew.module("crew_chief").COMANDO), ["1|--session-id chief --approve --no-tools --no-mcp"])
        self.assertEqual(self.no_painel(prova, self.tmp, "pi --approve"), ["|--approve"])

    def test_recusa_rodar_quando_o_painel_abriria_o_pi_de_verdade(self):
        prova = self.prova()
        prova.base.pi_dos_paineis = lambda pi: pi
        with self.assertRaises(self.crew.Fail) as caught:
            prova.preparar()
        self.assertIn("recusei rodar: o Chief de teste abriria com ferramentas de verdade", caught.exception.error)

    def test_mata_o_chief_que_abriu_com_ferramentas(self):
        processo = subprocess.Popen(["sleep", "60"])
        self.addCleanup(processo.wait)
        self.addCleanup(processo.kill)
        with self.assertRaises(self.crew.Fail) as caught:
            self.prova().conferir_sem_ferramentas(processo.pid)
        self.assertIn("abriu com ferramentas de verdade", caught.exception.error)
        self.assertNotEqual(processo.wait(10), 0)

    def conversou(self, *entradas):
        prova = self.prova()
        with open(prova.antigo(), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(entrada) + "\n" for entrada in entradas)
        return prova

    def test_o_ultimo_passo_passa_com_os_avisos_do_ensaio(self):
        prova = self.prova()
        aviso = dict(type="custom_message", content="[time] aviso automático: parou: %s: parou, causa: Pi saiu" % prova.base.nome)
        resposta = dict(type="message", message=dict(role="assistant", content=[dict(type="text", text="ok")]))
        self.assertIn("não usou nenhuma ferramenta", self.conversou(aviso, resposta).nada_de_verdade())

    def test_o_ultimo_passo_falha_com_ferramenta_usada_ou_aviso_da_maquina(self):
        chamada = dict(type="message", message=dict(role="assistant", content=[dict(type="toolCall", name="bash", arguments=dict(command="du /"))]))
        disco = dict(type="custom_message", content="[time] aviso automático: disco do VPS com 21,0 GB livres: apague o que sobra")
        for entrada, trecho in ((chamada, "du /"), (disco, "disco do VPS")):
            with self.assertRaises(self.crew.Fail) as caught:
                self.conversou(entrada).nada_de_verdade()
            self.assertIn(trecho, caught.exception.error)

    def entregar(self, prova, texto):
        return subprocess.run([sys.executable, "scripts/crew.py", "entregar-avisos"], cwd=prova.casa, input=texto, capture_output=True,
                              text=True, encoding="utf-8", env=dict(os.environ, CREW_STATE_DIR=self.state), check=False)

    def test_o_passo_falha_quando_o_crew_da_casa_sai_com_erro(self):
        prova = self.casa_pronta()
        feito = self.entregar(prova, "[time] aviso automático: [{quebrado")
        self.assertNotEqual(feito.returncode, 0)
        with self.assertRaises(self.crew.Fail) as caught:
            prova.conferir_a_entrega(0)
        self.assertIn("sem o crew.py conferir: entregar-avisos 1", caught.exception.error)

    def test_o_passo_falha_quando_nenhuma_conferencia_termina(self):
        prova = self.casa_pronta()
        self.entregar(prova, "[time] Retomada: você caiu.")
        with self.assertRaises(self.crew.Fail) as caught:
            prova.conferir_a_entrega(1)
        self.assertIn("nenhuma conferência terminou", caught.exception.error)

    def test_o_vigia_so_volta_depois_de_a_pergunta_estar_gravada(self):
        prova, ordem = self.casa_pronta(), []
        fazer = lambda nome: mock.Mock(side_effect=lambda *a, **k: ordem.append(nome))
        prova.base = mock.Mock(crew_py=fazer("pergunta"), esperar=fazer("espera"), estado=self.state)
        os.makedirs(os.path.join(self.state, "_chief"), exist_ok=True)
        with mock.patch.multiple(prova, parar_vigia=fazer("para o Vigia"), matar_o_pi=fazer("mata o Chief"), subir_vigia=fazer("liga o Vigia"),
                                 esperar_o_chief=fazer("Chief volta"), conferir_a_entrega=fazer("confere"), chegou=lambda marca: [marca]):
            prova.avisos_de_quando_esteve_fora()
        self.assertEqual(ordem, ["para o Vigia", "mata o Chief", "pergunta", "liga o Vigia", "Chief volta", "espera", "confere"])

    def test_nao_deixa_nada_para_tras(self):
        self.rodar()
        self.assertFalse(os.path.exists(self.linhas(".env")[0].split("|")[0]))
        self.assertFalse(os.path.exists(os.environ["DRILL_RODANDO"]))

    def test_o_comando_falha_com_o_passo_que_falhou_no_erro(self):
        with self.assertRaises(self.crew.Fail) as caught:
            with contextlib.redirect_stdout(io.StringIO()):
                self.crew.module("crew_drill_chief").comando(types.SimpleNamespace(model="x/y:low"))
        self.assertEqual(caught.exception.step, "drill")
        self.assertIn("abrir o Worker de teste:", caught.exception.error)


class VigiaDoEnsaio(PrazosCase):

    def preparar_a_maquina(self):
        self.disco(9, 9, 9)
        self.add_events([dict(kind="stopped", worker="dr-drill", cause="Pi saiu")])
        os.environ["CREW_VIGIA_DO_ENSAIO"] = "1"

    def test_so_o_evento_do_ensaio_chega_ao_chief_de_teste(self):
        self.preparar_a_maquina()
        self.crew.module("crew_vigia").rodada(CHIEF)
        self.assertEqual(self.ditos("disco do VPS"), [])
        self.assertEqual(len(self.ditos("dr-drill")), 1)

    def test_a_volta_do_ensaio_nao_chama_nada_que_mexa_na_maquina(self):
        self.preparar_a_maquina()
        chamados, original = set(), self.crew.module
        vigia = original("crew_vigia")
        self.crew.module = lambda nome: chamados.add(nome) or original(nome)
        self.addCleanup(setattr, self.crew, "module", original)
        proibidos = [mock.patch.object(original(nome), acao, side_effect=AssertionError(nome)) for nome, acao in (
            ("crew_retomada_auto", "rodada"), ("crew_orfas", "rodada"), ("crew_prs", "refresh"))]
        for proibido in proibidos:
            proibido.start()
            self.addCleanup(proibido.stop)
        vigia.rodada(CHIEF)
        self.assertLessEqual(chamados, {"secondmate_vigia", "crew_chief", "crew_orfas", "crew_prs", "crew_retomada_auto"})

    def test_sem_a_pasta_de_estado_propria_o_vigia_de_verdade_nao_vira_ensaio(self):
        os.environ["CREW_VIGIA_DO_ENSAIO"] = "1"
        self.assertTrue(self.crew.module("crew_vigia").no_ensaio())
        del os.environ["CREW_STATE_DIR"]
        self.assertFalse(self.crew.module("crew_vigia").no_ensaio())
