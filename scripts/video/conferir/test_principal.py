import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import principal
    from scripts.video.conferir.base import SEM, Relatorio
    from scripts.video.conferir.test_mutantes import chamadas_do_corte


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


@exige_numpy
class RodadaDasExperimentais(unittest.TestCase):
    def rodar(self, experimentais, trava, experimental):
        c = SimpleNamespace(op=SimpleNamespace(experimentais=experimentais))
        fn = mock.Mock(__module__="x", __name__="f", return_value=7)
        with mock.patch.object(principal.regras, "experimental", return_value=experimental):
            return principal.checar(c, fn, c, trava=trava), fn.call_count

    def test_no_padrao_so_as_que_bloqueiam_rodam(self):
        self.assertEqual(self.rodar(False, "t", False), (7, 1))
        self.assertEqual(self.rodar(False, None, False), (7, 1))
        self.assertEqual(self.rodar(False, "t", True), (None, 0))

    def test_na_rodada_das_experimentais_so_elas_rodam(self):
        self.assertEqual(self.rodar(True, "t", True), (7, 1))
        self.assertEqual(self.rodar(True, "t", False), (None, 0))
        self.assertEqual(self.rodar(True, None, False), (None, 0))

    def test_sem_opcoes_vale_o_padrao(self):
        self.assertEqual(principal.checar(SimpleNamespace(), lambda: 1, trava=None), 1)

    def test_o_fim_de_take_so_roda_na_rodada_das_experimentais(self):
        trava = principal.SO_AVISO[0]
        self.assertEqual(self.rodar(False, trava, False), (None, 0))
        self.assertEqual(self.rodar(True, trava, False), (7, 1))

    def test_emenda_so_e_conferida_com_a_lista_o_grupo_regras_e_a_rodada_das_experimentais(self):
        regras = lambda g: g == "regras"  # noqa: E731
        with mock.patch.object(principal, "na_rodada_das_experimentais", return_value=True):
            feitas, c = chamadas_do_corte(regras)
            feitas["conferir_passadas"].assert_called_once_with(c, "imagem")
            for quer, parte in ((lambda g: g == "estilo", "lista"), (regras, None)):
                feitas, _ = chamadas_do_corte(quer, parte)
                feitas["conferir_passadas"].assert_not_called()
        feitas, _ = chamadas_do_corte(regras)
        feitas["conferir_passadas"].assert_not_called()


@exige_numpy
class LeitorDoAprovado(unittest.TestCase):
    def rodar(self, experimentais):
        c = SimpleNamespace(rel=Relatorio(), video="v.mp4", op=SimpleNamespace(experimentais=experimentais), quer=lambda g: g == "aprovado")
        lido = SimpleNamespace(problemas=["fonte que não existe"], falas=[], soltas=[], removidos=lambda: [], ouvidas={})
        with mock.patch.object(principal.aprovado, "ler", return_value=lido), mock.patch.object(principal.nada_some, "experimental", return_value=True):
            principal.etapa_do_aprovado(c, SimpleNamespace(aprovado="a.json", threads=1, ouvido=None), {"palavras": []})
        return [i["estado"] for i in c.rel.itens]

    def test_o_leitor_do_aprovado_reprova_no_padrao_e_nao_roda_nas_experimentais(self):
        self.assertEqual(self.rodar(False)[0], "falha")
        self.assertNotIn("falha", self.rodar(True))
