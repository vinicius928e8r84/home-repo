import os
import time
import types
import unittest

from scripts.test_crew_uma_revisao import Base, registro


class RecadoAoRevisor(Base):
    def setUp(self):
        super().setUp()
        self.revisar("rev-1", 5)
        self.spawn("job", "Corrija a tela")
        self.revisar("rev-2", 8)
        self.enviados = []
        self.crew.send = lambda passo, painel, texto: self.enviados.append(texto)

    def recado(self, texto="Segunda rodada, mesmas regras", palavras=None, nome="t-rev-1", revisa=None):
        return self.crew.cmd_tell(types.SimpleNamespace(name=nome, message=texto, outra_revisao_do_dono=palavras, revisa=revisa))

    def recusado(self, **campos):
        antes = len(self.enviados)
        with self.assertRaises(self.crew.Fail) as caught:
            self.recado(**campos)
        self.assertEqual(len(self.enviados), antes)
        return str(caught.exception)

    def relatorio(self, nome="t-rev-1", texto="Veredito: CLEAN", segundos=5):
        caminho = os.path.join(self.state, nome, "report.md")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(texto)
        os.utime(caminho, (time.time() + segundos,) * 2)

    def test_nova_rodada_depois_do_relatorio_e_recusada_como_no_rev_vel(self):
        self.relatorio()
        for revisa in (None, ["Test#5"], ["Test#5", "Test#7"]):
            dito = self.recusado(revisa=revisa)
            for trecho in ("t-rev-1", "regra 87", "quem confere é o chief", "--outra-revisao-do-dono"):
                self.assertIn(trecho, dito)

    def test_relatorio_parcial_nao_fecha_o_revisor(self):
        for texto in ("**Resultado**: parcial — falta a #7", "# PR\n\nResultado: parcial", "- **Veredito: PARCIAL**"):
            self.relatorio(texto=texto)
            self.assertTrue(self.recado("O head da PR mudou")["ok"], texto)
        self.relatorio(texto="**Resultado**: feito. A prova parcial da autora não vale")
        self.recusado()

    def test_quem_tem_pr_sem_veredito_no_relatorio_segue_aberto(self):
        self.recado("Some esta", revisa=["Test#17"])
        self.relatorio(texto="PR #5: CLEAN. Falta outra, #170")
        self.assertTrue(self.recado("O head mudou")["ok"])
        self.relatorio(texto="PR #5: CLEAN\nPR #17: CLEAN")
        self.recusado()

    def test_relatorio_velho_de_nome_reusado_nao_conta_como_entrega(self):
        self.relatorio(segundos=-3600)
        self.assertTrue(self.recado("O head mudou")["ok"])

    def test_pr_somada_por_recado_entra_no_livro_e_reabre_quem_ja_entregou(self):
        self.relatorio(segundos=-1)
        self.assertNotIn("aviso", self.recado("Revise também a PR #7", revisa=["Test#7"]))
        self.assertEqual(self.livro()["dono/test#7"]["worker"], "t-rev-1")
        self.assertEqual([e.get("revisa") for e in self.crew.read_events() if e["kind"] == "told"], [["Test#7"]])
        self.assertTrue(self.recado("O head da #7 mudou")["ok"])
        self.assertIn("dono/test#7", self.recusado(nome="t-rev-2", revisa=["Test#7"]))

    def test_segunda_revisao_por_recado_e_recusada_a_qualquer_worker(self):
        for nome in ("t-rev-2", "t-job"):
            self.assertIn("dono/test#5", self.recusado(texto="Revise também", nome=nome, revisa=["Test#5"]))
        self.gh.comentarios[("dono/test", 9)] = [registro()]
        self.assertIn("GitHub", self.recusado(texto="Revise", nome="t-job", revisa=["Test#9"]))

    def test_sem_o_campo_o_recado_vai_e_so_avisa(self):
        for texto in ("Revise também a PR #7", "Faça uma nova revisão da PR #7"):
            dito = self.recado(texto, nome="t-job")
            self.assertIn("--revisa dono/test#7", dito["aviso"])
        self.assertNotIn("aviso", self.recado("Corrija os achados da PR #7", nome="t-job"))
        self.assertEqual((len(self.enviados), sorted(self.livro())), (3, ["dono/test#5", "dono/test#8"]))

    def test_recado_que_nao_chega_devolve_so_a_reserva_nova(self):
        self.crew.send = lambda *a: (_ for _ in ()).throw(self.crew.Fail("prompt", "painel fora"))
        with self.assertRaises(self.crew.Fail):
            self.recado("Some a #7", revisa=["Test#5", "Test#7"])
        self.assertEqual({chave: e["worker"] for chave, e in self.livro().items()}, {"dono/test#5": "t-rev-1", "dono/test#8": "t-rev-2"})

    def test_antes_do_relatorio_o_recado_passa(self):
        self.assertTrue(self.recado("O head da PR mudou")["ok"])
        self.relatorio(texto="")
        self.assertTrue(self.recado("Pare os testes de navegador")["ok"])
        self.assertTrue(self.recado("O head da #5 mudou", revisa=["Test#5"])["ok"])
        self.assertEqual(len(self.enviados), 3)

    def test_quem_conserta_recebe_recado_mesmo_com_relatorio(self):
        self.relatorio("t-job")
        self.assertTrue(self.recado("Conserte os 3 achados da revisão", nome="t-job")["ok"])

    def test_so_as_palavras_do_dono_liberam_e_ficam_com_a_pr(self):
        self.relatorio(segundos=-1)
        self.mod.gravar_livro({"dono/test#5": dict(self.livro()["dono/test#5"], at="2026-12-24T00:00:00+00:00")})
        self.recusado(palavras="  ", revisa=["Test#5"])
        self.assertIn("--revisa dono/test#5", self.recusado(texto="De novo, PR #5", palavras="pode revisar de novo"))
        self.assertTrue(self.recado(palavras="pode revisar de novo", revisa=["Test#5"])["ok"])
        self.assertEqual([e.get("liberada") for e in self.crew.read_events() if e["kind"] == "told"], ["pode revisar de novo"])
        self.assertEqual([a["palavras"] for a in self.livro()["dono/test#5"]["autorizadas"]], ["pode revisar de novo"])
        self.assertTrue(self.recado("O head mudou")["ok"])
        self.relatorio()
        self.recusado(revisa=["Test#5"])


if __name__ == "__main__":
    unittest.main()
