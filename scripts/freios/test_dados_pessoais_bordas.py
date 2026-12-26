import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import dados_pessoais
from scripts.freios.apoio_de_teste import contexto_de_memoria

BARRA = chr(92)
ARROBA = "@"
EMAIL = "fulana" + ARROBA + "provedor.com"
IP_PRIVADO = ".".join(["10", "9", "8", "7"])
USUARIOS = "/" + "Users" + "/"


def ip(*octetos):
    return ".".join(map(str, octetos))


class BaseDasBordas(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.lista = Path(pasta.name) / "nomes.txt"

    def achados(self, texto):
        ambiente = {"HOME": str(self.lista.parent), "FREIOS_NOMES": str(self.lista)}
        with mock.patch.dict(os.environ, ambiente, clear=True):
            return dados_pessoais.verificar(contexto_de_memoria({"a.md": texto}))

    def falham(self, tipo, *textos):
        for texto in textos:
            with self.subTest(falha=texto):
                achados = self.achados(texto)
                self.assertEqual(len(achados), 1)
                self.assertIn(tipo, achados[0].detalhe)

    def passam(self, *textos):
        for texto in textos:
            with self.subTest(passa=texto):
                self.assertEqual(self.achados(texto), [])


class TesteDoEmail(BaseDasBordas):
    def test_cada_forma_de_endereco_falha(self):
        locais = ("f", "F", "9f", "fulana.silva", "fulana_silva", "fulana%x", "fulana+x", "fulana-silva", "FULANA9")
        dominios = ("provedor.com", "mail.provedor.com", "pro-vedor9.io", "PROVEDOR.COM.BR", "a.b.c.museum")
        self.falham("e-mail", *(local + ARROBA + "provedor.com" for local in locais))
        self.falham("e-mail", *("fulana" + ARROBA + dominio for dominio in dominios))

    def test_pontuacao_em_volta_nao_esconde_o_endereco(self):
        for molde in ("<{}>", "({}),", "mailto:{}", '"{}"', "**{}**", "{}.", "/{}/"):
            self.falham("e-mail", molde.format(EMAIL))

    def test_o_que_nao_e_endereco_passa(self):
        self.passam("fulana" + ARROBA + "provedor", "fulana" + ARROBA + "provedor.c", "fulana" + ARROBA + "provedor.com-x")

    def test_endereco_sem_dono_so_vale_inteiro(self):
        self.passam("git" + ARROBA + "provedor.com", "NoReply" + ARROBA + "provedor.com", "no-reply" + ARROBA + "x.com")
        self.falham("e-mail", "git2" + ARROBA + "provedor.com", "xnoreply" + ARROBA + "provedor.com")

    def test_cada_dominio_de_exemplo_e_subdominio_dele_passam(self):
        for dominio in (
            "example.com", "example.net", "example.org", "exemplo.com", "exemplo.com.br", "users.noreply.github.com",
            "noreply.github.com", "a.example", "a.test", "a.invalid", "a.localhost",
        ):
            self.passam("fulana" + ARROBA + dominio, "fulana" + ARROBA + "sub." + dominio)

    def test_dominio_que_so_termina_igual_ao_de_exemplo_falha(self):
        for dominio in ("meuexample.com", "example.com.provedor.net", "github.com", "test.com", "exemplo.net"):
            self.falham("e-mail", "fulana" + ARROBA + dominio)

    def test_endereco_de_exemplo_nao_esconde_o_seguinte(self):
        self.falham("e-mail", "a" + ARROBA + "example.com " + EMAIL)


class TesteDoIp(BaseDasBordas):
    def test_bordas_das_faixas(self):
        self.falham("IP", *(ip(*p) for p in ((1, 1, 1, 1), (126, 0, 0, 1), (128, 0, 0, 1), (254, 255, 255, 255))))
        self.falham("IP", *(ip(*p) for p in ((192, 0, 3, 1), (198, 51, 101, 1), (203, 0, 114, 1), (192, 1, 2, 1))))
        self.passam(*(ip(*p) for p in ((192, 0, 2, 1), (198, 51, 100, 1), (203, 0, 113, 1), (8, 8, 8, 256))))

    def test_faixa_de_exemplo_nao_esconde_o_ip_seguinte(self):
        self.falham("IP", "127.0.0.1 " + IP_PRIVADO, "192.0.2.1 e " + IP_PRIVADO)

    def test_ip_com_mascara_porta_ou_pontuacao_falha(self):
        for molde in ("{}/24", "{}:22", "({})", "ip={}", "{}, {}", "root" + ARROBA + "{}"):
            self.falham("IP", molde.format(IP_PRIVADO, IP_PRIVADO))

    def test_numero_mais_comprido_nao_e_ip(self):
        self.passam("1" + ip(100, 9, 8, 7), IP_PRIVADO + "x", "x." + IP_PRIVADO, IP_PRIVADO + ".1")


class TesteDoCaminho(BaseDasBordas):
    def test_cada_barra_e_cada_unidade_do_windows(self):
        for barra in (BARRA, BARRA * 2, "/", "//"):
            for unidade in ("C", "d", "Z"):
                for pasta in ("Users", "users", "USERS"):
                    self.falham("caminho", unidade + ":" + barra + pasta + barra + "fulano" + barra + "x")

    def test_o_que_nao_e_unidade_do_windows_passa(self):
        self.passam("AC:" + BARRA + "Users" + BARRA + "fulano")
        self.passam("abC:" + BARRA + "Users" + BARRA + "fulano")

    def test_o_nome_para_em_espaco_aspas_e_dois_pontos(self):
        chaves = set()
        for fim in ("", "/x", " x", '"', "'", "`", ":x", BARRA + "x"):
            for inicio in (USUARIOS, "C:" + USUARIOS):
                self.falham("caminho", inicio + "fulano" + fim)
                chaves.add(self.achados(inicio + "fulano" + fim)[0].grupo)
        self.assertEqual(len(chaves), 1)

    def test_users_dentro_de_outro_caminho_passa(self):
        self.passam(*(antes + USUARIOS + "fulano" for antes in ("src", "a.b", "~", "$HOME", "%X%", "${X}", ".", "x-")))

    def test_cada_marcador_no_lugar_do_nome_passa(self):
        for marcador in "<$%{[(*~.…":
            self.passam(USUARIOS + marcador + "x", "C:" + USUARIOS + marcador + "x")

    def test_cada_pasta_generica_passa_e_nome_parecido_falha(self):
        for pasta in (
            "Public", "default", "Shared", "all", "user", "username", "usuario", "usuário", "nome", "name",
        ):
            self.passam(USUARIOS + pasta)
            self.falham("caminho", USUARIOS + pasta + "9")


class TesteDosNomes(BaseDasBordas):
    def test_linha_com_espaco_em_volta_vale_e_nome_com_ponto_e_literal(self):
        self.lista.write_text("  Beltrano  \n   \nA.B\n", encoding="utf-8")
        self.falham("nome da lista", "oi Beltrano", "oi a.b!", "Beltrano")
        self.passam("oi axb", "xBeltrano", "Beltranox", "")

    def test_lista_so_com_comentario_nao_acha_nada_nem_avisa(self):
        self.lista.write_text("# nada\n\n", encoding="utf-8")
        self.passam("nada # nada", "qualquer texto")

    def test_acento_no_texto_ou_na_lista_da_no_mesmo(self):
        self.lista.write_text("João\nCecilia\n", encoding="utf-8")
        self.falham("nome da lista", "Joao", "JOÃO", "Cecília", "Joa" + chr(0x303) + "o")

    def test_lista_que_nao_e_utf8_avisa_sem_quebrar(self):
        self.lista.write_bytes(b"Jo\xe3o\n")
        ctx = contexto_de_memoria({"a.md": "x"})
        with mock.patch.dict(os.environ, {"FREIOS_NOMES": str(self.lista)}):
            self.assertEqual(dados_pessoais.verificar(ctx), [])
        self.assertEqual(len(ctx.avisos), 1)


class TesteDaExcecao(BaseDasBordas):
    def test_arquivo_com_excecao_nao_esconde_os_seguintes(self):
        ctx = contexto_de_memoria({"a.md": EMAIL, "b.md": EMAIL}, excecoes={"dados_pessoais": [{"glob": "a.md"}]})
        with mock.patch.dict(os.environ, {"FREIOS_NOMES": str(self.lista)}):
            self.assertEqual([a.arquivo for a in dados_pessoais.verificar(ctx)], ["b.md"])


class TesteDoGrupo(BaseDasBordas):
    def grupos(self, texto):
        return [a.grupo for a in self.achados(texto)]

    def test_o_grupo_junta_o_mesmo_dado_e_separa_dado_e_tipo(self):
        outro = "outra" + ARROBA + "provedor.com"
        mesmo = self.grupos(f"{EMAIL}\n{EMAIL.upper()} {EMAIL}\n")
        self.assertEqual(len(set(mesmo)), 1)
        self.assertNotEqual(self.grupos(EMAIL), self.grupos(outro))
        self.assertEqual(self.grupos(f"{EMAIL} {outro}"), self.grupos(f"{outro} {EMAIL}"))
        self.assertNotEqual(self.grupos(f"{EMAIL} {outro}"), self.grupos(EMAIL))

    def test_o_grupo_diz_arquivo_e_tipo_sem_o_valor(self):
        grupo = self.grupos(EMAIL)[0]
        self.assertRegex(grupo, r"^a\.md#e-mail#[0-9a-f]{16}$")

    def test_nome_de_usuario_em_maiuscula_e_o_mesmo_dado(self):
        self.assertEqual(self.grupos(USUARIOS + "Fulano"), self.grupos(USUARIOS + "fulano"))


if __name__ == "__main__":
    unittest.main()
