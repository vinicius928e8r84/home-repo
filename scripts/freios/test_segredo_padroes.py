import unittest

from scripts.freios import segredo

MISTURA = "a1B2c3D4e5F6g7H8i9J0" * 6


def pedaco(tamanho):
    return MISTURA[:tamanho]


GOOGLE = "AI" + "za"
SLACK = "xo" + "x"
JWT = "ey" + "J"
SK = "s" + "k-"
PEM = "-----BEGIN {}PRIVATE" + " KEY{}-----"


class TesteDosPadroes(unittest.TestCase):
    def acha(self, nome, *textos):
        for texto in textos:
            with self.subTest(tamanho=len(texto)):
                self.assertEqual(segredo.achar_na_linha(texto), nome)

    def passa(self, *textos):
        self.acha(None, *textos)

    def test_chave_privada_de_todo_tipo(self):
        tipos = ("", "RSA ", "EC ", "OPENSSH ", "ENCRYPTED ", "X Y ")
        self.acha("chave privada", *(PEM.format(tipo, "") for tipo in tipos))
        self.acha("chave privada", PEM.format("PGP ", " BLOCK"))
        self.passa(PEM.format("RSA ", "").replace("PRIVATE", "PUBLIC"))

    def test_chave_da_aws_permanente_e_temporaria(self):
        for prefixo in ("AK" + "IA", "AS" + "IA"):
            self.acha("chave de acesso da AWS", prefixo + "Z9" * 8, f"x={prefixo}{'A0' * 8};")
            self.passa(prefixo + "Z" * 15, prefixo + "Z" * 17, "X" + prefixo + "Z" * 16)

    def test_chave_do_google(self):
        self.acha("chave de API do Google", GOOGLE + pedaco(35), GOOGLE + "-_" + pedaco(33))
        self.passa(GOOGLE + pedaco(34), GOOGLE + pedaco(36), "x" + GOOGLE + pedaco(35))

    def test_cada_tipo_de_token_do_github(self):
        for letra in "pousr":
            self.acha("token do GitHub", "gh" + letra + "_" + pedaco(36), "gh" + letra + "_" + pedaco(80))
        self.passa("gh" + "p_" + pedaco(35), "gh" + "x_" + pedaco(36), "x" + "gh" + "p_" + pedaco(36))

    def test_token_fino_do_github(self):
        fino = "github" + "_pat_"
        self.acha("token do GitHub", fino + pedaco(50), fino + pedaco(20) + "_" + pedaco(29))
        self.passa(fino + pedaco(49))

    def test_cada_tipo_de_token_do_slack(self):
        for letra in "abprs":
            self.acha("token do Slack", SLACK + letra + "-" + pedaco(10), SLACK + letra + "-12-34-" + pedaco(4))
        self.passa(SLACK + "b-" + pedaco(9), SLACK + "z-" + pedaco(10), "x" + SLACK + "b-" + pedaco(10))

    def test_chave_sk_de_cada_familia(self):
        for familia in ("", "ant-", "proj-"):
            self.acha("chave de API (sk-)", SK + familia + pedaco(24))
        self.acha("chave de API (sk-)", SK + "a_b-" + pedaco(20))
        self.passa(SK + pedaco(23), "ta" + SK + pedaco(24))

    def test_jwt_com_as_tres_partes(self):
        partes = (JWT + pedaco(10), JWT + pedaco(10), pedaco(10))
        self.acha("JWT", ".".join(partes), ".".join((JWT + "-_" + pedaco(8), JWT + "-_" + pedaco(8), "-_" + pedaco(8))))
        for indice in range(3):
            curtas = [parte[:-1] if i == indice else parte for i, parte in enumerate(partes)]
            self.passa(".".join(curtas))
        self.passa("x" + ".".join(partes), "x".join(partes))

    def test_token_do_telegram_solto_e_na_url_da_api(self):
        for digitos in ("12345678", "123456789", "1234567890"):
            self.acha("token de bot do Telegram", f"{digitos}:{pedaco(35)}", f"/bot{digitos}:-_{pedaco(33)}/getMe")
        self.passa("1234567:" + pedaco(35), "12345678901:" + pedaco(35), "123456789:" + pedaco(34), "123456789:" + pedaco(36))


if __name__ == "__main__":
    unittest.main()
