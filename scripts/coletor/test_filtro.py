import unittest

from scripts.coletor import filtro

CELULAR = "119" + "00000000"


class Terceiros(unittest.TestCase):
    def test_troca_nome_telefone_e_email(self):
        trocar = filtro.trocador(["Fulana", "Fulana Souza", ""])
        texto = "a Fulana Souza (fulana@exemplo.com, " + "+55 11 " + "90000-0000) e a fulana"
        self.assertEqual(trocar(texto), "a [pessoa] ([email], [telefone]) e a [pessoa]")

    def test_nome_dentro_de_palavra_fica(self):
        self.assertEqual(filtro.trocador(["Ana"])("a banana da semana"), "a banana da semana")

    def test_nome_com_ou_sem_acento_e_com_sublinhado(self):
        trocar = filtro.trocador(["João", "Conceicao"])
        self.assertEqual(trocar("Joao, JOÃO, Joa\u0303o e joão_silva"), "[pessoa], [pessoa], [pessoa] e [pessoa]_silva")
        self.assertEqual(trocar("Conceição e o Joãozinho"), "[pessoa] e o Joãozinho")

    def test_troca_nome_menor_dentro_do_maior_por_ultimo(self):
        self.assertEqual(filtro.trocador(["Bia", "Bia Souza"])("Bia Souza"), "[pessoa]")

    def test_celular_colado_e_link_de_conversa(self):
        trocar = filtro.trocador([])
        for texto in (CELULAR, "55" + CELULAR, "119" + "0000-0000", "90000" + "-0000", "(11) " + "3000-0000"):
            with self.subTest(texto=texto):
                self.assertEqual(trocar(f"liga {texto} hoje"), "liga [telefone] hoje")
        self.assertEqual(trocar("https://wa.me/55" + CELULAR), "https://wa.me/[telefone]")
        self.assertEqual(trocar("https://a.exemplo/send?phone=55" + CELULAR), "https://a.exemplo/send?phone=[telefone]")

    def test_numero_comum_fica(self):
        for texto in ("custou 45000 em 2026-12-24", "o id 1766577600000 da rodada", "https://a.exemplo/11900000000"):
            with self.subTest(texto=texto):
                self.assertEqual(filtro.trocador([])(texto), texto)

    def test_sem_lista_o_texto_passa(self):
        self.assertEqual(filtro.trocador([])("oi"), "oi")


class Intimo(unittest.TestCase):
    def test_marca_o_tema(self):
        self.assertEqual(filtro.temas_intimos("levei minha mãe ao médico"), ["saúde", "família"])

    def test_marca_pedido_de_dinheiro_sem_a_palavra_dinheiro(self):
        self.assertEqual(filtro.temas_intimos("como conseguir 10 dólares hoje?"), ["dinheiro"])

    def test_marca_frases_claras_de_cada_tema(self):
        casos = {
            "saúde": ("minha saúde piorou", "estou com câncer", "estou deprimido", "tive uma crise de pânico", "tomo rivotril"),
            "família": ("mamãe ligou", "meus filhos", "briguei com a minha irmã", "nossa família", "my mom is sick"),
            "relacionamento": ("minha namorada", "terminei com ela ontem", "minha noiva"),
            "dinheiro": ("tô sem grana", "minha conta tá no vermelho", "estou devendo no cartão", "me manda um pix de 500", "ganho 5 mil por mês"),
        }
        for tema, frases in casos.items():
            for frase in frases:
                with self.subTest(frase=frase):
                    self.assertIn(tema, filtro.temas_intimos(frase))

    def test_assunto_comum_passa(self):
        for texto in ("o custo do vídeo caiu", "terminei com o roteiro", "ganhou 5 mil views", "a saúde do servidor está boa"):
            with self.subTest(texto=texto):
                self.assertEqual(filtro.temas_intimos(texto), [])
