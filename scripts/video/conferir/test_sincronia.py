import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import altura, ouvir, sincronia
    from scripts.video.conferir.base import Relatorio


@exige_numpy
class Som(unittest.TestCase):
    def test_correlacao_acha_o_atraso_em_ms(self):
        import numpy as np

        rng = np.random.default_rng(3)
        base = rng.standard_normal(2000)
        b = np.concatenate([np.zeros(300), base, np.zeros(400)])
        for atraso in (0, 12, -9):
            a = b[300 + atraso:300 + atraso + 1000]
            lag, corr = sincronia.correlacao_do_som(a, b, 40)
            self.assertAlmostEqual(lag, atraso, delta=0.6)
            self.assertGreater(corr, 0.95)

    def test_envelope_tem_piso_e_um_ponto_por_ms(self):
        import numpy as np

        e = sincronia.envelope(np.zeros(4800, dtype=np.float32))
        self.assertTrue((e == -34.0).all())
        self.assertEqual(len(e), (4800 - 240 + 47) // 48)

    def test_sem_lista_de_cortes_nao_mede(self):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        sincronia.conferir_sincronia(c)
        self.assertEqual(c.rel.itens[0]["estado"], "sem medida")

    def sonda(self, audio, video=0.0):
        return {"streams": [{"codec_type": "video", "start_time": str(video)}, {"codec_type": "audio", "start_time": str(audio)}]}

    def test_som_que_comeca_98_ms_depois_da_imagem_no_arquivo_reprova_mesmo_com_medida_boa(self):
        c = SimpleNamespace(parte=object(), rel=Relatorio(), sonda=lambda: self.sonda(0.098))
        medidas = [{"t": 10.0, "trecho": 3, "som": 5.0, "corr": 0.9, "imagem": 2.0}]
        with mock.patch.object(sincronia, "medir_pecas", return_value=medidas):
            sincronia.conferir_sincronia(c)
        self.assertEqual([i["estado"] for i in c.rel.itens], ["falha", "ok"])
        self.assertIn("+98 ms", c.rel.itens[0]["detalhes"][0])

    def test_faixas_que_comecam_juntas_passam_e_o_limite_e_o_de_40_ms(self):
        for audio, esperado in ((0.0, "ok"), (0.039, "ok"), (0.041, "falha"), (-0.05, "falha")):
            c = SimpleNamespace(parte=object(), rel=Relatorio(), sonda=lambda a=audio: self.sonda(a))
            with mock.patch.object(sincronia, "medir_pecas", return_value=[{"t": 1.0, "trecho": 1, "som": 1.0, "corr": 0.9, "imagem": 1.0}]):
                sincronia.conferir_sincronia(c)
            self.assertEqual(c.rel.itens[0]["estado"], esperado, audio)

    def test_o_atraso_e_o_do_som_menos_o_da_imagem(self):
        for audio, video, esperado in ((0.080, 0.050, "ok"), (0.100, 0.098, "ok"), (0.050, 0.100, "falha"), (0.098, 0.0, "falha")):
            c = SimpleNamespace(parte=object(), rel=Relatorio(), sonda=lambda a=audio, v=video: self.sonda(a, v))
            with mock.patch.object(sincronia, "medir_pecas", return_value=[{"t": 1.0, "trecho": 1, "som": 1.0, "corr": 0.9, "imagem": 1.0}]):
                sincronia.conferir_sincronia(c)
            self.assertEqual(c.rel.itens[0]["estado"], esperado, (audio, video))

    def test_diferenca_acima_de_40_ms_reprova(self):
        c = SimpleNamespace(parte=object(), rel=Relatorio(), sonda=lambda: self.sonda(0.0))
        medidas = [{"t": 10.0, "trecho": 3, "som": 55.0, "corr": 0.9, "imagem": 5.0}, {"t": 20.0, "trecho": 4, "som": 8.0, "corr": 0.9, "imagem": 2.0}]
        with mock.patch.object(sincronia, "medir_pecas", return_value=medidas):
            sincronia.conferir_sincronia(c)
        self.assertEqual(c.rel.itens[1]["estado"], "falha")
        self.assertEqual(len(c.rel.itens[1]["detalhes"]), 1)


@exige_numpy
class Velocidade(unittest.TestCase):
    def conferir(self, ppm, real, **regras):
        parte = SimpleNamespace(pd=SimpleNamespace(regras=SimpleNamespace(aceleracao_teto=1.3, **regras)))
        c = SimpleNamespace(parte=parte, rel=Relatorio(), duracao=lambda: 100.0)
        with mock.patch.object(altura, "plano", return_value=([], real * 100.0)):
            altura.conferir_velocidade(c, ppm)
        return c.rel.itens[0]

    def test_dentro_do_teto_passa(self):
        self.assertEqual(self.conferir(160, 1.09)["estado"], "ok")

    def test_o_teto_de_palavras_vem_do_padrao_da_parte(self):
        self.assertEqual(self.conferir(199, 1.09, palavras_por_minuto_teto=200)["estado"], "ok")
        item = self.conferir(201, 1.09, palavras_por_minuto_teto=200)
        self.assertEqual(item["estado"], "falha")
        self.assertIn("teto 200", item["detalhes"][0])
        self.assertEqual(self.conferir(186, 1.09)["estado"], "falha")

    def test_sem_lista_de_cortes_vale_so_o_ppm(self):
        c = SimpleNamespace(parte=None, rel=Relatorio(), duracao=lambda: 100.0)
        altura.conferir_velocidade(c, 192)
        self.assertEqual(c.rel.itens[0]["estado"], "falha")
        self.assertIn("192", c.rel.itens[0]["detalhes"][0])

    def test_ppm_ou_velocidade_acima_reprova(self):
        self.assertEqual(self.conferir(186, 1.09)["estado"], "falha")
        self.assertEqual(self.conferir(185, 1.09)["estado"], "ok")
        self.assertEqual(self.conferir(170, 1.09)["estado"], "ok")
        self.assertEqual(self.conferir(150, 1.31)["estado"], "falha")
        self.assertEqual(self.conferir(150, 1.3)["estado"], "ok")


@exige_numpy
class Ouvido(unittest.TestCase):
    def test_le_o_cache_sem_transcrever(self):
        with tempfile.TemporaryDirectory() as pasta:
            cache = os.path.join(pasta, "o.json")
            with open(cache, "w", encoding="utf-8") as arquivo:
                json.dump({"ditas": 1, "palavras": [], "erro_acustico": None, "frases": []}, arquivo)
            with mock.patch.object(ouvir, "ouvir_o_video", side_effect=AssertionError):
                self.assertEqual(ouvir.ouvido("v.mp4", (), 2, cache)["ditas"], 1)

    def test_sem_cache_transcreve_e_guarda(self):
        with tempfile.TemporaryDirectory() as pasta:
            cache = os.path.join(pasta, "n", "o.json")
            feito = {"ditas": 2, "palavras": [], "erro_acustico": None, "frases": []}
            with mock.patch.object(ouvir, "ouvir_o_video", return_value=feito):
                self.assertEqual(ouvir.ouvido("v.mp4", (), 2, cache), feito)
            self.assertTrue(os.path.isfile(cache))


@exige_numpy
class AtrasoDoSom(unittest.TestCase):
    def test_atraso_vem_do_start_time_da_faixa_de_som(self):
        from scripts.video.conferir.base import atraso_do_som
        self.assertAlmostEqual(atraso_do_som({"streams": [{"codec_type": "video"}, {"codec_type": "audio", "start_time": "0.098000"}]}), 0.098)
        self.assertEqual(atraso_do_som({"streams": [{"codec_type": "video"}]}), 0.0)

    def test_som_atrasado_ganha_silencio_na_frente_e_adiantado_perde_o_comeco(self):
        import numpy as np

        from scripts.video.conferir.base import TAXA, com_atraso
        x = np.ones((TAXA, 2), np.float32)
        atrasado = com_atraso(x, 0.1)
        self.assertEqual(len(atrasado), TAXA + TAXA // 10)
        self.assertEqual(float(np.abs(atrasado[:TAXA // 10]).max()), 0.0)
        self.assertEqual(len(com_atraso(x, -0.1)), TAXA - TAXA // 10)
        self.assertEqual(len(com_atraso(x, 0.0)), TAXA)

    def test_o_som_decodificado_do_video_leva_o_atraso_da_faixa(self):
        import numpy as np

        from scripts.video.conferir import base
        bruto = np.ones(2 * 480, "<f4").tobytes()
        with mock.patch.object(base, "rodar", return_value=SimpleNamespace(returncode=0, stdout=bruto)):
            self.assertEqual(len(base.decodificar_som("v.mp4", 2, 0.01)), 480 + 480)

    def test_a_conferencia_pede_o_som_com_o_start_time_da_faixa(self):
        from scripts.video.conferir import contexto
        c = contexto.Conferencia.__new__(contexto.Conferencia)
        c.video, c.cache = "v.mp4", {"sonda": {"streams": [{"codec_type": "audio", "start_time": "0.098"}]}}
        with mock.patch.object(contexto, "decodificar_som", return_value="som") as dec:
            c.estereo()
        dec.assert_called_once_with("v.mp4", 2, 0.098)

    def test_wav_da_transcricao_ganha_o_silencio_do_atraso(self):
        import wave
        with tempfile.TemporaryDirectory() as pasta:
            arq = os.path.join(pasta, "v.wav")
            with wave.open(arq, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(b"\x01\x00" * 16000)
            ouvir.adiar_wav(arq, 0.25)
            with wave.open(arq) as w:
                self.assertEqual(w.getnframes(), 16000 + 4000)


@exige_numpy
class OuvirComAtraso(unittest.TestCase):
    def ouvir(self, atraso):
        with tempfile.TemporaryDirectory() as pasta:
            with mock.patch.object(ouvir, "sondar", return_value={"streams": [{"codec_type": "audio", "start_time": str(atraso)}]}), \
                    mock.patch.object(ouvir.transcricao, "carregar_modelo"), mock.patch.object(ouvir.transcricao, "transcrever", return_value=[]), \
                    mock.patch.object(ouvir.audio, "pasta_de_trabalho") as p, mock.patch.object(ouvir.audio, "extrair", return_value="x.wav"), \
                    mock.patch.object(ouvir.medir, "anexar_acustica", return_value=None), mock.patch.object(ouvir.prosodia, "avaliar", return_value=[]), \
                    mock.patch.object(ouvir, "adiar_wav") as adiar:
                p.return_value.__enter__.return_value = pasta
                ouvir.ouvir_o_video("v.mp4", {}, 2)
        return adiar

    def test_som_atrasado_no_arquivo_atrasa_o_wav_da_transcricao(self):
        self.ouvir(0.098).assert_called_once_with("x.wav", 0.098)

    def test_faixas_juntas_nao_mexem_no_wav(self):
        self.ouvir(0.0).assert_not_called()
