import tempfile
import unittest
from pathlib import Path

from scripts.video.montar import padrao
from scripts.video.montar.base import ErroDeMontagem, caminho_de, final_video, mmss, norm, par, sem_perda
from scripts.video.montar.texto import conteudo, fim_de_frase, melhor_janela


class Base(unittest.TestCase):
    def test_par_arredonda_para_numero_par(self):
        self.assertEqual([par(1), par(2.9), par(3.1), par(1079.4)], [0, 2, 4, 1080])

    def test_mmss(self):
        self.assertEqual(mmss(75.5), "01:15.50")
        self.assertEqual(mmss(0), "00:00.00")

    def test_norm_tira_pontuacao_e_caixa(self):
        self.assertEqual(norm("Agents,"), "agents")

    def test_caminho_relativo_vai_para_a_raiz(self):
        self.assertEqual(caminho_de("/r", "partes/a.json"), Path("/r/partes/a.json"))
        self.assertEqual(caminho_de("/r", "/x/a.json"), Path("/x/a.json"))


class Padrao(unittest.TestCase):
    def setUp(self):
        self.pd = padrao.carregar()

    def test_numeros_do_padrao(self):
        self.assertEqual((self.pd.quadro.largura, self.pd.quadro.altura, self.pd.quadro.fps), (1920, 1080, 30))
        self.assertEqual(self.pd.ritmo.velocidade, 1.09)
        self.assertEqual(self.pd.ritmo.folga, 0.15)
        self.assertEqual((self.pd.ritmo.pre, self.pd.ritmo.emenda_antes), (0.10, 0.10))
        self.assertEqual((self.pd.ritmo.hesitacao_depois, self.pd.ritmo.hesitacao_antes), (0.11, 0.09))
        self.assertEqual(list(self.pd.zoom.niveis), [1.0, 1.12])
        self.assertEqual(self.pd.som.lufs_final, -14.0)

    def test_codificacao_respeita_o_limite_de_fios(self):
        self.assertLessEqual(self.pd.codificacao.fios, 2)
        self.assertLessEqual(self.pd.codificacao.fios_final, 8)
        self.assertLessEqual(self.pd.codificacao.paralelo * self.pd.codificacao.fios, 6)
        self.assertEqual(final_video(self.pd)[-2:], ["-threads", str(self.pd.codificacao.fios_final)])
        self.assertIn("-qp", sem_perda(self.pd))
        self.assertIn("-crf", final_video(self.pd))

    def test_sobrescrita_troca_so_a_chave_pedida(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "prova.json"
            arq.write_text('{"ritmo": {"pre": 0.08}}', encoding="utf-8")
            pd = padrao.carregar(arq)
        self.assertEqual((pd.ritmo.pre, pd.ritmo.folga, pd.ritmo.velocidade), (0.08, 0.15, 1.09))
        self.assertEqual(padrao.carregar().ritmo.pre, 0.10)

    def test_sobrescrita_com_chave_que_nao_existe_e_recusada(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "prova.json"
            arq.write_text('{"ritmo": {"pree": 0.08}}', encoding="utf-8")
            with self.assertRaises(ErroDeMontagem) as erro:
                padrao.carregar(arq)
        self.assertIn("ritmo.pree", str(erro.exception))

    def test_cada_carga_e_independente(self):
        self.pd.ritmo.velocidade = 2
        self.assertEqual(padrao.carregar().ritmo.velocidade, 1.09)


class Texto(unittest.TestCase):
    def test_fim_de_frase(self):
        self.assertTrue(fim_de_frase("done."))
        self.assertTrue(fim_de_frase("what?"))
        self.assertFalse(fim_de_frase("done,"))

    def test_conteudo_tira_palavras_vazias_e_acha_o_radical(self):
        self.assertEqual(conteudo("The agents are waiting"), conteudo("agent waiting"))
        self.assertEqual(conteudo("the of and"), [])

    def test_conteudo_junta_numeros(self):
        self.assertEqual(conteudo("twenty one tickets"), conteudo("21 tickets"))

    def test_melhor_janela_mede_a_cobertura(self):
        fluxo = [["a"], ["b"], ["x"], ["x"], ["c"]]
        cob, i, j = melhor_janela({"a", "b"}, fluxo, 3)
        self.assertEqual((cob, i, j), (1.0, 0, 2))
        cob, _, _ = melhor_janela({"a", "c"}, fluxo, 3)
        self.assertEqual(cob, 0.5)

    def test_texto_no_tempo_poe_em_ordem_a_palavra_que_o_whisper_comecou_antes_do_trecho(self):
        from scripts.video.montar.texto import texto_no_tempo
        ws = [{"s": 9.5, "e": 11.0, "w": "your"}, {"s": 11.0, "e": 11.6, "w": "engineer,"}]
        saida = texto_no_tempo(ws, "Don't fire your engineer,", 10.0, 12.0)
        self.assertEqual([w["w"] for w in saida], ["Don't", "fire", "your", "engineer,"])
        self.assertEqual((saida[0]["s"], saida[2]["e"], saida[3]["s"]), (10.0, 11.0, 11.0))
        self.assertTrue(all(a["s"] < b["s"] and a["e"] <= b["s"] + 1e-9 for a, b in zip(saida, saida[1:])))
        self.assertGreater(saida[2]["s"] - saida[0]["s"], 0.5)

    def test_texto_no_tempo_nao_mexe_no_que_ja_esta_em_ordem(self):
        from scripts.video.montar.texto import texto_no_tempo
        ws = [{"s": 1.0, "e": 1.4, "w": "one"}, {"s": 1.5, "e": 1.9, "w": "two"}]
        self.assertEqual(texto_no_tempo(ws, "One two", 0.9, 2.0), [{"s": 1.0, "e": 1.4, "w": "One"}, {"s": 1.5, "e": 1.9, "w": "two"}])

    def test_melhor_janela_sem_marcas(self):
        self.assertEqual(melhor_janela({"a"}, [["z"]], 5)[0], 0.0)


if __name__ == "__main__":
    unittest.main()
