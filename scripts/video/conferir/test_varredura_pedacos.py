import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import varredura, varredura_pedacos
    from scripts.video.conferir.test_revelacao import seta
    from scripts.video.conferir.test_fundo import mapa

QUADROS = 90


def cena(k):
    q = mapa()
    if 20 <= k < 46:
        q[200:260, 300:700] = 40
    if 61 <= k < 70:
        q[200:260, 300:700] = 200
    if 25 <= k < 71:
        q[500:800, 900:1500] = 20
    if 57 <= k < 63:
        q = seta(q)
    return q


def gravar(destino):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "1920x1080", "-r", "10", "-i", "-", "-c:v", "libx264", "-qp", "0", "-preset", "ultrafast", "-g", "25", "-pix_fmt", "yuv420p", destino]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(QUADROS):
        p.stdin.write(cena(k).tobytes())
    p.stdin.close()
    p.wait()


@exige_numpy
class Ordem(unittest.TestCase):
    def test_mutante_lotes_juntados_fora_de_ordem(self):
        juntados = []
        quadros = ((k, None) for k in range(40))
        with mock.patch.object(varredura_pedacos, "quadros_em_cinza", return_value=quadros), \
                mock.patch.object(varredura_pedacos, "medir_quadro", side_effect=lambda y: {"nivel": 0}), \
                mock.patch.object(varredura_pedacos.Varredura, "juntar", lambda self, k, medido: juntados.append(k)):
            varredura_pedacos.varrer_em_pedacos("video", None, 3)
        self.assertEqual(list(range(40)), juntados)


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "precisa do ffmpeg")
class EmPedacos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.video = os.path.join(cls.pasta.name, "mapa.mp4")
        gravar(cls.video)
        cls.inteiro = varredura.varrer(cls.video, [(0.0, 100.0)])

    @classmethod
    def tearDownClass(cls):
        cls.pasta.cleanup()

    def em(self, n, janelas=((0.0, 100.0),)):
        return varredura.varrer(self.video, [tuple(j) for j in janelas], n)

    def test_a_cena_de_prova_tem_o_que_cruzar_as_emendas(self):
        v = self.inteiro
        self.assertEqual(QUADROS, v["quadros"])
        self.assertTrue(v["fundo"] and v["fantasmas"] and v["setas"])

    def test_mutante_emenda_perde_quadro(self):
        self.assertEqual(json.dumps(self.inteiro, sort_keys=True, default=str), json.dumps(self.em(3), sort_keys=True, default=str))

    def test_mutante_pedacos_fora_de_ordem(self):
        self.assertEqual(json.dumps(self.inteiro, sort_keys=True, default=str), json.dumps(self.em(2), sort_keys=True, default=str))

    def test_com_janelas_de_mapa_que_nao_cobrem_tudo(self):
        janelas = ((1.0, 4.0), (5.5, 8.5))
        self.assertEqual(json.dumps(varredura.varrer(self.video, [tuple(j) for j in janelas]), sort_keys=True, default=str), json.dumps(self.em(3, janelas), sort_keys=True, default=str))

    def test_lote_que_falha_reprova_em_vez_de_sumir(self):
        with mock.patch.object(varredura_pedacos, "medir_quadro", side_effect=ValueError("quadro ruim")):
            with self.assertRaisesRegex(ValueError, "quadro ruim"):
                self.em(2)


if __name__ == "__main__":
    unittest.main()
