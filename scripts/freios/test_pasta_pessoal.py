import contextlib
import io
import unittest

from scripts.freios import principal
from scripts.freios.apoio_de_teste import RepositorioTemporario


class TesteDaPastaPessoal(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)

    def rodar(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = principal.main(["--commit", "--raiz", str(self.repo.raiz)])
        return codigo, saida.getvalue()

    def test_o_commit_recusa_arquivo_ignorado_forcado_com_add_f(self):
        self.repo.adicionar(".gitignore", "pessoal/\nconteudo/\nwiki/me/\n")
        for caminho in ("pessoal/a.md", "conteudo/b.md", "wiki/me/c.md"):
            self.repo.escrever(caminho, "x\n")
            self.repo.git("add", "-f", caminho)
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1)
        for caminho in ("pessoal/a.md", "conteudo/b.md", "wiki/me/c.md"):
            self.assertIn(caminho, saida)

    def test_nome_parecido_passa_e_link_para_a_pasta_reprova(self):
        self.repo.adicionar("scripts/pessoal.py", "x = 1\n")
        self.assertEqual(self.rodar()[0], 0)
        self.repo.adicionar_link("pessoal", "../fora")
        self.assertEqual(self.rodar()[0], 1)
