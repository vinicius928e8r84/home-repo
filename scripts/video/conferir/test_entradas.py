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
        self.dito = []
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

    def test_existente_usa_as_soltas_da_lista_de_cortes_so_se_o_arquivo_existe(self):
        self.escrever_parte({"roteiro": "roteiro/parte-1.json", "soltas": "outras/soltas.json"})
        self.assertIsNone(entradas.existente(self.pasta, self.parte, "soltas"))
        (self.pasta / "outras").mkdir()
        (self.pasta / "outras" / "soltas.json").write_text("{}")
        self.assertEqual(entradas.existente(self.pasta, self.parte, "soltas"), self.pasta / "outras" / "soltas.json")

    def test_acha_soltas_na_pasta_do_roteiro_e_aprovado_na_pasta_das_respostas(self):
        (self.pasta / "roteiro" / "soltas-parte-1.json").write_text("{}")
        (self.pasta / "dados" / "retro-respostas" / "aprovado-parte-1.json").write_text("{}")
        a = self.args()
        entradas.completar(a, lambda t, f=None: self.dito.append(t))
        self.assertTrue(a.soltas.endswith("roteiro/soltas-parte-1.json"))
        self.assertTrue(a.aprovado.endswith("retro-respostas/aprovado-parte-1.json"))
        self.assertIsNone(a.prosodia)
        self.assertEqual(len(self.dito), 2)

    def test_o_que_o_dono_passou_ou_a_parte_aponta_nao_e_trocado(self):
        (self.pasta / "roteiro" / "soltas-parte-1.json").write_text("{}")
        (self.pasta / "roteiro" / "prosodia-parte-1.json").write_text("{}")
        self.escrever_parte({"roteiro": "roteiro/parte-1.json", "soltas": "outro.json"})
        a = self.args()
        a.prosodia = "meu.json"
        entradas.completar(a, lambda t, f=None: self.dito.append(t))
        self.assertEqual(self.dito, [])
        self.assertEqual((a.prosodia, a.soltas), ("meu.json", None))

    def test_sem_parte_ou_sem_roteiro_nao_inventa_nada(self):
        a = self.args()
        a.parte = None
        entradas.completar(a, lambda t, f=None: self.dito.append(t))
        self.assertEqual(self.dito, [])
        self.escrever_parte({})
        entradas.completar(self.args(), lambda t, f=None: self.dito.append(t))
        self.assertEqual(self.dito, [])


if __name__ == "__main__":
    unittest.main()
