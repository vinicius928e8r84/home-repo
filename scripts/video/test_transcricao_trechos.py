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


def audio_de_cinco(valores=(0.2,) * 5):
    partes = []
    for v in valores:
        partes += [fala(9, v), mudo(0.6)]
    return np.concatenate(partes[:-1])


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
        sons = np.flatnonzero(a != 0)
        quebras = np.flatnonzero(np.diff(sons) > 1) + 1
        ilhas = np.split(sons, quebras) if len(sons) else []
        return [{"inicio": round(i[0] / TAXA + 0.5, 3), "fim": round(i[0] / TAXA + 1.0, 3), "palavra": f"v{a[i].max():.2f}", "certeza": 0.9} for i in ilhas]

    def rodar(self, audio):
        wav = os.path.join(self.dir.name, "a.wav")
        TT.gravar_wav(wav, audio)
        self.chamadas.clear()
        with mock.patch.object(TT.transcricao, "transcrever", self.falso):
            return TT.transcrever_em_trechos(None, wav, self.pasta, self.dir.name)

    def test_soma_o_inicio_do_trecho_em_cada_palavra(self):
        palavras, refeitos = self.rodar(audio_de_tres())
        self.assertEqual(refeitos, 3)
        self.assertEqual([(p["inicio"], p["fim"]) for p in palavras], [(0.5, 1.0), (10.1, 10.6), (19.7, 20.2)])

    def test_segunda_vez_nao_transcreve_nada_e_devolve_o_mesmo(self):
        antes, _ = self.rodar(audio_de_tres())
        depois, refeitos = self.rodar(audio_de_tres())
        self.assertEqual((refeitos, self.chamadas, depois), (0, [], antes))

    def test_mudar_um_trecho_transcreve_so_ele(self):
        antes, _ = self.rodar(audio_de_cinco())
        depois, refeitos = self.rodar(audio_de_cinco((0.2, 0.2, 0.3, 0.2, 0.2)))
        self.assertEqual(refeitos, 1)
        self.assertEqual(len(self.chamadas), 1)
        self.assertEqual([p["palavra"] for p in depois], [a["palavra"] if i != 2 else "v0.30" for i, a in enumerate(antes)])

    def test_acertos_abaixo_do_limiar_transcrevem_o_arquivo_inteiro_uma_vez(self):
        self.rodar(audio_de_cinco())
        _, refeitos = self.rodar(audio_de_cinco((0.2, 0.2, 0.3, 0.4, 0.2)))
        self.assertEqual((refeitos, len(self.chamadas)), (2, 1))
        self.assertGreater(self.chamadas[0], 9 * TAXA * 4)

    def test_acertos_no_limiar_ficam_trecho_a_trecho(self):
        self.rodar(audio_de_cinco())
        _, refeitos = self.rodar(audio_de_cinco((0.2, 0.2, 0.2, 0.2, 0.3)))
        self.assertEqual((refeitos, len(self.chamadas)), (1, 1))
        self.assertLess(self.chamadas[0], 10 * TAXA)

    def test_frio_transcreve_o_audio_inteiro_numa_chamada_so(self):
        audio = audio_de_tres()
        wav = os.path.join(self.dir.name, "a.wav")
        TT.gravar_wav(wav, audio)
        inteira = [{"inicio": t, "fim": round(t + 0.4, 3), "palavra": str(t), "certeza": 1.0} for t in (0.5, 9.3, 12.0, 18.9)]
        with mock.patch.object(TT.transcricao, "transcrever", return_value=inteira) as chamada:
            palavras, refeitos = TT.transcrever_em_trechos(None, wav, self.pasta, self.dir.name)
        self.assertEqual((chamada.call_count, refeitos), (1, 3))
        self.assertEqual(palavras, inteira)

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
