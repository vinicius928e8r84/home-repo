import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class MusicaEmBlocos(unittest.TestCase):
    def test_mutante_musica_lida_em_blocos_e_igual_a_inteira(self):
        import numpy as np
        from scripts.video.juntar import som
        from scripts.video.montar.audio import gravar_wav, ler_wav, repetir

        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "m.wav"
            ruido = np.random.default_rng(3).uniform(-0.5, 0.5, (3 * som.SR, 2))
            ruido[-som.SR // 2:] = 0
            gravar_wav(arquivo, ruido, som.SR)
            base = ler_wav(arquivo)[:-som.SR // 2]
            for total, adianta in ((2 * som.SR, 0), (9 * som.SR + 7, 0), (5 * som.SR, 3 * som.SR)):
                with self.subTest(total=total, adianta=adianta), som.Musica(arquivo, total + adianta) as musica:
                    pedacos = [musica.pega(adianta + i, min(50001, total - i)) for i in range(0, total, 50001)]
                    esperado = repetir(base, total + adianta, som.SR, som.FUSAO_S)[adianta:]
                    self.assertLess(float(np.abs(np.concatenate(pedacos) - esperado).max()), 1e-6)

    def test_mutante_silencio_no_meio_da_musica_nao_e_o_fim_dela(self):
        import numpy as np
        from scripts.video.juntar import som
        from scripts.video.montar.audio import gravar_wav, ler_wav

        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "m.wav"
            ruido = np.random.default_rng(3).uniform(-0.5, 0.5, (3 * som.SR, 2))
            ruido[som.SR:2 * som.SR] = 0
            gravar_wav(arquivo, ruido, som.SR)
            precisa = som.SR * 3 // 2
            with som.Musica(arquivo, precisa) as musica:
                np.testing.assert_array_equal(musica.pega(0, precisa), ler_wav(arquivo)[:precisa])

    def test_musica_muda_e_recusada(self):
        import numpy as np
        from scripts.video.juntar import som
        from scripts.video.montar.audio import gravar_wav

        with tempfile.TemporaryDirectory() as pasta:
            gravar_wav(Path(pasta) / "m.wav", np.zeros((som.SR, 2)), som.SR)
            with self.assertRaisesRegex(ValueError, "vazia"):
                som.Musica(Path(pasta) / "m.wav", som.SR)


@exige_numpy
class MedidorDeVolume(unittest.TestCase):
    def medir(self, **rodou):
        from scripts.video.montar import audio

        with mock.patch.object(audio, "rodar", **rodou):
            return audio.lufs("som.wav")

    def test_mutante_so_vale_o_resumo_final_de_um_ffmpeg_que_deu_certo(self):
        parcial = "[Parsed_ebur128] t: 0.1  I: -28.0 LUFS\n"
        resumo = parcial + "Summary:\n\n  Integrated loudness:\n    I:  -14.2 LUFS\n"
        self.assertEqual(self.medir(return_value=subprocess.CompletedProcess([], 0, "", resumo)), -14.2)
        for caso, codigo, dito in (("morto depois do resumo", -9, resumo), ("sem resumo", 0, parcial)):
            with self.subTest(caso), self.assertRaisesRegex(ErroDeMontagem, "morreu antes do fim"):
                self.medir(return_value=subprocess.CompletedProcess([], codigo, "", dito))

    def test_mutante_medidor_que_nao_acaba_e_parado(self):
        from scripts.video.montar import audio

        def dormir(_, **opcoes):
            return subprocess.run(["sleep", "5"], **opcoes)

        with mock.patch.object(audio, "LIMITE_DO_VOLUME_S", 0.2), self.assertRaisesRegex(ErroDeMontagem, "foi parado"):
            self.medir(side_effect=dormir)
