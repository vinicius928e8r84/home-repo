import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar import clipes_herdados


def _P(raiz, cfg):
    return SimpleNamespace(cfg=cfg, trab=raiz / "trabalho" / "parte-1-v7")


class ClipesHerdados(unittest.TestCase):
    def test_peca_igual_da_versao_anterior_entra_sem_gravar(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            velha = raiz / "trabalho" / "parte-1-v6" / "clipes"
            velha.mkdir(parents=True)
            (velha / "mapa-abc.mp4").write_bytes(b"x")
            P = _P(raiz, {"versao": {"nome": "v7", "de": "parte-1-v6"}})
            (P.trab / "clipes").mkdir(parents=True)
            self.assertTrue(clipes_herdados.herdar(P, P.trab / "clipes" / "mapa-abc.mp4"))
            self.assertEqual((P.trab / "clipes" / "mapa-abc.mp4").read_bytes(), b"x")
            self.assertFalse(clipes_herdados.herdar(P, P.trab / "clipes" / "mapa-outra.mp4"))
            self.assertFalse((P.trab / "clipes" / "mapa-outra.mp4").exists())

    def test_sem_versao_anterior_nao_herda(self):
        with tempfile.TemporaryDirectory() as d:
            P = _P(Path(d), {})
            self.assertIsNone(clipes_herdados.pasta_anterior(P))
            self.assertFalse(clipes_herdados.herdar(P, P.trab / "clipes" / "a.mp4"))


if __name__ == "__main__":
    unittest.main()
