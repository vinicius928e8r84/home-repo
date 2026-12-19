import json
import os
import tempfile
import unittest
import wave
from unittest import mock

from scripts.video import fatias_whisper


def gravar_json(caminho, conteudo):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(conteudo, arquivo)


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def tocar(caminho):
    with open(caminho, "wb"):
        pass


class Palavra:
    def __init__(self, palavra, inicio, fim):
        self.word, self.start, self.end, self.probability = palavra, inicio, fim, 0.9


def wav(caminho, segundos):
    with wave.open(caminho, "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(16000)
        arquivo.writeframes(bytes(int(segundos * 16000) * 2))


class Whisper(unittest.TestCase):
    def test_o_comando_tem_teto_de_4g_nice_19_e_2_threads(self):
        comando = fatias_whisper.comando("dados.json", False)
        self.assertIn("MemoryMax=4G", comando)
        self.assertEqual(comando[comando.index("nice") + 1:comando.index("nice") + 3], ["-n", "19"])
        self.assertEqual(fatias_whisper.MAXIMO_DE_THREADS, 2)
        self.assertIn("--aqui", comando)

    def test_importar_nao_carrega_o_whisper(self):
        import subprocess
        import sys

        codigo = "import sys; import scripts.video.fatias_whisper; print('faster_whisper' in sys.modules)"
        self.assertEqual(subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True).stdout.strip(), "False")

    def test_a_palavra_medida_guarda_so_o_texto_e_o_tempo(self):
        self.assertEqual(fatias_whisper.palavra_medida({"palavra": "is", "inicio": 1.0, "fim": 2.0, "certeza": 0.9}), {"t": "is", "inicio": 1.0, "fim": 2.0})

    def test_lote_devolve_as_palavras_de_cada_clip_com_o_tempo_do_proprio_clip(self):
        pasta = tempfile.mkdtemp()
        for nome, segundos in (("a", 1.0), ("b", 2.0)):
            wav(os.path.join(pasta, nome + ".wav"), segundos)
        ditas = [
            {"palavra": "one", "inicio": 0.3, "fim": 0.6},
            {"palavra": "two", "inicio": 2.4, "fim": 2.9},
        ]

        def extrair(origem, destino, faixa=0):
            os.replace(origem.replace(".mp3", ".wav"), destino)
            return destino

        with mock.patch("scripts.video.audio.extrair", extrair), mock.patch("scripts.video.transcricao.transcrever", lambda motor, caminho: ditas):
            saida = fatias_whisper.medir_lote(None, pasta, ["a.mp3", "b.mp3"])
        self.assertEqual([[p["t"] for p in clip] for clip in saida], [["one"], ["two"]])
        self.assertEqual(saida[1][0]["inicio"], 0.4)

    def test_medir_pula_o_que_ja_tem_whisper_e_mede_de_novo_com_refazer(self):
        pasta = tempfile.mkdtemp()
        tocar(os.path.join(pasta, "a.mp3"))
        dados = {"cenas": [{"cena": 1, "pontos": [{"frases": [{"audio": "a.mp3", "whisper": [{"t": "x", "inicio": 0, "fim": 1}]}]}]}]}
        with mock.patch.object(fatias_whisper, "medir_frase", return_value=[{"t": "y", "inicio": 0, "fim": 1}]):
            self.assertEqual(fatias_whisper.medir(dados, pasta, None), 0)
            self.assertEqual(fatias_whisper.medir(dados, pasta, None, (True, None)), 1)
        self.assertEqual(dados["cenas"][0]["pontos"][0]["frases"][0]["whisper"][0]["t"], "y")

    def test_clip_proprio_ganha_o_whisper_no_json_ao_lado(self):
        pasta = tempfile.mkdtemp()
        os.makedirs(os.path.join(pasta, "voz/fatias"))
        gravar_json(os.path.join(pasta, "voz/fatias/x.mp3.json"), {"texto": "is"})
        dados = {"cenas": [{"cena": 1, "pontos": [{"frases": [{"fatias": {"palavra": [{"audio": "voz/fatias/x.mp3"}]}}]}]}]}
        with mock.patch.object(fatias_whisper, "medir_lote", return_value=[[{"t": "is", "inicio": 0.3, "fim": 0.6}]]):
            self.assertEqual(fatias_whisper.medir_clips(dados, pasta, None), 1)
            self.assertEqual(fatias_whisper.medir_clips(dados, pasta, None), 0)
        self.assertEqual(ler_json(os.path.join(pasta, "voz/fatias/x.mp3.json"))["whisper"][0]["t"], "is")


if __name__ == "__main__":
    unittest.main()
