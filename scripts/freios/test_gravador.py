import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.freios import ambiente, gravador

TESTE = (
    "import os\nimport subprocess\nimport unittest\nfrom pathlib import Path\n\n\nclass T(unittest.TestCase):\n"
    "    def test_a(self):\n        Path(__file__).with_name('lido.txt').read_text()\n"
    "        os.listdir(os.path.dirname(__file__))\n"
    "        with open(Path(os.environ['SAIDA_DO_TESTE']), 'w') as f:\n            f.write('x')\n"
    "        subprocess.run(['echo', 'oi'], check=True, capture_output=True)\n"
    "        self.assertTrue(True)\n"
)
QUEBRADO = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.fail('quebrou')\n"


class TesteDoGravador(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)
        (self.raiz / "pkg").mkdir()
        (self.raiz / "pkg" / "__init__.py").write_text("")
        (self.raiz / "pkg" / "lido.txt").write_text("1")
        self.saida = self.raiz / "gravacao.json"

    def rodar(self, nome, conteudo):
        (self.raiz / "pkg" / nome).write_text(conteudo)
        ambiente_do_filho = {**os.environ, "PYTHONPATH": str(ambiente.PASTA.parents[1]), "SAIDA_DO_TESTE": str(self.raiz / "escrito.txt")}
        resposta = subprocess.run(
            [sys.executable, "-m", "scripts.freios.gravador", f"pkg.{nome[:-3]}", str(self.saida)],
            cwd=self.raiz, env=ambiente_do_filho, capture_output=True, check=False,
        )
        return resposta.returncode

    def test_grava_o_que_o_teste_abriu_listou_e_executou(self):
        self.assertEqual(self.rodar("test_a.py", TESTE), 0)
        gravacao = json.loads(self.saida.read_text())
        self.assertIs(gravacao["abertos"][str(self.raiz / "pkg" / "lido.txt")], False)
        self.assertIs(gravacao["abertos"][str(self.raiz / "escrito.txt")], True)
        self.assertIn(str(self.raiz / "pkg"), gravacao["pastas"])
        self.assertEqual(gravacao["subprocessos"][0]["args"], ["echo", "oi"])
        self.assertIn(str(self.raiz / "pkg" / "test_a.py"), gravacao["modulos"])

    def test_modulo_que_declara_os_filhos_conhecidos_grava_a_declaracao(self):
        self.rodar("test_d.py", TESTE)
        self.assertIs(json.loads(self.saida.read_text())["filhos_conhecidos"], False)
        self.rodar("test_e.py", "FILHOS_CONHECIDOS = True\n" + TESTE)
        self.assertIs(json.loads(self.saida.read_text())["filhos_conhecidos"], True)

    def test_teste_que_falha_sai_com_um_mas_ainda_grava(self):
        self.assertEqual(self.rodar("test_q.py", QUEBRADO), 1)
        self.assertTrue(self.saida.exists())

    def test_modulo_que_nao_importa_sai_com_um(self):
        self.assertEqual(self.rodar("test_i.py", "import nao_existe_mesmo\n"), 1)


class TesteDoGancho(unittest.TestCase):
    def test_abertura_relativa_que_nao_existe_e_ignorada(self):
        gravacao = gravador.Gravacao()
        gravacao.gancho("open", ("nome-que-nao-existe-aqui.txt", "r", 0))
        gravacao.gancho("open", (3, "r", 0))
        self.assertEqual(gravacao.abertos, {})

    def test_leitura_depois_de_escrita_conta_como_leitura(self):
        gravacao = gravador.Gravacao()
        gravacao.gancho("open", ("/x/y", "w", 0))
        gravacao.gancho("open", ("/x/y", "r", 0))
        self.assertIs(gravacao.abertos["/x/y"], False)

    def test_arquivo_aberto_para_ler_e_escrever_conta_como_leitura(self):
        for modo in ("r+", "rb+", "a+", "w+"):
            gravacao = gravador.Gravacao()
            gravacao.gancho("open", ("/x/y", modo, 0))
            self.assertIs(gravacao.abertos["/x/y"], False, modo)
        for modo in ("w", "wb", "a", "x"):
            gravacao = gravador.Gravacao()
            gravacao.gancho("open", ("/x/y", modo, 0))
            self.assertIs(gravacao.abertos["/x/y"], True, modo)

    def test_fork_conta_como_subprocesso(self):
        gravacao = gravador.Gravacao()
        gravacao.gancho("os.fork", ())
        self.assertEqual(len(gravacao.subprocessos), 1)

    def test_listagem_sem_caminho_e_a_pasta_atual(self):
        gravacao = gravador.Gravacao()
        gravacao.gancho("os.listdir", (None,))
        self.assertEqual(gravacao.pastas, {os.getcwd()})


if __name__ == "__main__":
    unittest.main()
