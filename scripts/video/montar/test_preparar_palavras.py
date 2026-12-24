import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.video.montar import preparar
from scripts.video.montar.exige_numpy import exige_numpy


class CopiarPalavras(unittest.TestCase):
    def setUp(self):
        self.de = Path(tempfile.mkdtemp())
        self.destino = self.de / "palavras-novas.json"

    def test_pega_a_transcricao_solta_do_checar_bloco(self):
        (self.de / "sf-v3_2026-12-25_10-00-00.json").write_text('[{"w": "oi"}]')
        preparar._copiar_palavras("sf-v3_2026-12-25_10-00-00", self.destino, str(self.de))
        self.assertEqual(json.loads(self.destino.read_text()), [{"w": "oi"}])

    def test_pasta_com_palavras_json_continua_valendo(self):
        (self.de / "10-00-00").mkdir()
        (self.de / "10-00-00" / "palavras.json").write_text("[]")
        preparar._copiar_palavras("sf-v3_10-00-00", self.destino, str(self.de))
        self.assertEqual(self.destino.read_text(), "[]")

    def test_sem_transcricao_nao_cria_nada(self):
        preparar._copiar_palavras("outro", self.destino, str(self.de))
        self.assertFalse(self.destino.exists())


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


if __name__ == "__main__":
    unittest.main()
