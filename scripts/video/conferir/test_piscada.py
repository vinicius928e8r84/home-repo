import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import piscada
    from scripts.video.conferir.base import ErroDeConferencia, Relatorio
    from scripts.video.conferir.test_uso import rodar


def tela(nivel):
    return np.full(64, nivel, np.int16)


def video_com(meio, antes=20, depois=20, fim=50):
    return [tela(50)] * antes + [tela(n) for n in meio] + [tela(fim)] * depois


@exige_numpy
class Piscadas(unittest.TestCase):
    def test_mutante_tela_que_pisca_avisa_e_corte_ou_zoom_nao(self):
        for meio in ([90], [90, 90], [90] * 10):
            self.assertEqual(piscada.piscadas(video_com(meio)), [(20, len(meio))])
        for passa in (video_com([90] * 11), video_com([90] * 30, fim=90), video_com(range(50, 90, 3), fim=90), video_com([53])):
            self.assertEqual(piscada.piscadas(passa), [])

    def test_acha_duas_seguidas_e_a_que_fica_no_fim_do_video(self):
        self.assertEqual(piscada.piscadas(video_com([90], depois=5) + video_com([10, 10], antes=1, depois=1)), [(20, 1), (27, 2)])

    def test_video_de_um_quadro_ou_vazio_nao_quebra(self):
        self.assertEqual(piscada.piscadas([tela(1)]), [])
        self.assertEqual(piscada.piscadas([]), [])

    def test_o_achado_e_aviso_com_o_tempo_e_nunca_reprova(self):
        c = SimpleNamespace(video="v.mp4", rel=Relatorio())
        with mock.patch.object(piscada, "ler_quadros", return_value=video_com([90])):
            piscada.conferir_piscada(c)
        self.assertEqual([(i["estado"], i["detalhes"]) for i in c.rel.itens], [("aviso", ["00:00.67: a tela muda por 1 quadro e volta"])])


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "precisa do ffmpeg")
class NoRascunho(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.video = os.path.join(tmp.name, "parte-1-v2-rascunho.mp4")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "anoisesrc=d=2:r=48000:a=0.3",
               "-vf", "drawbox=c=white:t=fill:enable='eq(n,30)'", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", cls.video]
        subprocess.run(cmd, check=True)

    def test_o_rascunho_roda_so_som_e_piscada_e_acha_a_piscada(self):
        saida = Path(self.video).with_name("r.json")
        codigo, _, erro = rodar("conferir", self.video, "--saida", str(saida), "--paralelo", "1")
        self.assertIn(codigo, (0, 1), erro)
        self.assertIn("não aprova o vídeo", erro)
        itens = json.loads(saida.read_text(encoding="utf-8"))["itens"]
        self.assertEqual({i["grupo"] for i in itens}, {"som", "piscada"})
        self.assertEqual([i["detalhes"] for i in itens if i["grupo"] == "piscada"], [["00:01.00: a tela muda por 1 quadro e volta"]])

    def test_o_rascunho_recusa_os_outros_grupos(self):
        for flags in (["--so", "som,estilo"], ["--experimentais"]):
            codigo, _, erro = rodar("conferir", self.video, *flags)
            self.assertEqual(codigo, 2)
            self.assertIn("nada foi conferido", erro)

    def test_video_quebrado_e_erro_e_nao_video_sem_piscada(self):
        ruim = Path(self.video).with_name("ruim.mp4")
        ruim.write_bytes(b"x")
        with self.assertRaises(ErroDeConferencia):
            list(piscada.ler_quadros(ruim))


if __name__ == "__main__":
    unittest.main()
