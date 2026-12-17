import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import rascunho, rascunho_notas, rascunho_plano, registro
from scripts.video.laco_dados import gravar_json, gravar_texto
from scripts.video.test_rodadas import linha

PLANO = {
    "cenas": [
        {"cena": 1, "nome": "The folder", "tela": "VS Code, the file tree", "pontos": [{"titulo": "tree", "modelo": ["Look at this folder full of files."]}]},
        {"cena": 2, "nome": "Deletion test", "tela": "Terminal", "pontos": [{"titulo": "delete", "modelo": ["Delete the module and see what breaks."]}]},
    ]
}
NOTAS = """[00:01] So this folder has a lot of files, and I open the folder tree here.
Then I delete the module. I delete the module and see what breaks, right?
Ok.
"""


def preparar(pasta):
    return gravar_texto(pasta, "notas.txt", NOTAS), gravar_json(pasta, "plano.json", PLANO), os.path.join(pasta, "saida")


def ler(pasta, nome):
    with open(os.path.join(pasta, nome), encoding="utf-8") as arquivo:
        return arquivo.read()


def rodar(argv):
    saida, erro = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
        codigo = rascunho.main(argv)
    return codigo, saida.getvalue(), erro.getvalue()


class Whisper(unittest.TestCase):
    def test_o_audio_roda_sob_systemd_run_com_teto_de_memoria_nice_e_no_maximo_2_threads(self):
        feito = mock.Mock(returncode=0, stdout="so this is my idea\n", stderr="")
        with mock.patch("shutil.which", return_value="/usr/bin/systemd-run"), mock.patch("subprocess.run", return_value=feito) as roda:
            texto = rascunho_notas.transcrever("ideia.m4a", 1, 8)
        comando = roda.call_args.args[0]
        self.assertEqual(texto, "so this is my idea")
        self.assertEqual(comando[:9], ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4G", "nice", "-n", "19"])
        self.assertEqual(comando[-7:], ["-m", "scripts.video.rascunho_notas", "ideia.m4a", "--faixa", "1", "--threads", "2"])
        self.assertEqual(comando[comando.index("--threads") + 1], "2")

    def test_sem_systemd_run_ou_com_o_whisper_falhando_reclama(self):
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(rascunho_notas.ErroDeNotas, "sem systemd-run"):
                rascunho_notas.transcrever("ideia.m4a", 0, 2)
        falha = mock.Mock(returncode=3, stdout="", stderr="boom")
        with mock.patch("shutil.which", return_value="/usr/bin/systemd-run"), mock.patch("subprocess.run", return_value=falha):
            with self.assertRaisesRegex(rascunho_notas.ErroDeNotas, "falhou.*boom"):
                rascunho_notas.transcrever("ideia.m4a", 0, 2)

    def test_o_audio_chega_ao_ler_texto_pelo_whisper_sob_teto(self):
        with tempfile.TemporaryDirectory() as pasta:
            audio = gravar_texto(pasta, "ideia.m4a", "x")
            with mock.patch.object(rascunho_notas, "transcrever", return_value="texto") as feito:
                self.assertEqual(rascunho_notas.ler_texto(audio, 2, 4), "texto")
        self.assertEqual(feito.call_args.args[1:], (2, 4))

    def test_o_comando_do_whisper_imprime_o_texto(self):
        saida = io.StringIO()
        with mock.patch.object(rascunho_notas, "transcrever_aqui", return_value="one two") as feito, contextlib.redirect_stdout(saida):
            self.assertEqual(rascunho_notas.main(["a.m4a", "--threads", "9"]), 0)
        self.assertEqual((saida.getvalue(), feito.call_args.args), ("one two\n", ("a.m4a", 0, 9)))


class Notas(unittest.TestCase):
    def test_frases_sem_carimbo_curtas_ou_repetidas(self):
        frases = rascunho_notas.frases_das_notas(NOTAS + "So this folder has a lot of files, and I open the folder tree here.\n")
        self.assertEqual(frases, ["So this folder has a lot of files, and I open the folder tree here.", "Then I delete the module.", "I delete the module and see what breaks, right?"])

    def test_json_de_palavras_e_de_frases(self):
        palavras = [{"palavra": p} for p in "this is the first thing".split()]
        self.assertEqual(rascunho_notas.texto_do_json(palavras), "this is the first thing")
        self.assertEqual(rascunho_notas.texto_do_json({"frases": ["One two three four.", "Five six seven eight."]}), "One two three four.\nFive six seven eight.")
        with self.assertRaises(rascunho_notas.ErroDeNotas):
            rascunho_notas.texto_do_json({})

    def test_arquivo_que_nao_existe_reclama(self):
        with self.assertRaises(rascunho_notas.ErroDeNotas):
            rascunho_notas.ler_texto("/tmp/nada-238.txt")


class Plano(unittest.TestCase):
    def test_cada_frase_vai_para_a_cena_certa_e_na_ordem(self):
        with tempfile.TemporaryDirectory() as pasta:
            cenas = rascunho_plano.ler_plano(gravar_json(pasta, "p.json", PLANO))
        por_cena = rascunho_plano.distribuir(rascunho_notas.frases_das_notas(NOTAS), cenas)
        self.assertEqual([len(f) for f in por_cena], [1, 2])
        self.assertIn("folder tree", por_cena[0][0])

    def test_plano_sem_cenas_ou_sem_nome_reclama(self):
        with tempfile.TemporaryDirectory() as pasta:
            for ruim in ({}, {"cenas": [{"tela": "x"}]}, []):
                with self.assertRaises(rascunho_plano.ErroDePlano):
                    rascunho_plano.ler_plano(gravar_json(pasta, "p.json", ruim))

    def test_sem_frases_nenhuma_cena_recebe(self):
        cenas = [rascunho_plano.normalizar_cena(c, n) for n, c in enumerate(PLANO["cenas"], 1)]
        self.assertEqual(rascunho_plano.distribuir([], cenas), [[], []])


class Comando(unittest.TestCase):
    def test_gera_o_mapa_o_selo_e_o_relatorio_em_ingles(self):
        with tempfile.TemporaryDirectory() as pasta:
            notas, plano, saida = preparar(pasta)
            codigo, texto, _ = rodar([notas, plano, "--saida", saida])
            mapa = json.loads(ler(saida, "mapa_fala.json"))
            selo = json.loads(ler(saida, "selo.json"))
            relatorio = ler(saida, "rascunho.md")
        self.assertEqual(codigo, 1)
        self.assertEqual([c["pontos"][0]["modelo"] for c in mapa][0][0], "So this folder has a lot of files, and I open the folder tree here.")
        self.assertGreater(selo["acusacoes"], 0)
        self.assertIn("# Script draft, round 1 of 2", relatorio)
        self.assertIn("The draft goes to you only when the accusations are 0.", relatorio)
        self.assertIn("reprovado", texto)

    def test_parte_com_duas_rodadas_recusa_o_rascunho(self):
        with tempfile.TemporaryDirectory() as pasta:
            parte = os.path.join(pasta, "software-factory", "parte-2")
            os.makedirs(parte)
            for numero in (1, 2):
                self.assertEqual(registro.anexar(parte, linha(numero)), [])
            notas, plano, saida = preparar(pasta)
            codigo, _, erro = rodar([notas, plano, "--saida", saida, "--parte", parte])
            self.assertEqual(codigo, 2)
            self.assertIn("2 rodadas", erro)
            self.assertFalse(os.path.exists(saida))

    def test_rodada_do_relatorio_e_a_proxima_da_parte(self):
        with tempfile.TemporaryDirectory() as pasta:
            parte = os.path.join(pasta, "software-factory", "parte-2")
            os.makedirs(parte)
            registro.anexar(parte, linha(1))
            notas, plano, saida = preparar(pasta)
            rodar([notas, plano, "--saida", saida, "--parte", parte])
            self.assertIn("round 2 of 2", ler(saida, "rascunho.md"))

    def test_notas_que_nao_existem_e_erro_de_uso(self):
        with tempfile.TemporaryDirectory() as pasta:
            _, plano, saida = preparar(pasta)
            self.assertEqual(rodar(["/tmp/nada-238.txt", plano, "--saida", saida])[0], 2)


if __name__ == "__main__":
    unittest.main()
