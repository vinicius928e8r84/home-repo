import os
import shutil
import subprocess
import tempfile
import unittest

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class CacheDasMedidas(unittest.TestCase):
    def setUp(self):
        from scripts.video.conferir import cache

        self.cache = cache
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.video = os.path.join(self.pasta.name, "v.mp4")
        with open(self.video, "wb") as f:
            f.write(b"abc")
        self.dir = os.path.join(self.pasta.name, "c")
        self.chamadas = 0

    def quem(self):
        return self.cache.identidade_do_arquivo(self.video)

    def fazer(self):
        self.chamadas += 1
        return {"a": [1, 2], "b": "x"}

    def test_a_segunda_vez_vem_do_cache(self):
        for _ in range(2):
            self.assertEqual(self.cache.lembrar_json(self.dir, self.quem(), ("t", 1), self.fazer), {"a": [1, 2], "b": "x"})
        self.assertEqual(self.chamadas, 1)

    def test_dado_diferente_ou_video_mudado_mede_de_novo(self):
        self.cache.lembrar_json(self.dir, self.quem(), ("t", 1), self.fazer)
        self.cache.lembrar_json(self.dir, self.quem(), ("t", 2), self.fazer)
        with open(self.video, "ab") as f:
            f.write(b"d")
        self.cache.lembrar_json(self.dir, self.quem(), ("t", 1), self.fazer)
        self.assertEqual(self.chamadas, 3)

    def test_sem_pasta_nao_guarda_nada(self):
        self.cache.lembrar_json("", self.quem(), ("t",), self.fazer)
        self.cache.lembrar_json("", self.quem(), ("t",), self.fazer)
        self.assertEqual(self.chamadas, 2)
        self.assertFalse(os.path.exists(self.dir))

    def test_amostra_volta_igual_do_cache(self):
        import numpy as np

        def amostra():
            self.chamadas += 1
            return {"taxa": 6, "classes": ["a", "camera"], "mudou": np.array([0.0, 0.5]), "quadros": np.zeros((1, 2, 2), np.uint8)}

        primeira = self.cache.lembrar_amostra(self.dir, self.quem(), ("i",), amostra)
        segunda = self.cache.lembrar_amostra(self.dir, self.quem(), ("i",), amostra)
        self.assertEqual(self.chamadas, 1)
        self.assertEqual(segunda["classes"], primeira["classes"])
        self.assertEqual(segunda["taxa"], 6)
        self.assertTrue((segunda["mudou"] == primeira["mudou"]).all())

    def test_arquivo_ilegivel_cai_na_identidade_do_arquivo(self):
        self.assertEqual(self.cache.identidade_do_audio(self.video), self.quem())

    @unittest.skipUnless(shutil.which("ffmpeg"), "precisa de ffmpeg")
    def test_so_o_audio_conta_para_a_chave_da_transcricao(self):
        azul = os.path.join(self.pasta.name, "a.mp4")
        base = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
        subprocess.run(base + ["-f", "lavfi", "-i", "color=c=blue:s=64x64:d=1:r=10", "-f", "lavfi", "-i", "sine=frequency=440:d=1", "-shortest", "-c:a", "aac", azul], check=True)
        outro = os.path.join(self.pasta.name, "b.mp4")
        subprocess.run(base + ["-i", azul, "-vf", "negate", "-c:a", "copy", outro], check=True)
        self.assertNotEqual(self.cache.identidade_do_arquivo(azul)[1:], self.cache.identidade_do_arquivo(outro)[1:])
        self.assertEqual(self.cache.identidade_do_audio(azul), self.cache.identidade_do_audio(outro))
        self.assertEqual(self.cache.identidade_do_audio(azul)[0], "audio")


if __name__ == "__main__":
    unittest.main()
