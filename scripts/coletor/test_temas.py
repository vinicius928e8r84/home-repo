import unittest

from scripts.coletor.temas import temas_intimos

CASOS = {
    "saúde": (
        "minha saúde piorou",
        "estou com câncer",
        "estou deprimido",
        "tive uma crise de pânico",
        "tomo rivotril",
        "ela pensou em aborto",
        "fiz teste de HIV",
        "remédio tarja preta",
        "fiquei bêbado ontem",
        "мне нужен врач",
        "estoy enfermo",
    ),
    "família": ("mamãe ligou", "meus filhos", "briguei com a minha irmã", "nossa família", "my mom is sick", "моя мама", "mi madre"),
    "relacionamento": (
        "minha namorada",
        "terminei com ela ontem",
        "minha noiva",
        "a gente fez sexo",
        "descobri a traição",
        "моя жена",
        "mi novia",
    ),
    "dinheiro": (
        "tô sem grana",
        "minha conta tá no vermelho",
        "estou devendo no cartão",
        "me manda um pix de 500",
        "ganho 5 mil por mês",
        "perdi tudo em aposta",
        "нет денег",
        "tengo deudas",
    ),
}


class Intimo(unittest.TestCase):
    def test_marca_os_temas_da_frase(self):
        self.assertEqual(temas_intimos("levei minha mãe ao médico"), ["saúde", "família"])

    def test_marca_pedido_de_dinheiro_sem_a_palavra_dinheiro(self):
        self.assertEqual(temas_intimos("como conseguir 10 dólares hoje?"), ["dinheiro"])

    def test_marca_frases_claras_de_cada_tema(self):
        for tema, frases in CASOS.items():
            for frase in frases:
                with self.subTest(frase=frase):
                    self.assertIn(tema, temas_intimos(frase))

    def test_assunto_comum_passa(self):
        for texto in (
            "o custo do vídeo caiu",
            "terminei com o roteiro",
            "ganhou 5 mil views",
            "a saúde do servidor está boa",
            "reunião sex 14h",
            "the build broke again",
            "uma borracha apaga",
            "namoral, ficou bom",
            "a aposta do canal é o vídeo longo",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(temas_intimos(texto), [])
