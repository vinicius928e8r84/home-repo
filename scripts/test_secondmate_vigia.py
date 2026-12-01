import contextlib
import io
import os
import unittest

from scripts.test_crew_vigia import VigiaCase


class SecondmateCase(VigiaCase):
    def setUp(self):
        super().setUp()
        self.nova = self.add_worker("nova-secondmate", pane="w5:p1", repo="Nova-AI", type="secondmate", state="idle", turns=1)
        self.pm = self.add_worker("pm-secondmate", pane="w5:p2", repo="PerpetualMiner", type="secondmate", state="idle", turns=1)
        self.worker = self.add_worker("nova-t1", pane="w6:p1", repo="Nova-AI", state="idle", turns=1)
        self.vigia = self.crew.module("secondmate_vigia")

    def escrever(self, meta, texto):
        with open(meta["report"], "w", encoding="utf-8") as f:
            f.write(texto)

    def acordou(self, meta):
        return [linha for linha in self.herdr.sent.get(meta["pane"], []) if linha.startswith("[vigia]")]

    def reiniciar(self):
        del self.crew.MODULES["secondmate_vigia"]
        self.vigia = self.crew.module("secondmate_vigia")


class AcordaOCerto(SecondmateCase):
    def test_relatorio_novo_acorda_so_o_secondmate_do_projeto(self):
        self.vigia.rodada()
        self.escrever(self.worker, "**Resultado**: feito")
        self.vigia.rodada()
        self.assertEqual(len(self.acordou(self.nova)), 1)
        self.assertIn("nova-t1", self.acordou(self.nova)[0])
        self.assertIn(self.worker["report"], self.acordou(self.nova)[0])
        self.assertEqual(self.acordou(self.pm), [])

    def test_envio_que_falha_volta_na_rodada_sem_imprimir_e_tenta_de_novo(self):
        self.vigia.rodada()
        self.escrever(self.worker, "feito")
        enviar = self.crew.send

        def falhar(*argumentos):
            raise self.crew.Fail("send", "painel ocupado")
        self.crew.send = falhar
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            feito = self.vigia.rodada()
        self.crew.send = enviar
        self.assertEqual(saida.getvalue(), "")
        self.assertFalse(feito["ok"])
        self.assertEqual(feito["falhas"], [dict(worker="nova-secondmate", error="painel ocupado")])
        self.vigia.rodada()
        self.assertEqual(len(self.acordou(self.nova)), 1)

    def test_o_mesmo_relatorio_nao_acorda_duas_vezes(self):
        self.vigia.rodada()
        self.escrever(self.worker, "um")
        self.vigia.rodada()
        self.vigia.rodada()
        self.assertEqual(len(self.acordou(self.nova)), 1)

    def test_relatorio_alterado_acorda_de_novo(self):
        self.vigia.rodada()
        self.escrever(self.worker, "um")
        self.vigia.rodada()
        self.escrever(self.worker, "dois")
        self.vigia.rodada()
        self.assertEqual(len(self.acordou(self.nova)), 2)
        self.assertIn("alterado", self.acordou(self.nova)[1])

    def test_reinicio_nao_acorda_pelo_que_ja_viu(self):
        self.vigia.rodada()
        self.escrever(self.worker, "um")
        self.vigia.rodada()
        self.reiniciar()
        self.vigia.rodada()
        self.assertEqual(len(self.acordou(self.nova)), 1)

    def test_primeira_rodada_nao_despeja_o_historico(self):
        self.escrever(self.worker, "antigo")
        self.vigia.rodada()
        self.assertEqual(self.acordou(self.nova), [])

    def test_relatorio_de_projeto_sem_secondmate_nao_acorda_ninguem_e_nao_volta(self):
        cb = self.add_worker("cb-t1", pane="w6:p2", repo="cloakbrowser-perfis", state="idle", turns=1)
        self.vigia.rodada()
        self.escrever(cb, "feito")
        self.vigia.rodada()
        self.add_worker("cb-secondmate", pane="w5:p3", repo="cloakbrowser-perfis", type="secondmate", state="idle", turns=1)
        self.vigia.rodada()
        self.assertEqual(self.herdr.sent.get("w5:p3"), None)

    def test_secondmate_com_painel_fechado_nao_recebe_e_o_relatorio_fica_visto(self):
        self.vigia.rodada()
        self.herdr.panes[self.nova["pane"]]["alive"] = False
        self.escrever(self.worker, "um")
        self.vigia.rodada()
        self.assertEqual(self.acordou(self.nova), [])

    def test_relatorio_de_outro_repo_e_o_do_secondmate_sao_ignorados(self):
        outro = self.add_worker("t-x", pane="w6:p3", repo="home-repo", state="idle", turns=1)
        self.vigia.rodada()
        self.escrever(outro, "feito")
        self.escrever(self.nova, "nada")
        self.vigia.rodada()
        self.assertEqual(self.acordou(self.nova), [])

    def test_pr_pronta_para_revisao_acorda_o_secondmate(self):
        self.vigia.rodada()
        self.add_events([dict(kind="pr_ready_review", worker="nova-t1", repo="Nova-AI", number=12, head="a" * 40, title="Algo")])
        self.vigia.rodada()
        self.assertIn("PR #12 pronta para revisão", self.acordou(self.nova)[0])

    def test_muitos_itens_numa_linha_curta(self):
        self.vigia.rodada()
        self.add_events([dict(kind="pr_ready_merge", repo="Nova-AI", number=n, head="a" * 40, title="t") for n in range(10)])
        self.vigia.rodada()
        self.assertIn("e mais 4", self.acordou(self.nova)[0])


class OChiefNaoRecebe(SecondmateCase):
    def test_relatorio_do_projeto_com_secondmate_nao_acorda_o_chief(self):
        self.rodada()
        self.escrever(self.worker, "feito")
        avisos = self.rodada()
        self.assertEqual(avisos, [])
        self.assertEqual(len(self.acordou(self.nova)), 1)

    def test_sem_secondmate_o_chief_recebe_como_antes(self):
        self.herdr.panes[self.nova["pane"]]["alive"] = False
        self.rodada()
        self.escrever(self.worker, "feito")
        self.assertIn("relatório sem PR", " ".join(self.rodada()))

    def test_erros_do_worker_continuam_com_o_chief(self):
        self.rodada()
        self.add_events([dict(kind="stalled", worker="nova-t1")])
        self.assertIn("nova-t1", " ".join(self.rodada()))

    def test_pr_pronta_do_projeto_vai_ao_secondmate_e_nao_ao_chief(self):
        self.rodada()
        self.add_events([dict(kind="pr_ready_merge", worker="nova-t1", repo="Nova-AI", number=3, head="b" * 40, title="x")])
        self.assertEqual(self.rodada(), [])
        self.assertIn("PR #3", self.acordou(self.nova)[0])

    def test_vistos_ficam_em_disco(self):
        self.rodada()
        self.assertTrue(os.path.exists(os.path.join(self.state, "_secondmates", "vistos.json")))


if __name__ == "__main__":
    unittest.main()
