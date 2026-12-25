import shutil
import unittest

from scripts.freios import externos
from scripts.freios.apoio_de_teste import RepositorioTemporario, contexto_de_memoria

NL = chr(10)
ANTIGO = NL.join(["import os", "", "def f():", "    return 1", "", "def g():", "    return 2", ""])
RUFF = {
    "nome": "ruff",
    "quando_existe": ["ruff.toml"],
    "comando": ["ruff", "check", "--no-cache", "--config", "ruff.toml"],
    "formato_json": ["--output-format", "json"],
    "alvo_tudo": ["."],
    "extensoes": [".py"],
}


@unittest.skipUnless(shutil.which("ruff"), "precisa do ruff")
class SoCobraOQuePiora(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)
        self.repo.adicionar("ruff.toml", 'lint.select = ["F401"]' + NL)
        self.repo.adicionar("velho.py", ANTIGO)
        self.repo.commitar("main")
        self.repo.git("checkout", "-q", "-b", "mudanca")

    def medir(self, base="main"):
        ctx = contexto_de_memoria({}, raiz=self.repo.raiz, base=base)
        ctx.limites = {**ctx.limites, "ferramentas": [RUFF]}
        return ctx, externos.verificar(ctx)

    def test_aviso_antigo_em_arquivo_que_nao_mudou_passa(self):
        ctx, achados = self.medir()
        self.assertEqual(achados, [])
        self.assertTrue(any("antigo" in a for a in ctx.avisos))

    def test_arquivo_renomeado_com_o_mesmo_aviso_passa(self):
        self.repo.git("mv", "velho.py", "novo.py")
        self.repo.commitar("renomeia")
        self.assertEqual(self.medir()[1], [])

    def test_linha_movida_passa(self):
        self.repo.adicionar("velho.py", NL.join(["X = 1", "Y = 2", "", ANTIGO]))
        self.repo.commitar("move")
        self.assertEqual(self.medir()[1], [])

    def test_aviso_novo_em_arquivo_velho_conta(self):
        self.repo.adicionar("velho.py", ANTIGO + "import sys" + NL)
        self.repo.commitar("piora")
        achados = self.medir()[1]
        self.assertEqual([a.arquivo for a in achados], ["velho.py"])
        self.assertIn("a main tinha 1", achados[0].detalhe)

    def test_aviso_em_arquivo_novo_conta(self):
        self.repo.adicionar("outro.py", "import os" + NL)
        self.repo.commitar("novo")
        self.assertEqual([a.arquivo for a in self.medir()[1]], ["outro.py"])

    def test_sem_a_main_falha_e_avisa_nunca_passa_calado(self):
        ctx, achados = self.medir(base="origin/nao-existe")
        self.assertEqual(len(achados), 1)
        self.assertTrue(any("não medi a main" in a for a in ctx.avisos))


if __name__ == "__main__":
    unittest.main()
