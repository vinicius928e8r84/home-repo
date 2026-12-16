import os
import statistics
import tempfile
import unittest

from scripts.video import acustica, prosodia

try:
    import numpy
    import parselmouth
    from parselmouth.praat import call
except ImportError:
    parselmouth = None

TAXA = 16000
FRASE = "this is a real test today"
MAPA = {
    "frase": "This is a real test, today.", "forte": ["real"], "blocos": ["This is a real test,", "today."],
    "entonacao": "desce", "intencao": "segura",
}
FORTE = {"f0": 180, "amplitude": 0.4, "segundos": 0.5}
COMUM = {"f0": 120, "amplitude": 0.1, "segundos": 0.25}


def vogal(f0, amplitude, segundos):
    t = numpy.arange(int(TAXA * segundos)) / TAXA
    return amplitude * sum(numpy.sin(2 * numpy.pi * f0 * h * t) / h for h in range(1, 8)) / 2


def voz_modelo(caminho):
    pausa = numpy.zeros(int(TAXA * 0.08))
    pedacos, palavras, agora = [numpy.zeros(int(TAXA * 0.2))], [], 0.2
    for texto in FRASE.split():
        modelo = FORTE if texto == "real" else COMUM
        pedacos += [vogal(**modelo), pausa]
        palavras.append({"palavra": texto, "inicio": agora, "fim": agora + modelo["segundos"]})
        agora += modelo["segundos"] + 0.08
    parselmouth.Sound(numpy.concatenate(pedacos), TAXA).save(caminho, "WAV")
    return palavras


def achatar(entrada, saida):
    som = parselmouth.Sound(entrada)
    manipulacao = call(som, "To Manipulation", 0.01, acustica.TOM_MINIMO_HZ, acustica.TOM_MAXIMO_HZ)
    tom = som.to_pitch(time_step=0.01, pitch_floor=acustica.TOM_MINIMO_HZ, pitch_ceiling=acustica.TOM_MAXIMO_HZ)
    alvo = statistics.median([v for v in tom.selected_array["frequency"] if v > 0])
    plano = call("Create PitchTier", "plano", som.xmin, som.xmax)
    call(plano, "Add point", som.xmin, alvo)
    call(plano, "Add point", som.xmax, alvo)
    call([plano, manipulacao], "Replace pitch tier")
    call(manipulacao, "Get resynthesis (overlap-add)").save(saida, "WAV")


@unittest.skipIf(parselmouth is None, "falta a parselmouth (pip install -r scripts/video/requirements.txt)")
class AlturaAchatadaPorCodigo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.modelo = os.path.join(tmp.name, "modelo.wav")
        self.achatada = os.path.join(tmp.name, "achatada.wav")
        self.palavras = voz_modelo(self.modelo)
        achatar(self.modelo, self.achatada)

    def medir(self, caminho):
        palavras = acustica.anexar([dict(p) for p in self.palavras], caminho)
        return prosodia.avaliar(palavras, [MAPA])[0]

    def test_na_voz_modelo_a_palavra_forte_sai_marcada(self):
        frase = self.medir(self.modelo)
        self.assertEqual(frase["forte"], {"ok": 1, "de": 1})
        self.assertGreater(frase["tom_faixa_st"], 6)

    def test_com_a_altura_achatada_ela_nao_sai(self):
        frase = self.medir(self.achatada)
        self.assertEqual(frase["forte"], {"ok": 0, "de": 1})
        self.assertLess(frase["tom_faixa_st"], 1)

    def test_o_achatamento_muda_so_a_altura(self):
        modelo, achatada = self.medir(self.modelo), self.medir(self.achatada)
        self.assertEqual((modelo["inicio"], modelo["fim"]), (achatada["inicio"], achatada["fim"]))
        self.assertEqual(modelo["ppm"], achatada["ppm"])

    def test_a_frase_perde_a_cor_junto(self):
        self.assertNotEqual(self.medir(self.modelo)["cor"], "vermelha")
        self.assertEqual(self.medir(self.achatada)["cor"], "vermelha")


if __name__ == "__main__":
    unittest.main()
