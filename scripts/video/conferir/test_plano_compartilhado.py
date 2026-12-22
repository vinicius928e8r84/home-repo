import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import contexto, cortes, paralelo
    from scripts.video.conferir.principal import Opcoes


@exige_numpy
class PlanoCompartilhado(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.lista = self.raiz / "parte.json"
        self.lista.write_text("{}")
        self.original = self.raiz / "fonte.mp4"
        self.original.write_bytes(b"video")
        self.cache = str(self.raiz / "cache")
        self.grupos = ("regras", "sincronia", "fundo")
        self.assinatura = self.enterContext(mock.patch.object(cortes.cache, "assinatura_do_codigo", return_value="v1"))
        self.calculo = self.enterContext(mock.patch.object(cortes, "plano", side_effect=self.calcular))
        self.enterContext(mock.patch.object(contexto, "Parte", side_effect=self.parte))

    def parte(self, *_):
        fonte = SimpleNamespace(video=self.original, pasta=self.raiz / "fonte")
        return SimpleNamespace(raiz=self.raiz, arq=self.lista, fontes={"a": fonte}, trab=self.raiz / "trabalho", trechos=[], cfg={}, pd=SimpleNamespace())

    def calcular(self, parte):
        parte.motions = [{"nome": "entrada"}]
        parte.coberturas = [{"tela": "mapa"}]
        parte._fatias_de_velocidade = ([0], [1.2], [0])
        return ([{"k": 0, "n": 30, "mot": [0]}], 1.0)

    def abrir(self, grupo="fundo", pasta=None):
        op = Opcoes(parte=str(self.lista), fase="imagem", so=(grupo,), cache=self.cache if pasta is None else pasta)
        return contexto.Conferencia("v.mp4", op).parte

    def test_plano_pronto_antes_dos_tres_grupos_e_igual_ao_calculado(self):
        from scripts.video.conferir import principal
        op = Opcoes(parte=str(self.lista), so=self.grupos, cache=self.cache)
        vistos = []

        def iniciar(jobs, *_):
            vistos.extend(jobs)
            raise StopIteration

        with mock.patch.object(paralelo, "rodar_jobs", iniciar), self.assertRaises(StopIteration):
            paralelo.conferir("v.mp4", op, None, paralelo.Sessao(self.grupos, 3))
        por = {j.nome: j for j in vistos}
        self.assertEqual(por["plano"].fase, "plano")
        self.assertEqual(por["plano"].deps, ())
        for nome in ("fundo", "telas", "sincronia"):
            self.assertIn("plano", por[nome].deps)
        self.assertNotIn("plano", por["amostra"].deps)
        principal.conferir("v.mp4", Opcoes(parte=str(self.lista), fase="plano", cache=self.cache))
        self.calculo.assert_called_once()
        referencia = self.parte()
        esperado = self.calcular(referencia)
        for grupo in self.grupos:
            parte = self.abrir(grupo)
            self.assertEqual(parte._plano, esperado)
            self.assertEqual(parte.motions, referencia.motions)
            self.assertEqual(parte.coberturas, referencia.coberturas)
            self.assertEqual(parte._fatias_de_velocidade, referencia._fatias_de_velocidade)
        self.calculo.assert_called_once()

    def test_lista_original_e_codigo_invalidam_separadamente(self):
        self.abrir()
        self.lista.write_text('{"cenas": {}}')
        self.abrir()
        self.assertEqual(self.calculo.call_count, 2)
        self.original.write_bytes(b"outro video")
        self.abrir()
        self.assertEqual(self.calculo.call_count, 3)
        self.assinatura.return_value = "v2"
        self.abrir()
        self.assertEqual(self.calculo.call_count, 4)

    def test_sem_cache_nao_le_o_plano_anterior(self):
        self.abrir()
        for _ in range(2):
            cortes.plano_da_parte(self.abrir(pasta=""))
        self.assertEqual(self.calculo.call_count, 3)
