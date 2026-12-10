import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import prova_em_lote
from scripts.freios.github_api import ErroDoGitHub
from scripts.freios.registro_da_pr import FRASE

REPO = "dono/repo"
CORPO = "Atenção: BAIXA\n\nSem issue\n"
IDENTIDADE = {
    "GIT_AUTHOR_NAME": "Dono",
    "GIT_AUTHOR_EMAIL": "dono@example.com",
    "GIT_COMMITTER_NAME": "Dono",
    "GIT_COMMITTER_EMAIL": "dono@example.com",
}


def git(pasta, *args):
    feito = subprocess.run(["git", "-C", str(pasta), *args], capture_output=True, text=True, check=True)
    return feito.stdout.strip()


class ClienteFalso:
    def __init__(self, heads):
        self.repositorio = REPO
        self.heads = dict(heads)
        self.corpos = {numero: CORPO for numero in heads}
        self.escritas = []

    def pedir(self, metodo, caminho, corpo=None):
        numero = caminho.split("/")[1]
        if metodo != "GET":
            self.escritas.append((numero, corpo["body"]))
            self.corpos[numero] = corpo["body"]
            return None
        return {"body": self.corpos[numero], "head": {"sha": self.heads[numero]}, "user": {"login": "dono"}}

    def todas(self, caminho):
        return []


class ClienteQueFalhaUmaVez(ClienteFalso):
    leituras = 0

    def pedir(self, metodo, caminho, corpo=None):
        self.leituras += 1
        if self.leituras == 2:
            raise ErroDoGitHub("o GitHub respondeu 503")
        return super().pedir(metodo, caminho, corpo)


class Origem:
    def __init__(self, pasta):
        self.bare = pasta / "origem.git"
        self.trabalho = pasta / "trabalho"
        self.clone = pasta / "clone"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.bare)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.bare), str(self.trabalho)], check=True, capture_output=True)
        self.escrever("README.md", "base\n")
        self.escrever("scripts/prova/roteiros/.keep", "")
        git(self.trabalho, "checkout", "-q", "-b", "main")
        self.commit("base")
        git(self.trabalho, "push", "-q", "origin", "main")

    def escrever(self, caminho, texto):
        destino = self.trabalho / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")

    def commit(self, mensagem):
        git(self.trabalho, "add", "-A")
        git(self.trabalho, "commit", "-q", "-m", mensagem)
        return git(self.trabalho, "rev-parse", "HEAD")

    def pr(self, numero, arquivos):
        git(self.trabalho, "checkout", "-q", "-B", f"pr{numero}", "main")
        for caminho, texto in arquivos.items():
            self.escrever(caminho, texto)
        head = self.commit(f"pr {numero}")
        git(self.trabalho, "push", "-q", "origin", f"HEAD:refs/pull/{numero}/head")
        git(self.trabalho, "checkout", "-q", "main")
        return head

    def clonar(self):
        subprocess.run(["git", "clone", "-q", str(self.bare), str(self.clone)], check=True, capture_output=True)
        return self.clone


def roteiro(codigo, ultima="tudo certo"):
    return f"#!/bin/bash\necho comecei\necho '{ultima}'\nexit {codigo}\n"


