import os
import tempfile
import unittest
import wave
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import ouvir, palavras_da_fonte as pf, vocabulario_da_fonte as vocabulario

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
    return SimpleNamespace(cfg={}, fontes={"a": fonte}, trechos=[{"velocidade": velocidade}] * 3, pd=SimpleNamespace(ritmo=SimpleNamespace(velocidade=velocidade), quadro=SimpleNamespace(fps=FPS)))


def preparar(caso):
    caso.pasta = tempfile.TemporaryDirectory()
    caso.addCleanup(caso.pasta.cleanup)
    caso.mic = os.path.join(caso.pasta.name, "mic.wav")
    caso.fonte48 = ruido(12, 1, 48000)
    gravar(caso.mic, caso.fonte48, 48000)
    caso.P = parte(caso.mic)


@exige_numpy
class CorrelacaoComAFonte(unittest.TestCase):
    def setUp(self):
        preparar(self)

    def final_de(self, ini, fim, deslocamento=0.0):
        x = self.fonte48[int(ini * 48000):int(fim * 48000)].reshape(-1, 3).mean(axis=1)
        return np.concatenate([np.zeros(int(deslocamento * 16000), np.float32), x])

    def test_peca_vinda_da_fonte_casa(self):
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), self.final_de(3.0, 8.5)), True)

    def test_tomada_errada_nao_casa(self):
        errada = ruido(5.5, 99, 16000)
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), errada), False)

    def test_som_deslocado_200_ms_nao_casa_e_20_ms_casa(self):
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), self.final_de(3.0, 8.5, 0.2)), False)
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), self.final_de(3.0, 8.5, 0.02)), True)

    def test_um_segundo_zerado_no_comeco_ou_no_fim_nao_casa(self):
        sem_comeco, sem_fim = self.final_de(3.0, 8.5), self.final_de(3.0, 8.5)
        sem_comeco[:16000] = 0
        sem_fim[-16000:] = 0
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), sem_comeco), False)
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), sem_fim), False)

    def test_final_truncado_no_meio_da_peca_nao_da_para_verificar(self):
        self.assertIsNone(pf.casa(self.P, peca(0, 90, 150, 0.0), self.final_de(3.0, 5.5)))

    def test_peca_curta_nao_da_para_verificar(self):
        self.assertIsNone(pf.casa(self.P, peca(0, 90, 20, 0.0), self.final_de(3.0, 8.5)))

    def test_peca_no_comecinho_do_original_nao_da_para_verificar(self):
        self.assertIsNone(pf.casa(self.P, peca(0, 0, 60, 10.0), np.concatenate([np.zeros(10 * 16000, np.float32), self.final_de(0.0, 3.0)])))

    def test_casa_com_velocidade_acelerada(self):
        P = parte(self.mic, 1.25)
        x = self.fonte48[int(3.0 * 48000):int(8.5 * 48000)].reshape(-1, 3).mean(axis=1)
        final = x[(np.arange(int(len(x) / 1.25)) * 1.25).astype(int)]
        self.assertIs(pf.casa(P, peca(0, 90, 150, 0.0), final), True)

    def test_voz_afogada_por_musica_nao_casa(self):
        final = self.final_de(3.0, 8.5) * 0.02 + ruido(5.5, 7, 16000) * 3
        self.assertIs(pf.casa(self.P, peca(0, 90, 150, 0.0), final), False)


@exige_numpy
class Escolha(unittest.TestCase):
    def pecas(self):
        return [peca(0, 0, 100, 0.0), peca(0, 100, 100, 100 / FPS), peca(1, 300, 100, 200 / FPS)]

    def com_vereditos(self, vereditos):
        mapeadas = [(0, {}), (1, {}), (2, {})]
        with mock.patch.object(pf, "casa", side_effect=vereditos):
            return pf.pecas_que_caem(None, self.pecas(), mapeadas, None)

    def test_so_a_peca_que_casa_fica_na_fonte(self):
        self.assertEqual(self.com_vereditos([True, False, None]), ([1, 2], {"casaram": 1, "whisper": 2, "sem_medida": 1}))

    def test_tudo_casando_nada_vai_ao_whisper(self):
        self.assertEqual(self.com_vereditos([True, True, True]), ([], {"casaram": 3, "whisper": 0, "sem_medida": 0}))

    def test_peca_sem_medida_vai_ao_whisper_mesmo_com_a_tomada_casando(self):
        self.assertEqual(self.com_vereditos([True, None, True])[0], [1])

    def test_pecas_coladas_viram_um_trecho_so(self):
        self.assertEqual(pf.trechos_a_refazer(self.pecas(), [0, 1]), [[0.0, 200 / FPS]])
        self.assertEqual(pf.trechos_a_refazer(self.pecas(), [0, 2]), [[0.0, 100 / FPS], [200 / FPS, 300 / FPS]])


