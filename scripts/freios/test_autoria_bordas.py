import os
import unittest
from unittest import mock

from scripts.freios import autoria
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.git import montar_contexto

DONO = "dono@example.com"


class TesteDasBordasDaAutoria(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)
        self.repo.adicionar("a.txt", "base\n")
        self.repo.commitar("base")
        self.repo.git("branch", "base")
        self.aceitos = ["noreply@github.com"]

    def commitar(self, mensagem, email=DONO, committer=DONO):
        self.repo.git("config", "user.email", committer)
        self.repo.git("commit", "-q", "--allow-empty", "-m", mensagem, "--author", f"Alguem <{email}>")

    def verificar(self, base="base"):
        ctx = montar_contexto(self.repo.raiz, "tudo", base)
        limites = {"emails_do_dono": [DONO], "emails_de_commit_aceitos": self.aceitos}
        ctx.limites = {**ctx.limites, "autoria": limites}
        return autoria.verificar(ctx)

    def test_coautor_com_espaco_ou_tab_antes_dos_dois_pontos_falha(self):
        for antes in (" ", "   ", "\t", "\t\t", " \t "):
            with self.subTest(antes=antes):
                self.repo.git("reset", "-q", "--hard", "base")
                self.commitar(f"um\n\nCo-Authored-By{antes}: Alguem <a@example.com>")
                self.assertEqual(len(self.verificar()), 1)

    def test_falar_de_coautor_no_meio_da_frase_passa(self):
        self.commitar("um\n\nO freio procura a linha Co-authored-by: na mensagem.")
        self.assertEqual(self.verificar(), [])

    def test_committer_do_dono_ignora_maiusculas(self):
        self.commitar("um", committer="DONO@Example.com")
        self.assertEqual(self.verificar(), [])

    def test_committer_aceito_ignora_maiusculas_na_lista(self):
        self.aceitos = ["NoReply@GitHub.com"]
        self.commitar("um", committer="noreply@github.com")
        self.assertEqual(self.verificar(), [])

    def test_o_aceito_como_committer_nao_vale_como_autor(self):
        self.commitar("um", email="noreply@github.com")
        achados = self.verificar()
        self.assertEqual(len(achados), 1)
        self.assertIn("autor noreply@github.com", achados[0].detalhe)

    def test_os_tres_problemas_do_mesmo_commit_aparecem_juntos(self):
        self.commitar("um\n\nCo-authored-by: X <x@example.com>", email="a@example.com", committer="c@example.com")
        achados = self.verificar()
        self.assertEqual(len(achados), 1)
        self.assertTrue(achados[0].detalhe.endswith("autor a@example.com, committer c@example.com, tem Co-authored-by"))

    def test_o_achado_e_do_commit_e_nao_de_um_arquivo(self):
        self.commitar("um", email="intruso@example.com")
        self.assertEqual([a.arquivo for a in self.verificar()], [""])
        with mock.patch.dict(os.environ, {"CI": "true"}):
            self.assertEqual([a.arquivo for a in self.verificar(base="origin/main")], [""])


if __name__ == "__main__":
    unittest.main()
