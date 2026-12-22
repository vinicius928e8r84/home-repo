import itertools
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np
    from scipy import ndimage

    from scripts.video.conferir import cursor, fantasma
    from scripts.video.conferir.base import LIMITES, Relatorio
    from scripts.video.conferir.test_fundo import mapa, varrer

MODELO = Path(__file__).with_name("cursor-modelo.json")


def quadro(nivel=None, caixa=(100, 100, 250, 130), fracao=1.0):
    s = np.full((540, 960), 12, np.uint8)
    if nivel is not None:
        x0, y0, x1, y1 = caixa
        s[y0:y1, x0:x0 + int((x1 - x0) * fracao)] = nivel
    return s


def modelo():
    return np.array(json.loads(MODELO.read_text(encoding="utf-8")), np.uint8)


def seta(base=None, y=600, x=800, forma=None):
    q = mapa() if base is None else base.copy()
    forma = modelo() if forma is None else forma
    q[y:y + forma.shape[0], x:x + forma.shape[1]] = forma
    return q


def seta_deslocada(dx):
    forma = np.full((20, 14 + dx), 12, np.uint8)
    forma[:, dx:] = modelo()
    forma[10, 1:dx + 2] = 255
    return forma


def degrade():
    return np.tile(np.linspace(0, 255, 1920).astype(np.uint8), (1080, 1))


@exige_numpy
class Fantasma(unittest.TestCase):
    def achar(self, apagado, depois, espera=0, **como):
        f = fantasma.Fantasmas(10)
        k = 0
        for q in [quadro(como.get("nivel", 40))] * apagado + [quadro()] * espera + [quadro(como.get("nivel_depois", 200), fracao=como.get("fracao", 1.0))] * depois:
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
        self.assertEqual(item["estado"], "aviso")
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

    def test_a_subida_pede_60_niveis_em_um_quarto_da_area(self):
        self.assertEqual(len(self.achar(20, 5, nivel=55, nivel_depois=115)), 1)
        self.assertEqual(self.achar(20, 5, nivel=55, nivel_depois=114), [])
        self.assertEqual(len(self.achar(20, 5, fracao=0.3)), 1)
        self.assertEqual(self.achar(20, 5, fracao=0.2), [])

    def test_a_piscada_e_experimental_e_o_fantasma_so_avisa(self):
        c = SimpleNamespace(rel=Relatorio())
        fantasma.conferir_fantasma(c, {"de_mapa": 30, "fantasmas": self.achar(20, 5), "piscadas": [{"t0": 1.0, "t1": 1.0, "px": 9000, "mediana": 3}]})
        self.assertEqual([i["estado"] for i in c.rel.itens], ["aviso", "experimental"])
        self.assertEqual(c.rel.falhas(), [])
        self.assertIn("00:01.00", c.rel.itens[1]["detalhes"][0])

    def test_sem_achado_nenhum_dos_dois_reclama(self):
        c = SimpleNamespace(rel=Relatorio())
        fantasma.conferir_fantasma(c, {"de_mapa": 30, "fantasmas": [], "piscadas": []})
        self.assertEqual([i["estado"] for i in c.rel.itens], ["ok", "ok"])

    def test_a_regra_do_registro_diz_experimental(self):
        from scripts.video import regras
        self.assertTrue(regras.experimental(fantasma.TRAVA))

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

    def test_a_lacuna_vai_ate_4_quadros_sem_seta(self):
        self.assertEqual(cursor.trechos_da_seta([(0, 0), (5, 0)], 10), [(0.0, 0.6)])
        self.assertEqual(cursor.trechos_da_seta([(0, 0), (6, 0)], 10), [(0.0, 0.1), (0.6, 0.7)])

    def test_o_limite_de_quadros_com_seta_e_comparado(self):
        quadros = [mapa()] * 2 + [seta()] * 3
        with patch.dict(LIMITES["cursor"], quadros_nenhum=3):
            self.assertEqual(self.conferir(quadros)["estado"], "ok")
            self.assertEqual(self.conferir(quadros + [seta()])["estado"], "falha")
        self.assertEqual(self.conferir(quadros)["estado"], "falha")

    def test_forma_parecida_com_a_seta_mas_espelhada_passa(self):
        self.assertEqual(self.conferir([seta(forma=modelo()[:, ::-1].copy())] * 4)["estado"], "ok")

    def test_a_seta_na_camera_no_meio_de_quadros_de_mapa_nao_conta(self):
        dado = varrer([mapa()] * 3 + [seta(degrade())] * 3)
        self.assertEqual(dado["setas"], [])
        self.assertEqual(dado["de_mapa"], 3)

    def test_a_seta_com_um_pixel_de_desvio_ainda_e_achada(self):
        self.assertEqual(self.conferir([seta(forma=seta_deslocada(1))] * 4)["estado"], "falha")
        self.assertEqual(self.conferir([seta(forma=seta_deslocada(2))] * 4)["estado"], "ok")


