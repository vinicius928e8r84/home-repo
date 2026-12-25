import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import pessoal, pessoal_trava
from scripts.freios.apoio_de_teste import RepositorioTemporario

CHAVE = "AKIA" + "ABCDEFGHIJKLMNOP"


class ComRepositorioPrivado(unittest.TestCase):
    def setUp(self):
        self.privado = RepositorioTemporario()
        self.addCleanup(self.privado.limpar)
        self.base = self.privado.raiz
        fora = tempfile.TemporaryDirectory()
        self.addCleanup(fora.cleanup)
        self.fora = Path(fora.name)
        (self.fora / "nomes.txt").write_text("Fulana de Tal\n", encoding="utf-8")
        self.privado.escrever("config.json", json.dumps({"terceiros": str(self.fora / "nomes.txt")}))
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.fora / "remoto.git")], check=True)
        self.privado.git("remote", "add", "origin", str(self.fora / "remoto.git"))
        privado = mock.patch.object(pessoal_trava, "e_privado", return_value=True)
        self.e_privado = privado.start()
        self.addCleanup(privado.stop)

    def barrado(self, modo="commit"):
        with self.assertRaises(pessoal_trava.Barrado) as pego:
            pessoal_trava.exigir_limpo(self.base, modo)
        return str(pego.exception)


class TesteDaTrava(ComRepositorioPrivado):
    def test_segredo_terceiro_midia_e_caminho_vetado_barram_sem_mostrar_o_valor(self):
        for caminho, conteudo in {
            "a.md": f"k {CHAVE}\n", "b.md": "oi fulana de tal\n", "v/take.mp4": "x", "whatsapp/x.md": "x", "c/.env": "A=1",
        }.items():
            self.privado.adicionar(caminho, conteudo)
        texto = self.barrado()
        for caminho in ("a.md:1", "b.md:1", "v/take.mp4", "whatsapp/x.md", "c/.env"):
            self.assertIn(caminho, texto)
        self.assertNotIn(CHAVE, texto)
        self.assertNotIn("fulana", texto.lower())

    def test_liberado_vale_para_nome_e_nunca_para_segredo(self):
        linhas = {"b.md": "Fulana de Tal", "a.md": CHAVE}
        for caminho, linha in linhas.items():
            self.privado.adicionar(caminho, linha + "\n")
        self.privado.escrever("liberados.txt", "".join(f"{c} {pessoal_trava.marca(v)} # ok\n" for c, v in linhas.items()))
        texto = self.barrado()
        self.assertIn("a.md:1", texto)
        self.assertNotIn("b.md", texto)

    def test_sem_a_lista_de_terceiros_nada_passa(self):
        (self.fora / "nomes.txt").unlink()
        self.privado.adicionar("a.md", "oi\n")
        self.assertIn("terceiros", self.barrado())

    def test_o_push_confere_o_historico_novo_e_nao_so_a_ponta(self):
        self.privado.adicionar("a.md", f"k {CHAVE}\n")
        self.privado.commitar("um")
        self.privado.adicionar("a.md", "limpo\n")
        self.privado.commitar("dois")
        self.assertIn("a.md:1", self.barrado("push"))

    def test_sem_a_confirmacao_de_privado_nao_envia(self):
        self.privado.adicionar("a.md", "oi\n")
        self.privado.commitar("um")
        self.e_privado.return_value = False
        self.assertIn("privado", self.barrado("push"))


class TesteDoSincronizar(ComRepositorioPrivado):
    def outro_clone(self):
        outro = self.fora / "outro"
        subprocess.run(["git", "clone", "-q", str(self.fora / "remoto.git"), str(outro)], check=True, capture_output=True)
        for chave, valor in (("user.email", "dono@example.com"), ("user.name", "Dono"), ("commit.gpgsign", "false")):
            pessoal.exigir(outro, "config", chave, valor)
        return outro

    def test_envia_e_no_conflito_para_sem_forcar(self):
        self.privado.escrever("a.md", "um\n")
        pessoal.sincronizar(self.base, pessoal_trava)
        outro = self.outro_clone()
        (outro / "a.md").write_text("do outro\n", encoding="utf-8")
        pessoal.exigir(outro, "commit", "-qam", "outro")
        pessoal.exigir(outro, "push", "-q", "origin", "main")
        self.privado.escrever("a.md", "daqui\n")
        with self.assertRaises(pessoal.Falta) as pego:
            pessoal.sincronizar(self.base, pessoal_trava)
        self.assertIn("nada foi enviado", str(pego.exception))
        self.assertEqual(pessoal.exigir(self.fora / "remoto.git", "show", "main:a.md"), "do outro\n")
        self.assertEqual((self.base / "a.md").read_text(encoding="utf-8"), "daqui\n")


class TesteDoDono(unittest.TestCase):
    def test_o_remote_com_dono_sai_do_origin_e_o_resto_fica(self):
        origem = subprocess.CompletedProcess([], 0, "git@github.com:alguem/home-repo.git\n", "")
        repos = {"a": {"remote": "https://github.com/{dono}/a"}, "b": {"remote": "none"}}
        with mock.patch.object(pessoal, "git", return_value=origem):
            self.assertEqual(pessoal.completar_remotos(repos), {"a": {"remote": "https://github.com/alguem/a"}, "b": {"remote": "none"}})

    def test_sem_a_pasta_o_dado_cai_no_padrao(self):
        with mock.patch.dict(os.environ, {pessoal.VARIAVEL: "/nonexistent"}):
            self.assertEqual(pessoal.dado("host", "localhost"), "localhost")


class TesteDoCaminho(unittest.TestCase):
    def test_arquivo_que_falta_sai_com_erro_que_diz_o_caminho(self):
        with tempfile.TemporaryDirectory() as vazia, mock.patch.dict(os.environ, {pessoal.VARIAVEL: vazia}):
            saida, erro = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
                codigo = pessoal.main(["voz.md"])
            self.assertEqual((codigo, saida.getvalue()), (1, ""))
            self.assertIn(str(Path(vazia, "voz.md")), erro.getvalue())
