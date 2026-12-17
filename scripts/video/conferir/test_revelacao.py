import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np
    from scipy import ndimage

    from scripts.video.conferir import cursor, fantasma
    from scripts.video.conferir.base import Relatorio
    from scripts.video.conferir.test_fundo import mapa, varrer

MODELO = Path(__file__).with_name("cursor-modelo.json")


def quadro(nivel=None, caixa=(100, 100, 250, 130)):
    s = np.full((540, 960), 12, np.uint8)
    if nivel is not None:
        x0, y0, x1, y1 = caixa
        s[y0:y1, x0:x1] = nivel
    return s


def seta(base=None, y=600, x=800):
    q = mapa() if base is None else base.copy()
    q[y:y + 20, x:x + 14] = np.array(json.loads(MODELO.read_text(encoding="utf-8")), np.uint8)
    return q


def degrade():
    return np.tile(np.linspace(0, 255, 1920).astype(np.uint8), (1080, 1))


@exige_numpy
class Fantasma(unittest.TestCase):
    def achar(self, apagado, depois, espera=0, nivel_depois=200):
        f = fantasma.Fantasmas(10)
        k = 0
        for q in [quadro(40)] * apagado + [quadro()] * espera + [quadro(nivel_depois)] * depois:
            f.quadro(k, q, 12)
            k += 1
        return f.fim()

    def conferir(self, achados):
        c = SimpleNamespace(rel=Relatorio())
        fantasma.conferir_fantasma(c, {"de_mapa": 30, "fantasmas": achados})
        return c.rel.itens[0]

    def test_texto_apagado_por_2_s_que_depois_sobe_a_200_reprova(self):
        achados = self.achar(20, 5)
        self.assertEqual(len(achados), 1)
        item = self.conferir(achados)
        self.assertEqual(item["estado"], "experimental")
        self.assertIn("00:00.00–00:02.00", item["detalhes"][0])
        self.assertIn("nível 40", item["detalhes"][0])

    def test_o_mesmo_texto_por_0_5_s_e_fade_e_passa(self):
        self.assertEqual(self.achar(5, 5), [])

    def test_texto_que_nunca_sobe_e_rotulo_de_estilo_e_passa(self):
        self.assertEqual(self.achar(20, 5, nivel_depois=40), [])
        self.assertEqual(self.achar(20, 5, nivel_depois=90), [])

    def test_so_conta_a_subida_nos_10_s_seguintes(self):
        self.assertEqual(len(self.achar(20, 2, espera=95)), 1)
        self.assertEqual(self.achar(20, 2, espera=105), [])

    def test_o_limite_de_1_s(self):
        self.assertEqual(len(self.achar(10, 3)), 1)
        self.assertEqual(self.achar(9, 3), [])

    def test_texto_pequeno_demais_nao_conta(self):
        f = fantasma.Fantasmas(10)
        pequeno = (100, 100, 110, 110)
        for k, q in enumerate([quadro(40, pequeno)] * 20 + [quadro(200, pequeno)] * 3):
            f.quadro(k, q, 12)
        self.assertEqual(f.fim(), [])

    def test_o_canto_do_dono_nao_conta(self):
        f = fantasma.Fantasmas(10)
        canto = (600, 300, 750, 330)
        for k, q in enumerate([quadro(40, canto)] * 20 + [quadro(200, canto)] * 3):
            f.quadro(k, q, 12)
        self.assertEqual(f.fim(), [])

    def test_sem_quadro_de_mapa_fica_como_nao_medido(self):
        c = SimpleNamespace(rel=Relatorio())
        fantasma.conferir_fantasma(c, {"de_mapa": 0, "fantasmas": []})
        self.assertEqual(c.rel.itens[0]["estado"], "sem medida")


@exige_numpy
class Cursor(unittest.TestCase):
    def conferir(self, quadros):
        c = SimpleNamespace(rel=Relatorio())
        cursor.conferir_cursor(c, varrer(quadros))
        return c.rel.itens[0]

    def test_a_seta_pintada_num_quadro_de_mapa_reprova(self):
        item = self.conferir([mapa()] * 3 + [seta()] * 4 + [mapa()] * 3)
        self.assertEqual(item["estado"], "falha")
        self.assertIn("00:00.30–00:00.70", item["detalhes"][1])
        self.assertIn("4 de 10", item["detalhes"][0])

    def test_a_seta_num_quadro_de_camera_passa(self):
        item = self.conferir([seta(degrade())] * 3)
        self.assertNotEqual(item["estado"], "falha")

    def test_mapa_sem_seta_passa(self):
        self.assertEqual(self.conferir([mapa()] * 5)["estado"], "ok")

    def test_um_quadro_so_com_a_seta_ja_reprova(self):
        self.assertEqual(self.conferir([mapa()] * 4 + [seta()])["estado"], "falha")

    def test_a_seta_em_outro_tamanho_tambem_e_achada(self):
        base = np.array(json.loads(MODELO.read_text(encoding="utf-8")), np.float32)
        for escala in (1.12, 1.25):
            t = np.clip(ndimage.zoom(base, escala, order=1), 0, 255).astype(np.uint8)
            q = mapa()
            q[600:600 + t.shape[0], 800:800 + t.shape[1]] = t
            self.assertEqual(self.conferir([q])["estado"], "falha", escala)

    def test_mancha_branca_que_nao_e_seta_passa(self):
        q = mapa()
        q[600:620, 800:814] = 255
        self.assertEqual(self.conferir([q] * 4)["estado"], "ok")

    def test_trechos_com_lacuna_curta_viram_um_so(self):
        achados = cursor.trechos_da_seta([(0, 0), (1, 0), (4, 0), (30, 0)], 10)
        self.assertEqual(achados, [(0.0, 0.5), (3.0, 3.1)])


if __name__ == "__main__":
    unittest.main()
