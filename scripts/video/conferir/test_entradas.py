import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.conferir import entradas


class PorConvencao(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.pasta, ignore_errors=True))
        (self.pasta / "roteiro").mkdir()
        (self.pasta / "dados" / "retro-respostas").mkdir(parents=True)
        self.parte = self.pasta / "parte-1-v7.json"
        self.escrever_parte({"roteiro": "roteiro/parte-1.json"})
        patch = mock.patch.dict(os.environ, {"VIDEO_DADOS": str(self.pasta / "dados")})
        patch.start()
        self.addCleanup(patch.stop)

    def escrever_parte(self, cfg):
        self.parte.write_text(json.dumps(cfg), encoding="utf-8")

    def args(self, **extra):
        return SimpleNamespace(parte=str(self.parte), raiz=str(self.pasta), prosodia=None, soltas=None, aprovado=None, **extra)

    def test_acha_soltas_na_pasta_do_roteiro_e_aprovado_na_pasta_das_respostas(self):
        (self.pasta / "roteiro" / "soltas-parte-1.json").write_text("{}")
        (self.pasta / "dados" / "retro-respostas" / "aprovado-parte-1.json").write_text("{}")
        a = self.args()
        entradas.completar(a)
        self.assertTrue(a.soltas.endswith("roteiro/soltas-parte-1.json"))
        self.assertTrue(a.aprovado.endswith("retro-respostas/aprovado-parte-1.json"))
        self.assertIsNone(a.prosodia)

    def test_o_que_o_dono_passou_ou_a_parte_aponta_nao_e_trocado(self):
        (self.pasta / "roteiro" / "soltas-parte-1.json").write_text("{}")
        (self.pasta / "roteiro" / "prosodia-parte-1.json").write_text("{}")
        self.escrever_parte({"roteiro": "roteiro/parte-1.json", "soltas": "outro.json"})
        a = self.args()
        a.prosodia = "meu.json"
        self.assertEqual(entradas.completar(a), [])
        self.assertEqual((a.prosodia, a.soltas), ("meu.json", None))

    def test_sem_parte_ou_sem_roteiro_nao_inventa_nada(self):
        a = self.args()
        a.parte = None
        self.assertEqual(entradas.completar(a), [])
        self.escrever_parte({})
        self.assertEqual(entradas.completar(self.args()), [])


if __name__ == "__main__":
    unittest.main()
