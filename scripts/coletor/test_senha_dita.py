import unittest

from scripts.coletor import pessoa

SEIS = "4829" + "13"
MISTA = "jabuti" + "77"
CHAVE = "w" * 9 + "42" + "w" * 9
DOZE = "faca ninho tigela corda pluma manga trevo balde grade sino lenha pomba"


class SenhaDita(unittest.TestCase):
    def confere(self, casos):
        for texto, limpo in casos.items():
            with self.subTest(limpo=limpo):
                self.assertEqual(pessoa.sem_dado_de_pessoa(texto), limpo)

    def test_numero_perto_da_palavra_senha_sai(self):
        self.confere(
            {
                f"a senha daquele aplicativo antigo que a gente usava antes era {SEIS}": "a senha daquele aplicativo antigo que a gente usava antes era [segredo]",
                f"a senha que eu uso, {SEIS}": "a senha que eu uso, [segredo]",
                f"o pin que o banco mandou pelo correio ontem é {SEIS}": "o pin que o banco mandou pelo correio ontem é [segredo]",
                f"senha: {SEIS}": "senha: [segredo]",
                f"senha:{SEIS}": "senha:[segredo]",
                f"o pedido chegou, a senha é {SEIS}": "o pedido chegou, a senha é [segredo]",
                f"peguei com ele, senha: {SEIS}": "peguei com ele, senha: [segredo]",
                f"senha={SEIS}": "senha=[segredo]",
                "pass is 4829 ok": "pass is [segredo] ok",
                f"snh do tablet {SEIS}": "snh do tablet [segredo]",
                f"{SEIS} essa é a senha nova": "[segredo] essa é a senha nova",
                f"{SEIS} это пароль": "[segredo] это пароль",
                "senhas\nluz: 3581\nágua: 9264": "senhas\nluz: [segredo]\nágua: [segredo]",
            }
        )

    def test_senha_com_letra_e_numero_sai(self):
        self.confere(
            {
                f"mudei a senha pra {MISTA}": "mudei a senha pra [segredo]",
                f"{MISTA} é a senha da sala": "[segredo] é a senha da sala",
                "the password is now " + "gaz" + "77!": "the password is now [segredo]!",
                f"la contraseña nueva es {MISTA}": "la contraseña nueva es [segredo]",
                "senha do wifi: framboesa": "senha do wifi: [segredo]",
                f"user ana\npass {MISTA}": "user ana\npass [segredo]",
                f"new pw {MISTA}": "new pw [segredo]",
                f"curl -u ana:{MISTA} https://api.exemplo.test": "curl -u ana:[segredo] https://api.exemplo.test",
            }
        )

    def test_codigo_que_chega_por_mensagem_sai(self):
        self.confere(
            {
                f"chegou o código aqui {SEIS}": "chegou o código aqui [segredo]",
                "código do sms\n482 913": "código do sms\n[segredo]",
                "não compartilhe este código: 4829": "não compartilhe este código: [segredo]",
                "abre o autenticador e me fala\n482 913": "abre o autenticador e me fala\n[segredo]",
                f"your code is {SEIS}": "your code is [segredo]",
                f"код из смс {SEIS}": "код из смс [segredo]",
                f"{SEIS} é o seu código": "[segredo] é o seu código",
                f"itoken {SEIS}": "itoken [segredo]",
                "o token do banco deu 482 913": "o token do banco deu [segredo]",
            }
        )

    def test_codigo_de_porta_sai(self):
        self.confere(
            {
                "o portão abre com 4829": "o portão abre com [segredo]",
                "no prédio digita 4829 e entra": "no prédio digita [segredo] e entra",
                "o alarme desliga com 4829 viu": "o alarme desliga com [segredo] viu",
                "cofre: 4829": "cofre: [segredo]",
                "código novo do portão 4829": "código novo do portão [segredo]",
                "pra garagem o código agora é 4829": "pra garagem o código agora é [segredo]",
                "код от подъезда " + "31К" + "4829": "код от подъезда [segredo]",
            }
        )

    def test_chave_comprida_sai(self):
        self.confere(
            {
                f"a chave da api é {CHAVE}": "a chave da api é [segredo]",
                f"{CHAVE} essa é a key nova": "[segredo] essa é a key nova",
                f"o token do bot ficou {CHAVE} salva": "o token do bot ficou [segredo] salva",
            }
        )

    def test_palavras_da_carteira_saem(self):
        numeradas = " ".join(f"{vez} {palavra}" for vez, palavra in enumerate(DOZE.split(), 1))
        self.confere(
            {
                f"minhas 12 palavras: {DOZE}": "minhas 12 palavras: [segredo]",
                f"seed da carteira\n{DOZE.replace(' ', chr(10))}": "seed da carteira\n[segredo]",
                f"recovery words: {DOZE.replace(' ', ', ')}": "recovery words: [segredo]",
                f"frase de recuperação {numeradas}": "frase de recuperação [segredo]",
                f"wallet: {DOZE}": "wallet: [segredo]",
                f"as da ledger: {DOZE.replace(' ', ', ')}": "as da ledger: [segredo]",
            }
        )

    def test_limpar_de_novo_nao_muda(self):
        link = "https://mapa.exemplo.test/?code=" + "br12" + "&zoom=12"
        for texto in (link, f"a senha é {SEIS}", f"seed da carteira\n{DOZE}", f"chegou o código aqui {SEIS}"):
            uma = pessoa.sem_dado_de_pessoa(texto)
            with self.subTest(uma=uma):
                self.assertEqual(uma.count("[segredo]"), 1)
                self.assertEqual(pessoa.sem_dado_de_pessoa(uma), uma)

    def test_numero_comum_perto_de_senha_fica(self):
        for texto in (
            "mudei a senha e o total é 1500",
            "a senha vence em 2027",
            "troquei a senha em 2024",
            f"a feira tinha {DOZE}",
            f"abri uma carteira nova. {'depois eu fui ali ver isso. ' * 5}a feira tinha {DOZE}",
            "a senha é [segredo]abc99",
            "vazaram senhas de 3000 clientes",
            "o gerenciador de senha custa 120 por ano",
            "peguei a senha 247 na fila",
            "esqueci a senha, me liga às 1530",
            "errei a senha e deu erro 403",
            "a senha do moto10 é a mesma",
            "a senha mudou às 10:30",
            "o site não aceita minha senha desde as 1430",
            "salvei 340 pins de cozinha",
            "abri o chamado da senha, chamado 4829",
            "a senha te conto depois, chego 1840",
            "olha meu pin de tricô, já tem 4829 salvos",
            "a conta é 4829 dividido por 3",
            "o token do modelo custa 482913",
            "o pass 4 do jogo saiu",
            "docker run -u ana:grupo imagem",
            "o código do produto é " + SEIS,
            "o código tem 4800 linhas",
            "esse token gasta mais no modelo novo",
            "o portão custou 4829",
            "o código chegou no moto10 dela",
            "a conta deu 1500 reais",
            "a conta 1500 reais esse mês",
            "mora na rua faz 20 anos",
            "aprendi 12 palavras novas hoje no curso de inglês e gostei muito da aula",
        ):
            with self.subTest(texto=texto):
                self.assertEqual(pessoa.sem_dado_de_pessoa(texto), texto)