@exige_numpy
class CortesEJanelas(unittest.TestCase):
    def test_corte_e_onde_a_peca_nao_continua_a_anterior_na_gravacao(self):
        continua, salta, outra = peca(0, 0, 30, 0.0), peca(0, 30, 30, 1.0), peca(0, 90, 30, 2.0)
        self.assertEqual(pf.nucleos_dos_cortes([continua, salta]), [])
        self.assertEqual(pf.nucleos_dos_cortes([continua, outra]), [[2.0 - pf.NUCLEO_S, 2.0 + pf.NUCLEO_S]])
        outra_fonte = {**salta, "fonte": "b"}
        self.assertEqual(pf.nucleos_dos_cortes([continua, outra_fonte]), [[1.0 - pf.NUCLEO_S, 1.0 + pf.NUCLEO_S]])

    def test_intervalos_que_se_tocam_viram_um(self):
        self.assertEqual(pf.unir([[5.0, 6.0], [0.0, 1.0], [0.9, 2.0]]), [[0.0, 2.0], [5.0, 6.0]])

    def test_palavra_e_do_nucleo_pelo_meio_dela(self):
        self.assertTrue(pf.dentro({"inicio": 1.9, "fim": 2.3}, [[2.0, 3.0]]))
        self.assertFalse(pf.dentro({"inicio": 1.5, "fim": 2.0}, [[2.0, 3.0]]))
        self.assertFalse(pf.dentro({"inicio": 3.0, "fim": 3.4}, [[2.0, 3.0]]))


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



