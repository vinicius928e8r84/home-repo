import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.freios import ambiente, chave, dados, grafo


class TesteDoDigestor(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)

    def test_hash_do_conteudo_muda_com_um_byte_e_ausente_e_pasta_tem_marca_propria(self):
        (self.raiz / "a.txt").write_text("um")
        antes = chave.Digestor(str(self.raiz)).arquivo("a.txt")
        (self.raiz / "a.txt").write_text("uM")
        self.assertNotEqual(chave.Digestor(str(self.raiz)).arquivo("a.txt"), antes)
        self.assertEqual(chave.Digestor(str(self.raiz)).arquivo("nada.txt"), "ausente")
        (self.raiz / "sub").mkdir()
        self.assertEqual(chave.Digestor(str(self.raiz)).arquivo("sub"), "pasta")

    def test_o_digestor_lembra_o_primeiro_hash_da_rodada(self):
        (self.raiz / "a.txt").write_text("um")
        digestor = chave.Digestor(str(self.raiz))
        primeiro = digestor.arquivo("a.txt")
        (self.raiz / "a.txt").write_text("dois")
        self.assertEqual(digestor.arquivo("a.txt"), primeiro)

    def test_listagem_muda_com_arquivo_novo_e_ignora_pycache(self):
        (self.raiz / "a.txt").write_text("x")
        antes = chave.listagem(str(self.raiz))
        (self.raiz / "__pycache__").mkdir()
        self.assertEqual(chave.listagem(str(self.raiz)), antes)
        (self.raiz / "b.txt").write_text("x")
        self.assertNotEqual(chave.listagem(str(self.raiz)), antes)
        self.assertEqual(chave.listagem(str(self.raiz / "nao-existe")), "ausente")

    def test_assinatura_de_arquivo_externo_segue_o_conteudo(self):
        (self.raiz / "m.bin").write_bytes(b"1")
        antes = chave.assinatura(str(self.raiz / "m.bin"))
        (self.raiz / "m.bin").write_bytes(b"2")
        self.assertNotEqual(chave.assinatura(str(self.raiz / "m.bin")), antes)
        self.assertEqual(chave.assinatura(str(self.raiz / "x.bin")), "ausente")

    def test_assinatura_de_arquivo_grande_usa_tamanho_e_data(self):
        (self.raiz / "m.bin").write_bytes(b"1234")
        with mock.patch.object(chave, "TAMANHO_MAXIMO_PARA_LER", 2):
            self.assertRegex(chave.assinatura(str(self.raiz / "m.bin")), r"^4:\d+$")

    def test_existencia_de_caminho(self):
        (self.raiz / "a.txt").write_text("x")
        digestor = chave.Digestor(str(self.raiz))
        self.assertTrue(digestor.existe("a.txt"))
        self.assertFalse(digestor.existe("b.txt"))


class TesteDaChave(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)
        for nome in ("t.py", "lib.py", "dado.txt"):
            (self.raiz / nome).write_text(nome)

    def entrada(self, impressao="amb", dados_extra=None, candidatos=()):
        fechamento = grafo.Fechamento(
            frozenset({"t.py", "lib.py"}), frozenset({"UMA_VARIAVEL"}), frozenset(), (), frozenset(candidatos),
        )
        extra = dados_extra or dados.Dados({"dado.txt"}, set(), set(), [])
        return chave.Entrada(chave.Digestor(str(self.raiz)), "t.py", fechamento, extra, impressao)

    def test_chave_estavel_para_o_mesmo_conteudo(self):
        self.assertEqual(chave.calcular(self.entrada()), chave.calcular(self.entrada()))

    def test_cada_parte_muda_a_chave(self):
        base = chave.calcular(self.entrada())
        (self.raiz / "lib.py").write_text("outro")
        self.assertNotEqual(chave.calcular(self.entrada()), base)
        (self.raiz / "lib.py").write_text("lib.py")
        (self.raiz / "dado.txt").write_text("outro")
        self.assertNotEqual(chave.calcular(self.entrada()), base)
        (self.raiz / "dado.txt").write_text("dado.txt")
        self.assertNotEqual(chave.calcular(self.entrada(impressao="outro")), base)
        with mock.patch.dict(os.environ, {"UMA_VARIAVEL": "1"}):
            self.assertNotEqual(chave.calcular(self.entrada()), base)
        self.assertEqual(chave.calcular(self.entrada()), base)

    def test_criar_um_arquivo_que_o_teste_procura_muda_a_chave(self):
        antes = chave.calcular(self.entrada(candidatos=["talvez.json"]))
        (self.raiz / "talvez.json").write_text("{}")
        self.assertNotEqual(chave.calcular(self.entrada(candidatos=["talvez.json"])), antes)

    def test_pasta_listada_entra_na_chave(self):
        extra = dados.Dados(set(), {"."}, set(), [])
        antes = chave.calcular(self.entrada(dados_extra=extra))
        (self.raiz / "novo.txt").write_text("x")
        self.assertNotEqual(chave.calcular(self.entrada(dados_extra=extra)), antes)

    def test_arquivo_externo_entra_na_chave(self):
        externo = self.raiz / "fora.bin"
        externo.write_bytes(b"1")
        extra = dados.Dados(set(), set(), {str(externo)}, [])
        antes = chave.calcular(self.entrada(dados_extra=extra))
        externo.write_bytes(b"2")
        self.assertNotEqual(chave.calcular(self.entrada(dados_extra=extra)), antes)


