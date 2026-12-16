import subprocess
import unittest
from unittest import mock

from scripts.video import audio


class ComandoDeExtracao(unittest.TestCase):
    def test_roda_com_nice_19_e_no_maximo_2_threads(self):
        comando = audio.comando_de_extracao("a.mp4", "voz.wav", 1, (0, None))
        self.assertEqual(comando[:4], ["nice", "-n", "19", "ffmpeg"])
        self.assertEqual(comando[comando.index("-threads") + 1], "2")

    def test_pega_a_faixa_pedida_em_mono_16k(self):
        comando = audio.comando_de_extracao("a.mp4", "voz.wav", 1, (0, None))
        self.assertEqual(comando[comando.index("-map") + 1], "0:a:1")
        self.assertEqual(comando[comando.index("-ac") + 1], "1")
        self.assertEqual(comando[comando.index("-ar") + 1], "16000")

    def test_trecho_vira_ss_e_to_antes_da_entrada(self):
        comando = audio.comando_de_extracao("a.mp4", "voz.wav", 1, (4.5, 51.8))
        self.assertEqual(comando[comando.index("-ss") + 1], "4.5")
        self.assertEqual(comando[comando.index("-to") + 1], "51.8")
        self.assertLess(comando.index("-ss"), comando.index("-i"))

    def test_sem_trecho_nao_poe_ss_nem_to(self):
        comando = audio.comando_de_extracao("a.mp4", "voz.wav", 1, (0, None))
        self.assertNotIn("-ss", comando)
        self.assertNotIn("-to", comando)

    def test_falha_do_ffmpeg_diz_o_arquivo_e_o_motivo(self):
        falha = subprocess.CompletedProcess([], 1, stdout="", stderr="aviso\nStream map '0:a:1' matches no streams.")
        with mock.patch.object(subprocess, "run", return_value=falha):
            with self.assertRaises(audio.ErroDeAudio) as erro:
                audio.extrair("a.mp4", "/tmp/nao-sai.wav", 1)
        self.assertIn("a.mp4", str(erro.exception))
        self.assertIn("matches no streams", str(erro.exception))


if __name__ == "__main__":
    unittest.main()
