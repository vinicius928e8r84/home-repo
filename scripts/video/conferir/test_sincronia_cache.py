import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import sincronia


def peca(k, f0=100, n=90, v0=5.0, **mais):
    return {"k": k, "t": f0 / 30, "f0": f0, "n": n, "v0": v0, "fonte": "a", **mais}


@exige_numpy
class PorPeca(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        raiz = Path(self.pasta.name)
        (raiz / "mic.wav").write_bytes(b"mic")
        (raiz / "fonte.mp4").write_bytes(b"video")
        self.fonte = SimpleNamespace(mic=raiz / "mic.wav", video=raiz / "fonte.mp4")
        self.pecas = [peca(0), peca(1, f0=400, v0=20.0)]
        self.chamadas = []
        self.atraso = 0.0

    def c(self, pasta=True):
        sonda = {"streams": [{"codec_type": "audio", "start_time": str(self.atraso)}]}
        return SimpleNamespace(op=SimpleNamespace(cache=str(Path(self.pasta.name) / "c") if pasta else ""), sonda=lambda: sonda, parte=SimpleNamespace(fontes={"a": self.fonte}))

    def som(self, c, q, fonte):
        self.chamadas.append(("som", q["f0"]))
        return (q["f0"] / 100, 0.9 if q["f0"] != 999 else 0.1)

    def imagem(self, c, q, fonte):
        self.chamadas.append(("imagem", q["f0"]))
        return q["f0"] / 50

    def medir(self, c):
        with mock.patch.object(sincronia, "escolher", side_effect=lambda _: self.pecas), mock.patch.object(sincronia, "medir_som", self.som), mock.patch.object(sincronia, "medir_imagem", self.imagem):
            return sincronia.medir_pecas(c)

    def antigo(self, c):
        saida = []
        for q in self.pecas:
            som = self.som(c, q, self.fonte)
            if som is None or som[1] < sincronia.LIMITES["sincronia"]["correlacao_minima"]:
                continue
            saida.append({"t": q["v0"], "trecho": q["k"] + 1, "som": som[0], "corr": som[1], "imagem": self.imagem(c, q, self.fonte)})
        return saida

    def test_com_e_sem_cache_o_resultado_e_o_do_caminho_antigo(self):
        esperado = self.antigo(self.c())
        self.pecas.append(peca(2, f0=999))
        esperado = self.antigo(self.c())
        self.assertEqual(len(esperado), 2)
        for _ in range(2):
            self.assertEqual(self.medir(self.c()), esperado)
        self.assertEqual(self.medir(self.c(pasta=False)), esperado)

    def test_segunda_rodada_nao_mede_nada(self):
        self.medir(self.c())
        self.chamadas.clear()
        self.medir(self.c())
        self.assertEqual(self.chamadas, [])

    def test_peca_descartada_por_correlacao_baixa_tambem_fica_lembrada(self):
        self.pecas = [peca(0, f0=999)]
        self.medir(self.c())
        self.chamadas.clear()
        self.assertEqual(self.medir(self.c()), [])
        self.assertEqual(self.chamadas, [])

    def test_so_a_peca_com_chave_nova_e_medida(self):
        self.medir(self.c())
        self.chamadas.clear()
        self.pecas[1] = peca(1, f0=401, v0=20.0)
        self.medir(self.c())
        self.assertEqual(self.chamadas, [("som", 401), ("imagem", 401)])

    def test_cada_parte_da_chave_invalida_a_peca(self):
        mudancas = {
            "entrada": lambda: self.pecas.__setitem__(0, peca(0, f0=101)),
            "saida": lambda: self.pecas.__setitem__(0, peca(0, n=91)),
            "velocidade": lambda: self.pecas.__setitem__(0, peca(0, vel=1.2)),
            "posicao no video": lambda: self.pecas.__setitem__(0, peca(0, v0=6.0)),
            "deslocamento do mux": lambda: setattr(self, "atraso", 0.05),
            "mic da fonte": lambda: self.fonte.mic.write_bytes(b"outro mic maior"),
            "video da fonte": lambda: self.fonte.video.write_bytes(b"outro video maior"),
        }
        for nome, muda in mudancas.items():
            with self.subTest(nome):
                self.medir(self.c())
                self.chamadas.clear()
                muda()
                self.medir(self.c())
                self.assertTrue(self.chamadas, nome)

    def test_mudar_so_o_numero_do_trecho_reaproveita_a_medida_e_atualiza_o_rotulo(self):
        self.medir(self.c())
        self.chamadas.clear()
        self.pecas = [peca(7), peca(8, f0=400, v0=20.0)]
        medidas = self.medir(self.c())
        self.assertEqual(self.chamadas, [])
        self.assertEqual([m["trecho"] for m in medidas], [8, 9])

    def test_a_chave_nao_usa_os_bytes_do_mp4_final(self):
        c = self.c()
        c.video = Path(self.pasta.name) / "final.mp4"
        c.video.write_bytes(b"v1")
        self.medir(c)
        self.chamadas.clear()
        c.video.write_bytes(b"v2 outra legenda")
        self.medir(c)
        self.assertEqual(self.chamadas, [])

    def test_a_correlacao_minima_entra_na_chave(self):
        self.pecas = [peca(0, f0=999)]
        self.medir(self.c())
        self.chamadas.clear()
        lim = {**sincronia.LIMITES["sincronia"], "correlacao_minima": 0.05}
        with mock.patch.dict(sincronia.LIMITES, {"sincronia": lim}):
            self.assertEqual(len(self.medir(self.c())), 1)
        self.assertTrue(self.chamadas)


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
