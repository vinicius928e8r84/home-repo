import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts.video import cli, inventario, medir, registro

BOA = {"duracao_s": 60.0, "largura": 1920, "altura": 1080, "erro": None}
DADOS = json.dumps({"arquivo": "a.mp4", "inicio_s": 1, "fim_s": 9, "tomada": 1, "intencao": "segura"})


def rodar(*argv, entrada=""):
    saida, erro = io.StringIO(), io.StringIO()
    with mock.patch("os.nice"), mock.patch("sys.stdin", io.StringIO(entrada)):
        with redirect_stdout(saida), redirect_stderr(erro):
            codigo = cli.main(list(argv))
    return codigo, saida.getvalue(), erro.getvalue()


class Registrar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parte = os.path.join(self.tmp.name, "software-factory", "parte-3")

    def arquivo(self):
        return os.path.join(self.parte, registro.ARQUIVO)

    def test_grava_uma_linha_valida_e_a_devolve(self):
        codigo, saida, _ = rodar("registrar", self.parte, "--etapa", "gravacao", "--tipo", "tomada", "--quem", "dono", "--json", DADOS)
        self.assertEqual(codigo, 0)
        with open(self.arquivo(), encoding="utf-8") as arquivo:
            gravada = json.load(arquivo)
        self.assertEqual(json.loads(saida), gravada)
        self.assertEqual((gravada["serie"], gravada["parte"], gravada["intencao"]), ("software-factory", 3, "segura"))

    def test_json_pela_entrada_padrao(self):
        codigo, _, _ = rodar("registrar", self.parte, "--etapa", "gravacao", "--tipo", "tomada", "--quem", "dono", "--json", "-", entrada=DADOS)
        self.assertEqual(codigo, 0)

    def test_linha_invalida_sai_com_1_diz_o_conserto_e_nao_escreve(self):
        codigo, _, erro = rodar("registrar", self.parte, "--etapa", "gravacao", "--tipo", "tomada", "--quem", "dono", "--json", "{}")
        self.assertEqual(codigo, 1)
        self.assertIn("registro reprovado: intencao: obrigatório na linha do tipo tomada", erro)
        self.assertFalse(os.path.exists(self.arquivo()))

    def test_json_quebrado_sai_com_2(self):
        codigo, _, erro = rodar("registrar", self.parte, "--etapa", "gravacao", "--tipo", "tomada", "--quem", "dono", "--json", "{")
        self.assertEqual(codigo, 2)
        self.assertIn("--json não é JSON", erro)

    def test_json_que_nao_e_objeto_reprova(self):
        codigo, _, erro = rodar("registrar", self.parte, "--etapa", "gravacao", "--tipo", "tomada", "--quem", "dono", "--json", "[1]")
        self.assertEqual(codigo, 1)
        self.assertIn("--json precisa ser um objeto", erro)

    def test_pasta_fora_do_padrao_pede_serie_e_parte(self):
        solta = os.path.join(self.tmp.name, "solta")
        argumentos = ("--etapa", "gravacao", "--tipo", "tomada", "--quem", "dono", "--json", DADOS)
        self.assertEqual(rodar("registrar", solta, *argumentos)[0], 1)
        codigo, _, _ = rodar("registrar", solta, *argumentos, "--serie", "sf", "--parte-n", "7")
        self.assertEqual(codigo, 0)


