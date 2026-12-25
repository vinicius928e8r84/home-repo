import unittest

from scripts.video.montar import tropecos


def blocos(*textos):
    return [{"ini": 10.0 * i, "puro": t} for i, t in enumerate(textos)]


class Tropecos(unittest.TestCase):
    def tipos(self, *textos):
        return [(t, tipo) for t, tipo, _ in tropecos.achar(blocos(*textos))]

    def test_mutante_os_tres_tropecos_da_v3(self):
        self.assertEqual(self.tipos("we have uh salt, yeast", "We've have just done it.", "I want to every warm loaf"),
                         [(0.0, "hesitação"), (10.0, "construção quebrada"), (20.0, "construção quebrada")])

    def test_tropeco_partido_entre_dois_blocos(self):
        self.assertEqual(self.tipos("so now I want to", "every warm loaf"), [(0.0, "construção quebrada")])

    def test_nome_trocado(self):
        self.assertEqual(self.tipos("I open Cloud Code."), [(0.0, "nome trocado (Claude Code)")])

    def test_fala_limpa_e_pedaco_de_palavra_nao_avisam(self):
        self.assertEqual(self.tipos("we've had an umbrella", "I want to theme every human page", "Claude Code"), [])

    def test_o_aviso_diz_o_tempo_e_o_trecho(self):
        self.assertIn("uh salt, yeast", tropecos.avisos(blocos("a b c d we have uh salt, yeast"))[0])
