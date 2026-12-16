import tempfile
import unittest
from pathlib import Path

from scripts.video import voz_congelar
from scripts.video.voz_texto import Achado


class TesteDoCongelamento(unittest.TestCase):
    def test_impressao_nao_depende_da_ordem_das_chaves(self):
        self.assertEqual(voz_congelar.impressao([{"a": 1, "b": 2}]), voz_congelar.impressao([{"b": 2, "a": 1}]))
        self.assertNotEqual(voz_congelar.impressao([{"a": 1}]), voz_congelar.impressao([{"a": 2}]))

    def test_sem_aprovacao_gravada_nao_acusa(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual(voz_congelar.conferir(str(Path(pasta) / "prosodia.json"), [{"a": 1}]), [])

    def test_aprovar_e_conferir(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = str(Path(pasta) / "prosodia.json")
            aprovado, _ = voz_congelar.aprovar(caminho, [{"a": 1}], [])
            self.assertTrue(aprovado)
            self.assertEqual(voz_congelar.conferir(caminho, [{"a": 1}]), [])
            achado = voz_congelar.conferir(caminho, [{"a": 2}])[0]
            self.assertEqual(achado.regra, "congelado")

    def test_nao_aprova_com_acusacao_de_qualquer_regra_nem_sem_entradas(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = str(Path(pasta) / "prosodia.json")
            for regra in ("prosodia", "tela", "contracao", "nunca-diria", "termo", "conversa", "duracao"):
                self.assertFalse(voz_congelar.aprovar(caminho, [{"a": 1}], [Achado("c1", regra, "x")])[0])
            self.assertFalse(voz_congelar.aprovar(caminho, [], [])[0])
            self.assertFalse(Path(voz_congelar.caminho_da_aprovacao(caminho)).exists())


if __name__ == "__main__":
    unittest.main()
