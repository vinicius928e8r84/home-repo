import os
import shutil
import subprocess
import tempfile
import unittest

from scripts.video.montar.exige_numpy import exige_numpy

DURACAO = 2.0


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg"), "precisa de ffmpeg")
class JanelasContraBuscaPorInstante(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.video = os.path.join(cls.pasta.name, "v.mp4")
        cmd = ["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-threads", "2", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1920x1080:r=30:d={DURACAO}",
               "-c:v", "libx264", "-preset", "ultrafast", "-g", "7", "-pix_fmt", "yuv420p", cls.video]
        subprocess.run(cmd, check=True)

    @classmethod
    def tearDownClass(cls):
        cls.pasta.cleanup()

    def setUp(self):
        import numpy as np

        from scripts.video.conferir import passada_imagem, sincronia
        from scripts.video.conferir.base import FF

        self.np, self.passada_imagem, self.sincronia, self.FF = np, passada_imagem, sincronia, FF

    def quadro_sozinho(self, t):
        largura, altura = self.passada_imagem.LARGURA, self.passada_imagem.ALTURA
        cmd = self.FF + ["-ss", f"{max(t, 0.0):.3f}", "-i", self.video, "-an", "-frames:v", "1", "-vf", f"scale={largura}:{altura}:flags=area,format=gray", "-f", "rawvideo", "-"]
        dados = subprocess.run(cmd, stdout=subprocess.PIPE, check=False).stdout
        if len(dados) < largura * altura:
            return None
        return self.np.frombuffer(dados, self.np.uint8)[:largura * altura].reshape(altura, largura)

    def iguais(self, a, b):
        if a is None or b is None:
            return a is None and b is None
        return bool((a == b).all())

    def test_mutante_quadros_do_lado_entrega_o_mesmo_quadro_que_uma_busca_por_instante(self):
        grupos = [[0.0, 0.033, 0.1], [-0.2, 0.0], [0.5, 0.517, 0.55, 0.6, 0.7], [DURACAO - 0.2, DURACAO - 0.05, DURACAO - 0.01], [DURACAO - 0.02, DURACAO + 0.5], [1.4995, 1.5, 1.5005]]
        for ts in grupos:
            for t, quadro in zip(ts, self.passada_imagem.quadros_do_lado(self.video, ts)):
                self.assertTrue(self.iguais(quadro, self.quadro_sozinho(t)), t)

    def test_mutante_quadros_do_lado_com_instantes_fora_de_ordem_e_repetidos(self):
        ts = [1.0, 0.2, 1.0, 0.7]
        for t, quadro in zip(ts, self.passada_imagem.quadros_do_lado(self.video, ts)):
            self.assertTrue(self.iguais(quadro, self.quadro_sozinho(t)), t)

    def test_mutante_quadros_dos_pedidos_entrega_os_mesmos_quadros_que_uma_busca_por_pedido(self):
        fim = int(DURACAO * 30)
        casos = [
            [((10 - 0.5) / 30, 1), ((20 - 0.5) / 30, 1), ((30 - 0.5) / 30, 1)],
            [((0 - 4.5) / 30, 9), ((10 - 4.5) / 30, 9)],
            [((fim - 3 - 4.5) / 30, 9), ((fim - 20 - 4.5) / 30, 9)],
            [((20 - 4.5) / 30, 9), ((25 - 4.5) / 30, 9), ((31 - 4.5) / 30, 9)],
        ]
        for pedidos in casos:
            for (t, n), (ids, quadros) in zip(pedidos, self.sincronia.quadros_dos_pedidos(self.video, pedidos)):
                esperado_ids, esperado = self.sincronia.quadros(self.video, t, n)
                self.assertEqual(ids, esperado_ids, (t, n))
                self.assertEqual(quadros.shape, esperado.shape, (t, n))
                self.assertTrue((quadros == esperado).all(), (t, n))


if __name__ == "__main__":
    unittest.main()
