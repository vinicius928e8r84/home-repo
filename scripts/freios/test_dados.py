import os
import tempfile
import unittest
from pathlib import Path

from scripts.freios import dados, grafo

ARQUIVOS = {
    "p/__init__.py": "", "p/t.py": "from p import lib\n", "p/lib.py": "", "p/dados.json": "{}",
    "p/script.py": "from p import lib\n", "p/outro.py": "", "p/usado.py": "from p import lib\n",
}


class TesteDeDados(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = os.path.realpath(self.pasta.name)
        self.repo = grafo.Repositorio(ARQUIVOS, lambda c: ARQUIVOS[c].encode())
        self.fechamento = self.repo.fechamento("p/t.py")

    def caminho(self, rel):
        return os.path.join(self.raiz, rel)

    def gravacao(self, **partes):
        base = {"cwd": self.raiz, "abertos": {}, "pastas": [], "subprocessos": [], "modulos": []}
        return {**base, **partes}

    def calcular(self, **partes):
        return dados.dados_da_gravacao(self.raiz, self.repo, self.gravacao(**partes), self.fechamento, [])

    def test_arquivo_de_dados_aberto_para_leitura_entra(self):
        achado = self.calcular(abertos={self.caminho("p/dados.json"): False})
        self.assertEqual(achado.arquivos, {"p/dados.json"})

    def test_arquivo_so_escrito_nao_entra(self):
        self.assertEqual(self.calcular(abertos={self.caminho("p/dados.json"): True}).arquivos, set())

    def test_modulo_carregado_dentro_do_grafo_nao_vira_dado_e_nao_levanta_alarme(self):
        achado = self.calcular(
            abertos={self.caminho("p/lib.py"): False}, modulos=[self.caminho("p/lib.py"), self.caminho("p/t.py")],
        )
        self.assertEqual(achado.arquivos, set())
        self.assertEqual(achado.sempre, [])

    def test_modulo_carregado_fora_do_grafo_obriga_a_rodar_sempre(self):
        achado = self.calcular(modulos=[self.caminho("p/outro.py")])
        self.assertEqual(len(achado.sempre), 1)
        self.assertIn("p/outro.py", achado.sempre[0])

    def test_a_propria_maquinaria_nao_conta_como_import_escondido(self):
        achado = self.calcular(modulos=[self.caminho("scripts/freios/gravador.py"), self.caminho("scripts/__init__.py")])
        self.assertEqual(achado.sempre, [])

    def test_temporarios_pycache_e_git_ficam_de_fora(self):
        achado = self.calcular(abertos={
            os.path.join(tempfile.gettempdir(), "x", "y.txt"): False,
            self.caminho("p/__pycache__/lib.pyc"): False,
            self.caminho(".git/config"): False,
        })
        self.assertEqual((achado.arquivos, achado.absolutos), (set(), set()))

    def test_arquivo_fora_do_repositorio_e_do_sistema_vira_dado_absoluto(self):
        achado = self.calcular(abertos={"/home/ninguem/modelo.bin": False})
        self.assertEqual(achado.absolutos, {"/home/ninguem/modelo.bin"})

    def test_pasta_listada_dentro_do_repositorio_entra_e_fora_dele_vira_absoluta(self):
        achado = self.calcular(pastas=[self.caminho("p"), "/home/ninguem/dados"])
        self.assertEqual(achado.pastas, {"p"})
        self.assertEqual(achado.absolutos, {"/home/ninguem/dados/"})

    def test_git_lendo_o_estado_do_repositorio_obriga_a_rodar_sempre(self):
        for caminho in (self.caminho(".git/HEAD"), "/home/ninguem/repo/.git/worktrees/x/index"):
            achado = self.rastreado([("le", caminho)])
            self.assertEqual(len(achado.sempre), 1, caminho)

    def test_rede_do_ferramental_so_e_ignorada_quando_o_modulo_declara(self):
        subprocesso = {"exe": "echo", "args": ["echo"], "cwd": "/tmp/xyz"}
        gravacao = self.gravacao(subprocessos=[subprocesso])
        eventos = [("sempre", "rede: 20.1.2.3"), ("cria", self.caminho("p/novo.txt"))]
        for ignorar, esperado in ((False, 2), (True, 1)):
            achado = dados.dados_da_gravacao(self.raiz, self.repo, gravacao, self.fechamento, eventos, ignorar)
            self.assertEqual(len(achado.sempre), esperado)

    def test_so_perguntar_se_existe_o_git_do_repositorio_nao_obriga(self):
        achado = self.rastreado([("existe", self.caminho(".git"), True, False), ("le", self.caminho(".git"))])
        self.assertEqual(achado.sempre, [])

    def test_git_em_pasta_temporaria_nao_obriga(self):
        eventos = [("le", "/tmp/xyz/.git/HEAD"), ("lista", "/tmp/xyz/.git/refs"), ("le", "/home/ninguem/.gitconfig")]
        achado = self.rastreado(eventos)
        self.assertEqual(achado.sempre, [])
        self.assertEqual(achado.absolutos, {"/home/ninguem/.gitconfig"})

    def test_subprocesso_sem_rastro_dos_filhos_obriga_a_rodar_sempre(self):
        subprocesso = {"exe": "echo", "args": ["echo", "oi"], "cwd": "/tmp/xyz"}
        gravacao = self.gravacao(subprocessos=[subprocesso])
        sem_rastro = dados.dados_da_gravacao(self.raiz, self.repo, gravacao, self.fechamento, None)
        self.assertEqual(len(sem_rastro.sempre), 1)
        self.assertEqual(self.calcular().sempre, [])
        self.assertEqual(self.calcular(subprocessos=[subprocesso]).sempre, [])

    def rastreado(self, eventos):
        subprocesso = {"exe": "echo", "args": ["echo", "oi"], "cwd": "/tmp/xyz"}
        return dados.dados_da_gravacao(self.raiz, self.repo, self.gravacao(subprocessos=[subprocesso]), self.fechamento, eventos)

    def test_o_que_o_filho_leu_entra_nos_dados(self):
        achado = self.rastreado([
            ("le", self.caminho("p/dados.json")), ("le", "/home/ninguem/modelo.bin"), ("le", "/usr/lib/x.so"),
            ("lista", self.caminho("p")), ("exec", "/home/ninguem/bin/ffmpeg", True), ("exec", "/home/ninguem/bin2/ffmpeg", False),
            ("existe", self.caminho("p/talvez.json"), False, False), ("existe", self.caminho("p/lib.py"), True, False),
            ("le", self.caminho("p/__pycache__/a.pyc")), ("le", "/tmp/qualquer"),
        ])
        self.assertTrue({"p/dados.json", "p/lib.py"} <= achado.arquivos)
        self.assertEqual(achado.absolutos, {"/home/ninguem/modelo.bin", "/home/ninguem/bin/ffmpeg"})
        self.assertEqual(achado.pastas, {"p"})
        self.assertEqual(achado.ausentes, {self.caminho("p/talvez.json"), "/home/ninguem/bin2/ffmpeg"})
        self.assertEqual(achado.sempre, [])

    def test_rede_e_criar_ou_remover_fora_de_tmp_obrigam_a_rodar_sempre(self):
        self.assertEqual(len(self.rastreado([("sempre", "rede: 1.2.3.4")]).sempre), 1)
        self.assertEqual(len(self.rastreado([("cria", self.caminho("p/novo.txt"))]).sempre), 1)
        self.assertEqual(self.rastreado([("cria", "/tmp/x/novo.txt"), ("cria", self.caminho("p/__pycache__/a.pyc"))]).sempre, [])

    def test_python_com_m_traz_o_modulo_e_o_fechamento(self):
        subprocesso = {"exe": "python3", "args": ["python3", "-m", "p.usado"], "cwd": self.raiz}
        achado = self.calcular(subprocessos=[subprocesso])
        self.assertTrue({"p/usado.py", "p/lib.py"} <= achado.arquivos)

    def test_python_com_c_traz_os_modulos_do_programa(self):
        subprocesso = {"exe": "python3", "args": ["python3", "-c", "from p import usado"], "cwd": self.raiz}
        self.assertIn("p/usado.py", self.calcular(subprocessos=[subprocesso]).arquivos)

    def test_script_passado_como_argumento_traz_o_fechamento_dele(self):
        subprocesso = {"exe": "python3", "args": ["python3", "p/script.py"], "cwd": self.raiz}
        self.assertTrue({"p/script.py", "p/lib.py"} <= self.calcular(subprocessos=[subprocesso]).arquivos)

    def test_arquivo_de_dados_aberto_que_e_python_traz_o_fechamento(self):
        achado = self.calcular(abertos={self.caminho("p/script.py"): False})
        self.assertTrue({"p/script.py", "p/lib.py"} <= achado.arquivos)

    def test_json_de_ida_e_volta(self):
        original = dados.Dados({"a"}, {"b"}, {"/c"}, ["d"])
        self.assertEqual(dados.Dados.de_json(original.para_json()), original)


class TesteDoRelativo(unittest.TestCase):
    def test_caminho_dentro_e_fora_da_raiz(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = os.path.realpath(pasta)
            Path(raiz, "a").mkdir()
            self.assertEqual(dados.relativo(raiz, os.path.join(raiz, "a", "b.txt")), "a/b.txt")
            self.assertIsNone(dados.relativo(raiz, "/home/ninguem/x"))


if __name__ == "__main__":
    unittest.main()