@exige_numpy
class LigacaoDaRevelacao(unittest.TestCase):
    def test_mutante_fantasma_junta_manchas_que_se_tocam_na_diagonal(self):
        z = np.full((540, 960), 12, np.uint8)
        z[50:90, 50:150] = 40
        z[90:130, 150:250] = 40
        achados = fantasma.candidatos(z, 12)
        self.assertEqual([(a["caixa"], a["area"]) for a in achados], [([100, 100, 500, 260], 8000)])

    def test_mutante_cursor_junta_a_ponta_que_so_toca_na_diagonal(self):
        y = np.full((540, 960), 12, np.uint8)
        y[100:100 + modelo().shape[0], 200:200 + modelo().shape[1]] = modelo()
        nota, caixa = cursor.achar_seta(y)
        self.assertGreaterEqual(nota, 0.99)
        esperado, _ = ndimage.label(y >= LIMITES["cursor"]["brilho_do_miolo"], structure=np.ones((3, 3), bool))
        tamanhos = np.bincount(esperado.ravel())[1:]
        sl = ndimage.find_objects(esperado)[int(tamanhos.argmax())]
        self.assertEqual(caixa, [sl[1].start, sl[0].start, sl[1].stop, sl[0].stop])


@exige_numpy
class SomaDaJanelaDoCursor(unittest.TestCase):
    def test_mutante_correlacoes_iguais_ao_laco_de_correlacao_em_regioes_aleatorias(self):
        folga = LIMITES["cursor"]["folga_px"]
        for escala, mod in enumerate(cursor.MODELOS):
            h, l = mod["t"].shape
            for semente in range(4):
                regiao = np.random.default_rng(10 * escala + semente).integers(0, 256, (h + 2 * folga, l + 2 * folga)).astype(np.uint8)
                vetorizado = cursor.correlacoes(regiao, mod, folga)
                for dy, dx in itertools.product(range(2 * folga + 1), repeat=2):
                    self.assertAlmostEqual(float(vetorizado[dy, dx]), cursor.correlacao(regiao, mod, dy, dx), delta=1e-5, msg=(escala, semente, dy, dx))


if __name__ == "__main__":
    unittest.main()


