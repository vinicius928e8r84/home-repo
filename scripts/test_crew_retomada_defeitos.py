import contextlib
import io
import json
import multiprocessing
import os
import threading
import types
import unittest
from unittest import mock

from scripts.test_crew import CHIEF
from scripts.test_crew_retomar import DISCO, Base

GUARD_MATA_SEGUNDOS = 600
API = dict(type="error", message="529 overloaded_error: Overloaded")
PARADO_EM = "1970-01-12T13:00:00+00:00"


class Defeitos(Base):

    def paineis_do_worker(self):
        return [pane for pane, dados in self.herdr.panes.items() if dados["alive"] and pane != CHIEF]

    def tipos(self, nome="t-job"):
        return [evento["kind"] for evento in self.events() if evento["worker"] == nome]

    def fechar(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=True))

    def tentar_retomar(self):
        try:
            self.retomar()
        except self.crew.Fail as falha:
            return falha
        return None

    def recusa(self, falha, trecho):
        self.assertIsNotNone(falha, "a Retomada passou sem recusar")
        self.assertEqual(falha.step, "retomar")
        self.assertIn(trecho, falha.error)

    def uma_vez_ao(self, comando, fazer):
        original = self.herdr.handlers[comando]

        def handler(step, *args):
            self.herdr.handlers[comando] = original
            feito = original(step, *args)
            fazer()
            return feito

        self.herdr.handlers[comando] = handler


class ProcessoMorto(Defeitos):

    def morrer_no_meio(self):
        self.herdr.handlers[("tab", "create")] = lambda *args: os._exit(9)
        self.retomar()

    def test_o_worker_volta_a_ser_visto_quando_a_retomada_morre_no_meio(self):
        self.parado()
        self.watch()
        filho = multiprocessing.get_context("fork").Process(target=self.morrer_no_meio)
        filho.start()
        filho.join(30)
        self.assertEqual(filho.exitcode, 9)
        self.herdr.panes["w4:p1"]["alive"] = False
        self.watch()
        self.assertIn("gone", self.tipos())
        resultado = self.retomar()
        self.assertEqual(self.paineis_do_worker(), [resultado["pane"]])

    def test_a_marca_que_uma_versao_antiga_deixou_nao_esconde_o_worker(self):
        self.parado(closing="2026-11-27T10:00:00-03:00")
        self.herdr.panes["w4:p1"]["alive"] = False
        self.watch()
        self.assertIn("gone", self.tipos())

    def test_o_vigia_retoma_sozinho_o_worker_com_a_marca_antiga(self):
        self.parado(closing="2026-11-27T10:00:00-03:00")
        with open(self.meta["state_file"], "w", encoding="utf-8") as f:
            json.dump(dict(state="idle", turns=1, at=PARADO_EM, outcome=API), f)
        self.watch()
        self.assertIn("resumed", self.tipos())


class MuitasRetomadas(Defeitos):

    def setUp(self):
        super().setUp()
        self.nomes = ["t-job%d" % n for n in range(8)]
        for n, nome in enumerate(self.nomes):
            meta = self.add_worker(nome, pane="w4:p%d" % (n + 1))
            with open(meta["state_file"], "w", encoding="utf-8") as f:
                json.dump(dict(state="idle", turns=1, at=PARADO_EM, outcome=API), f)
        self.herdr.handlers[("pane", "run")] = lambda step, *args: {}

    def voltas(self, quantas):
        marcas = []
        coracao = self.crew.module("crew_coracao").Coracao
        bater = coracao.bater

        def anotar(este, chief):
            marcas.append(self.clock.now)
            bater(este, chief)

        with mock.patch.object(coracao, "bater", anotar):
            for _ in range(quantas):
                self.watch()
                marcas.append(self.clock.now)
        return max(depois - antes for antes, depois in zip(marcas, marcas[1:]))

    def tentados(self):
        return [nome for nome in self.nomes if os.path.exists(os.path.join(self.state, nome, "retomada-sozinha.json"))]

    def test_oito_retomadas_que_nao_sobem_nao_calam_o_vigia_ate_o_guard_matar(self):
        self.assertLess(self.voltas(1), GUARD_MATA_SEGUNDOS)
        self.assertTrue(self.tentados())

    def test_quem_ficou_para_a_volta_seguinte_tambem_e_retomado(self):
        self.voltas(8)
        self.assertEqual(self.tentados(), self.nomes)


class DuasRetomadas(Defeitos):

    def test_a_segunda_retomada_nao_faz_nada_e_so_um_agente_fica_na_conversa(self):
        self.parado()
        segundas = []
        self.uma_vez_ao(("tab", "create"), lambda: segundas.append(self.retomar()))
        resultado = self.retomar()
        self.assertEqual(self.paineis_do_worker(), [resultado["pane"]])
        self.assertEqual(list(self.herdr.launched), [resultado["pane"]])
        self.assertTrue(segundas[0].get("already_running"))
        self.assertEqual(self.tipos().count("resumed"), 1)

    def test_quem_esperou_a_outra_acabar_nao_reabre_por_cima(self):
        self.parado()
        antes = self.crew.read_meta("t-job")
        resultado = self.retomar()
        ler = self.crew.read_meta
        leituras = [antes]
        with mock.patch.object(self.crew, "read_meta", lambda nome: leituras.pop() if leituras else ler(nome)):
            segunda = self.retomar()
        self.assertEqual(self.paineis_do_worker(), [resultado["pane"]])
        self.assertEqual((segunda.get("already_running"), segunda["pane"]), (True, resultado["pane"]))

    def test_depois_de_uma_retomada_outra_ainda_pode_acontecer(self):
        self.parado()
        self.retomar()
        self.gravar_estado(DISCO)
        resultado = self.retomar()
        self.assertEqual(self.paineis_do_worker(), [resultado["pane"]])


