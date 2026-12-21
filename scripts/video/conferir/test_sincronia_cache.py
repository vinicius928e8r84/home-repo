import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import sincronia


TAXA = 48000
Q = {"k": 0, "t": 10.0, "f0": 300, "n": 180, "v0": 5.0, "v1": 11.0, "zoom": 1.0, "fonte": "a"}


@exige_numpy
class LadoDaFonte(unittest.TestCase):
    def setUp(self):
        import wave

        import numpy as np

        self.np = np
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        raiz = Path(self.pasta.name)
        rng = np.random.default_rng(1)
        env = np.repeat(rng.uniform(0, 1, 40 * 20) ** 3, TAXA // 20)
        self.mic = (rng.standard_normal(40 * TAXA) * env * 0.3).astype(np.float32)
        with wave.open(str(raiz / "mic.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(TAXA)
            w.writeframes((self.mic * 32767).astype("<i2").tobytes())
        (raiz / "fonte.mp4").write_bytes(b"x")
        self.fonte = SimpleNamespace(mic=raiz / "mic.wav", video=raiz / "fonte.mp4")
        self.cache = str(raiz / "cache")

    def final(self, extra_ms):
        n = int(round((5.0 + extra_ms / 1000) * TAXA))
        return self.np.concatenate([self.mic[n:], self.np.zeros(n, self.np.float32)])

    def c(self, voz, pasta=True):
        return SimpleNamespace(op=SimpleNamespace(cache=self.cache if pasta else ""), parte=SimpleNamespace(fontes={"a": self.fonte}), voz=lambda: voz, video=Path(self.pasta.name) / "final.mp4")

    def som(self, extra_ms, pasta=True):
        with mock.patch.object(sincronia, "velocidade_em", lambda *_: 1.0):
            return sincronia.medir_som(self.c(self.final(extra_ms), pasta), Q, self.fonte)

    def test_final_com_o_som_deslocado_na_2a_rodada_reprova_como_sem_cache(self):
        alinhado = self.som(0)
        deslocado = self.som(200)
        self.assertAlmostEqual(alinhado[0], 0, delta=2)
        self.assertAlmostEqual(deslocado[0], -200, delta=3)
        self.assertEqual(deslocado, self.som(200, pasta=False))

    def test_o_mic_da_fonte_so_e_lido_uma_vez_e_muda_com_o_arquivo(self):
        with mock.patch.object(sincronia, "ler_trecho", wraps=sincronia.ler_trecho) as ler:
            self.som(0)
            self.som(200)
            self.assertEqual(ler.call_count, 1)
            self.fonte.mic.write_bytes(self.fonte.mic.read_bytes()[:-2])
            self.som(0)
            self.assertEqual(ler.call_count, 2)

    def pecas(self, extra_ms=0, quadros=0, pasta=True):
        np = self.np

        def busca(video, pedidos):
            saida = []
            for t, n in pedidos:
                ini = int(np.ceil(t * 30 - 1e-6))
                ids = list(range(ini, ini + n))
                desloc = 0 if video == self.fonte.video else 150 + quadros
                saida.append((ids, np.array([np.full((2, 2), (i + desloc - 340) * 2.0, np.float32) for i in ids])))
            return saida
        c = self.c(self.final(extra_ms), pasta)
        with mock.patch.object(sincronia, "escolher", lambda _: [Q]), mock.patch.object(sincronia, "velocidade_em", lambda *_: 1.0), mock.patch.object(sincronia, "quadros_dos_pedidos", busca):
            return sincronia.medir_pecas(c)

    def test_medir_pecas_com_cache_final_com_som_deslocado_reprova(self):
        self.assertAlmostEqual(self.pecas()[0]["som"], 0, delta=2)
        depois = self.pecas(extra_ms=200)
        self.assertAlmostEqual(depois[0]["som"], -200, delta=3)
        self.assertEqual(depois, self.pecas(extra_ms=200, pasta=False))

    def test_medir_pecas_com_cache_final_com_quadros_deslocados_muda_a_imagem(self):
        self.assertAlmostEqual(self.pecas()[0]["imagem"], 0, delta=0.01)
        depois = self.pecas(quadros=3)
        self.assertAlmostEqual(depois[0]["imagem"], -100, delta=0.01)
        self.assertEqual(depois, self.pecas(quadros=3, pasta=False))

    def test_outra_peca_le_o_mic_de_novo(self):
        with mock.patch.object(sincronia, "ler_trecho", wraps=sincronia.ler_trecho) as ler, mock.patch.object(sincronia, "velocidade_em", lambda *_: 1.0):
            sincronia.medir_som(self.c(self.final(0)), Q, self.fonte)
            sincronia.medir_som(self.c(self.final(0)), {**Q, "f0": 330, "v0": 6.0}, self.fonte)
            self.assertEqual(ler.call_count, 2)

    def quadros(self, alvos):
        np = self.np
        with mock.patch.object(sincronia, "quadros_dos_pedidos", side_effect=lambda v, ps: [(list(range(100, 109)), np.full((9, 2, 2), 7.0, np.float32)) for _ in ps]) as busca:
            return sincronia.quadros_da_fonte(self.c(None), self.fonte, alvos), busca

    def test_quadros_da_fonte_vem_do_cache_iguais_e_so_busca_os_que_faltam(self):
        primeira, busca = self.quadros([300, 500])
        self.assertEqual(busca.call_count, 1)
        segunda, busca = self.quadros([300, 500, 700])
        self.assertEqual(busca.call_args[0][1], [((700 - 4.5) / 30, 9)])
        for a, b in zip(primeira, segunda):
            self.assertEqual(a[0], b[0])
            self.assertTrue(self.np.array_equal(a[1], b[1]))
        self.assertEqual(segunda[0][1].dtype, self.np.float32)

    def test_quadros_da_fonte_refazem_quando_o_video_da_fonte_muda(self):
        self.quadros([300])
        self.fonte.video.write_bytes(b"outro video")
        _, busca = self.quadros([300])
        self.assertEqual(busca.call_count, 1)

    def test_so_o_video_da_fonte_e_buscado_pelo_cache(self):
        _, busca = self.quadros([300])
        self.assertEqual([c[0][0] for c in busca.call_args_list], [self.fonte.video])


@exige_numpy
class PlanoEmCache(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.identidade = ["parte-1"]
        self.vezes = 0
        self.plano = [{"k": i, "t": float(i), "f0": 30 * i, "n": 90, "v0": float(i), "v1": i + 3.0, "zoom": 1.0, "fonte": "a", **({"tom": 9.0} if i < 2 else {})} for i in range(40)]

    def c(self, video="final.mp4", pasta=True):
        return SimpleNamespace(video=video, op=SimpleNamespace(cache=self.pasta.name if pasta else ""), parte=object())

    def escolher(self, c):
        def pecas(_):
            self.vezes += 1
            return self.plano
        with mock.patch.object(sincronia, "pecas_no_video", pecas), mock.patch.object(sincronia, "identidade_da_parte", lambda _: self.identidade):
            return sincronia.escolher(c)

    def test_a_escolha_com_cache_e_a_mesma_do_caminho_sem_cache(self):
        direto = self.escolher(self.c(pasta=False))
        self.assertGreater(len(direto), 4)
        for _ in range(2):
            self.assertEqual(self.escolher(self.c()), direto)

    def test_segunda_rodada_nao_refaz_o_plano_nem_com_outro_mp4(self):
        self.escolher(self.c("v1.mp4"))
        self.escolher(self.c("v2-outra-legenda.mp4"))
        self.assertEqual(self.vezes, 1)

    def test_parte_mudada_refaz_o_plano(self):
        self.escolher(self.c())
        self.identidade = ["parte-1", "outro corte"]
        self.escolher(self.c())
        self.assertEqual(self.vezes, 2)


if __name__ == "__main__":
    unittest.main()
