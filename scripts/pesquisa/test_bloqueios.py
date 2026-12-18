import subprocess
import sys
import types
import unittest
from unittest import mock

from scripts.pesquisa import coleta, estatistica

BLOQUEIO = "ERROR: [youtube:tab] UC123: Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies for the authentication.\n"
SEM_ABA = "ERROR: [youtube:tab] UC123: This channel does not have a shorts tab\n"
LISTA_BOA = '{"channel": "Canal Bom", "channel_id": "UC1", "entries": [{"id": "abc", "title": "T", "view_count": 10, "duration": 600, "timestamp": 1}]}'


def resposta(stdout="", stderr=""):
    return subprocess.CompletedProcess([], 1 if stderr else 0, stdout, stderr)


def respostas_por_aba(**por_aba):
    def falso(argumentos, tempo=0):
        aba = argumentos[-1].rsplit("/", 1)[1]
        return por_aba[aba]
    return falso


class TestListaBloqueada(unittest.TestCase):
    def test_a_mensagem_de_bloqueio_marca_a_aba(self):
        with mock.patch.object(coleta, "rodar", return_value=resposta("", BLOQUEIO)):
            self.assertTrue(coleta.listar_aba("https://www.youtube.com/@x", "videos")["bloqueado"])

    def test_outro_erro_nao_conta_como_bloqueio(self):
        with mock.patch.object(coleta, "rodar", return_value=resposta("", SEM_ABA)):
            dados = coleta.listar_aba("https://www.youtube.com/@x", "shorts")
        self.assertFalse(dados["bloqueado"])
        self.assertIn("shorts tab", dados["erro"])

    def test_bloqueio_na_lista_levanta_a_excecao_propria(self):
        falso = respostas_por_aba(videos=resposta("", BLOQUEIO), shorts=resposta("", BLOQUEIO), streams=resposta("", BLOQUEIO))
        with mock.patch.object(coleta, "rodar", falso), self.assertRaises(coleta.ListaBloqueada) as contexto:
            coleta.listar_canal("https://www.youtube.com/@x")
        self.assertIn("bloqueou", str(contexto.exception))

    def test_canal_sem_nenhum_video_e_sem_bloqueio_levanta_sem_videos(self):
        falso = respostas_por_aba(videos=resposta("", SEM_ABA), shorts=resposta("", SEM_ABA), streams=resposta("", SEM_ABA))
        with mock.patch.object(coleta, "rodar", falso), self.assertRaises(coleta.SemVideos):
            coleta.listar_canal("https://www.youtube.com/@x")

    def test_aba_ausente_nao_derruba_o_canal(self):
        falso = respostas_por_aba(videos=resposta(LISTA_BOA), shorts=resposta("", SEM_ABA), streams=resposta("", SEM_ABA))
        with mock.patch.object(coleta, "rodar", falso):
            lista = coleta.listar_canal("https://www.youtube.com/@x")
        self.assertEqual([v["id"] for v in lista["videos"]], ["abc"])
        self.assertEqual(len(lista["erros"]), 2)

    def test_tempo_esgotado_nao_e_bloqueio(self):
        with mock.patch.object(coleta, "rodar", side_effect=subprocess.TimeoutExpired("yt-dlp", 1)):
            dados = coleta.listar_aba("https://www.youtube.com/@x", "videos")
        self.assertFalse(dados["bloqueado"])
        self.assertEqual(dados["entries"], [])

    def test_resposta_que_nao_e_json_nao_derruba(self):
        with mock.patch.object(coleta, "rodar", return_value=resposta("<html>", "")):
            self.assertEqual(coleta.listar_aba("https://www.youtube.com/@x", "videos")["entries"], [])


class TestLegendaBloqueada(unittest.TestCase):
    def setUp(self):
        coleta.ESTADO["bloqueado"] = False
        self.addCleanup(coleta.ESTADO.update, {"bloqueado": False})

    def falsa_api(self):
        class RequestBlocked(Exception):
            pass

        class Raiz(Exception):
            pass

        chamadas = []

        class Api:
            def fetch(self, video_id, languages):
                chamadas.append(video_id)
                raise RequestBlocked("bloqueado")

        modulo = types.SimpleNamespace(RequestBlocked=RequestBlocked, YouTubeTranscriptApi=Api, YouTubeTranscriptApiException=Raiz)
        return modulo, chamadas

    def test_bloqueio_na_legenda_e_registrado_e_nao_insiste(self):
        modulo, chamadas = self.falsa_api()
        with mock.patch.dict(sys.modules, {"youtube_transcript_api": modulo}):
            primeira = coleta.legenda_do_video("a")
            segunda = coleta.legenda_do_video("b")
        self.assertEqual(primeira, (None, "RequestBlocked"))
        self.assertTrue(segunda[1].startswith("RequestBlocked"))
        self.assertEqual(chamadas, ["a"])


class TestJanelaDeVizinhos(unittest.TestCase):
    def test_seis_antes_e_seis_depois(self):
        views = [1000] * 9 + [1] * 13 + [1000] * 8
        longos = [{"views": v, "duracao_s": 600, "aba": "videos"} for v in views]
        self.assertEqual(estatistica.mediana_do_periodo(15, longos), 1)

    def test_o_proprio_video_fica_de_fora(self):
        longos = [{"views": 5 if i != 10 else 10**6, "duracao_s": 600, "aba": "videos"} for i in range(21)]
        self.assertEqual(estatistica.mediana_do_periodo(10, longos), 5)


if __name__ == "__main__":
    unittest.main()
