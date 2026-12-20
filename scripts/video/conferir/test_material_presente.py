import os
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.conferir import material_presente
from scripts.video.conferir.base import Relatorio
from scripts.video.test_material import Base, entrada, escrever


class SoNoPc(Base):
    def conferir(self, animacoes, fontes=()):
        c = SimpleNamespace(rel=Relatorio(), parte=None)
        lido = SimpleNamespace(animacoes=animacoes, visuais=[])
        with mock.patch.object(material_presente.material, "fontes_ausentes", return_value=list(fontes)):
            material_presente.conferir_material(c, lido)
        return c.rel.itens[0]

    def test_arquivo_ausente_nesta_maquina_so_avisa(self):
        os.rename(self.arquivo, self.arquivo + ".velho")
        item = self.conferir([entrada("credito", self.bom)])
        self.assertEqual(item["estado"], "aviso")
        self.assertIn("só no PC do dono?", item["detalhes"][0])

    def test_arquivo_com_sha256_diferente_continua_trava(self):
        escrever(self.pasta.name, "avatar.png", b"outro")
        self.assertEqual(self.conferir([entrada("logo", self.bom)])["estado"], "falha")

    def test_fonte_ausente_continua_trava_e_leva_o_aviso_junto(self):
        os.rename(self.arquivo, self.arquivo + ".velho")
        item = self.conferir([entrada("a", self.bom)], ["fonte X: não está instalada"])
        self.assertEqual(item["estado"], "falha")
        self.assertEqual(len(item["detalhes"]), 2)

    def test_material_certo_passa(self):
        self.assertEqual(self.conferir([entrada("a", self.bom)])["estado"], "ok")


if __name__ == "__main__":
    unittest.main()