@exige_numpy
class DitasPelaFonte(unittest.TestCase):
    def setUp(self):
        preparar(self)
        self.pecas = [peca(0, 90, 150, 0.0), peca(1, 90, 150, 5.5)]
        self.mapeadas = [(0, {"inicio": 1.0, "fim": 1.5, "palavra": "um", "certeza": 0.9}), (1, {"inicio": 6.0, "fim": 6.5, "palavra": "dois", "certeza": 0.9})]
        x = self.fonte48[3 * 48000:int(8.5 * 48000)].reshape(-1, 3).mean(axis=1)
        self.wav = os.path.join(self.pasta.name, "voz.wav")
        self.final = np.concatenate([x, x])
        gravar(self.wav, self.final, 16000)

    def ditas(self, transcrever=None, cortes=()):
        motor = mock.Mock(side_effect=lambda: "motor")
        with mock.patch.object(pf, "pecas_no_video", return_value=self.pecas), mock.patch.object(pf, "palavras_mapeadas", return_value=self.mapeadas), \
                mock.patch.object(pf, "nucleos_dos_cortes", return_value=[list(c) for c in cortes]), \
                mock.patch.object(pf.transcricao, "transcrever", transcrever or mock.Mock(return_value=[])) as t:
            return pf.ditas_pela_fonte(self.P, self.wav, self.pasta.name, motor), t, motor

    def test_palavras_da_fonte_passam_pelo_vocabulario(self):
        self.mapeadas[0][1]["palavra"] = "breaks"
        (ditas, _), _, _ = self.ditas()
        self.assertEqual(ditas[0]["palavra"], "brakes")

    def test_tudo_casando_nao_chama_o_whisper_nem_carrega_o_modelo(self):
        (ditas, contagem), t, motor = self.ditas()
        self.assertEqual([d["palavra"] for d in ditas], ["um", "dois"])
        self.assertEqual(contagem, {"casaram": 2, "whisper": 0, "sem_medida": 0, "cortes": 0})
        t.assert_not_called()
        motor.assert_not_called()

    def test_peca_que_nao_casa_vai_para_o_whisper_so_ela(self):
        self.final[int(5.5 * 16000):] = ruido(5.5, 42, 16000)
        gravar(self.wav, self.final, 16000)
        whisper = mock.Mock(return_value=[{"inicio": 0.6, "fim": 0.9, "palavra": "tres", "certeza": 0.5}])
        (ditas, contagem), t, motor = self.ditas(whisper)
        self.assertEqual(contagem, {"casaram": 1, "whisper": 1, "sem_medida": 0, "cortes": 0})
        self.assertEqual([d["palavra"] for d in ditas], ["um", "tres"])
        self.assertEqual(t.call_count, 1)
        self.assertEqual(t.call_args.args[0], "motor")
        self.assertEqual(t.call_args.args[2], 0.0)
        self.assertEqual([(d["inicio"], d["fim"]) for d in ditas][1], (6.1, 6.4))
        with wave.open(t.call_args.args[1]) as w:
            self.assertEqual(w.getnframes(), 6 * 16000)

    def test_final_truncado_manda_a_peca_que_passa_do_fim_ao_whisper(self):
        gravar(self.wav, self.final[:int(7 * 16000)], 16000)
        whisper = mock.Mock(return_value=[{"inicio": 0.6, "fim": 0.9, "palavra": "tres", "certeza": 0.5}])
        (ditas, contagem), t, _ = self.ditas(whisper)
        self.assertEqual(contagem, {"casaram": 1, "whisper": 1, "sem_medida": 1, "cortes": 0})
        self.assertEqual([d["palavra"] for d in ditas], ["um", "tres"])
        t.assert_called_once()

    def test_varias_pecas_vao_ao_whisper_numa_chamada_so_e_os_tempos_voltam(self):
        self.pecas = [peca(0, 90, 150, 0.0), peca(1, 90, 150, 6.0), peca(1, 90, 150, 13.0)]
        self.mapeadas = [(i, {"inicio": 1.0 + 6.5 * i, "fim": 1.5 + 6.5 * i, "palavra": "x", "certeza": 0.9}) for i in range(3)]
        self.final = np.concatenate([self.final[:int(5.5 * 16000)], ruido(6.5, 3, 16000), ruido(5.5, 4, 16000)])
        gravar(self.wav, np.concatenate([self.final, np.zeros(2 * 16000, np.float32)]), 16000)
        whisper = mock.Mock(return_value=[{"inicio": 0.5, "fim": 0.8, "palavra": "a", "certeza": 1}, {"inicio": 7.0, "fim": 7.3, "palavra": "b", "certeza": 1}])
        (ditas, contagem), t, _ = self.ditas(whisper)
        self.assertEqual(t.call_count, 1)
        self.assertEqual(contagem["whisper"], 2)
        self.assertEqual([(d["palavra"], d["inicio"]) for d in ditas if d["palavra"] in ("a", "b")], [("a", 6.5), ("b", 14.0)])

    def test_o_whisper_do_final_em_volta_do_corte_troca_as_palavras_da_fonte_dali(self):
        whisper = mock.Mock(return_value=[{"inicio": 0.5, "fim": 0.9, "palavra": "tres", "certeza": 0.5}, {"inicio": 0.0, "fim": 0.1, "palavra": "borda", "certeza": 0.5}])
        (ditas, contagem), t, motor = self.ditas(whisper, cortes=[(5.9, 6.7)])
        self.assertEqual([(d["palavra"], d["inicio"], d["fim"]) for d in ditas], [("um", 1.0, 1.5), ("tres", 6.2, 6.6)])
        self.assertEqual(contagem["cortes"], 1)
        t.assert_called_once()
        with wave.open(t.call_args.args[1]) as w:
            self.assertEqual(w.getnframes(), int(1.2 * 16000) + 16000)

    def test_sem_palavras_na_fonte_volta_para_o_caminho_antigo(self):
        with mock.patch.object(pf, "pecas_no_video", return_value=self.pecas), mock.patch.object(pf, "palavras_mapeadas", side_effect=FileNotFoundError):
            self.assertIsNone(pf.ditas_pela_fonte(self.P, self.wav, self.pasta.name, None))



