import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

TEM_DEPENDENCIAS = bool(importlib.util.find_spec("PIL") and importlib.util.find_spec("cv2"))
TEM_FFMPEG = shutil.which("ffmpeg") is not None
if TEM_DEPENDENCIAS:
    from scripts.pesquisa import quadros


@unittest.skipUnless(TEM_DEPENDENCIAS, "faltam pillow e opencv (pip install -r scripts/video/requirements-montar.txt)")
@unittest.skipUnless(TEM_FFMPEG, "falta o ffmpeg do sistema")
class TestQuadros(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.mkdtemp()
        cls.video = os.path.join(cls.pasta, "v.mp4")
        filtro = ("color=c=red:s=320x180:d=3[a];color=c=blue:s=320x180:d=3[b];color=c=green:s=320x180:d=3[c];"
                  "[a][b][c]concat=n=3:v=1:a=0[v];sine=f=440:d=9[s]")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex", filtro, "-map", "[v]", "-map", "[s]", "-c:v", "libx264", "-c:a", "aac", cls.video],
                       check=True, stdin=subprocess.DEVNULL)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.pasta, ignore_errors=True)

    def test_conta_as_trocas_de_cena(self):
        r = quadros.contar_cortes(self.video, 9)
        self.assertEqual(r["cortes"], 2)
        self.assertAlmostEqual(r["cortes_por_min"], 13.3, places=1)

    def test_extrai_um_quadro_a_cada_10_segundos(self):
        caminhos = quadros.extrair_quadros(self.video, os.path.join(self.pasta, "q"))
        self.assertEqual(len(caminhos), 1)

    def test_energia_do_audio_em_janelas_de_um_quarto_de_segundo(self):
        niveis = quadros.energia_do_audio(self.video)
        self.assertGreaterEqual(len(niveis), 34)
        self.assertGreater(max(niveis), -30)

    def test_quadros_sem_rosto_nem_legenda(self):
        caminhos = quadros.extrair_quadros(self.video, os.path.join(self.pasta, "q2"))
        r = quadros.medir_quadros(caminhos)
        self.assertEqual((r["sem_rosto_pct"], r["legenda_provavel_pct"]), (100, 0))


if __name__ == "__main__":
    unittest.main()
