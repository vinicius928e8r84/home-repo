import os
import subprocess
import unittest
from unittest import mock

from scripts.crew_pasta import pasta_temporaria
from scripts.test_crew import CrewCase


def git(pasta, *args):
    subprocess.run(["git", "-C", pasta, "-c", "user.name=t", "-c", "user.email=t@t"] + list(args), check=True, capture_output=True)


class AutopullCase(CrewCase):
    def setUp(self):
        super().setUp()
        self.auto = self.crew.module("crew_autopull")
        base = pasta_temporaria(self, "autopull-")
        self.origem, self.raiz, self.outro = (os.path.join(base, n) for n in ("origem", "raiz", "outro"))
        subprocess.run(["git", "init", "-q", "-b", "main", "--bare", self.origem], check=True)
        subprocess.run(["git", "clone", "-q", self.origem, self.raiz], check=True, capture_output=True)
        subprocess.run(["git", "clone", "-q", self.origem, self.outro], check=True, capture_output=True)
        self.publicar("a.txt", "1\n", self.raiz)
        git(self.outro, "pull", "-q")
        self.t = 1000.0

    def publicar(self, nome, texto, pasta=None):
        pasta = pasta or self.outro
        with open(os.path.join(pasta, nome), "w", encoding="utf-8") as f:
            f.write(texto)
        git(pasta, "add", nome)
        git(pasta, "commit", "-q", "-m", nome)
        git(pasta, "push", "-q", "origin", "main")

    def rodar(self):
        self.t += 200
        return self.auto.rodada(self.raiz, self.t)

    def avisos(self):
        return [e for e in self.events() if e["kind"] == "autopull_falhou"]

    def ler(self, nome):
        with open(os.path.join(self.raiz, nome), encoding="utf-8") as f:
            return f.read()

    def test_avanca_e_mantem_a_edicao_local(self):
        with open(os.path.join(self.raiz, "local.txt"), "w", encoding="utf-8") as f:
            f.write("meu\n")
        git(self.raiz, "add", "local.txt")
        with open(os.path.join(self.raiz, "a.txt"), "a", encoding="utf-8") as f:
            f.write("edicao\n")
        self.publicar("b.txt", "novo\n")
        self.assertEqual(self.rodar(), "atualizado")
        self.assertEqual(self.ler("b.txt"), "novo\n")
        self.assertEqual(self.ler("a.txt"), "1\nedicao\n")
        self.assertEqual(self.ler("local.txt"), "meu\n")
        self.assertEqual(self.avisos(), [])

    def test_sem_novidade_nao_faz_nada(self):
        self.assertIsNone(self.rodar())

    def test_com_estado_isolado_nao_mexe_no_checkout_de_verdade(self):
        self.publicar("b.txt", "novo\n")
        with mock.patch.object(self.crew, "ROOT", self.raiz):
            self.assertIsNone(self.auto.rodada())
            self.assertFalse(os.path.exists(os.path.join(self.raiz, "b.txt")))
            with mock.patch.dict(os.environ):
                del os.environ["CREW_STATE_DIR"]
                self.assertEqual(self.auto.rodada(), "atualizado")

    def test_respeita_o_intervalo(self):
        self.publicar("b.txt", "novo\n")
        self.t = 1000.0
        self.auto.rodada(self.raiz, 5000.0)
        self.publicar("c.txt", "outro\n")
        self.assertIsNone(self.auto.rodada(self.raiz, 5010.0))
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "c.txt")))

    def test_conflito_avisa_uma_vez_so(self):
        with open(os.path.join(self.raiz, "a.txt"), "w", encoding="utf-8") as f:
            f.write("local\n")
        git(self.raiz, "commit", "-q", "-a", "-m", "local")
        self.publicar("b.txt", "novo\n")
        self.assertEqual(self.rodar(), "falhou")
        self.assertIsNone(self.rodar())
        self.assertIsNone(self.rodar())
        self.assertEqual(len(self.avisos()), 1)
        self.assertEqual(self.ler("a.txt"), "local\n")

    def test_edicao_que_colide_deixa_tudo_como_estava(self):
        self.publicar("a.txt", "2\n")
        with open(os.path.join(self.raiz, "a.txt"), "w", encoding="utf-8") as f:
            f.write("minha\n")
        self.assertEqual(self.rodar(), "falhou")
        self.assertEqual(self.ler("a.txt"), "minha\n")
        self.assertEqual(len(self.avisos()), 1)

    def test_novo_commit_depois_da_falha_tenta_de_novo(self):
        with open(os.path.join(self.raiz, "a.txt"), "w", encoding="utf-8") as f:
            f.write("local\n")
        git(self.raiz, "commit", "-q", "-a", "-m", "local")
        self.publicar("b.txt", "novo\n")
        self.rodar()
        self.publicar("c.txt", "outro\n")
        self.assertEqual(self.rodar(), "falhou")
        self.assertEqual(len(self.avisos()), 2)


if __name__ == "__main__":
    unittest.main()
