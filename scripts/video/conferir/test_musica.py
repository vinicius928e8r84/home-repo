import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import musica
    from scripts.video.conferir.base import Relatorio


def _faixa(seg, muda_de=None, sr=1000):
    import numpy as np
    x = 0.1 * np.sin(np.arange(int(seg * sr)) * 0.3)
    if muda_de is not None:
        x[int(muda_de * sr):] = 0
    return x, sr


@exige_numpy
class MusicaAteOFim(unittest.TestCase):
    def test_faixa_inteira_passa(self):
        self.assertEqual(musica.achados(*_faixa(60), 60.0, 2.5), [])

    def test_faixa_preenchida_com_zeros_reprova_e_diz_onde(self):
        a = musica.achados(*_faixa(60, muda_de=30), 60.0, 2.5)
        self.assertEqual(len(a), 1)
        self.assertIn("0:30", a[0])

    def test_faixa_curta_reprova(self):
        a = musica.achados(*_faixa(30), 60.0, 2.5)
        self.assertIn("30.0 s antes do vídeo", a[0])

    def test_a_saida_do_fim_nao_conta(self):
        self.assertEqual(musica.achados(*_faixa(60, muda_de=58), 60.0, 2.5), [])

    def test_le_o_wav_da_montagem(self):
        import numpy as np
        from scripts.video.montar.audio import gravar_wav
        with tempfile.TemporaryDirectory() as d:
            x, sr = _faixa(10, muda_de=6, sr=8000)
            gravar_wav(Path(d) / "musica.wav", np.stack([x, x], 1), sr)
            c = SimpleNamespace(parte=SimpleNamespace(trab=Path(d), pd=SimpleNamespace(som=SimpleNamespace(musica=SimpleNamespace(sai=1.0)))), rel=Relatorio(), duracao=lambda: 10.0)
            musica.conferir_musica(c)
        self.assertEqual(c.rel.itens[0]["estado"], "falha")
        self.assertIn("0:06", c.rel.itens[0]["detalhes"][0])

    def test_sem_lista_nao_mede(self):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        musica.conferir_musica(c)
        self.assertNotEqual(c.rel.itens[0]["estado"], "ok")

    def test_o_conferir_chama_a_trava(self):
        import inspect
        from scripts.video.conferir import principal
        self.assertIn("musica.conferir_musica(c)", inspect.getsource(principal.etapa_do_corte))


if __name__ == "__main__":
    unittest.main()
