import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import principal
    from scripts.video.conferir.base import SEM, Relatorio


@exige_numpy
class Principal(unittest.TestCase):
    def test_palavra_forte_sem_mapa_fica_como_nao_medida(self):
        c = SimpleNamespace(rel=Relatorio())
        principal.destaque_das_fortes(c, ({}, []), (), False)
        self.assertEqual(c.rel.itens[0]["estado"], SEM)

    def test_palavra_forte_com_mapa_e_trava(self):
        c = SimpleNamespace(rel=Relatorio())
        with mock.patch.object(principal.fala, "destaque_do_mapa", return_value=["sem cor: “fast”"]):
            principal.destaque_das_fortes(c, ({}, []), ("m",), True)
        self.assertEqual(c.rel.itens[0]["estado"], "falha")

    def test_pausa_depois_da_ancora_aparece_como_a_construir_com_a_issue(self):
        c = SimpleNamespace(rel=Relatorio(), parte=None, video="v.mp4", quer=lambda g: g == "estilo")
        op = SimpleNamespace(prosodia=(), threads=1, ouvido=None, legendas=None, trechos_saida=None)
        with mock.patch.object(principal.ouvir, "ouvido", return_value={}), mock.patch.object(principal.ouvir, "medidas_do_ouvido", return_value={}), \
                mock.patch.object(principal.altura, "conferir_velocidade"):
            principal.etapa_da_fala(c, op)
        item = next(i for i in c.rel.itens if i["nome"].startswith("6 pausa"))
        self.assertEqual(item["estado"], SEM)
        self.assertIn("#208", item["texto"])