@exige_numpy
class Piscada(unittest.TestCase):
    def pontos(self, valores):
        return list(enumerate(valores))

    def test_pico_isolado_e_achado(self):
        achados = fantasma.isoladas(self.pontos([100] * 20 + [30000] + [100] * 20), 10)
        self.assertEqual([(a["t"], a["px"]) for a in achados], [(2.0, 30000)])

    def test_pico_em_meio_a_ruido_alto_nao_conta(self):
        self.assertEqual(fantasma.isoladas(self.pontos([20000] * 20 + [30000] + [20000] * 20), 10), [])

    def test_pico_pequeno_nao_conta(self):
        self.assertEqual(fantasma.isoladas(self.pontos([0] * 20 + [5000] + [0] * 20), 10), [])

    def test_quadro_que_pisca_e_medido_contra_os_vizinhos(self):
        a = np.full((540, 960), 12, np.uint8)
        b = a.copy()
        b[100:300, 100:300] = 60
        self.assertEqual(fantasma.piscou(a, b, a), 200 * 200 * 4)
        self.assertEqual(fantasma.piscou(a, a, a), 0)

    def test_achados_proximos_viram_um_so(self):
        juntos = fantasma.juntar_piscadas([{"t": 1.0, "px": 5, "mediana": 1}, {"t": 2.0, "px": 9, "mediana": 0}, {"t": 9.0, "px": 3, "mediana": 0}])
        self.assertEqual([(g["t0"], g["t1"], g["px"]) for g in juntos], [(1.0, 2.0, 9), (9.0, 9.0, 3)])

    def varrer(self, quadros, primeiro=0):
        f = fantasma.Fantasmas(10)
        for k, q in enumerate(quadros, primeiro):
            f.quadro(k, q, 12)
        return f.piscadas()

    def test_um_quadro_claro_no_meio_de_quadros_iguais_pisca(self):
        claro = quadro(60, (100, 100, 400, 400))
        achados = self.varrer([quadro()] * 20 + [claro] + [quadro()] * 20)
        self.assertEqual([(a["t0"], a["px"], a["mediana"]) for a in achados], [(2.0, 300 * 300 * 4, 0)])

    def test_um_quadro_escuro_entre_quadros_claros_tambem_pisca(self):
        claro = quadro(60, (100, 100, 400, 400))
        self.assertEqual(len(self.varrer([claro] * 20 + [quadro()] + [claro] * 20)), 1)

    def test_quadro_acima_do_nivel_maximo_nao_conta(self):
        self.assertEqual(self.varrer([quadro()] * 20 + [quadro(150, (100, 100, 400, 400))] + [quadro()] * 20), [])

    def test_salto_de_quadros_zera_a_vizinhanca(self):
        f = fantasma.Fantasmas(10)
        claro = quadro(60, (100, 100, 400, 400))
        for k, q in [(0, quadro()), (1, claro), (5, quadro())]:
            f.quadro(k, q, 12)
        self.assertEqual(f.piscadas(), [])

    def test_mudanca_de_cena_nao_pisca(self):
        self.assertEqual(self.varrer([quadro()] * 20 + [quadro(60, (100, 100, 400, 400))] * 21), [])

    def tres(self, ant, atual, prox):
        cheio = lambda n: np.full((540, 960), n, np.uint8)
        return fantasma.piscou(cheio(ant), cheio(atual), cheio(prox))

    def test_limites_de_nivel_da_piscada(self):
        total = 450 * 960 * 4
        self.assertEqual(self.tres(12, 14, 12), total)
        self.assertEqual(self.tres(12, 13, 12), 0)
        self.assertEqual(self.tres(12, 20, 14), 0)
        self.assertEqual(self.tres(12, 14, 13), 0)
        self.assertEqual(self.tres(12, 110, 12), total)
        self.assertEqual(self.tres(12, 111, 12), 0)
        self.assertEqual(self.tres(60, 58, 60), total)
        self.assertEqual(self.tres(60, 59, 60), 0)
        self.assertEqual(self.tres(110, 60, 110), total)
        self.assertEqual(self.tres(111, 60, 111), 0)

    def test_pico_no_limite_de_area_e_de_razao(self):
        self.assertEqual(len(fantasma.isoladas([(20, 10000)], 10)), 1)
        self.assertEqual(fantasma.isoladas([(20, 9999)], 10), [])
        self.assertEqual(len(fantasma.isoladas([(20, 11000), (30, 1000)], 10)), 1)
        self.assertEqual(fantasma.isoladas([(20, 10999), (30, 1000)], 10), [])

    def test_o_pico_maior_a_3_quadros_ou_menos_esconde_o_menor(self):
        self.assertEqual([a["t"] for a in fantasma.isoladas([(20, 30000), (23, 40000)], 10)], [2.3])

    def test_so_o_que_esta_alem_de_3_quadros_e_ate_15_conta_como_vizinho(self):
        self.assertEqual(len(fantasma.isoladas([(17, 20000), (20, 30000), (23, 20000)], 10)), 1)
        self.assertEqual(fantasma.isoladas([(20, 30000), (35, 5000)], 10), [])
        self.assertEqual(len(fantasma.isoladas([(20, 30000), (36, 5000)], 10)), 1)

    def test_a_mediana_ignora_um_vizinho_isolado_alto(self):
        achados = fantasma.isoladas([(20, 30000), (10, 0), (11, 0), (30, 50000)], 10)
        self.assertEqual([(a["t"], a["mediana"]) for a in achados if a["t"] == 2.0], [(2.0, 0)])

    def test_juntar_vale_ate_2_s_e_guarda_a_menor_mediana(self):
        juntos = fantasma.juntar_piscadas([{"t": 1.0, "px": 5, "mediana": 7}, {"t": 3.0, "px": 9, "mediana": 2}])
        self.assertEqual([(g["px"], g["mediana"]) for g in juntos], [(9, 2)])
