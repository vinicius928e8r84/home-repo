import json
import types
import unittest
from unittest import mock

from scripts.crew_rotina import MARCA
from scripts.test_crew_vigia import CINZA, VigiaCase, check, pr

SO_FALTA_REVISAO = (check("Freios", "SUCCESS"), check("Registro da PR", "FAILURE"))
REVISADO = (check("Freios", "SUCCESS"), check("Registro da PR", "SUCCESS"))
CAIU = (check("Freios", "FAILURE"), check("Registro da PR", "FAILURE"))
RODANDO = (dict(CINZA, name="Freios"),)
ACHADOS = "Registro de revisão independente\n\nVeredito: NÃO CLEAN\nHead: %s\n" % ("a" * 40)
LIMPO = ACHADOS.replace("NÃO CLEAN", "**CLEAN**")


def rascunho(numero, checks, **campos):
    return pr(numero, checks=list(checks), isDraft=True, **campos)


class Rascunhos(VigiaCase):
    def setUp(self):
        super().setUp()
        self.add_worker()
        self.modulo_dos_rascunhos = self.crew.module("crew_rascunhos")
        self.registros, self.lidas = {}, []
        self.registros_de_verdade = self.modulo_dos_rascunhos.registros
        self.modulo_dos_rascunhos.registros = self.ler_registros

    def ler_registros(self, caminho):
        self.lidas.append(caminho)
        if self.registros is None:
            raise self.crew.Fail("gh", "sem rede")
        return self.registros

    def segurar(self, alvo=None, motivo=None, soltar=False):
        return self.modulo_dos_rascunhos.comando(types.SimpleNamespace(alvo=alvo, motivo=motivo, soltar=soltar))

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

    def test_um_aviso_por_pr_mesmo_com_commit_queda_e_revisao(self):
        for head, checks in (("a", SO_FALTA_REVISAO), ("b", RODANDO), ("b", SO_FALTA_REVISAO), ("b", REVISADO), ("c", CAIU), ("d", SO_FALTA_REVISAO), ("d", REVISADO)):
            self.prs = [rascunho(12, checks, head=head * 40)]
            self.rodada(61)
            self.assertEqual(self.ditos(), ["só falta a revisão: #12 «Titulo 12»"])

    def test_registro_vermelho_de_quem_ja_foi_revisado_nao_pede_outra_revisao(self):
        self.prs = [rascunho(n, SO_FALTA_REVISAO) for n in (12, 13, 14, 15)]
        self.registros = {12: ["parabéns", ACHADOS], 13: [LIMPO], 14: [ACHADOS, LIMPO], 15: ["cita o Veredito: CLEAN no meio"]}
        self.rodada()
        self.assertEqual(self.ditos(), ["já revisada, com achados a consertar: #12 «Titulo 12»; "
                                        "já revisada com CLEAN, mas o registro não vale neste head: #13 «Titulo 13», #14 «Titulo 14»; "
                                        "só falta a revisão: #15 «Titulo 15»"])

    def test_sem_ler_os_registros_espera_em_vez_de_afirmar(self):
        self.prs, self.registros = [rascunho(12, SO_FALTA_REVISAO)], None
        self.rodada()
        self.assertEqual(self.ditos(), [])
        self.registros = {12: [ACHADOS]}
        self.rodada()
        self.assertEqual(self.ditos(), ["já revisada, com achados a consertar: #12 «Titulo 12»"])

    def test_so_le_os_registros_quando_ha_o_que_dizer(self):
        self.prs = [rascunho(12, SO_FALTA_REVISAO)]
        self.rodada()
        self.prs += [rascunho(13, SO_FALTA_REVISAO)]
        self.rodada()
        self.assertEqual(len(self.lidas), 1)

    def test_rascunho_segurado_nao_avisa_e_sai_quando_solta(self):
        self.prs = [rascunho(12, SO_FALTA_REVISAO), rascunho(13, SO_FALTA_REVISAO)]
        self.segurar("Test#12", "espera o dono")
        self.rodada()
        self.assertEqual(self.ditos(), ["só falta a revisão: #13 «Titulo 13»"])
        self.segurar("Test#12", soltar=True)
        self.rodada(61)
        self.assertEqual(self.ditos()[1:], ["só falta a revisão: #12 «Titulo 12»"])

    def test_repositorio_em_pausa_segura_todos_os_rascunhos_dele(self):
        self.prs = [rascunho(12, SO_FALTA_REVISAO)]
        self.assertEqual(self.segurar("Test", "em pausa")["segurados"]["Test"]["motivo"], "em pausa")
        self.rodada()
        self.assertEqual((self.ditos(), self.lidas), ([], []))

    def test_segurar_recusa_alvo_errado_e_falta_de_motivo(self):
        for alvo, motivo, soltar in (("Outro", "x", False), ("Test#", "x", False), ("Test#a", "x", False), ("Test", None, False), ("Test", " ", False), ("Test", None, True)):
            with self.subTest(alvo=alvo, motivo=motivo, soltar=soltar), self.assertRaises(self.crew.Fail):
                self.segurar(alvo, motivo, soltar)
        self.assertEqual(self.segurar()["segurados"], {})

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

    def test_le_os_registros_de_quem_pode_registrar_na_ordem(self):
        prs = [dict(number=12, comments=[dict(createdAt="2", body="b", authorAssociation="OWNER"), dict(createdAt="3", body="x", authorAssociation="NONE")],
                    reviews=[dict(submittedAt="1", body="a", authorAssociation="MEMBER")])]
        with mock.patch.object(self.modulo, "gh_json", lambda caminho, *args: prs):
            self.assertEqual(self.registros_de_verdade("x"), {12: ["a", "b"]})

    def test_espera_o_lote_de_rotina_em_vez_de_interromper(self):
        rotina = self.crew.module("crew_rotina")
        item = dict(kind="rascunhos_prontos", worker="Test", repo="Test", texto="Test, 1: só falta a revisão: #12")
        saiu = self.crew.module("crew_vigia").entregar(["[time] aviso automático: " + json.dumps([item])])
        self.assertTrue(rotina.pode_esperar(item))
        self.assertTrue(saiu.startswith(MARCA + "1 aviso em lote"))


if __name__ == "__main__":
    unittest.main()
