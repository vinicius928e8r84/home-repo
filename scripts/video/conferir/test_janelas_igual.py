import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.conferir import cinza, fim_de_take, janelas, recorte
from scripts.video.conferir.medicao import RelatorioMedido

TAXA, QUADROS = 10, 400
SONDA = {"streams": [{"codec_type": "video", "width": 1920, "height": 1080, "duration": "40.04"}], "format": {"duration": "40.2"}}


def pacotes(mudados=()):
    return [(i / TAXA, i % 100 == 0, f"h{i}{'x' if i in mudados else ''}") for i in range(QUADROS)]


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
                with mock.patch.object(janelas, "pacotes", side_effect=[pacotes(pedido.get("velhos", ())), pacotes(pedido.get("novos", ()))]), mock.patch.object(janelas, "ler_janelas", return_value=list(pedido.get("dadas", ()))), mock.patch.object(janelas, "ler_anterior", return_value={"itens": antes}):
                    jan = janelas.abrir(SimpleNamespace(antes="a", antes_saida="s", janelas="j"), "n")
            c = contexto(jan)
            janelas.reusar(check)(c)
        return c

    def comparar(self, check, velhas, novas, **kw):
        antes = self.rodar(check, velhas).rel.itens
        incremental = self.rodar(check, novas, antes=antes, **kw)
        self.assertEqual(itens(incremental), itens(self.rodar(check, novas)))
        return incremental.rel.itens[0]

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
                self.assertEqual(janelas.mudadas_pelos_bytes("a", "n"), [(0.0, 1e9)])


if __name__ == "__main__":
    unittest.main()
