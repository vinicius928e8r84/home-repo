import unittest

from scripts.coletor import pessoa, segredo


class Documentos(unittest.TestCase):
    def test_cartao_e_cpf_saem_antes_de_gravar(self):
        texto = "cartão " + "4111 " * 4 + "e cpf " + "111.222.333" + "-44, dia 02/01/2026"
        self.assertEqual(segredo.sem_segredo(texto), "cartão [documento] e cpf [documento], dia 02/01/2026")

    def test_numero_solto_ficha_e_segredo_saem(self):
        ficha = "NOME: Fulana\nCPF: 1\nMÃE: Beltrana\nENDEREÇO: rua"
        casos = {
            "liga " + "8" * 11 + " às 10:30 de 2026": "liga [número] às 10:30 de 2026",
            ficha: "[ficha de pessoa]",
            "MEU_TOKEN=" + "abc12345xyz": "MEU_TOKEN=[segredo]",
        }
        for texto, limpo in casos.items():
            with self.subTest(limpo=limpo):
                self.assertEqual(pessoa.sem_dado_de_pessoa(texto), limpo)

    def test_dado_de_pessoa_em_frase_comum_sai(self):
        casos = {
            "a senha do cartão é " + "4829" + "13": "a senha do cartão é [segredo]",
            "a senha que eu uso no banco é " + "4829" + "13": "a senha que eu uso no banco é [segredo]",
            "a senha do cartão de crédito da loja é " + "4829" + "13": "a senha do cartão de crédito da loja é [segredo]",
            "4829" + "13 é a senha": "[segredo] é a senha",
            "cvv " + "123": "cvv [segredo]",
            "o código de segurança é " + "987": "o código de segurança é [segredo]",
            "meu RG é " + "12.345.678" + "-9": "meu RG é [documento]",
            "é " + "12.345.678" + "-X mesmo": "é [documento] mesmo",
            "agência " + "1234 conta " + "56789-0": "agência [conta] conta [conta]",
            "moro na Rua das Flores, " + "123": "moro na [endereço]",
            "o cep é " + "12345" + "-678": "o cep é [endereço]",
            "cep " + "12345" + "678": "cep [endereço]",
            "me liga " + "9" + "12345678": "me liga [telefone]",
            "manda para fulana@" + "exemplo.test": "manda para [email]",
            "https://wa.me/" + "55" + "11912345678": "https://wa.me/[telefone]",
        }
        for texto, limpo in casos.items():
            with self.subTest(limpo=limpo):
                self.assertEqual(pessoa.sem_dado_de_pessoa(texto), limpo)

    def test_texto_comum_fica_inteiro(self):
        for texto in (
            "https://x.com/i/status/" + "1" * 19,
            "ganhou 5 mil views em 2026",
            "a senha mudou às 10:30",
            "a senha chegou. O prazo é 2026",
            "2026 é a data",
            "a rua estava cheia",
            "a conta fechou em 30%",
            "versão 1.2.3 de 02/01/2026",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(pessoa.sem_dado_de_pessoa(texto), texto)

    def test_limpar_de_novo_nao_muda(self):
        uma = pessoa.sem_dado_de_pessoa("a senha é " + "4829" + "13, agência " + "1234, me liga " + "9" + "12345678")
        self.assertEqual(pessoa.sem_dado_de_pessoa(uma), uma)
