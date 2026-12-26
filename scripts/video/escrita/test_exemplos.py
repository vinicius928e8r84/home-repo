import unittest

from scripts.video.escrita import conferencia, leitura, passiva, tabela


def regras_de(texto, tipo, idioma="en"):
    return [a.regra for a in conferencia.conferir(leitura.do_texto(texto, tipo=tipo), idioma, tabela.do_tipo(tipo)).avisos]


class Exemplos(unittest.TestCase):
    def avisa(self, regra, tipo, frases, idioma="en"):
        for frase in frases:
            with self.subTest(frase):
                self.assertIn(regra, regras_de(frase, tipo, idioma))

    def test_mutante_o_lado_esquerdo_da_tela_avisa_no_roteiro_e_passa_no_post(self):
        self.avisa("lado-da-tela", "roteiro", ["The first tray rose, and on the left it went flat.", "Both sides burned the same loaf."])
        self.assertNotIn("lado-da-tela", regras_de("Both sides burned the same loaf", "post"))

    def test_mutante_ponto_antes_de_aspas_fecha_a_linha_do_post(self):
        self.avisa("ponto-final", "post", ['She said "the bread is ready."'])

    def test_mutante_todos_os_achados_de_voz_da_frase_saem(self):
        self.assertEqual(regras_de("It does not rise and you are late.", "roteiro").count("contracao"), 2)

    def test_mutante_cada_jeito_de_falar_com_um_grupo_avisa(self):
        self.avisa("uma-pessoa", "roteiro", ["Viewers love bread.", "Many of you burn it.", "Folks, the bread is ready."])
        self.avisa("uma-pessoa", "roteiro", ["Fala pessoal, o pão saiu.", "Galera, o pão saiu."], "pt")

    def test_mutante_a_lista_antiga_de_partes_avisa_no_roteiro(self):
        self.avisa("um-video-so", "roteiro", ["This is only part 1.", "The next part is about the oven."])

    def test_mutante_passiva_com_participio_irregular_mulher_ou_presente_avisa(self):
        for frase in (
            "O preço foi imposto por padeiros.",
            "O preço foi proposto por padeiros.",
            "O bolo foi composto por padeiros.",
            "O chefe foi eleito por padeiros.",
            "O pão foi feito por mulher.",
            "O pão é feito por padeiros.",
        ):
            with self.subTest(frase):
                self.assertIsNotNone(passiva.achar(frase, "pt"))


if __name__ == "__main__":
    unittest.main()
