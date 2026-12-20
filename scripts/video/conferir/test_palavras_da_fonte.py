import os
import tempfile
import unittest
import wave
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import ouvir, palavras_da_fonte as pf

FPS = 30


def ruido(segundos, semente, taxa):
    r = np.random.RandomState(semente)
    n = int(segundos * taxa)
    lento = np.repeat(r.rand(int(segundos * 20) + 1), taxa // 20 + 1)[:n]
    return (r.randn(n) * lento * 0.3).astype(np.float32)


def gravar(caminho, x, taxa):
    with wave.open(caminho, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes((x * 32768).astype(np.int16).tobytes())


def peca(k, f0, n, t, **extra):
    return {"k": k, "fonte": "a", "f0": f0, "n": n, "t": t, "v0": t, "v1": t + n / FPS, **extra}


def parte(mic, velocidade=1.0):
    palavras = [{"s": 4.0, "e": 4.5, "w": "hello", "p": 0.9}, {"s": 5.0, "e": 5.4, "w": "world", "p": 0.8}]
    fonte = SimpleNamespace(nome="a", mic=mic, palavras=palavras)
    return SimpleNamespace(fontes={"a": fonte}, trechos=[{"velocidade": velocidade}] * 3, pd=SimpleNamespace(ritmo=SimpleNamespace(velocidade=velocidade), quadro=SimpleNamespace(fps=FPS)))


@exige_numpy
class CorrelacaoComAFonte(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.mic = os.path.join(self.pasta.name, "mic.wav")
        self.fonte48 = ruido(12, 1, 48000)
        gravar(self.mic, self.fonte48, 48000)
        self.P = parte(self.mic)

    def final_de(self, ini, fim, deslocamento=0.0):
        x = self.fonte48[int(ini * 48000):int(fim * 48000)].reshape(-1, 3).mean(axis=1)
        return np.concatenate([np.zeros(int(deslocamento * 16000), np.float32), x])

    def test_peca_vinda_da_fonte_casa(self):
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), self.final_de(3.0, 8.0)), True)

    def test_casa_com_um_pequeno_atraso_do_som(self):
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), self.final_de(3.0, 8.0, 0.1)), True)

    def test_tomada_errada_nao_casa(self):
        errada = ruido(5, 99, 16000)
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), errada), False)

    def test_trecho_do_original_trocado_por_outro_nao_casa(self):
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), self.final_de(5.0, 10.0)), False)

    def test_peca_curta_nao_da_para_verificar(self):
        self.assertIsNone(pf.casa(self.P, peca(0, 90, 20, 0.0), self.final_de(3.0, 8.0)))

    def test_peca_no_comecinho_do_original_nao_da_para_verificar(self):
        self.assertIsNone(pf.casa(self.P, peca(0, 0, 60, 10.0), np.concatenate([np.zeros(10 * 16000, np.float32), self.final_de(0.0, 3.0)])))

    def test_casa_com_velocidade_acelerada(self):
        P = parte(self.mic, 1.25)
        x = self.fonte48[int(3.0 * 48000):int(8.0 * 48000)].reshape(-1, 3).mean(axis=1)
        final = x[(np.arange(int(len(x) / 1.25)) * 1.25).astype(int)]
        self.assertIs(pf.casa(P, peca(0, 90, 150, 0.0), final), True)

    def test_voz_afogada_por_musica_nao_casa(self):
        final = self.final_de(3.0, 8.0) * 0.02 + ruido(5, 7, 16000) * 3
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), final), False)


