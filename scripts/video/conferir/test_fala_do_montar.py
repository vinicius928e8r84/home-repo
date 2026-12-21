import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import fala
    from scripts.video.conferir.base import Relatorio
    from scripts.video.conferir.test_fala import palavras
    from scripts.video.montar import frases_prontas

TRECHOS = [{"cena": 1, "t0": 0.0, "t1": 8.0}, {"cena": 2, "t0": 8.0, "t1": 16.0}]
AVISO = "cena 2, “Brakes matter more than prompts here.”: no corte só 0%"
FRASES = [(1, "t", "The factory keeps working while you sleep."), (2, "t", "Brakes matter more than prompts here.")]


def parte(pasta):
    pasta = Path(pasta)
    fonte = pasta / "trabalho" / "fontes" / "a"
    fonte.mkdir(parents=True)
    (fonte / "palavras.json").write_text("[]", encoding="utf-8")
    regras = SimpleNamespace(cobertura_minima=0.6, janela_minima=8, janela_por_palavra=1.5)
    return SimpleNamespace(raiz=pasta, trab=pasta / "trabalho" / "p", cfg={"cobertura_minima": 0.6}, trechos=[{"i": 0, "inicio": 1.0}],
                           pd=SimpleNamespace(regras=regras), fontes={"a": SimpleNamespace(pasta=fonte)}), fonte


@exige_numpy
class DoMontar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.P, self.fonte = parte(self.tmp.name)
        self.ouvido = {"palavras": palavras("the factory keeps working while you sleep", 0.0) + palavras("and that is all", 8.0)}

    def rodar(self):
        c = SimpleNamespace(parte=self.P, rel=Relatorio())
        with mock.patch.object(fala, "frases_do_roteiro", return_value=FRASES):
            fala.conferir_frases(c, self.ouvido)
        return c.rel.itens

    def guardar(self):
        with mock.patch.object(fala, "trechos_no_video", return_value=TRECHOS):
            frases_prontas.guardar(self.P, [AVISO])
        self.P.__dict__.pop("_frases_prontas", None)

    def sem_montar(self):
        with mock.patch.object(fala, "trechos_no_video", return_value=TRECHOS), mock.patch.object(fala, "regra_frases", return_value=([], [AVISO], [])):
            return self.rodar()

    def com_montar(self):
        with mock.patch.object(fala, "trechos_no_video", side_effect=AssertionError("recalculou o plano")), \
                mock.patch.object(fala, "regra_frases", side_effect=AssertionError("refez o casamento do montar")):
            return self.rodar()

    def test_ler_do_montar_da_o_mesmo_resultado_de_recalcular(self):
        esperado = self.sem_montar()
        self.assertEqual(esperado[1]["estado"], "aviso")
        self.P.__dict__.pop("_frases_prontas", None)
        self.guardar()
        self.assertEqual(self.com_montar(), esperado)

    def test_sem_arquivo_do_montar_recalcula(self):
        self.assertIsNone(frases_prontas.ler(self.P))
        self.assertTrue(self.sem_montar())

    def test_mudou_a_lista_de_cortes_ou_a_gravacao_recalcula(self):
        for mudar in (lambda: self.P.trechos.append({"i": 1}), lambda: (self.fonte / "palavras.json").write_text('[{"w": "x"}]', encoding="utf-8")):
            self.guardar()
            self.assertIsNotNone(frases_prontas.ler(self.P))
            self.P.__dict__.pop("_frases_prontas")
            mudar()
            self.assertIsNone(frases_prontas.ler(self.P))
            self.P.__dict__.pop("_frases_prontas")

    def test_arquivo_estragado_recalcula(self):
        self.guardar()
        (self.P.trab / frases_prontas.NOME).write_text("{", encoding="utf-8")
        self.assertIsNone(frases_prontas.ler(self.P))
