import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import etiqueta
    from scripts.video.conferir.base import Relatorio


def parte(**cfg):
    cenas = {1: {"nome": "what it is"}, 2: {"nome": "what it isn't"}, 3: {"nome": "end", "sem_etiqueta": True}}
    return SimpleNamespace(cfg=cfg, cenas=cenas, pd=SimpleNamespace(ritmo=SimpleNamespace(velocidade=1.0), etiqueta=SimpleNamespace(entra_depois=0.1, sai_depois=3.1)))


@exige_numpy
class Etiqueta(unittest.TestCase):
    def esperadas(self, **cfg):
        with mock.patch.object(etiqueta, "plano", return_value=([], 0.0)), mock.patch.object(etiqueta, "inicio_das_cenas", return_value={1: 0.0, 2: 20.0, 3: 40.0}):
            return etiqueta.cenas_com_etiqueta(parte(**cfg))

    def test_numera_pela_base_e_pula_a_cena_sem_etiqueta(self):
        self.assertEqual(self.esperadas(etiqueta_base=-1), [(1, 0.0, "00  ·  WHAT IT IS"), (2, 20.0, "01  ·  WHAT IT ISN'T")])

    def test_primeira_sem_etiqueta_tira_a_primeira(self):
        self.assertEqual([e[0] for e in self.esperadas(primeira_sem_etiqueta=True)], [2])

    def conferir(self, fracoes):
        c = SimpleNamespace(parte=parte(), video="v.mp4", rel=Relatorio())
        with mock.patch.object(etiqueta, "cenas_com_etiqueta", return_value=[(1, 0.0, "01  ·  A"), (2, 20.0, "02  ·  B")]), \
                mock.patch.object(etiqueta, "fracao_roxa", side_effect=fracoes):
            etiqueta.conferir_etiqueta(c)
        return c.rel.itens[0]

    def test_etiqueta_em_toda_cena_passa(self):
        self.assertEqual(self.conferir([0.1, 0.12])["estado"], "ok")

    def test_cena_sem_a_caixa_roxa_reprova_e_diz_qual(self):
        item = self.conferir([0.1, 0.0])
        self.assertEqual(item["estado"], "falha")
        self.assertIn("cena 2", item["detalhes"][0])

    def test_sem_a_lista_de_cortes_nao_mede(self):
        c = SimpleNamespace(parte=None, video="v.mp4", rel=Relatorio())
        etiqueta.conferir_etiqueta(c)
        self.assertNotEqual(c.rel.itens[0]["estado"], "ok")

    def test_fracao_do_canto_roxo(self):
        import numpy as np
        cor = np.zeros((120, 360, 3), np.uint8)
        cor[:, :36] = (174, 62, 201)
        with mock.patch.object(etiqueta, "rodar", return_value=SimpleNamespace(stdout=cor.tobytes())):
            self.assertAlmostEqual(etiqueta.fracao_roxa("v.mp4", 1.0), 0.1, places=3)


def _assinatura():
    a = SimpleNamespace(x=68, y=800, distancia=58, traco=4, cor_traco="&H00F2BC59")
    P = parte()
    P.pd.etiqueta = SimpleNamespace(entra_depois=0.1, sai_depois=3.1, modo="assinatura", assinatura=a)
    return P


@exige_numpy
class AssinaturaNoConferir(unittest.TestCase):
    def conferir(self, fracoes):
        c = SimpleNamespace(parte=_assinatura(), video="v.mp4", rel=Relatorio())
        chamadas = []
        def medir(video, t, caixa=None, rgb=None):
            chamadas.append((caixa, rgb))
            return fracoes[len(chamadas) - 1]
        with mock.patch.object(etiqueta, "cenas_com_etiqueta", return_value=[(1, 0.0, "01  ·  A"), (2, 20.0, "02  ·  B")]), \
                mock.patch.object(etiqueta, "fracao_roxa", side_effect=medir):
            etiqueta.conferir_etiqueta(c)
        return c.rel.itens[0], chamadas

    def test_mede_o_traco_azul_na_mesma_caixa_em_toda_cena(self):
        item, chamadas = self.conferir([0.3, 0.3])
        self.assertEqual(item["estado"], "ok")
        self.assertIn("assinatura", item["nome"] if "nome" in item else str(item))
        self.assertEqual(chamadas, [([65, 854, 300, 12], [89, 188, 242])] * 2)

    def test_cena_sem_assinatura_reprova(self):
        item, _ = self.conferir([0.3, 0.05])
        self.assertEqual(item["estado"], "falha")
        self.assertIn("cena 2", item["detalhes"][0])

    def test_o_quadro_com_o_traco_azul_na_caixa(self):
        import numpy as np
        q = np.zeros((12, 300, 3), np.uint8)
        q[4:8, :] = (89, 188, 242)
        with mock.patch.object(etiqueta, "rodar", return_value=SimpleNamespace(stdout=q.tobytes())):
            f = etiqueta.fracao_roxa("v.mp4", 1.0, [65, 854, 300, 12], [89, 188, 242])
        self.assertAlmostEqual(f, 4 / 12, places=3)
        self.assertGreater(f, etiqueta.LIMITES["imagem"]["assinatura_minima"])
