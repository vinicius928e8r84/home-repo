import json
import unittest

from scripts.crew_rotina import MARCA
from scripts.test_crew_vigia import CINZA, VigiaCase, check, pr

SO_FALTA_REVISAO = (check("Freios", "SUCCESS"), check("Registro da PR", "FAILURE"))
REVISADO = (check("Freios", "SUCCESS"), check("Registro da PR", "SUCCESS"))
CAIU = (check("Freios", "FAILURE"), check("Registro da PR", "FAILURE"))
RODANDO = (dict(CINZA, name="Freios"),)


def rascunho(numero, checks, **campos):
    return pr(numero, checks=list(checks), isDraft=True, **campos)


class Rascunhos(VigiaCase):
    def setUp(self):
        super().setUp()
        self.add_worker()

    def ditos(self):
        return [e["texto"] for e in self.events() if e["kind"] == "rascunhos_prontos"]

    def test_varios_saem_numa_linha_so_e_dizem_o_que_falta(self):
        self.prs = [rascunho(12, SO_FALTA_REVISAO), rascunho(13, REVISADO), rascunho(14, CAIU), rascunho(15, RODANDO), rascunho(16, ())]
        avisos = self.rodada()
        self.assertEqual(len(avisos), 1)
        self.assertIn("Rascunho que passou nas conferências: Test, 2: com a revisão feita: #13 «Titulo 13»; só falta a revisão: #12 «Titulo 12»", avisos[0])
        self.assertNotIn("pr_ready_review", self.kinds())

    def test_fila_grande_vai_so_com_os_numeros(self):
        self.prs = [rascunho(n, SO_FALTA_REVISAO) for n in range(1, 41)]
        self.rodada()
        self.assertEqual(len(self.ditos()), 1)
        self.assertNotIn("Titulo", self.ditos()[0])
        self.assertIn("#40", self.ditos()[0])

    def test_no_maximo_um_aviso_por_hora_sem_perder_ninguem(self):
        self.prs = [rascunho(12, SO_FALTA_REVISAO)]
        self.rodada()
        self.prs += [rascunho(13, SO_FALTA_REVISAO)]
        self.rodada()
        self.prs += [rascunho(14, SO_FALTA_REVISAO)]
        self.rodada(30)
        self.assertEqual(len(self.ditos()), 1)
        self.rodada(31)
        self.assertEqual(self.ditos()[1:], ["só falta a revisão: #13 «Titulo 13», #14 «Titulo 14»"])

    def test_o_mesmo_rascunho_so_volta_se_caiu_ou_ganhou_revisao(self):
        for head, checks, avisos in (("a", SO_FALTA_REVISAO, 1), ("b", RODANDO, 1), ("b", SO_FALTA_REVISAO, 1), ("b", REVISADO, 2), ("c", CAIU, 2), ("d", REVISADO, 3)):
            self.prs = [rascunho(12, checks, head=head * 40)]
            self.rodada(61)
            self.assertEqual(len(self.ditos()), avisos)

    def test_registro_vermelho_antigo_nao_esconde_a_revisao_ja_feita(self):
        antigo, novo = (dict(c, startedAt=quando) for c, quando in ((SO_FALTA_REVISAO[1], "2026-12-25T08:18:25Z"), (REVISADO[1], "2026-12-25T09:35:06Z")))
        self.prs = [rascunho(12, (REVISADO[0], novo, antigo))]
        self.rodada()
        self.assertEqual(self.ditos(), ["com a revisão feita: #12 «Titulo 12»"])

    def test_github_fora_do_ar_nao_repete_nem_esquece(self):
        self.prs = [rascunho(12, SO_FALTA_REVISAO)]
        self.rodada()
        self.gh_quebrado = True
        self.rodada(61)
        self.gh_quebrado = False
        self.rodada(61)
        self.assertEqual(len(self.ditos()), 1)

    def test_espera_o_lote_de_rotina_em_vez_de_interromper(self):
        rotina = self.crew.module("crew_rotina")
        item = dict(kind="rascunhos_prontos", worker="Test", repo="Test", texto="Test, 1: só falta a revisão: #12")
        saiu = self.crew.module("crew_vigia").entregar(["[time] aviso automático: " + json.dumps([item])])
        self.assertTrue(rotina.pode_esperar(item))
        self.assertTrue(saiu.startswith(MARCA + "1 aviso em lote"))


if __name__ == "__main__":
    unittest.main()