class Lote(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.pasta)], check=False)
        ambiente = mock.patch.dict(os.environ, IDENTIDADE)
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.origem = Origem(self.pasta)

    def rodar(self, heads, *extra, cliente=None):
        cliente = (cliente or ClienteFalso)(heads)
        clone = self.origem.clonar()
        argv = ["--prs", ",".join(heads), "--pasta", str(self.pasta / "lote"), *extra]
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo, itens = prova_em_lote.executar_lote(cliente, prova_em_lote.ler_argumentos(argv), clone)
        return codigo, {item.pr: item for item in itens}, cliente, saida.getvalue()

    def test_mescla_o_head_exato_de_cada_pr_roda_os_trechos_e_publica_por_pr(self):
        a = self.origem.pr(7, {"a.txt": "a\n", "scripts/prova/roteiros/7.sh": roteiro(0, "a ok")})
        b = self.origem.pr(9, {"b.txt": "b\n", "scripts/prova/roteiros/9.sh": "test -f a.txt && test -f b.txt\n"})
        codigo, itens, cliente, saida = self.rodar({"7": a, "9": b}, "--publicar")
        self.assertEqual(codigo, 0, saida)
        self.assertEqual([itens["7"].resultado, itens["9"].resultado], ["passou", "passou"])
        arvore = self.pasta / "lote" / "arvore"
        self.assertEqual(git(arvore, "merge-base", "--is-ancestor", a, "HEAD"), "")
        self.assertIn(f"lote: #9 no head {b}", git(arvore, "log", "--format=%s"))
        corpos = dict(cliente.escritas)
        self.assertIn(FRASE, corpos["7"])
        self.assertIn(f"Head: {a}", corpos["7"])
        self.assertIn(f"Head: {b}", corpos["9"])
        self.assertIn("a ok", corpos["7"])
        self.assertIn(f"#7 {a}", corpos["9"])
        self.assertIn(f"| #7 | {a} | passou |  | publicada |", saida)

    def test_trecho_que_falha_publica_bloqueada_com_o_motivo_so_naquela_pr(self):
        a = self.origem.pr(7, {"a.txt": "a\n", "scripts/prova/roteiros/7.sh": roteiro(0)})
        b = self.origem.pr(9, {"b.txt": "b\n", "scripts/prova/roteiros/9.sh": roteiro(1, "o link sumiu")})
        codigo, itens, cliente, saida = self.rodar({"7": a, "9": b}, "--publicar")
        self.assertEqual(codigo, 1)
        self.assertEqual((itens["9"].resultado, itens["9"].motivo), ("falhou", "saída 1: o link sumiu"))
        corpos = dict(cliente.escritas)
        self.assertIn(FRASE, corpos["7"])
        self.assertNotIn(FRASE, corpos["9"])
        self.assertIn("BLOQUEADA", corpos["9"])
        self.assertIn("o link sumiu", corpos["9"])
        self.assertIn(f"Head: {b}", corpos["9"])
        self.assertIn(f"| #9 | {b} | falhou | saída 1: o link sumiu |", saida)

    def test_pr_que_conflita_fica_para_o_proximo_lote_sem_rodar_nem_publicar(self):
        a = self.origem.pr(7, {"x.txt": "sete\n", "scripts/prova/roteiros/7.sh": roteiro(0)})
        b = self.origem.pr(9, {"x.txt": "nove\n", "scripts/prova/roteiros/9.sh": roteiro(0)})
        codigo, itens, cliente, saida = self.rodar({"7": a, "9": b}, "--publicar")
        self.assertEqual(codigo, 1)
        self.assertEqual(itens["7"].resultado, "passou")
        self.assertEqual(itens["9"].resultado, "próximo lote")
        self.assertIn("x.txt", itens["9"].motivo)
        self.assertEqual([numero for numero, _ in cliente.escritas], ["7"])
        arvore = self.pasta / "lote" / "arvore"
        self.assertEqual(git(arvore, "status", "--porcelain"), "")
        self.assertNotIn("#9", git(arvore, "log", "--format=%s"))

    def test_head_do_github_diferente_do_git_fica_para_o_proximo_lote(self):
        a = self.origem.pr(7, {"a.txt": "a\n", "scripts/prova/roteiros/7.sh": roteiro(0)})
        outro = "f" * 40
        codigo, itens, cliente, _ = self.rodar({"7": outro})
        self.assertEqual(codigo, 1)
        self.assertEqual(itens["7"].resultado, "próximo lote")
        self.assertIn(a, itens["7"].motivo)
        self.assertEqual(cliente.escritas, [])

    def test_sem_roteiro_falha_e_pc_vai_para_o_proximo_lote(self):
        a = self.origem.pr(7, {"a.txt": "a\n"})
        b = self.origem.pr(9, {"b.txt": "b\n", "scripts/prova/roteiros/9.sh": roteiro(3, "falta o Nova no Windows")})
        _, itens, cliente, _ = self.rodar({"7": a, "9": b}, "--publicar")
        self.assertEqual(itens["7"].resultado, "falhou")
        self.assertIn("sem roteiro", itens["7"].motivo)
        self.assertEqual((itens["9"].resultado, itens["9"].motivo), ("PC: próximo lote", "falta o Nova no Windows"))
        corpos = dict(cliente.escritas)
        self.assertIn("PC: próximo lote", corpos["9"])
        self.assertNotIn(FRASE, corpos["9"])

    def test_roteiros_de_fora_do_lote_e_ensaio_sem_publicar(self):
        a = self.origem.pr(7, {"a.txt": "a\n"})
        fora = self.pasta / "roteiros"
        fora.mkdir()
        (fora / "7.sh").write_text("test -f a.txt\n", encoding="utf-8")
        codigo, itens, cliente, saida = self.rodar({"7": a}, "--roteiros", str(fora))
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(itens["7"].resultado, "passou")
        self.assertEqual(cliente.escritas, [])
        self.assertIn("ensaio", saida)


    def test_erro_do_github_ao_publicar_vira_publicacao_recusada(self):
        a = self.origem.pr(7, {"a.txt": "a\n", "scripts/prova/roteiros/7.sh": roteiro(0)})
        erro = ErroDoGitHub("o GitHub respondeu 503")
        respostas = [{"head": {"sha": a}}, erro, erro, erro]
        with mock.patch.object(ClienteFalso, "pedir", side_effect=respostas), mock.patch.object(prova_em_lote, "ESPERA", 0):
            codigo, itens, _, saida = self.rodar({"7": a}, "--publicar")
        self.assertEqual(codigo, 1)
        self.assertEqual((itens["7"].resultado, itens["7"].publicacao), ("passou", "recusada"))
        self.assertIn("503 (tentativa 3 de 3)", saida)

    def test_erro_passageiro_do_github_tenta_de_novo_e_publica(self):
        a = self.origem.pr(7, {"a.txt": "a\n", "scripts/prova/roteiros/7.sh": roteiro(0)})
        with mock.patch.object(prova_em_lote, "ESPERA", 0):
            codigo, itens, cliente, saida = self.rodar({"7": a}, "--publicar", cliente=ClienteQueFalhaUmaVez)
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(itens["7"].publicacao, "publicada")
        self.assertIn("tentativa 1 de 3", saida)
        self.assertEqual([numero for numero, _ in cliente.escritas], ["7"])


    def test_prova_que_o_registrador_recusa_nao_e_publicada(self):
        a = self.origem.pr(7, {"a.txt": "a\n", "scripts/prova/roteiros/7.sh": roteiro(0, "item bloqueado")})
        codigo, itens, cliente, saida = self.rodar({"7": a}, "--publicar")
        self.assertEqual(codigo, 1)
        self.assertEqual((itens["7"].resultado, itens["7"].publicacao), ("passou", "recusada"))
        self.assertEqual(cliente.escritas, [])
        self.assertIn("Nada foi publicado na PR 7", saida)


class Argumentos(unittest.TestCase):
    def test_prs_aceita_virgula_cerquilha_e_espaco_sem_repetir(self):
        self.assertEqual(prova_em_lote.ler_argumentos(["--prs", "#144, 132,144"]).prs, ["144", "132"])

    def test_prs_recusa_o_que_nao_e_numero(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            prova_em_lote.ler_argumentos(["--prs", "144,abc"])


if __name__ == "__main__":
    unittest.main()
