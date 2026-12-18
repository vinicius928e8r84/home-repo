import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy


def gerar(destino, cor, som):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "lavfi", "-i", f"color=c={cor}:s=64x64:r=10:d=1", "-f", "lavfi", "-i", f"sine=f={som}:d=1",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(destino)]
    subprocess.run(cmd, check=True)


@unittest.skipUnless(shutil.which("ffmpeg"), "precisa do ffmpeg")
@exige_numpy
class IdentidadeDoVideo(unittest.TestCase):
    def setUp(self):
        from scripts.video.conferir import conteudo

        self.conteudo = conteudo
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)

    def caminho(self, nome):
        return os.path.join(self.pasta.name, nome)

    def test_trocar_so_o_som_mantem_a_identidade_da_imagem(self):
        gerar(self.caminho("a.mp4"), "red", 440)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", self.caminho("a.mp4"), "-f", "lavfi", "-i", "sine=f=880:d=1", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", self.caminho("b.mp4")], check=True)
        self.assertEqual(self.conteudo.identidade_do_video(self.caminho("a.mp4")), self.conteudo.identidade_do_video(self.caminho("b.mp4")))

    def test_imagem_diferente_muda_a_identidade(self):
        gerar(self.caminho("a.mp4"), "red", 440)
        gerar(self.caminho("c.mp4"), "blue", 440)
        self.assertNotEqual(self.conteudo.identidade_do_video(self.caminho("a.mp4")), self.conteudo.identidade_do_video(self.caminho("c.mp4")))

    def test_arquivo_que_nao_abre_cai_na_identidade_do_arquivo(self):
        ruim = self.caminho("x.mp4")
        Path(ruim).write_bytes(b"nao e video")
        self.assertEqual(self.conteudo.identidade_do_video(ruim), self.conteudo.cache.identidade_do_arquivo(ruim))


@exige_numpy
class SomFinal(unittest.TestCase):
    def test_sem_som_wav_o_aquecer_para_com_a_causa(self):
        from scripts.video.conferir import aquecer
        from scripts.video.conferir.base import ErroDeConferencia

        with tempfile.TemporaryDirectory() as pasta:
            P = SimpleNamespace(trab=Path(pasta))
            with self.assertRaises(ErroDeConferencia):
                aquecer.som_final(P, Path(pasta) / "x.m4a")

    def test_o_comando_usa_a_codificacao_do_final(self):
        from unittest import mock

        from scripts.video.conferir import aquecer

        P = SimpleNamespace(trab=Path("/t"), pd=SimpleNamespace(codificacao=SimpleNamespace(final_audio=["-c:a", "aac", "-b:a", "320k", "-ar", "48000"])))
        with mock.patch.object(aquecer, "plano", return_value=(None, 10.0)), mock.patch.object(aquecer, "saida", return_value=9.5):
            cmd = aquecer.comando_do_som_final(P, Path("/o.m4a"))
        self.assertIn("320k", cmd)
        self.assertEqual(cmd[cmd.index("-t") + 1], "9.500")


if __name__ == "__main__":
    unittest.main()
