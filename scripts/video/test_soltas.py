import unittest

from scripts.video import soltas

FRASES = [
    (1, "The factory keeps working while you sleep."),
    (1, "Brakes matter more than prompts in the pipeline."),
    (2, "Planning is the most valuable moment of the whole system."),
]
MINIMO = 3


def fala(texto, inicio):
    palavras = texto.split()
    return [{"s": inicio + i * 0.4, "e": inicio + i * 0.4 + 0.3, "w": p, "p": 0.9} for i, p in enumerate(palavras)]


def ouvidas(*trechos):
    brutas = []
    for texto, inicio in trechos:
        brutas += fala(texto, inicio)
    return soltas.palavras_da_gravacao(brutas)


def listar(*trechos):
    return soltas.listar(soltas.vocabulario(FRASES), [c for c, _ in FRASES], ouvidas(*trechos), MINIMO)


class FalasSoltas(unittest.TestCase):
    def test_so_o_roteiro_nao_tem_fala_solta(self):
        self.assertEqual([], listar(("The factory keeps working while you sleep.", 0.0), ("Brakes matter more than prompts in the pipeline.", 10.0)))

    def test_pergunta_entre_duas_frases_aparece_com_minutagem_e_texto(self):
        achadas = listar(
            ("The factory keeps working while you sleep.", 0.0),
            ("What the hell is a hamster", 10.0),
            ("Brakes matter more than prompts in the pipeline.", 20.0),
        )
        self.assertEqual(1, len(achadas))
        self.assertEqual("What the hell is a hamster", achadas[0]["texto"])
        self.assertEqual(10.0, achadas[0]["de"])
        self.assertAlmostEqual(12.3, achadas[0]["ate"])
        self.assertEqual((1, 1), (achadas[0]["depois_da_frase"], achadas[0]["cena"]))

    def test_fala_antes_da_primeira_frase_nao_tem_frase_anterior(self):
        achadas = listar(("Eat some pineapple pizza", 0.0), ("The factory keeps working while you sleep.", 10.0))
        self.assertEqual([(None, None)], [(a["depois_da_frase"], a["cena"]) for a in achadas])

    def test_credito_colado_na_frase_do_roteiro_aparece(self):
        achadas = listar(("The factory keeps working while you sleep.", 0.0), ("Potato Lauren obviously Planning is the most valuable moment of the whole system.", 10.0))
        self.assertEqual(["Potato Lauren obviously"], [a["texto"] for a in achadas])
        self.assertEqual(1, achadas[0]["depois_da_frase"])

    def test_comentario_depois_da_frase_na_mesma_fala_aparece(self):
        achadas = listar(("Planning is the most valuable moment of the whole system. Honestly my cat disagrees", 0.0))
        self.assertEqual(["Honestly my cat disagrees"], [a["texto"] for a in achadas])
        self.assertEqual(3, achadas[0]["depois_da_frase"])

    def test_repeticao_da_frase_e_falso_comeco_e_nao_fala_solta(self):
        achadas = listar(("The factory keeps working The factory keeps working while you sleep.", 0.0))
        self.assertEqual([], achadas)

    def test_fala_menor_que_o_minimo_e_ignorada(self):
        self.assertEqual([], listar(("The factory keeps working while you sleep.", 0.0), ("okay so", 10.0)))
        self.assertEqual(1, len(listar(("okay so yes", 10.0))))

    def test_sobra_colada_a_frase_so_conta_com_o_minimo_de_palavras(self):
        self.assertEqual([], listar(("Planning is the most valuable moment of the whole system. Honestly my", 0.0)))
        self.assertEqual([], listar(("Potato Lauren Planning is the most valuable moment of the whole system.", 0.0)))
        self.assertEqual(1, len(listar(("Planning is the most valuable moment of the whole system. Honestly my cat", 0.0))))
        self.assertEqual(1, len(listar(("Potato Lauren Tan Planning is the most valuable moment of the whole system.", 0.0))))

    def test_fala_solta_traz_o_tempo_de_cada_palavra(self):
        achada = listar(("okay so yes", 10.0))[0]
        self.assertEqual([[10.0, 10.3, "okay"], [10.4, 10.7, "so"], [10.8, 11.1, "yes"]], [[round(x, 1) if isinstance(x, float) else x for x in t] for t in achada["tempos"]])

    def test_fala_na_mesma_gravacao_sai_na_ordem_do_tempo(self):
        achadas = listar(("Whatever happens happens here", 0.0), ("The factory keeps working while you sleep.", 10.0), ("Another random thought appears", 20.0))
        self.assertEqual([0.0, 20.0], [a["de"] for a in achadas])
