import unittest

from scripts.freios import segredo
from scripts.freios.apoio_de_teste import contexto_de_memoria

VALOR = "Zx9fQ3pLm7" + "Rt2Vb8Nc4Hw6"
SENHA = "Xk29v" + "Lq81"
CHAVE_AWS = "AK" + "IA" + "ABCDEFGHIJKLMNOP"
TOKEN_COMPRIDO = "github" + "_pat_" + "Ab3" * 27 + "x"
CAMPO = "valor literal em campo de segredo"
URL = "URL com usuário e senha"
SERVIDOR = "@" + "servidor.net"


class Base(unittest.TestCase):
    def acha(self, nome, *textos):
        for texto in textos:
            with self.subTest(inicio=texto[:14], tamanho=len(texto)):
                self.assertEqual(segredo.achar_na_linha(texto), nome)


class TesteDoCampoDeSegredo(Base):
    def test_cada_nome_de_campo_conta(self):
        nomes = (
            "secret", "passwd", "password", "senha", "api_key", "api-key", "apikey", "token", "private_key",
            "private-key", "privatekey", "auth_key", "auth-key", "authkey", "access_key", "access-key", "accesskey",
        )
        self.acha(CAMPO, *(f"{nome} = '{VALOR}'" for nome in nomes))
        self.acha(CAMPO, *(f"MEU_{nome.upper()}_DE.PROD-2: \"{VALOR}\"" for nome in nomes))
        self.acha(None, f"cor = '{VALOR}'")

    def test_as_formas_de_escrever_a_atribuicao(self):
        self.acha(CAMPO, f"token='{VALOR}'", f'"token":"{VALOR}"', f"'token'     :     '{VALOR}'")
        self.acha(CAMPO, "token" + "a" * 60 + f"='{VALOR}'")

    def test_o_valor_conta_a_partir_de_16_caracteres(self):
        self.acha(CAMPO, f"token='{VALOR[:16]}'")
        self.acha(None, f"token='{VALOR[:15]}'")

    def test_valor_com_espaco_e_frase_e_nao_segredo(self):
        self.acha(None, "senha = 'Digite 1 senha com Letra e numero'")


class TesteDoValor(unittest.TestCase):
    def test_marcador_de_exemplo_passa(self):
        marcas = (
            "xxxx", "***", "example", "EXEMPLO", "sample", "your", "seu_", "seu-", "changeme", "placeholder", "dummy",
            "fake", "falso", "<token>", "${", "%(", "{{", "process.env", "os.environ", "...",
        )
        for marca in marcas:
            with self.subTest(marca=marca):
                self.assertFalse(segredo.parece_segredo(VALOR + marca))
        for inicio in ("$TOKEN", "$token", "$_token", "$(pass"):
            self.assertFalse(segredo.parece_segredo(inicio + VALOR))

    def test_o_que_so_lembra_marcador_continua_segredo(self):
        for resto in ("xxx", "**", "seu", "$A", "%", "{", "..", "<a", "processAenv", "osAenviron"):
            with self.subTest(resto=resto):
                self.assertTrue(segredo.parece_segredo(VALOR + resto))

    def test_hexadecimal_de_32_ou_mais_e_segredo(self):
        self.assertTrue(segredo.parece_segredo("0123456789abcdef" * 2))
        self.assertTrue(segredo.parece_segredo("0123456789ABCDEF" * 4))
        self.assertTrue(segredo.parece_segredo("0" * 32))
        self.assertFalse(segredo.parece_segredo("0123456789abcdef" * 2 + "g"))
        self.assertFalse(segredo.parece_segredo(("0123456789abcdef" * 2)[:31]))

    def test_pede_tres_classes_de_caractere_e_oito_diferentes(self):
        for valor in ("abcdefgh" + "ABCD1234", "abcdefgh" + "1234-_/+", "abcdefgh" + "ABCD-_/+", "ABCDEFGH" + "1234-_/+"):
            self.assertTrue(segredo.parece_segredo(valor))
        for valor in ("abcdefghABCDEFGH", "abcdefgh12345678", "ABCDEFGH-_/+-_/+"):
            self.assertFalse(segredo.parece_segredo(valor))
        self.assertTrue(segredo.parece_segredo("abcdeA1-" * 2))
        self.assertFalse(segredo.parece_segredo("abcdA1-" * 3))