class PainelVelho(Defeitos):

    def nao_fechar(self, step, *args):
        raise self.crew.Fail(step, "herdr: timed out")

    def test_painel_que_o_herdr_nao_fechou_nao_ganha_um_segundo_agente(self):
        self.parado()
        self.herdr.handlers[("pane", "close")] = self.nao_fechar
        falha = self.tentar_retomar()
        self.assertEqual(self.paineis_do_worker(), ["w4:p1"])
        self.assertEqual(self.herdr.launched, {})
        self.assertEqual(self.crew.read_meta("t-job")["pane"], "w4:p1")
        self.recusa(falha, "w4:p1")

    def test_herdr_que_diz_que_fechou_e_nao_fechou_tambem_e_recusado(self):
        self.parado()
        self.herdr.handlers[("pane", "close")] = lambda step, *args: {}
        falha = self.tentar_retomar()
        self.assertEqual(self.herdr.launched, {})
        self.recusa(falha, "w4:p1")

    def test_painel_que_ja_tinha_sumido_nao_impede_a_retomada(self):
        self.parado()
        self.herdr.panes["w4:p1"]["alive"] = False
        self.herdr.handlers[("pane", "close")] = self.nao_fechar
        resultado = self.retomar()
        self.assertEqual(self.paineis_do_worker(), [resultado["pane"]])


class SondagemDaTrava(Defeitos):

    def test_uma_sondagem_de_outro_processo_nao_passa_por_close_em_andamento(self):
        self.parado()
        troca = self.crew.module("crew_troca")
        with open(troca.arquivo("t-job", "close"), "a+b") as outra:
            self.assertTrue(self.crew.module("crew_fila").tentar_travar(outra))
            solta = threading.Timer(0.03, outra.close)
            solta.start()
            self.assertFalse(troca.fechado("t-job"))
            solta.join()


class FechadoDurante(Defeitos):

    def confere_fechado(self):
        falha = self.tentar_retomar()
        self.assertTrue(self.crew.read_meta("t-job").get("closed"), "o worker fechado voltou como aberto")
        self.assertEqual(self.paineis_do_worker(), [])
        self.assertEqual(self.crew.workers(), [])
        self.assertNotIn("resumed", self.tipos())
        self.recusa(falha, "closed")

    def test_fechado_antes_do_painel_novo_continua_fechado(self):
        self.parado()
        self.uma_vez_ao(("pane", "close"), self.fechar)
        self.confere_fechado()
        self.assertEqual(self.herdr.next_pane, 0)

    def test_fechado_enquanto_o_pi_novo_nao_sobe_diz_que_foi_fechado(self):
        self.parado()
        self.herdr.handlers[("pane", "run")] = lambda step, *args: {}
        self.uma_vez_ao(("pane", "run"), self.fechar)
        self.confere_fechado()

    def test_fechado_enquanto_o_painel_novo_abre_continua_fechado(self):
        self.parado()
        self.uma_vez_ao(("tab", "create"), self.fechar)
        self.confere_fechado()

    def test_fechado_com_o_pi_novo_no_ar_continua_fechado(self):
        self.parado()
        self.uma_vez_ao(("pane", "send-keys"), self.fechar)
        self.confere_fechado()

    def test_fechado_na_hora_de_trocar_o_modelo_continua_fechado(self):
        self.parado(type="implement", model="claude-bridge/claude-sonnet-5-5", thinking="high")
        retomada = self.crew.module("crew_retomada")
        original = retomada.trocar_vetado

        def fechar_e_trocar(meta):
            self.fechar()
            return original(meta)

        with mock.patch.object(retomada, "trocar_vetado", fechar_e_trocar):
            self.confere_fechado()
        self.assertNotIn("modelo_trocado", self.tipos())
        self.assertEqual(self.crew.read_meta("t-job")["model"], "claude-bridge/claude-sonnet-5-5")

    def test_troca_de_modelo_que_deu_certo_nao_fica_pendente(self):
        self.parado(type="implement", model="claude-bridge/claude-sonnet-5-5", thinking="high")
        self.assertIn("troca", self.retomar())
        self.assertNotIn("trocou_de", self.crew.read_meta("t-job"))

    def test_segundo_close_com_o_primeiro_em_andamento_e_recusado(self):
        self.parado()
        troca = self.crew.module("crew_troca")
        with troca.trancado("t-job", "close"), self.assertRaises(self.crew.Fail) as falha:
            troca.derrubar(types.SimpleNamespace(name="t-job", force=True))
        self.assertEqual(falha.exception.step, "close")
        self.assertFalse(self.crew.read_meta("t-job").get("closed"))

    def test_retomada_no_meio_do_close_nao_abre_painel(self):
        self.parado()
        falhas = []
        self.uma_vez_ao(("pane", "close"), lambda: falhas.append(self.tentar_retomar()))
        self.fechar()
        self.assertEqual(self.herdr.launched, {})
        self.assertTrue(self.crew.read_meta("t-job").get("closed"))
        self.recusa(falhas[0], "closed")


if __name__ == "__main__":
    unittest.main()
