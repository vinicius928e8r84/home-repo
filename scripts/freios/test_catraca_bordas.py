import unittest
from types import SimpleNamespace

from scripts.freios import catraca
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.contexto import Achado
from scripts.freios.git import montar_contexto


def contar_xis(ctx):
    achados = []
    for entrada in ctx.alvos:
        achados += [Achado("xis", entrada.caminho, "x") for _ in range(ctx.texto(entrada).count("x"))]
    return achados


XIS = SimpleNamespace(verificar=contar_xis)


class TesteDaCatracaPorDentro(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)

    def na_main(self, arquivos):
        for caminho, conteudo in arquivos.items():
            self.repo.adicionar(caminho, conteudo)
        sha = self.repo.commitar("main")
        self.repo.git("checkout", "-q", "-b", "feature")
        return sha

    def aplicar(self, soltos=(), base="main"):
        ctx = montar_contexto(self.repo.raiz, "tudo", base)
        falhas, divida = catraca.aplicar(ctx, XIS, [*soltos, *contar_xis(ctx)])
        return falhas, divida, ctx

    def test_a_divida_soma_so_os_grupos_que_passaram(self):
        self.na_main({"a.txt": "xx", "b.txt": "xxx", "c.txt": "x"})
        self.repo.adicionar("c.txt", "xx")
        falhas, divida, _ = self.aplicar()
        self.assertEqual([a.arquivo for a in falhas], ["c.txt"])
        self.assertEqual(divida, 5)

    def test_a_falha_diz_o_commit_curto_da_main(self):
        sha = self.na_main({"a.txt": "x"})
        self.repo.adicionar("a.txt", "xx")
        falhas, _, _ = self.aplicar()
        self.assertIn(f"piorou: 2 contra 1 na main ({sha[:7]});", falhas[0].detalhe)

    def test_as_falhas_saem_em_ordem_de_arquivo(self):
        self.na_main({"base.txt": "nada"})
        for nome in ("c.txt", "a.txt", "b.txt"):
            self.repo.adicionar(nome, "x")
        ctx = montar_contexto(self.repo.raiz, "tudo", "main")
        falhas, _ = catraca.aplicar(ctx, XIS, list(reversed(contar_xis(ctx))))
        self.assertEqual([a.arquivo for a in falhas], ["a.txt", "b.txt", "c.txt"])

    def test_achado_sem_arquivo_reprova_uma_vez_so_e_nao_conta_como_divida(self):
        self.na_main({"a.txt": "x"})
        solto = Achado("xis", "", "do repositório inteiro")
        falhas, divida, _ = self.aplicar([solto])
        self.assertEqual((falhas, divida), ([solto], 1))

    def test_so_achado_sem_arquivo_reprova_sem_divida(self):
        self.na_main({"a.txt": "nada"})
        solto = Achado("xis", "", "do repositório inteiro")
        self.assertEqual(self.aplicar([solto])[:2], ([solto], 0))

    def test_sem_achado_e_sem_main_nao_avisa_nada(self):
        self.na_main({"a.txt": "nada"})
        falhas, divida, ctx = self.aplicar(base="origin/main")
        self.assertEqual((falhas, divida, ctx.avisos), ([], 0, []))

    def test_divida_de_um_arquivo_nao_paga_a_de_outro(self):
        self.na_main({"a.txt": "xxxxx", "b.txt": "x"})
        self.repo.adicionar("a.txt", "x")
        self.repo.adicionar("b.txt", "xx")
        falhas, _, _ = self.aplicar()
        self.assertEqual([a.arquivo for a in falhas], ["b.txt"])


if __name__ == "__main__":
    unittest.main()
