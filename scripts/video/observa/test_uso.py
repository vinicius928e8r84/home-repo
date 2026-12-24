import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts.video import cli
from scripts.video.observa import exemplo, sessoes


def rodar(*argumentos):
    saida, erro = io.StringIO(), io.StringIO()
    with redirect_stdout(saida), redirect_stderr(erro):
        codigo = cli.main(list(argumentos))
    return codigo, saida.getvalue(), erro.getvalue()


class Comandos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        self.estado = os.path.join(pasta.name, "estado")
        exemplo.estado(self.estado, [exemplo.metrica("home-roteiro2b", "t1"), exemplo.metrica("home-edicao-p1v3", "t2")], cota=exemplo.cota(usado=10))
        self.dados = os.path.join(pasta.name, "dados")

    def test_sessoes_grava_painel_gera_e_a_segunda_rodada_e_igual(self):
        codigo, saida, _ = rodar("observar", "sessoes", self.dados, "--estado", self.estado, "--serie", "software-factory")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("gravadas", saida)
        codigo, saida, _ = rodar("observar", "sessoes", self.dados, "--estado", self.estado, "--serie", "software-factory")
        self.assertIn("já no registro", saida)
        codigo, saida, erro = rodar("observar", "painel", os.path.join(self.dados, "software-factory"), "--estado", self.estado, "--saida", os.path.join(self.pasta, "p.html"))
        self.assertEqual((codigo, erro), (0, ""), erro)
        self.assertTrue(os.path.isfile(os.path.join(self.pasta, "p.html")))

    def test_estado_sem_metricas_e_recusado(self):
        codigo, _, erro = rodar("observar", "sessoes", self.dados, "--estado", os.path.join(self.pasta, "vazio"))
        self.assertEqual(codigo, 2)
        self.assertIn("metricas.jsonl", erro)

    def test_painel_de_pasta_sem_partes_reprova_com_codigo_1(self):
        codigo, _, erro = rodar("observar", "painel", self.pasta, "--saida", os.path.join(self.pasta, "p.html"))
        self.assertEqual(codigo, 1)
        self.assertIn("painel reprovado", erro)
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "p.html")))

    def test_dono_grava_as_sessoes_de_um_arquivo_de_horarios(self):
        parte = os.path.join(self.dados, "serie", "parte-1")
        pontos = os.path.join(self.pasta, "e.jsonl")
        exemplo.escrever_jsonl(pontos, [{"quando": "2026-12-15T10:00:00+01:00"}, {"quando": "2026-12-15T10:10:00+01:00"}])
        codigo, saida, _ = rodar("observar", "dono", parte, "--etapa", "ensaio", "--pontos", pontos)
        self.assertEqual(codigo, 0)
        self.assertIn("gravadas 1", saida)
        self.assertEqual(len(sessoes.ler_jsonl(os.path.join(parte, "registro.jsonl"))), 1)

    def test_dono_exige_exatamente_uma_origem(self):
        parte = os.path.join(self.dados, "serie", "parte-1")
        self.assertEqual(rodar("observar", "dono", parte, "--etapa", "ensaio")[0], 2)
        self.assertEqual(rodar("observar", "dono", parte, "--etapa", "ensaio", "--pontos", os.path.join(self.pasta, "nao"))[0], 2)

    def test_observar_help_exibe_subcomandos(self):
        saida, erro = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro), self.assertRaises(SystemExit) as ctx:
            cli.main(["observar", "--help"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertEqual(erro.getvalue(), "")
        self.assertIn("% usáveis", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
