import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import imagem, telas
    from scripts.video.conferir.base import Relatorio

TELAS = {"camera": {"zoom": "quadro"}, "mapa": {"zoom": "dono", "prova": {"rgb": [11, 11, 11], "caixa": [400, 6, 1600, 34], "min": 0.9}},
         "mapa cheio": {"zoom": "nenhum", "conta_como": "mapa"}, "terminal": {"zoom": "quadro", "conta_como": "terminal"}}


def peca(tela, v0, v1, zoom=1.0):
    return {"tela": tela, "v0": v0, "v1": v1, "zoom": zoom}


@exige_numpy
class Classe(unittest.TestCase):
    def quadro(self, rgb):
        import numpy as np

        q = np.zeros((imagem.ALTURA, imagem.LARGURA, 3), np.uint8)
        q[:] = rgb
        return q

    def test_fundo_do_mapa_vira_mapa_e_o_resto_camera(self):
        provas = imagem.provas_da_parte(SimpleNamespace(telas=TELAS))
        self.assertEqual(imagem.classificar(self.quadro((11, 11, 11)), provas), "mapa")
        self.assertEqual(imagem.classificar(self.quadro((200, 90, 40)), provas), "camera")

    def test_prova_sem_caixa_usa_a_caixa_padrao_do_montar(self):
        provas = imagem.provas_da_parte(SimpleNamespace(telas={"pr": {"zoom": "quadro", "prova": {"rgb": [12, 16, 22]}}}))
        self.assertEqual(imagem.classificar(self.quadro((12, 16, 22)), provas), "pr")
        self.assertEqual(imagem.classificar(self.quadro((200, 90, 40)), provas), "camera")

    def test_corridas_e_maior_parado(self):
        import numpy as np

        self.assertEqual(imagem.corridas([False, True, True, False, True], 2), [(0.5, 1.5), (2.0, 2.5)])
        im = {"taxa": 2, "mudou": np.array([0.1, 0.0, 0.0, 0.0, 0.1]), "classes": ["camera"] * 5, "brilho": np.full(5, 100.0)}
        self.assertEqual(imagem.maior_parado(im), (0.5, 2.0))
        preto, congelado = imagem.quadros_ruins({**im, "brilho": np.full(5, 1.0)})
        self.assertEqual(len(preto), 1)


@exige_numpy
class Trocas(unittest.TestCase):
    def test_esperado_junta_pecas_da_mesma_tela(self):
        P = SimpleNamespace(telas=TELAS)
        with mock.patch.object(telas, "pecas_no_video", return_value=[peca("camera", 0, 5), peca("camera", 5, 9), peca("mapa cheio", 9, 20), peca("mapa", 20, 30)]):
            self.assertEqual(telas.esperado_no_video(P), [[0, 9, "camera"], [9, 30, "mapa"]])

    def test_troca_fora_do_plano_e_achada(self):
        esperado = [[0, 9, "camera"], [9, 30, "mapa"]]
        vistas = [(0.0, "camera"), (9.2, "mapa"), (15.0, "terminal")]
        self.assertEqual(telas.trocas_fora_do_plano(vistas, esperado, 0.8), [(15.0, "terminal")])

    def test_rostos_contam_aproximacao_e_tela_cheia(self):
        P = SimpleNamespace(telas=TELAS)
        pecas = [peca("camera", 0, 5, 1.25), peca("camera", 5, 9, 1.38), peca("mapa", 9, 20), peca("mapa cheio", 20, 30), peca("camera", 30, 30.5, 1.25)]
        with mock.patch.object(telas, "pecas_no_video", return_value=pecas):
            self.assertEqual([(k, a) for k, a, _ in telas.rostos(P)], [("rosto", 0), ("cheia", 20)])

    def test_codigo_sem_zoom_reprova(self):
        P = SimpleNamespace(telas=TELAS)
        with mock.patch.object(telas, "pecas_no_video", return_value=[peca("terminal", 3, 9, 1.0), peca("terminal", 9, 12, 1.12)]):
            self.assertEqual(len(telas.codigo_sem_zoom(P)), 1)

    def test_tela_real_antes_dos_10s(self):
        P = SimpleNamespace(telas=TELAS)
        im = {"taxa": 6, "classes": ["camera"] * 100}
        c = SimpleNamespace(parte=P, rel=Relatorio())
        with mock.patch.object(telas, "pecas_no_video", return_value=[peca("camera", 0, 17), peca("mapa", 17, 30)]):
            self.assertEqual(len(telas.reais_antes_dos_10s(c, im)), 1)
            im["classes"] = ["camera"] * 20 + ["mapa"] * 80
            self.assertEqual(telas.reais_antes_dos_10s(c, im), [])


@exige_numpy
class SemLista(unittest.TestCase):
    def test_rostos_vistos_pelas_classes_do_video(self):
        im = {"taxa": 6, "classes": ["camera"] * 60 + ["mapa"] * 600 + ["camera"] * 3 + ["mapa"] * 20}
        achados = telas.rostos_vistos(im)
        self.assertEqual(achados, [["rosto", 0.0, 10.0]])

    def test_sem_a_lista_o_video_que_abre_com_a_camera_reprova_e_diz_quando_a_tela_chega(self):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        im = {"taxa": 6, "classes": ["camera"] * 90 + ["mapa"] * 30}
        achados = telas.reais_antes_dos_10s(c, im)
        self.assertEqual(len(achados), 1)
        self.assertIn("00:15.00", achados[0])


@exige_numpy
class TrocaNoTempoCerto(unittest.TestCase):
    def conferir(self, quando):
        classes = ["camera"] * quando + ["mapa"] * (40 - quando)
        c = SimpleNamespace(parte=SimpleNamespace(telas=TELAS), rel=Relatorio())
        pecas = [peca("camera", 0, 9), peca("mapa", 9, 40)]
        with mock.patch.object(telas, "pecas_no_video", return_value=pecas), mock.patch.object(telas, "regra_telas", return_value=([], [])):
            telas.conferir_telas(c, {"taxa": 1, "classes": classes})
        return c.rel.itens[0]

    def test_troca_na_hora_passa(self):
        self.assertEqual(self.conferir(9)["estado"], "ok")

    def test_troca_adiantada_ou_atrasada_demais_reprova_nas_duas_pontas(self):
        for quando in (3, 16, 25):
            item = self.conferir(quando)
            self.assertEqual(item["estado"], "falha", quando)
            self.assertTrue(any("o roteiro não pede troca aí" in d for d in item["detalhes"]))
