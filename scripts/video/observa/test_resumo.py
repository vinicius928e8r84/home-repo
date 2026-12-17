import os
import tempfile
import unittest

from scripts.video.observa import exemplo, resumo


class Agregar(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.partes = resumo.ler_partes(exemplo.raiz_de_exemplo(pasta.name))
        self.agregado = resumo.agregar(self.partes)

    def test_a_soma_da_etapa_traz_sessao_tokens_horas_custo_e_cota(self):
        roteiro = self.agregado[2]["etapas"]["roteiro"]
        self.assertEqual((roteiro["sessoes"], roteiro["tokens"], roteiro["horas_ia"], roteiro["custo_usd"], roteiro["custo_brl"], roteiro["cota_pct"]), (1, 500, 1.0, 5.0, 25.0, 2.0))

    def test_horas_do_dono_vem_das_linhas_de_presenca_por_etapa(self):
        self.assertEqual(self.agregado[1]["etapas"]["ensaio"]["horas_dono"], 3.0)
        self.assertEqual(self.agregado[2]["total"]["horas_dono"], 1.5)

    def test_comentarios_do_dono_e_travas_novas_contam_so_o_que_e_do_dono_e_de_trava(self):
        parte = self.partes[1] + [exemplo.comentario(1, "ia"), exemplo.regra(1, "estilo")]
        total = resumo.agregar({1: parte})[1]["total"]
        self.assertEqual((total["comentarios"], total["travas"]), (2, 1))

    def test_por_minuto_usa_a_duracao_da_ultima_versao(self):
        self.assertEqual(self.agregado[1]["minutos_prontos"], 6.0)
        self.assertEqual(self.agregado[1]["por_minuto"], {"custo_usd": round(10 / 6, 4), "horas": round(5 / 6, 3)})
        tarde = self.partes[1] + [exemplo.versao(1, 300, "2026-12-18T13:00:00+00:00")]
        self.assertEqual(resumo.agregar({1: tarde})[1]["minutos_prontos"], 5.0)

    def test_sem_versao_nao_ha_numero_por_minuto(self):
        sem = [l for l in self.partes[1] if l["tipo"] != "versao"]
        self.assertEqual(resumo.agregar({1: sem})[1]["por_minuto"], {"custo_usd": None, "horas": None})

    def test_preco_desconhecido_e_contado_a_parte(self):
        linha = exemplo.sessao(preco="desconhecido")
        del linha["custo_usd"], linha["custo_brl"]
        self.assertEqual(resumo.agregar({1: [linha]})[1]["total"]["sem_preco"], 1)


class Comparar(unittest.TestCase):
    def test_variacao_em_percentual_e_sem_base_nao_inventa(self):
        self.assertEqual(resumo.variacao(50, 100), -50.0)
        self.assertEqual(resumo.variacao(150, 100), 50.0)
        for atual, anterior in ((1, 0), (1, None), (None, 1)):
            self.assertIsNone(resumo.variacao(atual, anterior))

    def test_parte_dois_contra_a_um(self):
        with tempfile.TemporaryDirectory() as raiz:
            comparacao = resumo.comparar(resumo.agregar(resumo.ler_partes(exemplo.raiz_de_exemplo(raiz))))
        self.assertEqual(comparacao[2]["contra"], 1)
        self.assertEqual(comparacao[2]["custo_usd"], -50.0)
        self.assertEqual(comparacao[2]["comentarios"], -50.0)
        self.assertEqual(comparacao[2]["travas"], -100.0)
        self.assertNotIn(1, comparacao)


class Problemas(unittest.TestCase):
    def achar(self, linhas, pasta=1):
        return resumo.problemas({pasta: linhas})

    def test_registro_bom_nao_tem_problema(self):
        with tempfile.TemporaryDirectory() as raiz:
            self.assertEqual(resumo.problemas(resumo.ler_partes(exemplo.raiz_de_exemplo(raiz))), [])

    def test_sessao_sem_custo_e_sem_preco_desconhecido_reprova(self):
        linha = exemplo.sessao(1)
        del linha["custo_usd"]
        self.assertIn("sem custo", " ".join(self.achar([linha])))

    def test_sessao_sem_etapa_reprova(self):
        linha = exemplo.sessao(1)
        del linha["etapa"]
        self.assertTrue(self.achar([linha]))
        self.assertIn("sem etapa", " ".join(resumo.problemas_da_sessao({**linha, "etapa": ""})))

    def test_sessao_sem_parte_reprova(self):
        linha = exemplo.sessao(1)
        del linha["parte"]
        self.assertTrue(self.achar([linha]))

    def test_linha_na_pasta_errada_reprova(self):
        self.assertIn("parte-2", " ".join(self.achar([exemplo.sessao(1)], pasta=2)))

    def test_pasta_que_nao_existe_e_sem_partes(self):
        with tempfile.TemporaryDirectory() as raiz:
            self.assertEqual(resumo.ler_partes(os.path.join(raiz, "nao")), {})


if __name__ == "__main__":
    unittest.main()
