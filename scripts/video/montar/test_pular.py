import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar import pular


def _P(raiz):
    pd = SimpleNamespace(quadro=SimpleNamespace(fps=30), codificacao=SimpleNamespace(fios=3), som=SimpleNamespace(musica_faixa=None))
    return SimpleNamespace(pd=pd, raiz=Path(raiz), trab=Path(raiz) / "t", _plano=([{"k": 0, "n": 5}], 1.0), cfg={}, trechos=[{"texto": "oi"}], telas={}, cenas={}, fontes={})


class TestPular(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.P = _P(self.tmp.name)
        self.P.trab.mkdir()
        self.feitos = []

    def tearDown(self):
        self.tmp.cleanup()

    def rodar(self, nome="legendas", modulo="ass", com_texto=True):
        def fazer():
            self.feitos.append(nome)
            (self.P.trab / "saida.txt").write_text("x")
        pular.etapa(self.P, nome, modulo, ("saida.txt",), fazer, com_texto)

    def test_segunda_vez_sem_mudanca_pula(self):
        self.rodar()
        self.rodar()
        self.assertEqual(self.feitos, ["legendas"])

    def test_mudar_o_texto_de_um_trecho_refaz(self):
        self.rodar()
        self.P.trechos[0]["texto"] = "tchau"
        self.rodar()
        self.assertEqual(self.feitos, ["legendas", "legendas"])

    def test_texto_nao_refaz_o_som_mas_refaz_as_legendas(self):
        self.rodar("som", "som", False)
        self.rodar("legendas", "ass", True)
        self.P.trechos[0]["texto"] = "tchau"
        self.rodar("som", "som", False)
        self.rodar("legendas", "ass", True)
        self.assertEqual(self.feitos, ["som", "legendas", "legendas"])

    def test_plano_diferente_refaz_o_som(self):
        self.rodar("som", "som", False)
        self.P._plano = ([{"k": 0, "n": 6}], 1.0)
        self.rodar("som", "som", False)
        self.assertEqual(len(self.feitos), 2)

    def test_mudar_um_ajuste_refaz(self):
        self.rodar()
        self.P.pd.quadro.fps = 25
        self.rodar()
        self.assertEqual(len(self.feitos), 2)

    def test_threads_nao_refazem(self):
        self.rodar()
        self.P.pd.codificacao.fios = 9
        self.rodar()
        self.assertEqual(len(self.feitos), 1)

    def test_saida_apagada_refaz(self):
        self.rodar()
        (self.P.trab / "saida.txt").unlink()
        self.rodar()
        self.assertEqual(len(self.feitos), 2)

    def test_codigo_do_modulo_diferente_muda_a_chave(self):
        self.assertNotEqual(pular.chave(self.P, "ass", True), pular.chave(self.P, "som", True))

    def test_falha_no_meio_nao_deixa_chave(self):
        def quebra():
            raise RuntimeError
        self.rodar()
        self.P.trechos[0]["texto"] = "x"
        with self.assertRaises(RuntimeError):
            pular.etapa(self.P, "legendas", "ass", ("saida.txt",), quebra, True)
        self.rodar()
        self.assertEqual(len(self.feitos), 2)

    def test_falha_e_volta_ao_valor_antigo_refaz(self):
        def quebra():
            raise RuntimeError
        self.rodar()
        self.P.trechos[0]["texto"] = "x"
        with self.assertRaises(RuntimeError):
            pular.etapa(self.P, "legendas", "ass", ("saida.txt",), quebra, True)
        self.P.trechos[0]["texto"] = "oi"
        self.rodar()
        self.assertEqual(len(self.feitos), 2)

    def test_cfg_so_refaz_o_som_pela_musica(self):
        self.rodar("som", "som", False)
        self.rodar("legendas", "ass", True)
        self.P.cfg["titulo"] = "novo"
        self.rodar("som", "som", False)
        self.rodar("legendas", "ass", True)
        self.assertEqual(self.feitos, ["som", "legendas", "legendas"])
        self.P.cfg["musica"] = "m.mp3"
        self.rodar("som", "som", False)
        self.assertEqual(len(self.feitos), 4)

    def test_arquivo_de_entrada_trocado_refaz(self):
        pasta = Path(self.tmp.name) / "f"
        pasta.mkdir()
        (pasta / "palavras.json").write_text("[]")
        self.P.fontes = {"a": SimpleNamespace(pasta=pasta)}
        self.rodar()
        (pasta / "palavras.json").write_text("[1, 2]")
        self.rodar()
        self.assertEqual(len(self.feitos), 2)
