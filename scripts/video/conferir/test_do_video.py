import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.conferir import cache, recorte, som
from scripts.video.conferir.base import Relatorio


class ResultadoDoVideoInteiro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "v.mp4"
        self.video.write_bytes(b"video")
        self.c = SimpleNamespace(video=self.video, op=SimpleNamespace(cache=self.tmp.name + "/cache"), rel=Relatorio(), parte=object())
        self.feitas = []

    def tearDown(self):
        self.tmp.cleanup()

    def medir(self, extra=1):
        def fazer():
            self.feitas.append(1)
            return {"x": [1, 2]}
        return cache.do_video(self.c, ("medida", lambda: extra, (cache.__file__,)), fazer)

    def test_a_segunda_vez_usa_o_guardado(self):
        self.assertEqual(self.medir(), self.medir())
        self.assertEqual(len(self.feitas), 1)

    def test_entrada_diferente_mede_de_novo(self):
        self.medir(1)
        self.medir(2)
        self.assertEqual(len(self.feitas), 2)

    def test_video_diferente_mede_de_novo(self):
        self.medir()
        self.video.write_bytes(b"outro video")
        self.medir()
        self.assertEqual(len(self.feitas), 2)

    def test_sem_pasta_de_cache_mede_sempre(self):
        self.c.op.cache = ""
        self.medir()
        self.medir()
        self.assertEqual(len(self.feitas), 2)

    def test_o_salto_de_volume_nao_remede_o_som_com_o_video_igual(self):
        trechos = [{"num": 1, "t0": 0.0, "t1": 3.0}, {"num": 2, "t0": 3.0, "t1": 6.0}]
        with mock.patch.object(som, "trechos_no_video", return_value=trechos), mock.patch.object(som, "nivel_por_trecho", return_value=[(1, -20.0, 3.0), (2, -20.5, 3.0)]) as medir:
            som.conferir_salto(self.c)
            som.conferir_salto(self.c)
        self.assertEqual(medir.call_count, 1)
        self.assertEqual([i["estado"] for i in self.c.rel.itens], ["ok", "ok"])

    def test_o_recorte_nao_decodifica_de_novo_com_o_video_igual(self):
        c = self.c
        c.parte = SimpleNamespace(telas={})
        c.sonda = lambda: {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}
        with mock.patch.object(recorte, "intervalos_do_dono", return_value=[(0, 9)]), mock.patch.object(recorte, "achar", return_value=([], 7)) as achar, mock.patch.object(recorte.cinza, "quadros_do", return_value=iter(())):
            recorte.conferir_recorte(c)
            recorte.conferir_recorte(c)
        self.assertEqual(achar.call_count, 1)


if __name__ == "__main__":
    unittest.main()