class TesteDaUrl(Base):
    def test_senha_na_url_de_qualquer_protocolo(self):
        for protocolo in ("https", "postgres", "mongodb+srv", "x-a.b1", "HTTPS"):
            self.acha(URL, f"{protocolo}://admin:{SENHA}{SERVIDOR}/db")

    def test_senha_a_partir_de_quatro_caracteres(self):
        self.acha(URL, "https://admin:k9Zq" + SERVIDOR)
        self.acha(None, "https://admin:k9Z" + SERVIDOR)

    def test_url_sem_usuario_ou_sem_senha_passa(self):
        self.acha(None, "https://servidor.net:8080/x", "https://admin" + SERVIDOR, "https://servidor.net/a:b1234@c")

    def test_servidor_de_exemplo_passa_e_o_que_so_parece_exemplo_nao(self):
        for host in ("example.com", "exemplo.com", "db.example.net", "a.b-c.example.org:5432", "EXAMPLE.com"):
            self.acha(None, f"https://admin:{SENHA}@{host}", f"https://admin:{SENHA}@{host}/x")
        for host in ("example.com.servidor.net", "meuexample.com", "example.io", "servidor.net/example.com"):
            self.acha(URL, f"https://admin:{SENHA}@{host}")

    def test_senha_de_exemplo_passa_so_quando_e_a_senha_inteira(self):
        senhas = (
            "senha", "password", "passwd", "pass", "pwd", "secret", "segredo", "usuario", "user", "username", "xxxx", "****",
            "porta", "port", "host", "s3nha", "s3nh4", "<senha>", "{senha}", "$SENHA", "${SENHA}", "%SENHA", "PASSWORD",
        )
        for senha in senhas:
            self.acha(None, f"https://admin:{senha}{SERVIDOR}")
        for senha in ("senha" + "Zq9", "9Z" + "password", "<a>" + "9Zq", "{a}" + "9Zq"):
            self.acha(URL, f"https://admin:{senha}{SERVIDOR}")

    def test_url_de_exemplo_nao_esconde_a_seguinte(self):
        self.acha(URL, f"https://user:pass@example.com e https://admin:{SENHA}{SERVIDOR}")
        self.acha(URL, f"https://admin:senha{SERVIDOR} e https://admin:{SENHA}{SERVIDOR}")

    def test_proxy_com_o_servidor_antes_do_usuario(self):
        self.acha(URL, f"http://proxy.net:8080@admin:{SENHA}")
        self.acha(None, "http://proxy.net:8080@usuario:senha", f"http://proxy.example.com:8080@admin:{SENHA}")
        self.acha(None, "http://proxy.net:18080@usuario:senha", f"http://example.com:18080@admin:{SENHA}")

    def test_url_comum_nao_e_lida_como_servidor_antes_do_usuario(self):
        self.acha(None, "postgres://user:pass@localhost:5432")
        self.acha(URL, "https://admin:4321" + SERVIDOR)
        self.acha(None, "postgres://admin:123456@db.example.com:5432")

    def test_senha_com_dois_pontos_conta_pelo_fim(self):
        self.acha(URL, f"https://admin:senha:{SENHA}{SERVIDOR}")
        self.acha(None, f"https://admin:{SENHA}:senha{SERVIDOR}")

    def test_a_url_acaba_na_aspa(self):
        self.acha(None, f"'https://a' b:{SENHA}{SERVIDOR}".replace(" ", ""), f'"https://a"b:{SENHA}{SERVIDOR}')


class TesteDasJanelas(Base):
    def test_linha_comprida_sem_segredo_passa(self):
        self.acha(None, "-" * 5000, "texto comum " * 900)

    def test_segredo_no_comeco_da_linha_comprida_e_achado(self):
        self.acha("chave de acesso da AWS", CHAVE_AWS + "-" * 3000)

    def test_segredo_no_corte_da_janela_e_achado(self):
        for inicio in range(1780, 2021, 20):
            self.acha("chave de acesso da AWS", "-" * inicio + CHAVE_AWS + "-" * 3000)

    def test_segredo_comprido_no_corte_da_janela_e_achado(self):
        for inicio in range(1700, 2101):
            self.acha("token do GitHub", "-" * inicio + TOKEN_COMPRIDO + "-" * 1000)

    def test_segredo_na_ultima_janela_e_achado(self):
        for tamanho in (1979, 1980, 1981, 3600, 5400, 9000):
            self.acha("chave de acesso da AWS", "-" * tamanho + CHAVE_AWS)


class TesteDoArquivo(unittest.TestCase):
    def verificar(self, arquivos):
        return segredo.verificar(contexto_de_memoria(arquivos))

    def test_cada_linha_com_segredo_vira_um_achado_com_o_tipo(self):
        achados = self.verificar({"a.md": f"oi\n{CHAVE_AWS}\n\ntoken='{VALOR}'\n"})
        self.assertEqual([a.linha for a in achados], [2, 4])
        self.assertIn("chave de acesso da AWS", achados[0].detalhe)
        self.assertIn(CAMPO, achados[1].detalhe)

    def test_arquivo_proibido_nao_esconde_os_seguintes(self):
        achados = self.verificar({".env": CHAVE_AWS, "a.md": CHAVE_AWS, "b.dat": b"\0" + CHAVE_AWS.encode()})
        self.assertEqual([(a.arquivo, a.linha) for a in achados], [(".env", 0), (".env", 1), ("a.md", 1), ("b.dat", 0)])

    def test_arquivo_com_excecao_nao_esconde_os_seguintes(self):
        excecoes = {"segredo": [{"glob": "a.md"}]}
        achados = segredo.verificar(contexto_de_memoria({"a.md": CHAVE_AWS, "b.md": CHAVE_AWS}, excecoes=excecoes))
        self.assertEqual([a.arquivo for a in achados], ["b.md"])

    def test_binario_so_conta_trecho_legivel_e_da_um_achado(self):
        chave = CHAVE_AWS.encode()
        self.assertEqual(len(self.verificar({"a.dat": b"\0" + chave + b"\0\xff" + chave + b"\0"})), 1)
        self.assertEqual(self.verificar({"a.dat": b"\0" + chave[:10] + b"\0" + chave[10:]}), [])

    def test_binario_com_senha_na_url_curta(self):
        url = ("ftp://a:" + "k9Zq" + "@b").encode()
        self.assertEqual(len(self.verificar({"a.dat": b"\0" + url + b"\0"})), 1)

    def test_cada_arquivo_proibido_pelo_nome(self):
        nomes = (
            ".env", ".env.local", "a.pem", "a.p12", "a.pfx", "a.keystore", "a.jks", ".npmrc", ".netrc", "id_rsa",
            "id_ed25519", "id_ecdsa", "credentials.json", "service-account-x.json", "minha_key.json", "a.kdbx",
        )
        achados = self.verificar({"pasta/" + nome: "x" for nome in nomes})
        self.assertEqual([a.arquivo for a in achados], ["pasta/" + nome for nome in nomes])


if __name__ == "__main__":
    unittest.main()
