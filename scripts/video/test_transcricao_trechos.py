import os
import tempfile
import unittest
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy

try:
    import numpy as np
    from scripts.video import transcricao_trechos as TT
except ImportError:
    np = TT = None

TAXA = 16000


def fala(segundos, valor=0.2):
    return np.full(int(segundos * TAXA), valor, dtype=np.float32)


def mudo(segundos):
    return np.zeros(int(segundos * TAXA), dtype=np.float32)


def audio_de_tres(valores=(0.2, 0.2, 0.2)):
    a, b, c = valores
    return np.concatenate([fala(9, a), mudo(0.6), fala(9, b), mudo(0.6), fala(5, c)])


@exige_numpy
class Cortes(unittest.TestCase):
    def test_corta_no_meio_de_cada_silencio_longo(self):
        achados = TT.cortes(audio_de_tres())
        self.assertEqual([round(c / TAXA, 2) for c in achados], [9.3, 18.9])

    def test_silencio_curto_demais_nao_corta(self):
        a = np.concatenate([fala(9), mudo(0.2), fala(9)])
        self.assertEqual(TT.cortes(a), [])

    def test_trecho_curto_demais_nao_corta(self):
        a = np.concatenate([fala(3), mudo(0.6), fala(6), mudo(0.6), fala(3)])
        self.assertEqual([round(c / TAXA, 1) for c in TT.cortes(a)], [9.9])

    def test_conta_o_minimo_a_partir_do_ultimo_corte(self):
        a = np.concatenate([fala(5), mudo(0.6), fala(5), mudo(0.6), fala(5), mudo(0.6), fala(5)])
        self.assertEqual([round(c / TAXA, 1) for c in TT.cortes(a)], [10.9])

    def test_audio_menor_que_um_quadro_nao_corta(self):
        self.assertEqual(TT.cortes(np.zeros(10, dtype=np.float32)), [])

    def test_silencio_no_fim_nao_quebra(self):
        self.assertEqual(TT.cortes(np.concatenate([fala(9), mudo(1)])), [])


@exige_numpy
class EmTrechos(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.pasta = os.path.join(self.dir.name, "c")
        self.chamadas = []

    def falso(self, motor, caminho, deslocamento=0.0):
        a = TT.transcricao.ler_wav(caminho)
        self.chamadas.append(len(a))
        return [{"inicio": 0.5, "fim": 1.0, "palavra": f"v{a.max():.2f}", "certeza": 0.9}]

    def rodar(self, audio):
        wav = os.path.join(self.dir.name, "a.wav")
        TT.gravar_wav(wav, audio)
        self.chamadas.clear()
        with mock.patch.object(TT.transcricao, "transcrever", self.falso):
            return TT.transcrever_em_trechos(None, wav, self.pasta, self.dir.name)

    def test_soma_o_inicio_do_trecho_em_cada_palavra(self):
        palavras, refeitos = self.rodar(audio_de_tres())
        self.assertEqual(refeitos, 3)
        self.assertEqual([(p["inicio"], p["fim"]) for p in palavras], [(0.5, 1.0), (9.8, 10.3), (19.4, 19.9)])

    def test_segunda_vez_nao_transcreve_nada_e_devolve_o_mesmo(self):
        antes, _ = self.rodar(audio_de_tres())
        depois, refeitos = self.rodar(audio_de_tres())
        self.assertEqual((refeitos, self.chamadas, depois), (0, [], antes))

    def test_mudar_um_trecho_transcreve_so_ele(self):
        antes, _ = self.rodar(audio_de_tres())
        depois, refeitos = self.rodar(audio_de_tres((0.2, 0.3, 0.2)))
        self.assertEqual(refeitos, 1)
        self.assertEqual(len(self.chamadas), 1)
        self.assertEqual([p["palavra"] for p in depois], [antes[0]["palavra"], "v0.30", antes[2]["palavra"]])

    def test_configuracao_diferente_invalida_o_cache(self):
        self.rodar(audio_de_tres())
        with mock.patch.object(TT.transcricao, "MODELO", "outro"):
            _, refeitos = self.rodar(audio_de_tres())
        self.assertEqual(refeitos, 3)

    def test_sem_pasta_transcreve_sempre(self):
        self.pasta = ""
        self.rodar(audio_de_tres())
        _, refeitos = self.rodar(audio_de_tres())
        self.assertEqual(refeitos, 3)


if __name__ == "__main__":
    unittest.main()