@exige_numpy
class Escolha(unittest.TestCase):
    def pecas(self):
        return [peca(0, 0, 100, 0.0), peca(0, 100, 100, 100 / FPS), peca(1, 300, 100, 200 / FPS)]

    def com_vereditos(self, vereditos):
        pecas, mapeadas = self.pecas(), [(0, {}), (1, {}), (2, {})]
        with mock.patch.object(pf, "casa", side_effect=vereditos):
            return pf.pecas_que_caem(None, pecas, mapeadas, None)

    def test_todas_casando_nenhuma_cai(self):
        self.assertEqual(self.com_vereditos([True, True, True]), [])

    def test_peca_que_nao_casa_cai(self):
        self.assertEqual(self.com_vereditos([True, False, True]), [1])

    def test_peca_curta_fica_se_a_tomada_casou(self):
        self.assertEqual(self.com_vereditos([True, None, True]), [])

    def test_peca_curta_cai_se_outra_da_mesma_tomada_falhou(self):
        self.assertEqual(self.com_vereditos([False, None, True]), [0, 1])

    def test_peca_curta_cai_se_a_tomada_tem_uma_que_casa_e_outra_que_nao(self):
        pecas, mapeadas = [peca(0, 0, 100, 0.0), peca(0, 100, 100, 3.0), peca(0, 200, 100, 6.0)], [(0, {}), (1, {}), (2, {})]
        with mock.patch.object(pf, "casa", side_effect=[True, False, None]):
            self.assertEqual(pf.pecas_que_caem(None, pecas, mapeadas, None), [1, 2])

    def test_tomada_sem_nenhuma_peca_verificavel_cai_inteira(self):
        self.assertEqual(self.com_vereditos([None, None, True]), [0, 1])

    def test_pecas_coladas_viram_um_trecho_so(self):
        self.assertEqual(pf.trechos_a_refazer(self.pecas(), [0, 1]), [[0.0, 200 / FPS]])
        self.assertEqual(pf.trechos_a_refazer(self.pecas(), [0, 2]), [[0.0, 100 / FPS], [200 / FPS, 300 / FPS]])


@exige_numpy
class Mapeamento(unittest.TestCase):
    def mapear(self, velocidade, peca_, palavras):
        P = parte("x.wav", velocidade)
        with mock.patch.object(pf, "fluxo", return_value=palavras):
            return pf.palavras_mapeadas(P, [peca_])

    def test_palavra_vai_para_o_tempo_do_video_na_velocidade_do_trecho(self):
        w = {"w": "hello", "s": 4.0, "e": 4.5, "t": 10.0 + 1.0, "peca": 0}
        (i, dita), = self.mapear(1.25, peca(0, 90, 150, 10.0), [w])
        self.assertEqual((i, dita["inicio"], dita["fim"], dita["palavra"], dita["certeza"]), (0, 8.8, 9.2, "hello", 0.9))

    def test_palavra_que_passa_do_fim_da_peca_acaba_com_ela(self):
        w = {"w": "world", "s": 7.8, "e": 8.4, "t": 4.8, "peca": 0}
        (_, dita), = self.mapear(1.0, peca(0, 90, 150, 0.0), [w])
        self.assertEqual((dita["inicio"], dita["fim"]), (4.8, 5.0))

    def test_palavra_que_passa_do_tom_acaba_no_tom(self):
        w = {"w": "world", "s": 7.0, "e": 7.6, "t": 4.0, "peca": 0}
        (_, dita), = self.mapear(1.0, peca(0, 90, 150, 0.0, tom=7.3), [w])
        self.assertEqual(dita["fim"], 4.3)


