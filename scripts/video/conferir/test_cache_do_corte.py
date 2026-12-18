import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class CacheDoCorte(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.video = os.path.join(self.pasta.name, "v.mp4")
        with open(self.video, "wb") as f:
            f.write(b"abc")
        self.cache = os.path.join(self.pasta.name, "c")

    def test_rostos_das_emendas_sao_medidos_uma_vez(self):
        from scripts.video.conferir import passada_parte

        c = SimpleNamespace(video=self.video, op=SimpleNamespace(cache=self.cache))
        emendas = [{"t": 1.0, "achados": []}, {"t": 2.0, "achados": []}]
        with mock.patch.object(passada_parte, "rostos_das_emendas", return_value=[None, ["o rosto muda"]]) as medir:
            for _ in range(2):
                achados = passada_parte.juntar_imagem(c, {"classes": ["camera"]}, [dict(e) for e in emendas])
        self.assertEqual(medir.call_count, 1)
        self.assertEqual([e["rosto"] for e in achados], [None, ["o rosto muda"]])
        self.assertEqual(achados[1]["achados"], ["o rosto muda"])

    def test_classes_diferentes_medem_de_novo(self):
        from scripts.video.conferir import passada_parte

        c = SimpleNamespace(video=self.video, op=SimpleNamespace(cache=self.cache))
        with mock.patch.object(passada_parte, "rostos_das_emendas", return_value=[None]) as medir:
            passada_parte.juntar_imagem(c, {"classes": ["camera"]}, [{"t": 1.0, "achados": []}])
            passada_parte.juntar_imagem(c, {"classes": ["mapa"]}, [{"t": 1.0, "achados": []}])
        self.assertEqual(medir.call_count, 2)

    def test_o_nivel_do_som_vem_do_cache_igual(self):
        import numpy as np

        from scripts.video.conferir import contexto

        sonda = {"streams": [{"codec_type": "audio", "start_time": "0.0"}]}
        feito = np.array([-30.5, -12.25, -60.0])
        def novo():
            c = contexto.Conferencia(self.video, SimpleNamespace(parte=None, cache=self.cache, so=()))
            c.cache["sonda"] = sonda
            return c
        with mock.patch.object(contexto.cache, "identidade_do_audio", return_value=["audio", "x"]), mock.patch.object(contexto, "nivel_db", return_value=feito) as medir:
            primeiro = novo()
            primeiro.cache["voz"] = None
            a = primeiro.db()
            b = novo().db()
        self.assertEqual(medir.call_count, 1)
        self.assertEqual(a.tolist(), b.tolist())

    def test_o_aquecimento_tambem_guarda_o_nivel_do_som(self):
        from scripts.video.conferir import aquecer

        c = SimpleNamespace(parte=object())
        op = SimpleNamespace(prosodia=(1,), cache=self.cache)
        with mock.patch.object(aquecer, "som_final", return_value="s.m4a"), mock.patch.object(aquecer.ouvir, "ouvido_guardado") as ouvido, \
                mock.patch.object(aquecer, "Conferencia") as conferencia:
            aquecer.aquecer_a_fala(c, op)
        ouvido.assert_called_once()
        conferencia.return_value.db.assert_called_once()


if __name__ == "__main__":
    unittest.main()