@exige_numpy
class OuvirPelaFonte(unittest.TestCase):
    WHISPER = [{"inicio": 1.0, "fim": 1.5, "palavra": "codebase", "certeza": 0.9}, {"inicio": 6.0, "fim": 6.5, "palavra": "brakes", "certeza": 0.9}]
    FONTE = [{"inicio": 1.0, "fim": 1.5, "palavra": "code", "certeza": 0.8}, {"inicio": 1.5, "fim": 1.8, "palavra": "base", "certeza": 0.8}, {"inicio": 6.0, "fim": 6.5, "palavra": "breaks", "certeza": 0.7}]
    CONTAGEM = {"casaram": 2, "whisper": 0, "sem_medida": 0}

    def ouvir(self, parte_, **extra):
        with tempfile.TemporaryDirectory() as pasta, \
                mock.patch.object(ouvir, "sondar", return_value={"streams": []}), mock.patch.object(ouvir.transcricao, "carregar_modelo") as carregar, \
                mock.patch.object(ouvir.transcricao, "transcrever", return_value=list(self.WHISPER)) as whisper, \
                mock.patch.object(ouvir.audio, "pasta_de_trabalho") as p, mock.patch.object(ouvir.audio, "extrair", return_value="x.wav"), \
                mock.patch.object(ouvir.medir, "anexar_acustica", return_value=None), mock.patch.object(ouvir.prosodia, "avaliar", return_value=[]), \
                mock.patch.object(ouvir.palavras_da_fonte, "ditas_pela_fonte", **extra) as fonte:
            p.return_value.__enter__.return_value = pasta
            feito = ouvir.ouvir_o_video("v.mp4", {}, 2, ("", parte_))
        return feito, whisper, carregar, fonte

    def test_com_a_parte_as_palavras_vem_da_fonte_e_sem_ela_do_whisper(self):
        antigo, whisper_antigo, _, fonte_antigo = self.ouvir(None)
        novo, whisper, carregar, _ = self.ouvir("parte", return_value=(list(self.FONTE), self.CONTAGEM))
        self.assertEqual([p["palavra"] for p in antigo["palavras"]], ["codebase", "brakes"])
        self.assertEqual([p["palavra"] for p in novo["palavras"]], ["code", "base", "breaks"])
        self.assertEqual((antigo["ditas"], novo["ditas"], novo["fonte"]), (2, 3, self.CONTAGEM))
        self.assertNotIn("fonte", antigo)
        fonte_antigo.assert_not_called()
        whisper_antigo.assert_called_once()
        whisper.assert_not_called()
        carregar.assert_not_called()

    def test_as_pecas_que_caem_usam_o_modelo_em_int8_para_caber_em_3_gb(self):
        _, _, _, fonte = self.ouvir("parte", return_value=(list(self.FONTE), self.CONTAGEM))
        with mock.patch.object(ouvir.transcricao, "carregar_modelo") as carregar:
            fonte.call_args.args[3]()
        carregar.assert_called_once_with(2, "int8")

    def test_fonte_indisponivel_cai_no_whisper_do_final_inteiro(self):
        feito, whisper, carregar, _ = self.ouvir("parte", return_value=None)
        whisper.assert_called_once()
        carregar.assert_called_once_with(2)
        self.assertEqual((feito["ditas"], "fonte" in feito), (2, False))


