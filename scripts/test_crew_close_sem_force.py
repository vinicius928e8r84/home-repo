import os
import subprocess
import types
import unittest
from unittest import mock

from scripts import test_crew_remote as remoto
from scripts.test_crew import CrewCase


class FecharSemForce(CrewCase):
    def setUp(self):
        super().setUp()
        self.clone, self.pasta = os.path.join(self.tmp, "clone"), os.path.join(self.tmp, "arvore")
        origem = os.path.join(self.tmp, "origem.git")
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", origem)
        self.git(self.tmp, "clone", "-q", origem, self.clone)
        with open(os.path.join(self.clone, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("cache/\n")
        self.commit(self.clone, "inicio")
        self.git(self.clone, "push", "-q", "origin", "HEAD:main")
        self.git(self.clone, "worktree", "add", "-q", "-b", "pi/job", self.pasta, "origin/main")
        self.add_worker(repo_path=self.clone, worktree=self.pasta, branch="pi/job", base="origin/main")

    def git(self, pasta, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", pasta, *args], check=True, capture_output=True)

    def commit(self, pasta, nome):
        self.escrever(pasta, nome + ".txt")
        self.git(pasta, "add", ".")
        self.git(pasta, "commit", "-q", "-m", nome)

    def escrever(self, pasta, nome):
        caminho = os.path.join(pasta, nome)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("x\n")

    def fechar(self):
        with mock.patch.object(self.crew.module("crew_destino"), "recusar_sem_destino"):
            return self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=False))

    def fechou(self):
        self.assertTrue(self.fechar()["ok"])
        self.assertFalse(os.path.exists(self.pasta))
        self.assertTrue(self.crew.read_meta("t-job")["closed"])

    def recusou(self, motivo):
        with self.assertRaises(self.crew.Fail) as falha:
            self.fechar()
        self.assertIn(motivo, falha.exception.error)
        self.assertTrue(os.path.isdir(self.pasta))
        self.assertFalse(self.crew.read_meta("t-job").get("closed"))
        return falha.exception.error

    def test_quem_nunca_fez_commit_fecha(self):
        self.fechou()

    def test_quem_trabalhou_em_outra_branch_ja_mesclada_fecha(self):
        self.git(self.pasta, "checkout", "-q", "-b", "pi/outra")
        self.commit(self.pasta, "feito")
        self.git(self.pasta, "push", "-q", "origin", "HEAD:main")
        self.fechou()

    def test_arquivo_ignorado_nao_segura(self):
        self.escrever(self.pasta, "cache/lixo.bin")
        self.fechou()

    def test_outra_branch_sem_mesclar_segura_e_diz_qual_commit(self):
        self.git(self.pasta, "checkout", "-q", "-b", "pi/outra")
        self.commit(self.pasta, "feito")
        self.assertNotIn("pi/job", self.recusou("a pasta está em pi/outra, com 1 commit fora de origin/main"))

    def test_commit_solto_segura(self):
        self.git(self.pasta, "checkout", "-q", "--detach")
        self.commit(self.pasta, "solto")
        self.recusou("a pasta está em HEAD, com 1 commit fora de origin/main")

    def test_commit_na_branch_do_cadastro_segura_mesmo_com_a_pasta_em_outra(self):
        self.commit(self.pasta, "um")
        self.commit(self.pasta, "dois")
        self.git(self.pasta, "checkout", "-q", "--detach", "origin/main")
        self.recusou("a branch pi/job tem 2 commits fora de origin/main")

    def test_branch_mesclada_nao_dispensa_olhar_a_pasta(self):
        self.commit(self.pasta, "feito")
        self.git(self.pasta, "push", "-q", "origin", "HEAD:main")
        self.git(self.pasta, "checkout", "-q", "--detach")
        self.commit(self.pasta, "solto")
        self.recusou("a pasta está em HEAD, com 1 commit fora de origin/main")

    def test_recusa_antes_de_fechar_o_painel(self):
        self.escrever(self.pasta, "nota.md")
        self.recusou("nota.md")
        self.assertTrue(self.herdr.panes["w4:p1"]["alive"])

    def test_arquivo_novo_segura(self):
        self.escrever(self.pasta, "nota.md")
        self.recusou("a pasta tem 1 arquivo sem commit (nota.md)")

    def test_arquivo_mudado_segura(self):
        self.escrever(self.pasta, "inicio.txt")
        with open(os.path.join(self.pasta, "inicio.txt"), "a", encoding="utf-8") as f:
            f.write("y\n")
        self.recusou("a pasta tem 1 arquivo sem commit (inicio.txt)")

    def test_os_motivos_vem_juntos(self):
        self.commit(self.pasta, "um")
        self.escrever(self.pasta, "nota.md")
        erro = self.recusou("a branch pi/job tem 1 commit fora de origin/main")
        self.assertIn("nota.md", erro)

    def test_git_que_nao_responde_segura(self):
        self.git(self.clone, "update-ref", "-d", "refs/remotes/origin/main")
        self.git(self.clone, "remote", "remove", "origin")
        self.recusou("não consegui conferir")


class FecharNaOutraMaquina(unittest.TestCase):
    setUp, crew, spawn = remoto.RemoteCrewTest.setUp, remoto.RemoteCrewTest.crew, remoto.RemoteCrewTest.spawn

    def test_por_ssh_arquivo_solto_segura_e_sem_ele_fecha(self):
        self.spawn()
        solto = self.vps + "/worktrees/home-repo-toy/nota.md"
        with open(solto, "w", encoding="utf-8") as f:
            f.write("x")
        refused, _ = self.crew("close", "home-toy")
        self.assertFalse(refused["ok"])
        self.assertIn("a pasta tem 1 arquivo sem commit (nota.md)", refused["error"])
        os.remove(solto)
        closed, _ = self.crew("close", "home-toy")
        self.assertTrue(closed["ok"], closed)
        self.assertFalse(os.path.exists(self.vps + "/worktrees/home-repo-toy"))
        self.assertTrue(os.path.exists(self.vps + "/closed"))
        self.assertIn("pi/toy", remoto.git("-C", self.vps + "/home-repo", "branch"))
        status, _ = self.crew("status")
        self.assertEqual(status["workers"], [])


if __name__ == "__main__":
    unittest.main()
