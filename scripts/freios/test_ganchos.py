import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import ganchos, principal
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.contexto import RAIZ_PADRAO

NPM = shutil.which("npm")
SH = shutil.which("sh")


def clone_novo(teste):
    repo = RepositorioTemporario()
    teste.addCleanup(repo.limpar)
    ignorar = shutil.ignore_patterns("node_modules", "__pycache__")
    for pasta in ("scripts/freios", ".githooks"):
        shutil.copytree(RAIZ_PADRAO / pasta, repo.raiz / pasta, ignore=ignorar)
    repo.escrever("scripts/__init__.py", "")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "inicio")
    return repo


def tentar_commit(repo, caminho, conteudo):
    repo.adicionar(caminho, conteudo)
    return subprocess.run(["git", "commit", "-q", "-m", "tentativa"], cwd=repo.raiz, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def preparar(repo):
    return subprocess.run([NPM, "run", "prepare", "--prefix", "scripts/freios"], cwd=repo.raiz, capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout


@unittest.skipUnless(NPM and SH, "npm e sh são necessários")
class LigarNumCloneNovo(unittest.TestCase):
    def setUp(self):
        self.repo = clone_novo(self)

    def test_o_commit_ruim_passa_antes_e_e_barrado_depois_de_preparar(self):
        self.assertEqual(tentar_commit(self.repo, "antes.py", "# ruim\nx = 1\n").returncode, 0)
        self.assertIn("ligados", preparar(self.repo))
        barrado = tentar_commit(self.repo, "depois.py", "# ruim\nx = 1\n")
        self.assertEqual(barrado.returncode, 1)
        self.assertIn("depois.py:1", barrado.stdout + barrado.stderr)

    def test_o_commit_bom_continua_passando_com_os_ganchos_ligados(self):
        preparar(self.repo)
        feito = tentar_commit(self.repo, "bom.py", "x = 1\n")
        self.assertEqual(feito.returncode, 0, feito.stderr)

    def test_a_segunda_vez_diz_que_nada_mudou_e_nao_toca_na_configuracao(self):
        preparar(self.repo)
        configuracao = self.repo.raiz / ".git" / "config"
        antes = (configuracao.read_bytes(), configuracao.stat().st_mtime_ns)
        self.assertIn("nada mudou", preparar(self.repo))
        self.assertEqual((configuracao.read_bytes(), configuracao.stat().st_mtime_ns), antes)

    def test_outra_pasta_de_ganchos_e_trocada_e_a_antiga_aparece_na_saida(self):
        self.repo.git("config", "core.hooksPath", "meus-ganchos")
        self.assertIn("meus-ganchos", preparar(self.repo))
        self.assertEqual(self.repo.git("config", "core.hooksPath").strip(), ".githooks")


class AvisoDosFreios(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)
        self.repo.adicionar(".githooks/pre-commit", "#!/bin/sh\n")

    def rodar(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = principal.main(["--commit", "--raiz", str(self.repo.raiz)])
        return codigo, saida.getvalue()

    def test_desligados_o_freio_avisa_com_o_comando_e_nao_reprova(self):
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 0)
        self.assertIn(f"aviso: {ganchos.AVISO}", saida)

    def test_o_comando_do_aviso_liga_os_ganchos_mesmo_com_a_instalacao_so_leitura(self):
        comando = ganchos.AVISO.rsplit("ligue com ", 1)[1].split()
        subprocess.run(comando, cwd=self.repo.raiz, check=True)
        self.assertFalse(ganchos.desligados(self.repo.raiz))

    def test_ligados_o_freio_nao_avisa(self):
        self.repo.git("config", "core.hooksPath", ".githooks")
        self.assertNotIn("aviso:", self.rodar()[1])

    def test_no_ci_nao_avisa(self):
        with mock.patch.dict(os.environ, {"CI": "true"}):
            self.assertFalse(ganchos.desligados(self.repo.raiz))

    def test_repositorio_sem_ganchos_nao_avisa(self):
        self.repo.git("rm", "-qf", ".githooks/pre-commit")
        self.assertFalse(ganchos.desligados(self.repo.raiz))


@unittest.skipUnless(SH, "sh é necessário")
class PythonDoGancho(unittest.TestCase):
    def rodar_com(self, *nomes):
        with tempfile.TemporaryDirectory() as pasta:
            for nome in nomes:
                falso = Path(pasta) / nome
                falso.write_text(f'#!{SH}\necho "{nome} $*"\n', encoding="utf-8")
                falso.chmod(0o755)
            return {g: subprocess.run([SH, str(RAIZ_PADRAO / ".githooks" / g)], env={"PATH": pasta}, capture_output=True,
                                      text=True, check=False).stdout.strip() for g in ("pre-commit", "pre-push")}

    def test_sem_python_o_gancho_usa_o_python3(self):
        self.assertEqual(self.rodar_com("python3"), {"pre-commit": "python3 scripts/freios/freios.py --commit",
                                                     "pre-push": "python3 scripts/freios/freios.py --push"})

    def test_com_os_dois_o_gancho_usa_o_python(self):
        self.assertEqual(self.rodar_com("python", "python3")["pre-commit"], "python scripts/freios/freios.py --commit")


if __name__ == "__main__":
    unittest.main()
