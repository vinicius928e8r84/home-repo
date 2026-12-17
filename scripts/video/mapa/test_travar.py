import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.video.mapa import desenho, formas, travar
from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from PIL import Image, ImageDraw

CENA_4 = desenho.AQUI / "exemplos" / "parte-1-cena-4.json"


def rodar(*argumentos):
    saida = io.StringIO()
    codigo = travar.main([str(a) for a in argumentos], saida)
    return codigo, saida.getvalue()


class Comando(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.mapa = self.pasta / "cena.tldr"
        self.documento, _ = desenho.desenhar(json.loads(CENA_4.read_text(encoding="utf-8")))
        self.gravar(self.documento)

    def gravar(self, documento):
        self.mapa.write_text(json.dumps(documento), encoding="utf-8")

    def test_o_mapa_do_padrao_com_as_falas_sai_com_zero(self):
        codigo, saida = rodar(self.mapa, "--falas", CENA_4)
        self.assertEqual((codigo, saida), (0, f"aprovado: {self.mapa} segue o padrão do mapa\n"))

    def test_defeito_no_desenho_ou_na_fala_sai_com_um_e_diz_a_trava(self):
        formas.pecas(self.documento)[0]["props"]["color"] = "black"
        self.gravar(self.documento)
        codigo, saida = rodar(self.mapa)
        self.assertEqual(codigo, 1)
        self.assertEqual(saida.count("reprovado: paleta-do-mapa: 'Agents': título em 'black'"), 1)
        self.assertEqual(saida.count("reprovado:"), 1)
        falas = self.pasta / "falas.json"
        falas.write_text(json.dumps({"falas": ["Every factory has three parts."]}), encoding="utf-8")
        codigo, saida = rodar(self.mapa, "--falas", falas)
        self.assertEqual(codigo, 1)
        self.assertEqual(saida.count("reprovado: peca-do-mapa-tem-fala:"), 17)

    def test_trava_experimental_diz_reprovaria_sem_mudar_a_saida_e_a_firme_continua_reprovando(self):
        pecas = formas.pecas(self.documento)
        pecas[-1]["props"]["size"] = "s"
        self.gravar(self.documento)
        codigo, saida = rodar(self.mapa)
        self.assertEqual(codigo, 0, saida)
        self.assertIn("experimental: reprovaria: mapa-traco-e-letra:", saida)
        self.assertNotIn("reprovado:", saida)
        self.assertIn("aprovado:", saida)
        pecas[0]["props"]["color"] = "black"
        self.gravar(self.documento)
        codigo, saida = rodar(self.mapa)
        self.assertEqual(codigo, 1)
        self.assertIn("experimental: reprovaria: mapa-traco-e-letra:", saida)
        self.assertEqual(saida.count("reprovado: paleta-do-mapa:"), 1)
        self.assertNotIn("aprovado:", saida)

    def test_arquivo_que_nao_abre_sai_com_dois(self):
        for argumentos in ((self.pasta / "nada.tldr",), (self.mapa, "--falas", self.pasta / "nada.json"), (self.mapa, "--falas", self.mapa)):
            codigo, saida = rodar(*argumentos)
            self.assertEqual(codigo, 2, saida)
            self.assertTrue(saida.startswith("não rodou: "), saida)
        self.mapa.write_text("{", encoding="utf-8")
        self.assertEqual(rodar(self.mapa)[0], 2)


@exige_numpy
class ComandoComQuadro(Comando):
    def quadro(self, ate=None, nivel=12):
        estilo = desenho.estilo()
        imagem = Image.new("RGB", (1920, 1080), (nivel, nivel, nivel))
        pincel = ImageDraw.Draw(imagem)
        for forma in formas.pecas(self.documento):
            x, y, w, h = formas.caixa(forma, estilo)
            if ate is None or forma["meta"]["passo"] <= ate:
                pincel.rectangle((x, y, x + w - 1, y + h - 1), fill=(242, 242, 242))
        caminho = self.pasta / f"quadro-{ate}-{nivel}.png"
        imagem.save(caminho)
        return caminho

    def test_o_quadro_inteiro_e_o_quadro_de_um_passo_passam(self):
        self.assertEqual(rodar(self.mapa, "--quadro", self.quadro())[0], 0)
        self.assertEqual(rodar(self.mapa, "--quadro", self.quadro(ate=7), "--passo", 7)[0], 0)

    def test_quadro_com_defeito_sai_com_um_e_diz_a_trava(self):
        codigo, saida = rodar(self.mapa, "--quadro", self.quadro(), "--passo", 9)
        self.assertEqual(codigo, 0)
        self.assertEqual(saida.count("experimental: reprovaria: mapa-sem-fantasma:"), 14)
        self.assertIn("mapa-sem-fantasma: 'Brakes'", saida)
        self.assertNotIn("reprovado:", saida)
        codigo, saida = rodar(self.mapa, "--quadro", self.quadro(ate=7))
        self.assertEqual((codigo, saida.count("experimental: reprovaria: mapa-ocupacao-minima:")), (0, 1))
        codigo, saida = rodar(self.mapa, "--quadro", self.quadro(nivel=30))
        self.assertEqual((codigo, saida.count("reprovado: mapa-fundo-do-motion:")), (1, 1))

    def test_quadro_que_nao_abre_ou_mapa_de_duas_paginas_sai_com_dois(self):
        self.assertEqual(rodar(self.mapa, "--quadro", self.pasta / "nada.png")[0], 2)
        self.assertEqual(rodar(self.mapa, "--quadro", self.mapa)[0], 2)
        boa = self.quadro()
        self.documento["records"].append(dict(formas.quadros(self.documento)[0], id="page:outra"))
        self.gravar(self.documento)
        self.assertEqual(rodar(self.mapa, "--quadro", boa)[0], 0)
        formas.pecas(self.documento)[0]["parentId"] = "page:outra"
        self.gravar(self.documento)
        codigo, saida = rodar(self.mapa, "--quadro", boa)
        self.assertEqual(codigo, 2)
        self.assertIn("uma página só com peças", saida)


if __name__ == "__main__":
    unittest.main()
