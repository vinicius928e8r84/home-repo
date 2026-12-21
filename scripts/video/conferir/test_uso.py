import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts.video import cli
from scripts.video.conferir import uso
from scripts.video.montar.exige_numpy import exige_numpy

PADRAO = ["-c:v", "libx264", "-preset", "slow", "-crf", "14", "-tune", "film", "-pix_fmt", "yuv420p", "-profile:v", "high", "-c:a", "aac", "-b:a", "320k", "-ar", "48000"]


def rodar(*argv):
    saida, erro = io.StringIO(), io.StringIO()
    with mock.patch("os.nice"), redirect_stdout(saida), redirect_stderr(erro):
        codigo = cli.main(list(argv))
    return codigo, saida.getvalue(), erro.getvalue()


def gerar(destino, opcoes):
    ruido = "anoisesrc=d=2:c=white:r=48000:a=0.36:seed="
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=1920x1080:r=30:d=2",
           "-f", "lavfi", "-i", ruido + "1", "-f", "lavfi", "-i", ruido + "2",
           "-filter_complex", "[1:a][2:a]amerge=inputs=2[a]", "-map", "0:v", "-map", "[a]", *opcoes, destino]
    subprocess.run(cmd, check=True)


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "precisa do ffmpeg")
class Conferir(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.bom = os.path.join(cls.tmp.name, "bom.mp4")
        cls.ruim = os.path.join(cls.tmp.name, "ruim.mp4")
        gerar(cls.bom, PADRAO)
        gerar(cls.ruim, ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-s", "640x360"])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_arquivo_que_nao_existe_sai_com_2(self):
        codigo, _, erro = rodar("conferir", os.path.join(self.tmp.name, "nada.mp4"))
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro)

    def test_compressao_no_padrao_passa(self):
        codigo, saida, _ = rodar("conferir", self.bom, "--so", "compressao")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("0 reprovaram", saida)

    def test_compressao_fora_do_padrao_reprova_e_grava_o_relatorio(self):
        relatorio = os.path.join(self.tmp.name, "r.json")
        codigo, saida, _ = rodar("conferir", self.ruim, "--so", "compressao", "--saida", relatorio)
        self.assertEqual(codigo, 1)
        self.assertIn("REPROVOU", saida)
        with open(relatorio, encoding="utf-8") as arquivo:
            self.assertGreaterEqual(json.load(arquivo)["contagem"]["falha"], 2)

    def test_volume_e_pico_sao_medidos_no_arquivo(self):
        codigo, saida, _ = rodar("conferir", self.bom, "--so", "som")
        self.assertIn("volume −14 LUFS", saida)
        self.assertIn("pico", saida)
        self.assertIn(codigo, (0, 1))

    def test_sem_a_lista_de_cortes_as_medidas_de_corte_ficam_como_nao_medidas(self):
        _, saida, _ = rodar("conferir", self.bom, "--so", "som,sincronia")
        self.assertIn("não medido", saida)

    def test_a_rodada_das_experimentais_escolhe_os_grupos_delas_e_o_padrao_avisa_que_nao_rodou(self):
        from scripts.video.conferir.base import Relatorio

        for flags, so, experimentais, avisa in (([], (), False, True), (["--experimentais"], uso.GRUPOS_DAS_EXPERIMENTAIS, True, False), (["--experimentais", "--so", "som"], ("som",), True, False)):
            seen = []
            with mock.patch.object(uso, "conferir_com_paralelo", side_effect=lambda a, op, p, e, vistas=seen: vistas.append(op) or Relatorio()), mock.patch.object(uso, "erro_dos_pedidos", return_value=None):
                _, _, erro = rodar("conferir", "v.mp4", *flags)
            self.assertEqual((seen[0].so, seen[0].experimentais, "experimentais não rodaram" in erro), (so, experimentais, avisa))
