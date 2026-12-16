import os
import tempfile
import unittest

from scripts.video import acustica

try:
    import numpy
    import parselmouth
except ImportError:
    parselmouth = None

TAXA = 16000


def vogal(f0, amplitude, segundos):
    t = numpy.arange(int(TAXA * segundos)) / TAXA
    onda = sum(numpy.sin(2 * numpy.pi * f0 * h * t) / h for h in range(1, 8))
    return amplitude * onda / 2


@unittest.skipIf(parselmouth is None, "falta a parselmouth (pip install -r scripts/video/requirements.txt)")
class PitchEnergiaEDuracao(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        silencio = numpy.zeros(int(TAXA * 0.3))
        sinal = numpy.concatenate([silencio, vogal(120, 0.05, 0.6), silencio, vogal(200, 0.4, 0.9), silencio])
        self.wav = os.path.join(tmp.name, "voz.wav")
        parselmouth.Sound(sinal, TAXA).save(self.wav, "WAV")
        self.palavras = [
            {"inicio": 0.35, "fim": 0.85, "palavra": "baixa"},
            {"inicio": 1.25, "fim": 2.05, "palavra": "forte"},
        ]

    def test_cada_palavra_sai_com_tom_energia_e_duracao(self):
        baixa, forte = acustica.anexar(self.palavras, self.wav)
        self.assertAlmostEqual(baixa["tom_hz"], 120, delta=6)
        self.assertAlmostEqual(forte["tom_hz"], 200, delta=10)
        self.assertGreater(forte["energia_db"], baixa["energia_db"] + 10)
        self.assertEqual((baixa["duracao_s"], forte["duracao_s"]), (0.5, 0.8))

    def test_palavra_em_silencio_fica_sem_tom_e_nao_quebra(self):
        achada = acustica.anexar([{"inicio": 0.0, "fim": 0.2, "palavra": "x"}], self.wav)[0]
        self.assertIsNone(achada["tom_hz"])

    def test_deslocamento_leva_o_tempo_do_arquivo_para_o_tempo_do_trecho(self):
        deslocadas = [{**p, "inicio": p["inicio"] + 30, "fim": p["fim"] + 30} for p in self.palavras]
        baixa, forte = acustica.anexar(deslocadas, self.wav, deslocamento=30)
        self.assertAlmostEqual(baixa["tom_hz"], 120, delta=6)
        self.assertAlmostEqual(forte["tom_hz"], 200, delta=10)

    def test_sem_a_biblioteca_o_erro_diz_o_conserto(self):
        from unittest import mock
        with mock.patch.dict("sys.modules", {"parselmouth": None}):
            with self.assertRaises(acustica.ErroAcustico) as erro:
                acustica.carregar_som(self.wav)
        self.assertIn("requirements.txt", str(erro.exception))


if __name__ == "__main__":
    unittest.main()
