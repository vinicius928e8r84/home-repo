import os
import unittest

from scripts import test_crew_calados as base

FALTA = "**Resultado**: feito\n\n## %s\n%s\n"


class AchadosDaRevisao(base.VigiaCase):
    def setUp(self):
        super().setUp()
        self.vigia = self.crew.module("crew_vigia")
        self.vigia.andar_a_fila = lambda: None
        self.regra = self.crew.module("crew_avisos_regra")
        with open(os.path.join(self.state, "avisos-de-rotina.ligado"), "w"):
            pass

    def destino(self, texto):
        caminho = os.path.join(self.tmp, "r.md")
        self.crew.write_text(caminho, texto)
        return self.regra.destino(dict(kind="report_written", worker="w", report=caminho), set())

    @unittest.expectedFailure
    def test_mesclada_com_worker_que_ficou_aberto_nao_cala(self):
        def recusar(_):
            raise self.crew.Fail("close", "worktree com arquivos sem commit")

        self.crew.module("crew_prs").com_pr = lambda: {"t-job"}
        self.add_worker("t-job")
        self.vigia.mesclado_com_relatorio, self.crew.cmd_close = lambda meta: True, recusar
        self.add_events([dict(kind="report_written", worker="t-job", report="r"), dict(kind="merged", worker="t-job")])
        self.rodada()
        self.assertIn("branch mesclada: t-job", self.vigia.entregar(self.avisos()))

    @unittest.expectedFailure
    def test_pergunta_com_outro_titulo_chega_na_hora(self):
        self.assertEqual(self.destino(FALTA % ("Perguntas ao dono", "A ou B?")), self.regra.HORA)

    @unittest.expectedFailure
    def test_decisao_em_falta_chega_na_hora(self):
        self.assertEqual(self.destino(FALTA % ("Falta", "A decisão D1 espera o dono: A ou B?")), self.regra.HORA)

    @unittest.expectedFailure
    def test_feito_mas_bloqueado_chega_na_hora(self):
        self.assertEqual(self.destino("**Resultado**: feito, mas bloqueado no login"), self.regra.HORA)

    @unittest.expectedFailure
    def test_falha_depois_da_rotina_do_mesmo_worker_nao_some(self):
        self.add_events([dict(kind="revisao_auto", worker="w", resultado="CLEAN em r.md"),
                         dict(kind="revisao_auto", worker="w", resultado="sem veredito, reserva liberada; abra à mão: caiu")])
        self.rodada()
        self.assertIn("sem veredito", self.vigia.entregar(self.avisos()))

    @unittest.expectedFailure
    def test_entrega_que_falha_nao_repete_o_registro(self):
        self.vigia.avisar = lambda *_: False
        self.add_events([dict(kind="handoff", worker="w")])
        self.rodada()
        self.rodada()
        self.assertEqual(len(self.crew.module("crew_calados").lidos()), 1)
