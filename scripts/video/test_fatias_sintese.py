import json
import os
import tempfile
import unittest

from scripts.video import fatias_sintese


def gravar_json(caminho, conteudo):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(conteudo, arquivo)


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def tocar(caminho):
    with open(caminho, "wb"):
        pass


class Sintese(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.pedidos = []

    def gravar(self, texto, voz, velocidade, destino):
        self.pedidos.append((texto, voz, velocidade))
        with open(destino, "wb") as arquivo:
            arquivo.write(b"mp3")

    def test_o_audio_vai_para_voz_fatias_com_o_nome_do_texto_e_um_json_ao_lado(self):
        relativo = fatias_sintese.sintetizar("is here", self.pasta, ("en-US-AndrewNeural", "-20%"), self.gravar)
        self.assertTrue(relativo.startswith("voz/fatias/") and relativo.endswith(".mp3"))
        lateral = ler_json(os.path.join(self.pasta, relativo + ".json"))
        self.assertEqual((lateral["texto"], lateral["voz"], lateral["velocidade"]), ("is here", "en-US-AndrewNeural", "-20%"))

    def test_o_mesmo_texto_com_a_mesma_voz_e_velocidade_nao_sintetiza_de_novo(self):
        a = fatias_sintese.sintetizar("is  here", self.pasta, ("v", "-20%"), self.gravar)
        b = fatias_sintese.sintetizar("is here", self.pasta, ("v", "-20%"), self.gravar)
        self.assertEqual((a, len(self.pedidos)), (b, 1))

    def test_mutante_outra_voz_ou_outra_velocidade_e_outro_arquivo(self):
        base = fatias_sintese.sintetizar("is here", self.pasta, ("v", "-20%"), self.gravar)
        self.assertNotEqual(base, fatias_sintese.sintetizar("is here", self.pasta, ("w", "-20%"), self.gravar))
        self.assertNotEqual(base, fatias_sintese.sintetizar("is here", self.pasta, ("v", "-10%"), self.gravar))

    def test_falha_do_edge_tts_vira_erro_de_sintese(self):
        def quebra(texto, voz, velocidade, destino):
            raise OSError("sem rede")

        with self.assertRaises(fatias_sintese.ErroDeSintese):
            fatias_sintese.sintetizar("is here", self.pasta, ("v", "-20%"), quebra)

    def test_audio_vazio_vira_erro_de_sintese(self):
        def vazio(texto, voz, velocidade, destino):
            tocar(destino)

        with self.assertRaises(fatias_sintese.ErroDeSintese):
            fatias_sintese.sintetizar("is here", self.pasta, ("v", "-20%"), vazio)


if __name__ == "__main__":
    unittest.main()
