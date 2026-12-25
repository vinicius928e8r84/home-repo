import os
import shutil
import subprocess
import tempfile
import unittest

from scripts.video.montar import preparar
from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg"), "precisa de ffmpeg")
class Audio16k(unittest.TestCase):
    def test_entrega_o_audio_a_16k_em_vez_de_um_caminho(self):
        pasta = tempfile.mkdtemp()
        wav = os.path.join(pasta, "mic.wav")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-ar", "48000", "-ac", "1", wav], check=True)
        x = preparar._audio_16k(wav)
        self.assertEqual(x.dtype.name, "float32")
        self.assertAlmostEqual(len(x), 16000, delta=400)

    def test_arquivo_quebrado_da_erro_em_vez_de_audio_vazio(self):
        quebrado = os.path.join(tempfile.mkdtemp(), "x.wav")
        open(quebrado, "wb").write(b"nao e audio")
        with self.assertRaisesRegex(RuntimeError, "não leu"):
            preparar._audio_16k(quebrado)


if __name__ == "__main__":
    unittest.main()