@exige_numpy
class ChaveDoCache(unittest.TestCase):
    def chave(self, parte_):
        achada = []
        op = SimpleNamespace(ouvido=None, cache="/tmp/c", threads=2)
        with mock.patch.object(ouvir, "sondar", return_value={"streams": []}), mock.patch.object(ouvir.cache, "identidade_do_audio", return_value="a"), \
                mock.patch.object(ouvir.cache, "assinatura_do_codigo", return_value="c"), \
                mock.patch.object(ouvir.cache, "lembrar_json", side_effect=lambda pasta, quem, dados, fazer: achada.append(dados)):
            ouvir.ouvido_guardado("v.mp4", (), op, parte_)
        return achada[0]

    def test_chave_muda_com_a_parte_com_as_palavras_da_fonte_e_com_a_lista_de_cortes(self):
        base = parte("m.wav")
        outras_palavras, outros_cortes = parte("m.wav"), parte("m.wav")
        outras_palavras.fontes["a"].palavras = [{"s": 1.0, "e": 2.0, "w": "x", "p": 0.5}]
        outros_cortes.trechos = [{"velocidade": 1.1}]
        chaves = [self.chave(p) for p in (None, base, outras_palavras, outros_cortes)]
        self.assertEqual(len({str(c) for c in chaves}), 4)
        self.assertEqual(self.chave(base), self.chave(parte("m.wav")))


@exige_numpy
class TextoDoRelatorio(unittest.TestCase):
    def texto(self, ouvido):
        from scripts.video.conferir import fala
        from scripts.video.conferir.base import Relatorio
        c = SimpleNamespace(rel=Relatorio(), parte=None)
        with mock.patch.object(fala, "sumidas_do_video", return_value=([], 5, 0.6)), mock.patch.object(fala, "avisadas_pelo_montar", return_value={}):
            fala.conferir_frases(c, ouvido)
        return c.rel.itens[0]["texto"]

    def test_com_a_fonte_o_texto_conta_casaram_whisper_e_sem_medida(self):
        texto = self.texto({"fonte": {"casaram": 146, "whisper": 12, "sem_medida": 10}})
        self.assertIn("146 peças casaram", texto)
        self.assertIn("12 foram ao Whisper (10 sem medida)", texto)
        self.assertNotIn("transcrição dele", texto)

    def test_sem_a_fonte_o_texto_continua_o_de_antes(self):
        self.assertIn("achadas na transcrição dele", self.texto({}))


@exige_numpy
class VocabularioDaFonte(unittest.TestCase):
    FORMAS = {"brakes", "codebase", "afk", "the"}

    def palavras(self, *textos):
        return [{"inicio": i * 0.5, "fim": i * 0.5 + 0.4, "palavra": t, "certeza": 0.8} for i, t in enumerate(textos)]

    def test_breaks_vira_brakes_e_code_base_vira_codebase(self):
        feito = vocabulario.com_vocabulario(self.palavras("the", "breaks", "code", "base"), self.FORMAS)
        self.assertEqual([(d["palavra"], d["inicio"], d["fim"]) for d in feito], [("the", 0.0, 0.4), ("brakes", 0.5, 0.9), ("codebase", 1.0, 1.9)])

    def test_palavra_do_vocabulario_ou_desconhecida_fica_como_esta(self):
        feito = vocabulario.com_vocabulario(self.palavras("brakes", "cat", "act"), self.FORMAS)
        self.assertEqual([d["palavra"] for d in feito], ["brakes", "cat", "act"])
        feito = vocabulario.com_vocabulario(self.palavras("act"), {"cat", "act"})
        self.assertEqual(feito[0]["palavra"], "act")

    def test_palavras_distantes_nao_se_juntam(self):
        feito = vocabulario.com_vocabulario([{"inicio": 0, "fim": 0.4, "palavra": "code", "certeza": 1}, {"inicio": 2, "fim": 2.4, "palavra": "base", "certeza": 1}], self.FORMAS)
        self.assertEqual(len(feito), 2)

    def test_o_vocabulario_vem_do_prompt_do_whisper_e_do_roteiro(self):
        with mock.patch.object(vocabulario, "frases_do_roteiro", return_value=[(1, "t", "Check the Codebase now.")]):
            formas = vocabulario.formas_do_vocabulario(None)
        self.assertLessEqual({"brakes", "codebase", "afk"}, formas)

    def test_roteiro_ilegivel_deixa_so_o_vocabulario_do_whisper(self):
        with mock.patch.object(vocabulario, "frases_do_roteiro", side_effect=KeyError("x")):
            self.assertIn("brakes", vocabulario.formas_do_vocabulario(None))
