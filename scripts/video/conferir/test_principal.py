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

    def test_pausa_depois_da_ancora_e_conferida_so_no_grupo_estilo(self):
        for quer, vezes in ((lambda g: g == "estilo", 1), (lambda g: g == "som", 0)):
            c = SimpleNamespace(rel=Relatorio(), parte=None, video="v.mp4", quer=quer)
            op = SimpleNamespace(prosodia=(), threads=1, ouvido=None, legendas=None, trechos_saida=None)
            with mock.patch.object(principal.ouvir, "ouvido", return_value={}), mock.patch.object(principal.ouvir, "medidas_do_ouvido", return_value={}), \
                    mock.patch.object(principal.altura, "conferir_velocidade"), mock.patch.object(principal.pausa, "conferir_pausa") as pausa:
                principal.etapa_da_fala(c, op)
            self.assertEqual(pausa.call_count, vezes)


@exige_numpy
class VarrerOMapa(unittest.TestCase):
    def varrer(self, parte, pasta):
        c = SimpleNamespace(video="v.mp4", parte=parte, op=SimpleNamespace(cache=pasta, pedacos=1))
        with mock.patch.object(principal.varredura_cena, "varrer", return_value="cena") as cena, mock.patch.object(principal.varredura, "varrer", return_value="inteira"):
            return principal.varrer_o_mapa(c, None, "sig"), cena.called

    def test_com_a_lista_de_cortes_e_o_cache_varre_por_cena(self):
        self.assertEqual(self.varrer(object(), "/tmp/x"), ("cena", True))

    def test_sem_a_lista_ou_sem_o_cache_varre_o_video_inteiro(self):
        self.assertEqual(self.varrer(None, "/tmp/x"), ("inteira", False))
        self.assertEqual(self.varrer(object(), ""), ("inteira", False))


class UltimaPalavra(unittest.TestCase):
    def test_o_grupo_regras_confere_a_ultima_palavra_e_os_outros_nao(self):
        for quer, vezes in ((lambda g: g == "regras", 1), (lambda g: g == "som", 0)):
            c = SimpleNamespace(rel=Relatorio(), parte=object(), quer=quer)
            with mock.patch.object(principal.ultima_palavra, "conferir_ultima_palavra") as medida, mock.patch.object(principal.bordas, "conferir_bordas"), \
                    mock.patch.object(principal, "conferir_originais"), mock.patch.object(principal.som, "conferir_salto"), mock.patch.object(principal.som, "conferir_emendas"), mock.patch.object(principal.corte_seco, "conferir_corte_seco"):
                principal.etapa_do_som_e_da_fala_no_corte(c)
            self.assertEqual(medida.call_count, vezes)


@exige_numpy
class SemLista(unittest.TestCase):
    def test_sem_a_lista_de_cortes_o_que_depende_dela_sai_como_nao_medido_em_cada_grupo(self):
        c = SimpleNamespace(rel=Relatorio(), quer=lambda g: True)
        principal.sem_lista_de_cortes(c)
        self.assertEqual([(i["grupo"], i["estado"]) for i in c.rel.itens], [(g, SEM) for g in ("som", "regras", "sincronia", "fala")])
        self.assertIn("--parte", c.rel.itens[0]["texto"])

    def test_grupo_nao_pedido_nao_aparece(self):
        c = SimpleNamespace(rel=Relatorio(), quer=lambda g: g == "som")
        principal.sem_lista_de_cortes(c)
        self.assertEqual([i["grupo"] for i in c.rel.itens], ["som"])
