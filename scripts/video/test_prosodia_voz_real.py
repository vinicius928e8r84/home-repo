import json
import os
import tempfile
import unittest

from scripts.video import acustica, audio, prosodia
from scripts.video.test_prosodia_voz import achatar, parselmouth

PASTA = os.path.expanduser("~/video-dados/resgate-1512/pv-video/treino/audio")
DADOS = os.path.join(os.path.dirname(__file__), "dados_de_teste", "voz_modelo_andrew.json")
FORTES_QUE_SAEM_NA_VOZ_MODELO = 4


def frases_do_gabarito():
    with open(DADOS, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def forte_da_frase(item, wav):
    palavras = [{"palavra": p, "inicio": i, "fim": f} for p, i, f in item["palavras"]]
    acustica.anexar(palavras, wav)
    mapa = {"frase": item["frase"], "forte": [item["forte"]], "blocos": [item["frase"]], "entonacao": "desce"}
    frase = prosodia.avaliar(palavras, [mapa])[0]
    return frase["forte"]["ok"]


@unittest.skipIf(parselmouth is None, "falta a parselmouth")
@unittest.skipUnless(os.path.isdir(PASTA), "faltam as vozes modelo do treino (TTS Andrew) nesta máquina")
class VozModeloReal(unittest.TestCase):
    def medir_todas(self):
        modelo = achatada = 0
        with tempfile.TemporaryDirectory() as tmp:
            for item in frases_do_gabarito():
                wav = audio.extrair(os.path.join(PASTA, item["arquivo"]), os.path.join(tmp, "v.wav"), 0, (0, None))
                plano = os.path.join(tmp, "plano.wav")
                achatar(wav, plano)
                modelo += forte_da_frase(item, wav)
                achatada += forte_da_frase(item, plano)
        return modelo, achatada

    def test_a_forte_sai_em_parte_das_frases_da_voz_modelo_e_em_nenhuma_com_a_altura_achatada(self):
        modelo, achatada = self.medir_todas()
        self.assertGreaterEqual(modelo, FORTES_QUE_SAEM_NA_VOZ_MODELO)
        self.assertEqual(achatada, 0)


if __name__ == "__main__":
    unittest.main()
