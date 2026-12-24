import unittest

from scripts.coletor import filtro

CHAVE = "sk-" + "aB3" * 12
SOLTA = "Zx9" * 14


class Segredo(unittest.TestCase):
    def test_tira_chaves_e_senhas(self):
        for texto in (f"use {CHAVE} agora", f"use {SOLTA} agora", "senha: abc12345", "https://a.exemplo/x?token=abc123&b=1"):
            with self.subTest(texto=texto):
                limpo = filtro.sem_segredo(texto)
                self.assertIn("[segredo]", limpo)
                self.assertNotIn("abc123", limpo)
                self.assertNotIn(CHAVE, limpo)
                self.assertNotIn(SOLTA, limpo)

    def test_nao_mexe_em_link_nem_em_texto_comum(self):
        for texto in ("https://github.com/a/b/commit/" + "a1" * 20, "a senha é a mesma de sempre", "o token acabou"):
            with self.subTest(texto=texto):
                self.assertEqual(filtro.sem_segredo(texto), texto)


class Terceiros(unittest.TestCase):
    def test_troca_nome_telefone_e_email(self):
        trocar = filtro.trocador(["Fulana", "Fulana Souza", ""])
        texto = "a Fulana Souza (fulana@exemplo.com, " + "+55 11 " + "90000-0000) e a fulana"
        self.assertEqual(trocar(texto), "a [pessoa] ([email], [telefone]) e a [pessoa]")

    def test_nome_dentro_de_palavra_fica(self):
        self.assertEqual(filtro.trocador(["Ana"])("a banana da semana"), "a banana da semana")

    def test_sem_lista_o_texto_passa(self):
        self.assertEqual(filtro.trocador([])("oi"), "oi")


class Intimo(unittest.TestCase):
    def test_marca_o_tema(self):
        self.assertEqual(filtro.temas_intimos("levei minha mãe ao médico"), ["saúde", "família"])

    def test_marca_pedido_de_dinheiro_sem_a_palavra_dinheiro(self):
        self.assertEqual(filtro.temas_intimos("como conseguir 10 dólares hoje?"), ["dinheiro"])

    def test_assunto_comum_passa(self):
        self.assertEqual(filtro.temas_intimos("o custo do vídeo caiu"), [])
