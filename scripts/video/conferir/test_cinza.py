import io
import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import TEM_NUMPY, exige_numpy

if TEM_NUMPY:
    from scripts.video.conferir import cinza
    from scripts.video.conferir.base import ErroDeConferencia


class Processo:
    def __init__(self, dados):
        self.stdout = io.BytesIO(dados)
        self.matou = False
        self.esperou = False

    def kill(self):
        self.matou = True

    def wait(self):
        self.esperou = True


@exige_numpy
class QuadrosEmCinza(unittest.TestCase):
    def ler(self, dados, taxa=10):
        processo = Processo(dados)
        with mock.patch.object(cinza, "LARGURA", 4), mock.patch.object(cinza, "ALTURA", 2), mock.patch.object(cinza.subprocess, "Popen", return_value=processo) as popen:
            quadros = list(cinza.quadros_em_cinza("v.mp4", taxa))
        return quadros, processo, popen

    def test_cada_quadro_volta_com_o_numero_e_o_formato_da_imagem(self):
        quadros, _, _ = self.ler(bytes(range(8)) + bytes(range(8, 16)))
        self.assertEqual([k for k, _ in quadros], [0, 1])
        self.assertEqual(quadros[0][1].shape, (2, 4))
        self.assertEqual(quadros[1][1].tolist(), [[8, 9, 10, 11], [12, 13, 14, 15]])

    def test_quadro_incompleto_no_fim_nao_entra(self):
        quadros, _, _ = self.ler(bytes(8) + bytes(5))
        self.assertEqual(len(quadros), 1)

    def test_o_ffmpeg_le_na_taxa_pedida_em_cinza_de_8_bits_e_escala_para_o_quadro(self):
        _, _, popen = self.ler(bytes(8), taxa=7)
        cmd = popen.call_args.args[0]
        self.assertEqual(cmd[cmd.index("-vf") + 1], "fps=7,scale=4:2:flags=area")
        self.assertEqual(cmd[cmd.index("-pix_fmt") + 1], "gray")
        self.assertIn("v.mp4", cmd)

    def test_o_processo_e_encerrado_ao_fim_da_leitura(self):
        _, processo, _ = self.ler(bytes(8))
        self.assertTrue(processo.matou and processo.esperou)

    def test_sem_nenhum_quadro_diz_que_nao_conseguiu_ler(self):
        with self.assertRaises(ErroDeConferencia):
            self.ler(b"")

    def test_o_tamanho_vem_do_fluxo_de_video_da_sonda(self):
        sonda = {"streams": [{"codec_type": "audio"}, {"codec_type": "video", "width": 1280, "height": 720}]}
        self.assertEqual(cinza.tamanho_do_video(sonda), (1280, 720))
        self.assertEqual(cinza.tamanho_do_video({"streams": []}), (None, None))


if __name__ == "__main__":
    unittest.main()
