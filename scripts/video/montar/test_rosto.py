import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from scripts.video.montar import rosto


def saida_falsa(video, fps, i, n=rosto.LOTE):
    semente = (hash(str(video)) + int(fps) + i) % 251
    return (np.arange(n * rosto.ALTURA * rosto.LARGURA, dtype=np.int64) * 7 + semente).astype(np.uint8).tobytes()


class LoteEmDisco(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.video = Path(self.pasta.name) / "fonte.mp4"
        self.video.write_bytes(b"fonte")
        env = mock.patch.dict(os.environ, {"CONFERIR_CACHE": str(Path(self.pasta.name) / "cache")})
        env.start()
        self.addCleanup(env.stop)
        self.chamadas = []

        def rodar(cmd, **_):
            self.chamadas.append(cmd)
            i = round(float(cmd[cmd.index("-ss") + 1]) * 30)
            return SimpleNamespace(stdout=saida_falsa(self.video, 30, i))
        p = mock.patch.object(rosto, "rodar", rodar)
        p.start()
        self.addCleanup(p.stop)

    def antigo(self, fps=30, i=0):
        return {i + k: q.astype(np.int16) for k, q in enumerate(rosto._decodificar(self.video, fps, i))}

    def iguais(self, a, b):
        self.assertEqual(sorted(a), sorted(b))
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])
            self.assertEqual(a[k].dtype, b[k].dtype)

    def test_mesmo_resultado_que_decodificar_direto_e_so_uma_vez(self):
        esperado = self.antigo(30, 12)
        self.chamadas.clear()
        primeiro, segundo = rosto._lote(self.video, 30, 12), rosto._lote(self.video, 30, 12)
        self.iguais(primeiro, esperado)
        self.iguais(segundo, esperado)
        self.assertEqual(len(self.chamadas), 1)

    def test_fonte_alterada_decodifica_de_novo(self):
        rosto._lote(self.video, 30, 0)
        self.video.write_bytes(b"fonte mudou")
        os.utime(self.video, ns=(1, 2))
        rosto._lote(self.video, 30, 0)
        self.assertEqual(len(self.chamadas), 2)

    def test_outro_quadro_ou_taxa_nao_reusa(self):
        rosto._lote(self.video, 30, 0)
        rosto._lote(self.video, 30, 6)
        rosto._lote(self.video, 25, 0)
        self.assertEqual(len(self.chamadas), 3)

    def test_arquivo_estragado_decodifica_e_conserta(self):
        esperado = self.antigo(30, 0)
        rosto._lote(self.video, 30, 0)
        rosto._arquivo_do_lote(self.video, 30, 0).write_bytes(b"lixo")
        self.chamadas.clear()
        self.iguais(rosto._lote(self.video, 30, 0), esperado)
        self.iguais(rosto._lote(self.video, 30, 0), esperado)
        self.assertEqual(len(self.chamadas), 1)

    def test_arquivo_de_outro_formato_nao_vale(self):
        esperado = self.antigo(30, 0)
        rosto._lote(self.video, 30, 0)
        destino = rosto._arquivo_do_lote(self.video, 30, 0)
        for q in (np.zeros((2, rosto.ALTURA, rosto.LARGURA), np.int16), np.zeros((2, 3, 3), np.uint8)):
            np.savez(destino, q=q)
            self.chamadas.clear()
            self.iguais(rosto._lote(self.video, 30, 0), esperado)
            self.assertEqual(len(self.chamadas), 1)

    def test_lote_vazio_nao_grava_nem_quebra(self):
        with mock.patch.object(rosto, "rodar", lambda cmd, **_: SimpleNamespace(stdout=b"")):
            self.assertEqual(rosto._lote(self.video, 30, 99), {})
        self.assertFalse(rosto._arquivo_do_lote(self.video, 30, 99).exists())

    def test_salto_igual_com_cache_frio_e_quente(self):
        P = SimpleNamespace(pd=SimpleNamespace(ritmo=SimpleNamespace(rosto_parado=True), quadro=SimpleNamespace(fps=30)))
        f = SimpleNamespace(video=self.video)
        frio = rosto.salto_de(P, f)(0.0, 0.5)
        quente = rosto.salto_de(P, f)(0.0, 0.5)
        n = len(self.chamadas)
        self.assertEqual(frio, quente)
        self.assertEqual(n, 2)


if __name__ == "__main__":
    unittest.main()