class Inventario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.makedirs(os.path.join(self.tmp.name, "s1"))
        with open(os.path.join(self.tmp.name, "s1", "sf-v3 a.mp4"), "wb") as arquivo:
            arquivo.write(b"a")

    def test_imprime_o_resumo_e_grava_o_arquivo(self):
        saida = os.path.join(self.tmp.name, "out", "originais.json")
        with mock.patch.object(inventario, "sondar", return_value=BOA):
            codigo, texto, _ = rodar("inventario", self.tmp.name, "--saida", saida)
        self.assertEqual(codigo, 0)
        self.assertEqual(texto.strip(), "1 sessões, 1 arquivos, 1,0 min (1 min 0 s)")
        self.assertTrue(os.path.exists(saida))

    def test_sem_saida_nao_escreve_nada(self):
        with mock.patch.object(inventario, "sondar", return_value=BOA):
            rodar("inventario", self.tmp.name)
        self.assertEqual(os.listdir(self.tmp.name), ["s1"])

    def test_arquivo_sem_duracao_sai_com_1(self):
        with mock.patch.object(inventario, "sondar", return_value={**BOA, "duracao_s": None, "largura": None, "altura": None, "erro": "quebrado"}):
            codigo, texto, _ = rodar("inventario", self.tmp.name)
        self.assertEqual(codigo, 1)
        self.assertIn("sem duração: " + os.path.join("s1", "sf-v3 a.mp4"), texto)

    def test_original_fora_de_1920x1080_sai_com_1_e_diz_o_motivo(self):
        pequeno = {**BOA, "largura": 1280, "altura": 720}
        with mock.patch.object(inventario, "sondar", return_value=pequeno):
            codigo, texto, _ = rodar("inventario", self.tmp.name)
        self.assertEqual(codigo, 1)
        self.assertIn("o original precisa ter 1920x1080 e este tem 1280x720", texto)

    def test_copia_errada_sai_com_1(self):
        copia = tempfile.TemporaryDirectory()
        self.addCleanup(copia.cleanup)
        os.makedirs(os.path.join(copia.name, "s1"))
        with open(os.path.join(copia.name, "s1", "sf-v3 a.mp4"), "wb") as arquivo:
            arquivo.write(b"b")
        with mock.patch.object(inventario, "sondar", return_value=BOA):
            codigo, texto, _ = rodar("inventario", self.tmp.name, "--copia", copia.name)
        self.assertEqual(codigo, 1)
        self.assertIn("cópia não confirmada", texto)

    def test_copia_certa_sai_com_0(self):
        copia = tempfile.TemporaryDirectory()
        self.addCleanup(copia.cleanup)
        os.makedirs(os.path.join(copia.name, "s1"))
        with open(os.path.join(copia.name, "s1", "sf-v3 a.mp4"), "wb") as arquivo:
            arquivo.write(b"a")
        with mock.patch.object(inventario, "sondar", return_value=BOA):
            self.assertEqual(rodar("inventario", self.tmp.name, "--copia", copia.name)[0], 0)

    def test_pasta_que_nao_existe_sai_com_2(self):
        codigo, _, erro = rodar("inventario", os.path.join(self.tmp.name, "nao-existe"))
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro)


class Montar(unittest.TestCase):
    def test_o_comando_montar_esta_no_parser(self):
        args = cli.construir_parser().parse_args(["montar", "partes/p.json", "amostra", "10", "25", "--raiz", "x", "--seguir"])
        self.assertEqual((args.comando, args.parte, args.etapa, args.extras, args.raiz, args.seguir), ("montar", "partes/p.json", "amostra", ["10", "25"], "x", True))

    def test_comando_desconhecido_e_recusado(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            cli.construir_parser().parse_args(["montar", "p.json", "dancar"])

    def test_lista_de_cortes_que_nao_existe_da_erro_claro(self):
        with tempfile.TemporaryDirectory() as pasta:
            codigo, _, erro = rodar("montar", "partes/nao-existe.json", "plano", "--raiz", pasta)
        self.assertEqual(codigo, 1)
        self.assertIn("nao achei a lista de cortes", erro)


class Medir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.arquivo = os.path.join(self.tmp.name, "a.mp4")
        with open(self.arquivo, "wb") as arquivo:
            arquivo.write(b"a")

    def resposta(self, ppm):
        return {"medidas": {"ppm": ppm, "erro": {}}, "arquivos": []}

    def test_imprime_as_medidas_e_grava_o_resultado_completo(self):
        saida = os.path.join(self.tmp.name, "out", "medidas.json")
        with mock.patch.object(medir, "medir", return_value=self.resposta(150)) as chamada:
            codigo, texto, _ = rodar("medir", self.arquivo, "--inicio", "5", "--fim", "20", "--fortes", "real, never", "--saida", saida)
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(texto)["ppm"], 150)
        opcoes = chamada.call_args[0][1]
        self.assertEqual((opcoes.inicio, opcoes.fim, opcoes.fortes, opcoes.faixa), (5.0, 20.0, ("real", "never"), 1))
        self.assertTrue(os.path.exists(saida))

    def test_roteiro_e_termos_chegam_as_opcoes(self):
        roteiro = os.path.join(self.tmp.name, "roteiro.txt")
        with open(roteiro, "w", encoding="utf-8") as arquivo:
            arquivo.write("See the callers")
        with mock.patch.object(medir, "medir", return_value=self.resposta(150)) as chamada:
            rodar("medir", self.arquivo, "--roteiro", roteiro, "--termos", "callers, lib")
        opcoes = chamada.call_args[0][1]
        self.assertEqual((opcoes.roteiro, opcoes.termos), ("See the callers", ("callers", "lib")))

    def test_roteiro_que_nao_existe_sai_com_2(self):
        codigo, _, erro = rodar("medir", self.arquivo, "--roteiro", os.path.join(self.tmp.name, "x.txt"))
        self.assertEqual(codigo, 2)
        self.assertIn("x.txt não existe", erro)

    def test_sem_ppm_sai_com_1(self):
        with mock.patch.object(medir, "medir", return_value=self.resposta(None)):
            self.assertEqual(rodar("medir", self.arquivo)[0], 1)

    def test_arquivo_que_nao_existe_sai_com_2(self):
        codigo, _, erro = rodar("medir", os.path.join(self.tmp.name, "x.mp4"))
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro)


if __name__ == "__main__":
    unittest.main()
