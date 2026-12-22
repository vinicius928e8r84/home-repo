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
        self.pasta_cache = str(Path(self.pasta.name) / "cache")
        self.chamadas, self.codigo, self.saida = [], 0, lambda i: saida_falsa(self.video, 30, i)

        def rodar(cmd, **_):
            self.chamadas.append(cmd)
            i = round(float(cmd[cmd.index("-ss") + 1]) * 30)
            return SimpleNamespace(stdout=self.saida(i), returncode=self.codigo)
        p = mock.patch.object(rosto, "rodar", rodar)
        p.start()
        self.addCleanup(p.stop)

    def antigo(self, fps=30, i=0):
        return {i + k: q.astype(np.int16) for k, q in enumerate(rosto._decodificar(self.video, fps, i)[0])}

    def iguais(self, a, b):
        self.assertEqual(sorted(a), sorted(b))
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])
            self.assertEqual(a[k].dtype, b[k].dtype)

    def test_mesmo_resultado_que_decodificar_direto_e_so_uma_vez(self):
        esperado = self.antigo(30, 12)
        self.chamadas.clear()
        primeiro, segundo = rosto._lote(self.pasta_cache, self.video, 30, 12), rosto._lote(self.pasta_cache, self.video, 30, 12)
        self.iguais(primeiro, esperado)
        self.iguais(segundo, esperado)
        self.assertEqual(len(self.chamadas), 1)

    def test_fonte_alterada_decodifica_de_novo(self):
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        self.video.write_bytes(b"fonte mudou")
        os.utime(self.video, ns=(1, 2))
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        self.assertEqual(len(self.chamadas), 2)

    def test_outro_quadro_ou_taxa_nao_reusa(self):
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        rosto._lote(self.pasta_cache, self.video, 30, 6)
        rosto._lote(self.pasta_cache, self.video, 25, 0)
        self.assertEqual(len(self.chamadas), 3)

    def test_arquivo_estragado_decodifica_e_conserta(self):
        esperado = self.antigo(30, 0)
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0).write_bytes(b"lixo")
        self.chamadas.clear()
        self.iguais(rosto._lote(self.pasta_cache, self.video, 30, 0), esperado)
        self.iguais(rosto._lote(self.pasta_cache, self.video, 30, 0), esperado)
        self.assertEqual(len(self.chamadas), 1)

    def test_arquivo_de_outro_formato_nao_vale(self):
        esperado = self.antigo(30, 0)
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        destino = rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0)
        for q in (np.zeros((2, rosto.ALTURA, rosto.LARGURA), np.int16), np.zeros((2, 3, 3), np.uint8)):
            np.savez(destino, q=q)
            self.chamadas.clear()
            self.iguais(rosto._lote(self.pasta_cache, self.video, 30, 0), esperado)
            self.assertEqual(len(self.chamadas), 1)

    def test_lote_vazio_ou_curto_nao_grava_nem_quebra(self):
        for n in (0, 3):
            self.saida = lambda i, n=n: saida_falsa(self.video, 30, i, n)
            self.assertEqual(len(rosto._lote(self.pasta_cache, self.video, 30, 99)), n)
            self.assertFalse(rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 99).exists())

    def test_ffmpeg_com_erro_nao_grava(self):
        self.codigo = 1
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        self.assertFalse(rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0).exists())

    def test_argumentos_do_ffmpeg_entram_na_chave(self):
        antes = rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0)
        with mock.patch.object(rosto, "LARGURA", 64), mock.patch.object(rosto, "_argumentos", lambda fps, i: (["x"], ["-vf", "outro"])):
            self.assertNotEqual(rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0), antes)

    def test_versao_do_ffmpeg_entra_na_chave(self):
        with mock.patch.object(rosto.cache, "versao_do_ffmpeg", lambda: "ffmpeg 1"):
            um = rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0)
        with mock.patch.object(rosto.cache, "versao_do_ffmpeg", lambda: "ffmpeg 2"):
            self.assertNotEqual(rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0), um)

    def test_npz_truncado_recalcula(self):
        esperado = self.antigo(30, 0)
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        destino = rosto._arquivo_do_lote(self.pasta_cache, self.video, 30, 0)
        destino.write_bytes(destino.read_bytes()[:40])
        self.chamadas.clear()
        self.iguais(rosto._lote(self.pasta_cache, self.video, 30, 0), esperado)
        self.assertEqual(len(self.chamadas), 1)

    def test_gravacao_atomica_nao_deixa_resto(self):
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        self.assertEqual([p.suffix for p in Path(self.pasta_cache).iterdir()], [".npz"])

    def test_sem_pasta_nao_usa_nem_grava_cache(self):
        rosto._lote(self.pasta_cache, self.video, 30, 0)
        self.chamadas.clear()
        for pasta in ("", None):
            self.iguais(rosto._lote(pasta, self.video, 30, 0), self.antigo(30, 0))
        self.assertEqual(len(self.chamadas), 4)
        self.assertEqual(len(list(Path(self.pasta_cache).iterdir())), 1)

    def test_sem_cache_do_conferir_chega_ao_rosto(self):
        P = SimpleNamespace(pd=SimpleNamespace(ritmo=SimpleNamespace(rosto_parado=True), quadro=SimpleNamespace(fps=30)))
        f = SimpleNamespace(video=self.video)
        P.pasta_do_cache = ""
        rosto.salto_de(P, f)(0.0, 0.5)
        self.assertFalse(Path(self.pasta_cache).exists())
        P.pasta_do_cache = self.pasta_cache
        rosto.salto_de(P, f)(0.0, 0.5)
        self.assertTrue(Path(self.pasta_cache).exists())

    def test_salto_igual_com_cache_frio_e_quente(self):
        P = SimpleNamespace(pd=SimpleNamespace(ritmo=SimpleNamespace(rosto_parado=True), quadro=SimpleNamespace(fps=30)), pasta_do_cache=self.pasta_cache)
        f = SimpleNamespace(video=self.video)
        frio = rosto.salto_de(P, f)(0.0, 0.5)
        quente = rosto.salto_de(P, f)(0.0, 0.5)
        self.assertEqual(frio, quente)
        self.assertEqual(len(self.chamadas), 2)


class PastaDoConferir(unittest.TestCase):
    def test_contexto_passa_a_pasta_do_cache_para_a_parte(self):
        from scripts.video.conferir.contexto import Conferencia
        parte = SimpleNamespace()
        for pasta in ("", "/x/cache"):
            with mock.patch.object(Conferencia, "_parte", staticmethod(lambda op: parte)):
                Conferencia("v.mp4", SimpleNamespace(parte="p", cache=pasta, experimentais=False, fase="", so=()))
            self.assertEqual(parte.pasta_do_cache, pasta)


if __name__ == "__main__":
    unittest.main()
