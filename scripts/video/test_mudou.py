import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from fractions import Fraction

from scripts.video import mudou
from scripts.video.montar.exige_numpy import TEM_NUMPY


def pacote(inicio, chave):
    return (Fraction(inicio), Fraction(inicio + 1), (str(chave), chave))


class BlocosDeVideo(unittest.TestCase):
    def test_bloco_igual_e_deslocado(self):
        a = [pacote(i, i) for i in range(6)]
        b = [pacote(0, 0), pacote(1, 99), pacote(2, 3), pacote(3, 4), pacote(4, 5), pacote(5, 88)]
        self.assertEqual(mudou.blocos_de_video(a, b), [(0, 1, 0), (1, 2, None), (2, 5, 1), (5, 6, None)])

    def test_pacote_repetido_segue_o_deslocamento_do_bloco(self):
        a = [pacote(0, 1), pacote(1, 2), pacote(2, 1), pacote(3, 1)]
        b = [pacote(0, 2), pacote(1, 1), pacote(2, 1)]
        self.assertEqual(mudou.blocos_de_video(a, b), [(0, 3, 1)])

    def test_pacote_novo_fica_sem_par(self):
        blocos = mudou.blocos_de_video([pacote(0, 1)], [pacote(0, 2)])
        self.assertEqual(blocos, [(0, 1, None)])


@unittest.skipUnless(TEM_NUMPY and shutil.which("ffmpeg"), "precisa de numpy e ffmpeg")
class ComArquivos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.mkdtemp()
        cls.a = os.path.join(cls.pasta, "a.mp4")
        cls.b = os.path.join(cls.pasta, "b.mp4")
        cls.c = os.path.join(cls.pasta, "c.mp4")
        import numpy as np
        som = np.random.default_rng(7).uniform(-0.05, 0.05, (4 * 48000, 2))
        atrasado = som.copy()
        atrasado[48000:96000] = np.roll(som, 9600, axis=0)[48000:96000]
        wavs = [cls.escrever_wav(nome, dados) for nome, dados in (("a", som), ("b", atrasado))]
        cls.ffmpeg("-f", "lavfi", "-i", "testsrc=d=4:s=160x120:r=10", "-i", wavs[0], "-c:v", "libx264", "-c:a", "aac", "-b:a", "320k", cls.a)
        cls.ffmpeg("-i", cls.a, "-i", wavs[1], "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", cls.b)
        cls.ffmpeg("-i", cls.a, "-c", "copy", cls.c)

    @classmethod
    def escrever_wav(cls, nome, dados):
        caminho = os.path.join(cls.pasta, nome + ".wav")
        with wave.open(caminho, "wb") as saida:
            saida.setnchannels(2)
            saida.setsampwidth(2)
            saida.setframerate(48000)
            saida.writeframes((dados * 32767).astype("<i2").tobytes())
        return caminho

    @classmethod
    def ffmpeg(cls, *args):
        subprocess.check_call(["ffmpeg", "-v", "error", "-y", *args])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.pasta)

    def test_copia_identica_nao_muda_nada(self):
        r = mudou.comparar(self.a, self.c)
        self.assertEqual((r["video_mudado"], r["video_deslocado"], r["audio_mudado"]), ([], [], []))

    def test_atraso_de_200_ms_no_audio_de_video_identico_aparece(self):
        r = mudou.comparar(self.a, self.b)
        self.assertEqual(r["video_mudado"], [])
        (inicio, fim), = r["audio_mudado"]
        self.assertAlmostEqual(inicio, 1.0, delta=0.05)
        self.assertAlmostEqual(fim, 2.0, delta=0.05)

    def test_corte_no_fim_de_a_aparece(self):
        corte = os.path.join(self.pasta, "corte.mp4")
        self.ffmpeg("-i", self.a, "-t", "2", "-c", "copy", corte)
        r = mudou.comparar(self.a, corte)
        (inicio, fim), = r["video_removido_no_fim"]
        self.assertAlmostEqual(inicio, 2.0, delta=0.5)
        self.assertEqual(fim, 4.0)
        self.assertEqual(mudou.comparar(self.a, self.c)["video_removido_no_fim"], [])

    def test_audio_depois_do_fim_da_imagem_aparece(self):
        import numpy as np
        som = np.random.default_rng(3).uniform(-0.05, 0.05, (4 * 48000, 2))
        outro = som.copy()
        outro[3 * 48000:] = 0.03 * np.sin(np.arange(48000) / 5)[:, None]
        pontas = []
        for nome, dados in (("g", som), ("h", outro)):
            pontas.append(os.path.join(self.pasta, nome + ".mp4"))
            self.ffmpeg("-t", "2", "-i", self.a, "-i", self.escrever_wav(nome, dados), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", pontas[-1])
        r = mudou.comparar(*pontas)
        self.assertEqual(r["video_mudado"], [])
        (inicio, fim), = r["audio_mudado"]
        self.assertAlmostEqual(inicio, 3.0, delta=0.05)
        self.assertAlmostEqual(fim, 4.0, delta=0.05)

    def test_rotacao_de_exibicao_aparece(self):
        girado = os.path.join(self.pasta, "girado.mp4")
        self.ffmpeg("-display_rotation", "90", "-i", self.a, "-c", "copy", girado)
        self.assertTrue(mudou.comparar(self.a, girado)["exibicao_mudou"])
        self.assertFalse(mudou.comparar(self.a, self.c)["exibicao_mudou"])

    def test_som_baixo_sobre_silencio_aparece(self):
        import numpy as np
        silencio = np.zeros((2 * 48000, 2))
        baixo = np.zeros((2 * 48000, 2))
        baixo[:, :] = 0.004 * np.sin(np.arange(2 * 48000) / 20)[:, None]
        arquivos = []
        for nome, dados in (("e", silencio), ("f", baixo)):
            arquivos.append(os.path.join(self.pasta, nome + ".mp4"))
            self.ffmpeg("-t", "2", "-i", self.a, "-i", self.escrever_wav(nome, dados), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", arquivos[-1])
        (inicio, fim), = mudou.comparar(*arquivos)["audio_mudado"]
        self.assertLess(inicio, 0.05)
        self.assertGreater(fim, 1.95)

    def test_a_linha_de_comando_da_json(self):
        saida = subprocess.check_output([sys.executable, "-m", "scripts.video", "mudou", self.a, self.b, "--json"])
        self.assertEqual(json.loads(saida)["video_mudado"], [])


if __name__ == "__main__":
    unittest.main()
