import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest import mock

from scripts.video.conferir import cinza, fim_de_take, janelas, recorte
from scripts.video.conferir.medicao import RelatorioMedido

TAXA, QUADROS = 10, 400
SONDA = {"streams": [{"codec_type": "video", "width": 1920, "height": 1080, "duration": "40.04"}], "format": {"duration": "40.2"}}


def pacotes(mudados=(), corte=0):
    return [(Fraction(i - corte, TAXA), i == corte or i % 100 == 0, f"h{i}{'x' if i in mudados else ''}", Fraction(1, TAXA)) for i in range(corte, QUADROS)]


def contexto(jan):
    return SimpleNamespace(parte=object(), rel=RelatorioMedido(), janelas=jan, video="v.mp4", sonda=lambda: SONDA, duracao=lambda: QUADROS / TAXA)


def fluxo(c, taxa, inicio=0.0, faixas=None):
    return ((k, k) for k in range(QUADROS) if faixas is None or any(de * taxa - 1 <= k < ate * taxa + 1 for de, ate in faixas))


def itens(c):
    return [{k: v for k, v in i.items() if k not in ("check", "selo")} for i in c.rel.itens]


class Igual(unittest.TestCase):
    def rodar(self, check, ruins=(), antes=None, **pedido):
        ruim = lambda y: {"reta": 60 if y in ruins else 0, "eixo": "h", "onde": [1, 2]}
        with mock.patch.multiple(recorte, dono_no_canto=lambda P: lambda k: 20 <= k < 380, medir_quadro=ruim), mock.patch.object(cinza, "quadros_do", fluxo):
            if antes is None:
                jan = None
            else:
                par = [pacotes(pedido.get("velhos", ())), pacotes(pedido.get("novos", ()), pedido.get("corte", 0))]
                with mock.patch.object(janelas, "pacotes", side_effect=par), mock.patch.object(janelas.mudou, "exibicao", return_value=[]), mock.patch.object(janelas, "ler_janelas", return_value=list(pedido.get("dadas", ()))), mock.patch.object(janelas, "ler_anterior", return_value={"itens": antes}):
                    jan = janelas.abrir(SimpleNamespace(antes="a", antes_saida="s", janelas="j"), "n")
            c = contexto(jan)
            janelas.reusar(check)(c)
        return c

    def comparar(self, check, velhas, novas, **kw):
        antes = self.rodar(check, velhas).rel.itens
        incremental = self.rodar(check, novas, antes=antes, **kw)
        self.assertEqual(itens(incremental), itens(self.rodar(check, novas)))
        return incremental.rel.itens[0]

    def test_corte_desloca_as_duas_pontas_do_aviso_sem_medir_de_novo(self):
        check = recorte.conferir_recorte
        antes = self.rodar(check, range(205, 215)).rel.itens
        novo = self.rodar(check, range(203, 213), antes=antes, corte=2)
        self.assertEqual(itens(novo), itens(self.rodar(check, range(203, 213))))
        self.assertTrue(novo.janelas.medidos)
        self.assertLess(max(b for _, b in novo.janelas.medidos), 12)

    def test_mudar_um_pacote_invalida_o_grupo_deslocado_ate_a_proxima_chave(self):
        item = self.comparar(recorte.conferir_recorte, set(), range(210, 216), corte=2, novos={204})
        self.assertTrue(item["detalhes"])

    def test_aviso_atravessa_o_corte_entao_mede_tudo(self):
        self.comparar(recorte.conferir_recorte, range(95, 105), range(99, 104), corte=2)

    def test_aviso_deslocado_para_minuto_exato_nao_mostra_60_segundos(self):
        for antigo, delta, esperado in [("01:04.10", 4.1, "01:00.00"), ("02:08.20", 8.2, "02:00.00"), ("04:16.40", 16.4, "04:00.00")]:
            with self.subTest(antigo=antigo):
                self.assertEqual(janelas.transpor(antigo, [(20, 300, delta)]), esperado)

    def test_nao_adivinha_a_numeracao_dos_trechos_deslocados(self):
        self.assertIsNone(janelas.transpor("trecho 2 (fim em 00:11.00): x", [(10, 20, 0.2)]))

    def test_grupo_duplicado_no_novo_nao_reusa_o_aviso_uma_vez_so(self):
        a = [(0, True, "x", 1)]
        with mock.patch.object(janelas, "pacotes", side_effect=[a, a + [(1, True, "x", 1)]]), mock.patch.object(janelas.mudou, "exibicao", return_value=[]):
            self.assertIsNone(janelas.mudadas_pelos_bytes("a", "b"))

    def test_deslocamento_fora_da_grade_de_amostragem_nao_reusa(self):
        a = [(Fraction(i, 30), True, str(i), Fraction(1, 30)) for i in range(5)]
        b = [(t, k, str(i + 1), d) for i, (t, k, _, d) in enumerate(a[:-1])]
        with mock.patch.object(janelas, "pacotes", side_effect=[a, b]), mock.patch.object(janelas.mudou, "exibicao", return_value=[]):
            self.assertIsNone(janelas.mudadas_pelos_bytes("a", "b"))

    def test_bytes_do_video_novo_fora_da_janela_dada_entram_na_janela(self):
        item = self.comparar(recorte.conferir_recorte, set(), set(range(99, 103)), novos={99})
        self.assertNotEqual(item["estado"], "ok")

    def test_evento_antigo_que_cruza_a_borda_da_janela_e_remedido_inteiro(self):
        ruins = set(range(80, 96))
        item = self.comparar(recorte.conferir_recorte, ruins, ruins, dadas=[(10.0, 11.0)])
        self.assertEqual(len(item["detalhes"]), 1)

    def test_a_contagem_soma_o_reaproveitado_com_o_mesmo_texto_do_completo(self):
        self.assertTrue(self.comparar(recorte.conferir_recorte, set(), set())["texto"].startswith("360 quadros"))
        trechos = [{"num": n, "t0": 3.0 + 10 * n, "t1": 9.0 + 10 * n, "tela": "camera"} for n in range(5)]
        with mock.patch.object(fim_de_take, "trechos_no_video", return_value=trechos), mock.patch.object(fim_de_take, "detectar", return_value=[]), mock.patch.object(fim_de_take, "julgar", return_value=([], [])):
            self.assertTrue(self.comparar(fim_de_take.conferir_fim_de_take, set(), set())["texto"].startswith("5 fins de trecho"))

    def test_sem_pacotes_de_um_dos_dois_videos_a_janela_e_o_video_inteiro(self):
        for par in ([None, pacotes()], [pacotes(), None]):
            with mock.patch.object(janelas, "pacotes", side_effect=par):
                self.assertIsNone(janelas.mudadas_pelos_bytes("a", "n"))


if __name__ == "__main__":
    unittest.main()
