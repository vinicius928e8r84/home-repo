import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

TEM_DEPENDENCIAS = bool(importlib.util.find_spec("PIL") and importlib.util.find_spec("cv2"))
if TEM_DEPENDENCIAS:
    from scripts.pesquisa import amostras, baixados, canais, coleta

VTT = """WEBVTT
Kind: captions

00:00:00.000 --> 00:00:02.000 align:start position:0%
hello and welcome

00:00:02.000 --> 00:00:02.010 align:start position:0%
hello and welcome

00:00:02.010 --> 00:00:04.000 align:start position:0%
hello and welcome
<c>this</c><c> is</c><c> a test</c>
"""


def resultado_do_canal(nome, bloqueados=()):
    return {"canal": nome, "pasta": "/x/" + nome, "n_longos": 3, "diferenca": None, "legenda_bloqueada": list(bloqueados)}


def executar(argumentos):
    saida = io.StringIO()
    with redirect_stdout(saida), mock.patch.object(canais, "envolver", return_value=None):
        codigo = canais.main(argumentos)
    return codigo, saida.getvalue()


@unittest.skipUnless(TEM_DEPENDENCIAS, "faltam pillow e opencv (pip install -r scripts/pesquisa/requirements.txt)")
class TestCanaisComBloqueio(unittest.TestCase):
    def test_um_canal_bloqueado_vira_aviso_e_os_outros_seguem(self):
        efeitos = [coleta.ListaBloqueada("o YouTube bloqueou a lista da aba videos: Sign in to confirm"), resultado_do_canal("bom")]
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(canais, "estudar_canal", side_effect=efeitos) as estudar:
            codigo, texto = executar(["https://y/@ruim", "https://y/@bom", "--saida", pasta])
        self.assertEqual(estudar.call_count, 2)
        self.assertEqual(codigo, 0)
        self.assertIn("AVISO: https://y/@ruim ficou de fora", texto)
        self.assertIn("bom: 3 vídeos longos", texto)

    def test_todos_bloqueados_sai_com_erro_e_sem_traceback(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(canais, "estudar_canal", side_effect=coleta.ListaBloqueada("bloqueio")):
            codigo, texto = executar(["u1", "u2", "--saida", pasta])
        self.assertEqual(codigo, 1)
        self.assertIn("2 de 2 canais ficaram de fora", texto)

    def test_bloqueio_na_lista_nao_deixa_pasta_nem_lista_vazia(self):
        bloqueio = subprocess.CompletedProcess([], 1, "", "ERROR: Sign in to confirm you’re not a bot")
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(coleta, "rodar", return_value=bloqueio):
            codigo, texto = executar(["https://www.youtube.com/@x/videos", "--saida", pasta])
            self.assertEqual(sorted(n for n in os.listdir(pasta) if not n.startswith("semana-")), ["canais.json"])
        self.assertEqual(codigo, 1)
        self.assertIn("bloqueou", texto)

    def test_legenda_bloqueada_e_contada_e_listada(self):
        efeitos = [resultado_do_canal("bom", ["a1", "b2"])]
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(canais, "estudar_canal", side_effect=efeitos):
            codigo, texto = executar(["u", "--saida", pasta])
        self.assertEqual(codigo, 0)
        self.assertIn("legenda bloqueada pelo YouTube em 2 vídeos: a1, b2", texto)

    def test_semana_diz_quais_canais_e_quantas_legendas_foram_bloqueados(self):
        efeitos = [coleta.ListaBloqueada("bloqueio"), resultado_do_canal("bom", ["a1", "b2", "c3"])]
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(canais, "estudar_canal", side_effect=efeitos):
            executar(["https://y/@ruim", "https://y/@bom", "--saida", pasta])
            arquivos = [n for n in os.listdir(pasta) if n.startswith("semana-")]
            self.assertEqual(len(arquivos), 1)
            with open(os.path.join(pasta, arquivos[0]), encoding="utf-8") as arquivo:
                texto = arquivo.read()
        self.assertIn("canais bloqueados na lista: 1", texto)
        self.assertIn("https://y/@ruim", texto)
        self.assertIn("legendas bloqueadas: 3", texto)
        self.assertIn("bom: 3", texto)

    def test_bloqueadas_acha_so_os_bloqueios(self):
        feitos = [{"id": "a", "legenda": {"erro": "RequestBlocked"}}, {"id": "b", "legenda": {"erro": "RequestBlocked (já bloqueado nesta rodada; sem insistir)"}},
                  {"id": "c", "legenda": {"erro": "NoTranscriptFound"}}, {"id": "d", "legenda": {"ritmo": {}}}, {"id": "e"}]
        self.assertEqual(amostras.bloqueadas(feitos), ["a", "b"])


@unittest.skipUnless(TEM_DEPENDENCIAS and shutil.which("ffmpeg"), "faltam pillow, opencv ou ffmpeg")
class TestPastaBaixada(unittest.TestCase):
    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, True)
        self.entrada = os.path.join(self.raiz, "baixados")
        self.saida = os.path.join(self.raiz, "saida")
        pasta_canal = os.path.join(self.entrada, "canal-a")
        os.makedirs(pasta_canal)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=160x90:d=3", "-f", "lavfi", "-i", "sine=f=440:d=3", "-shortest",
                        "-c:v", "libx264", "-c:a", "aac", os.path.join(pasta_canal, "vid1.mp4")], check=True, stdin=subprocess.DEVNULL)
        with open(os.path.join(pasta_canal, "vid1.vtt"), "w", encoding="utf-8") as arquivo:
            arquivo.write(VTT)
        with open(os.path.join(pasta_canal, "vid2.vtt"), "w", encoding="utf-8") as arquivo:
            arquivo.write(VTT)

    def test_vtt_com_repeticao_vira_trechos_sem_duplicar(self):
        trechos = baixados.ler_vtt(os.path.join(self.entrada, "canal-a", "vid1.vtt"))
        self.assertEqual([t["text"] for t in trechos], ["hello and welcome", "this is a test"])
        self.assertEqual(trechos[1]["start"], 2.01)

    def test_analisa_a_pasta_sem_rede_e_aponta_o_que_falta(self):
        codigo, texto = executar(["--baixados", self.entrada, "--saida", self.saida])
        self.assertEqual(codigo, 0)
        self.assertIn("canal-a: 2 vídeos analisados", texto)
        um = os.path.join(self.saida, "canal-a", "amostras", "vid1", "analise.json")
        dois = os.path.join(self.saida, "canal-a", "amostras", "vid2", "analise.json")
        self.assertTrue(os.path.exists(um) and os.path.exists(dois))
        with open(um, encoding="utf-8") as arquivo:
            feito = json.load(arquivo)
        self.assertIn("ritmo", feito["legenda"])
        self.assertIn("cortes", feito["edicao"])
        with open(dois, encoding="utf-8") as arquivo:
            self.assertIn("erro", json.load(arquivo)["edicao"])

    def test_pasta_que_nao_existe_avisa(self):
        codigo, texto = executar(["--baixados", os.path.join(self.raiz, "nada"), "--saida", self.saida])
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", texto)


if __name__ == "__main__":
    unittest.main()