@exige_numpy
class DitasPelaFonte(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.mic = os.path.join(self.pasta.name, "mic.wav")
        self.fonte48 = ruido(12, 1, 48000)
        gravar(self.mic, self.fonte48, 48000)
        self.P = parte(self.mic)
        self.pecas = [peca(0, 90, 150, 0.0), peca(1, 90, 150, 5.0)]
        self.mapeadas = [(0, {"inicio": 1.0, "fim": 1.5, "palavra": "um", "certeza": 0.9}), (1, {"inicio": 6.0, "fim": 6.5, "palavra": "dois", "certeza": 0.9})]
        x = self.fonte48[3 * 48000:8 * 48000].reshape(-1, 3).mean(axis=1)
        self.wav = os.path.join(self.pasta.name, "voz.wav")
        self.final = np.concatenate([x, x])
        gravar(self.wav, self.final, 16000)

    def ditas(self, transcrever=None):
        motor = mock.Mock(side_effect=lambda: "motor")
        with mock.patch.object(pf, "pecas_no_video", return_value=self.pecas), mock.patch.object(pf, "palavras_mapeadas", return_value=self.mapeadas), \
                mock.patch.object(pf.transcricao, "transcrever", transcrever or mock.Mock(return_value=[])) as t:
            return pf.ditas_pela_fonte(self.P, self.wav, self.pasta.name, motor), t, motor

    def test_tudo_casando_nao_chama_o_whisper_nem_carrega_o_modelo(self):
        ditas, t, motor = self.ditas()
        self.assertEqual([d["palavra"] for d in ditas], ["um", "dois"])
        t.assert_not_called()
        motor.assert_not_called()

    def test_peca_que_nao_casa_vai_para_o_whisper_so_ela(self):
        self.final[int(5 * 16000):] = ruido(5, 42, 16000)
        gravar(self.wav, self.final, 16000)
        whisper = mock.Mock(return_value=[{"inicio": 6.1, "fim": 6.4, "palavra": "tres", "certeza": 0.5}])
        ditas, t, motor = self.ditas(whisper)
        self.assertEqual([d["palavra"] for d in ditas], ["um", "tres"])
        self.assertEqual(t.call_count, 1)
        self.assertEqual(t.call_args.args[0], "motor")
        self.assertEqual(t.call_args.args[2], 5.0)
        with wave.open(t.call_args.args[1]):
            pass

    def test_sem_palavras_na_fonte_volta_para_o_caminho_antigo(self):
        with mock.patch.object(pf, "pecas_no_video", return_value=self.pecas), mock.patch.object(pf, "palavras_mapeadas", side_effect=FileNotFoundError):
            self.assertIsNone(pf.ditas_pela_fonte(self.P, self.wav, self.pasta.name, None))

    def test_sem_palavra_nenhuma_volta_para_o_caminho_antigo(self):
        self.mapeadas = []
        self.assertIsNone(self.ditas()[0])


@exige_numpy
class OuvirPelaFonte(unittest.TestCase):
    PALAVRAS = [{"inicio": 1.0, "fim": 1.5, "palavra": "um", "certeza": 0.9}, {"inicio": 6.0, "fim": 6.5, "palavra": "dois", "certeza": 0.9}]

    def ouvir(self, parte_, **extra):
        with tempfile.TemporaryDirectory() as pasta, \
                mock.patch.object(ouvir, "sondar", return_value={"streams": []}), mock.patch.object(ouvir.transcricao, "carregar_modelo") as carregar, \
                mock.patch.object(ouvir.transcricao, "transcrever", return_value=list(self.PALAVRAS)) as whisper, \
                mock.patch.object(ouvir.audio, "pasta_de_trabalho") as p, mock.patch.object(ouvir.audio, "extrair", return_value="x.wav"), \
                mock.patch.object(ouvir.medir, "anexar_acustica", return_value=None), mock.patch.object(ouvir.prosodia, "avaliar", return_value=[]), \
                mock.patch.object(ouvir.palavras_da_fonte, "ditas_pela_fonte", **extra) as fonte:
            p.return_value.__enter__.return_value = pasta
            feito = ouvir.ouvir_o_video("v.mp4", {}, 2, "", parte_)
        return feito, whisper, carregar, fonte

    def test_mesmo_resultado_pela_fonte_e_pelo_whisper_nos_mesmos_dados(self):
        antigo, _, _, _ = self.ouvir(None)
        novo, whisper, carregar, fonte = self.ouvir("parte", return_value=list(self.PALAVRAS))
        self.assertEqual(novo, antigo)
        whisper.assert_not_called()
        carregar.assert_not_called()
        fonte.assert_called_once()

    def test_sem_parte_nem_olha_a_fonte(self):
        _, whisper, _, fonte = self.ouvir(None)
        fonte.assert_not_called()
        whisper.assert_called_once()

    def test_fonte_indisponivel_cai_no_whisper_do_final_inteiro(self):
        feito, whisper, carregar, _ = self.ouvir("parte", return_value=None)
        whisper.assert_called_once()
        carregar.assert_called_once_with(2)
        self.assertEqual(feito["ditas"], 2)
