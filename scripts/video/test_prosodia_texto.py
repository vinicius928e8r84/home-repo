import unittest

from scripts.video import prosodia, prosodia_texto
from scripts.video.test_prosodia import ENTRADA, fala


def frases_reais():
    ruim = prosodia.avaliar(fala({}, pausa=0.0), [ENTRADA])
    sem_tom = [{k: v for k, v in p.items() if k not in ("tom_hz", "tom_max_hz", "tom_ini_hz", "tom_fim_hz")} for p in fala({})]
    return ruim + prosodia.avaliar(sem_tom, [ENTRADA])


class Descrever(unittest.TestCase):
    def test_frase_vermelha_mostra_cada_medida_fora_com_valor_e_limiar(self):
        real = frases_reais()[0]
        frase = {**real, "ppm": 100}
        frase["pontos_por_medida"] = prosodia.notas_por_medida(frase)
        self.assertEqual(frase["cor"], "vermelha")
        texto = prosodia_texto.descrever(frase)
        self.assertIn("vermelha: The bakers are the people who knead it.", texto)
        self.assertIn("fora: palavra forte saiu em 0 de 1", texto)
        self.assertIn("fora: pausas no lugar 0 de 1 (verde a partir de 80%, amarela de 50%)", texto)
        self.assertIn("amarela de 2.5", texto)
        self.assertIn("ritmo 100 palavras por minuto (verde de 135 a 180, amarela de 120 a 200)", texto)
        self.assertIn("fim da frase plano, o mapa marca desce", texto)

    def test_medida_ok_nao_entra_na_linha(self):
        frase = {**frases_reais()[0], "pontos_por_medida": {"forte": 0, "ppm": 2}}
        texto = prosodia_texto.descrever(frase)
        self.assertNotIn("palavra forte", texto)
        self.assertIn("ritmo", texto)

    def test_medida_que_faltou_diz_o_motivo(self):
        frase = frases_reais()[1]
        self.assertIn("sem medida de", prosodia_texto.descrever(frase))

    def test_so_as_frases_nao_verdes_saem(self):
        verde = {**frases_reais()[0], "cor": "verde"}
        resultado = {"arquivos": [{"frases": [verde, frases_reais()[0]]}]}
        self.assertEqual(len(prosodia_texto.linhas_das_frases(resultado)), 1)


if __name__ == "__main__":
    unittest.main()
