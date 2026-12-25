import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import dependencias
from scripts.freios.apoio_de_teste import RepositorioTemporario

NPM_FALSO = (
    sys.executable,
    "-c",
    "import pathlib; p = pathlib.Path('node_modules/eslint'); p.mkdir(parents=True); (p / 'ok').write_text('x')",
)
NPM_PROIBIDO = (sys.executable, "-c", "raise SystemExit('instalou de novo')")
NPM_PRESO = (sys.executable, "-c", "import time; time.sleep(60)")
NPM_QUEBRADO = (sys.executable, "-c", "raise SystemExit('sem rede')")


def destravar(raiz):
    for pasta, _, _ in os.walk(raiz):
        os.chmod(pasta, 0o755)


@unittest.skipIf(os.name == "nt", "o atalho usa symlink")
class TesteDaInstalacaoUnica(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)
        self.addCleanup(destravar, self.repo.raiz)
        self.repo.adicionar(".gitignore", "node_modules/\n")
        for nome in dependencias.LISTAS:
            self.repo.adicionar(f"scripts/freios/{nome}", "{}")
        self.repo.commitar("inicio")
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)

    def nova(self, nome):
        arvore = self.pasta / nome
        self.repo.git("worktree", "add", "-q", "-b", nome, str(arvore))
        return arvore

    def atalho(self, arvore):
        return arvore / "scripts/freios/node_modules"

    def test_duas_worktrees_usam_a_mesma_instalacao(self):
        a, b = self.nova("a"), self.nova("b")
        self.assertEqual(dependencias.ligar(a, NPM_FALSO), "ligada")
        self.assertEqual(dependencias.ligar(b, NPM_PROIBIDO), "ligada")
        self.assertTrue((self.atalho(b) / "eslint/ok").is_file())
        self.assertEqual(self.atalho(a).resolve(), self.atalho(b).resolve())
        self.assertEqual(dependencias.ligar(b, NPM_PROIBIDO), "já estava ligada")

    def test_o_atalho_nao_suja_o_git_nem_impede_remover_a_worktree(self):
        a = self.nova("a")
        dependencias.ligar(a, NPM_FALSO)
        self.assertEqual(self.repo.git("-C", str(a), "status", "--porcelain"), "")
        instalado = self.atalho(a).resolve()
        self.repo.git("worktree", "remove", str(a))
        self.assertTrue((instalado / "eslint/ok").is_file())

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root ignora a permissão")
    def test_ninguem_apaga_a_instalacao_pelo_atalho(self):
        a = self.nova("a")
        dependencias.ligar(a, NPM_FALSO)
        with self.assertRaises(PermissionError):
            (self.atalho(a) / "eslint/ok").unlink()

    def test_a_instalacao_ja_chega_travada_ao_lugar_dela(self):
        a, vistas, rename = self.nova("a"), [], Path.rename

        def espiar(de, para):
            vistas.extend(os.stat(p).st_mode & 0o222 for p, _, _ in os.walk(de / "node_modules"))
            return rename(de, para)

        with mock.patch.object(Path, "rename", espiar):
            dependencias.ligar(a, NPM_FALSO)
        self.assertGreaterEqual(len(vistas), 2)
        self.assertEqual(set(vistas), {0})

    def test_quem_perde_a_corrida_usa_a_do_outro_e_apaga_o_rascunho_travado(self):
        a = self.nova("a")

        def outro_chegou_antes(_de, para):
            (para / "node_modules").mkdir(parents=True)
            raise OSError("já existe")

        with mock.patch.object(Path, "rename", outro_chegou_antes):
            self.assertEqual(dependencias.ligar(a, NPM_FALSO), "ligada")
        self.assertEqual(list((self.repo.raiz / ".git/freios-dependencias").iterdir()), [self.atalho(a).resolve().parent])

    def test_npm_que_nao_acaba_e_parado_e_vira_aviso(self):
        a = self.nova("a")
        with mock.patch.object(dependencias, "PRAZO_SEGUNDOS", 0.5):
            deu, texto = dependencias.ligar_ou_avisar(a, NPM_PRESO)
        self.assertFalse(deu)
        self.assertIn("passou de 0.5 s", texto)
        self.assertEqual(list((self.repo.raiz / ".git/freios-dependencias").iterdir()), [])

    def test_lista_diferente_ganha_outra_instalacao(self):
        a, b = self.nova("a"), self.nova("b")
        dependencias.ligar(a, NPM_FALSO)
        (b / "scripts/freios/package-lock.json").write_text('{"novo": 1}', encoding="utf-8")
        dependencias.ligar(b, NPM_FALSO)
        self.assertNotEqual(self.atalho(a).resolve(), self.atalho(b).resolve())

    def test_quem_tem_a_propria_instalacao_fica_como_esta(self):
        a = self.nova("a")
        self.atalho(a).mkdir()
        self.assertEqual(dependencias.ligar(a, NPM_PROIBIDO), "já tinha a própria instalação")
        self.assertFalse(self.atalho(a).is_symlink())

    def test_npm_que_falha_avisa_e_nao_deixa_resto(self):
        a = self.nova("a")
        deu, texto = dependencias.ligar_ou_avisar(a, NPM_QUEBRADO)
        self.assertFalse(deu)
        self.assertIn("sem rede", texto)
        self.assertFalse(self.atalho(a).is_symlink())
        self.assertEqual(list((self.repo.raiz / ".git/freios-dependencias").iterdir()), [])

    def test_repo_sem_freios_nao_instala_nada(self):
        self.assertEqual(dependencias.ligar(self.pasta, NPM_PROIBIDO), "não usa os freios")

    def test_lista_todas_as_worktrees_do_clone(self):
        a = self.nova("a")
        self.assertEqual({Path(p).resolve() for p in dependencias.arvores(self.repo.raiz)}, {self.repo.raiz.resolve(), a.resolve()})


if __name__ == "__main__":
    unittest.main()