class TesteDasVariaveis(unittest.TestCase):
    entrada = TesteDaChave.entrada
    setUp = TesteDaChave.setUp

    def test_qualquer_variavel_fora_da_lista_de_ruido_muda_a_chave(self):
        base = chave.calcular(self.entrada())
        for nome in ("CI", "x", "NOME_QUE_O_CODIGO_MONTA_" + "EM_EXECUCAO", "minha_var"):
            with mock.patch.dict(os.environ, {nome: "1"}):
                self.assertNotEqual(chave.calcular(self.entrada()), base, nome)
        with mock.patch.dict(os.environ, {"CI": "1"}):
            com = chave.calcular(self.entrada())
        with mock.patch.dict(os.environ, {"CI": "2"}):
            self.assertNotEqual(chave.calcular(self.entrada()), com)

    def test_ruido_do_terminal_e_da_sessao_nao_muda_a_chave(self):
        base = chave.calcular(self.entrada())
        ruido = {
            "TERM": "x", "SSH_AUTH_SOCK": "x", "SSH_CONNECTION": "x", "PWD": "/x", "OLDPWD": "/y", "SHLVL": "9", "_": "x",
            "TMUX": "x", "TMUX_PANE": "%9", "DISPLAY": ":9", "GIT_INDEX_FILE": "x", "TERM_SESSION_ID": "x", "XDG_SESSION_ID": "9",
        }
        with mock.patch.dict(os.environ, ruido):
            self.assertEqual(chave.calcular(self.entrada()), base)


class TesteDoAmbiente(unittest.TestCase):
    def test_a_impressao_muda_com_node_ffmpeg_e_trava_do_node(self):
        base = ambiente.impressao(lambda: [], ["node:1", "ffmpeg:1", "trava:1"])
        for externas in (["node:2", "ffmpeg:1", "trava:1"], ["node:1", "ffmpeg:2", "trava:1"], ["node:1", "ffmpeg:1", "trava:2"]):
            self.assertNotEqual(ambiente.impressao(lambda: [], externas), base)

    def test_versao_do_programa_muda_com_a_saida_dele_e_ausente_tem_marca(self):
        with tempfile.TemporaryDirectory() as pasta:
            programa = Path(pasta, "prog")
            programa.write_text("#!/bin/sh\necho v1\n")
            programa.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": pasta}):
                antes = ambiente.versao_do_programa("prog", "--version")
                programa.write_text("#!/bin/sh\necho v2\n")
                self.assertNotEqual(ambiente.versao_do_programa("prog", "--version"), antes)
                self.assertEqual(ambiente.versao_do_programa("nao-existe-mesmo", "-v"), "nao-existe-mesmo:ausente")

    def test_trava_do_node_segue_o_lock_e_o_instalado(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "a").mkdir()
            Path(pasta, "a", "package-lock.json").write_text("1")
            arquivos = ["a/package-lock.json", "a/x.py"]
            antes = ambiente.travas_do_node(pasta, arquivos)
            Path(pasta, "a", "package-lock.json").write_text("2")
            depois = ambiente.travas_do_node(pasta, arquivos)
            self.assertNotEqual(depois, antes)
            Path(pasta, "a", "node_modules").mkdir()
            Path(pasta, "a", "node_modules", ".package-lock.json").write_text("x")
            self.assertNotEqual(ambiente.travas_do_node(pasta, arquivos), depois)

    def test_a_impressao_muda_com_a_versao_de_um_pacote(self):
        self.assertNotEqual(ambiente.impressao(lambda: ["a==1"]), ambiente.impressao(lambda: ["a==2"]))
        self.assertEqual(ambiente.impressao(lambda: ["a==1"]), ambiente.impressao(lambda: ["a==1"]))

    def test_a_impressao_muda_com_a_versao_do_python(self):
        with mock.patch.object(ambiente.sys, "version", "9.9.9"):
            outra = ambiente.impressao(lambda: [])
        self.assertNotEqual(outra, ambiente.impressao(lambda: []))

    def test_a_impressao_muda_com_a_maquinaria_do_cache(self):
        with mock.patch.object(ambiente, "hash_da_maquinaria", return_value="outra"):
            outra = ambiente.impressao(lambda: [])
        self.assertNotEqual(outra, ambiente.impressao(lambda: []))

    def test_todo_arquivo_da_maquinaria_existe(self):
        for nome in ambiente.ARQUIVOS_DA_MAQUINARIA:
            self.assertTrue((ambiente.PASTA / nome).exists(), nome)

    def test_versoes_instaladas_lista_nome_e_versao(self):
        versoes = ambiente.versoes_instaladas()
        self.assertTrue(versoes)
        self.assertTrue(all("==" in v for v in versoes))


if __name__ == "__main__":
    unittest.main()
