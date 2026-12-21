import json
import unittest

from scripts.test_crew import CrewCase

LOG = "x\nERROR: test_a (scripts.test_b.C.test_a)\nFAIL: test_z (scripts.test_y.W.test_z)\n"


class MainVermelha(CrewCase):
    def setUp(self):
        super().setUp()
        self.mod = self.crew.module("crew_main_vermelha")
        self.mod.gh = self.gh
        self.conclusao = "success"
        self.chamadas = []

    def gh(self, *args):
        self.chamadas.append(args)
        if args[:2] == ("run", "list"):
            return json.dumps([dict(conclusion=self.conclusao, url="https://gh/run/9", displayTitle="Merge #9", databaseId=9)])
        return LOG

    def avisos(self):
        return [e for e in self.crew.read_events() if e["kind"].startswith("main_")]

    def passar(self, conclusao, agora):
        self.conclusao = conclusao
        self.mod.rodada(agora)

    def test_avisa_uma_vez_ao_ficar_vermelha_com_o_primeiro_teste(self):
        self.passar("failure", 1000)
        self.passar("failure", 2000)
        (aviso,) = self.avisos()
        self.assertEqual((aviso["kind"], aviso["url"], aviso["teste"]), ("main_vermelha", "https://gh/run/9", "test_a (scripts.test_b.C.test_a)"))

    def test_avisa_uma_vez_ao_voltar_a_verde(self):
        self.passar("failure", 1000)
        self.passar("success", 2000)
        self.passar("success", 3000)
        self.assertEqual([e["kind"] for e in self.avisos()], ["main_vermelha", "main_verde"])

    def test_main_verde_desde_sempre_nao_avisa(self):
        self.passar("success", 1000)
        self.assertEqual(self.avisos(), [])

    def test_so_olha_o_github_a_cada_cinco_minutos(self):
        self.passar("success", 1000)
        self.passar("failure", 1100)
        self.assertEqual(self.avisos(), [])
        self.passar("failure", 1400)
        self.assertEqual(len(self.avisos()), 1)

    def test_consulta_que_falha_tambem_espera_cinco_minutos(self):
        def quebra(*args):
            self.chamadas.append(args)
            raise self.crew.Fail("gh", "sem rede")
        self.mod.gh = quebra
        with self.assertRaises(self.crew.Fail):
            self.mod.rodada(1000)
        self.mod.rodada(1020)
        self.assertEqual(len(self.chamadas), 1)

    def test_resposta_que_nao_e_json_vira_erro_de_consulta(self):
        self.mod.gh = lambda *args: "not JSON"
        with self.assertRaises(self.crew.Fail):
            self.mod.rodada(1000)

    def test_o_chief_le_o_aviso_com_o_link(self):
        self.passar("failure", 1000)
        vigia = self.crew.module("crew_vigia")
        linhas = vigia.agrupar(self.avisos(), set(), {})
        self.assertIn("MAIN VERMELHA", linhas[0])
        self.assertIn("https://gh/run/9", linhas[0])


if __name__ == "__main__":
    unittest.main()
