import array
import math
import unittest

from scripts.video import fatias_corte as fc

TAXA = 16000
FALA_DB = 20 * math.log10(8000 / math.sqrt(2) / 32768)


def sinal(palavras, vao_db=None, duracao=3.0):
    amostras = array.array("h", bytes(2 * int(duracao * TAXA)))
    pico = int(32768 * 10 ** (vao_db / 20) * math.sqrt(2)) if vao_db is not None else 0
    for k in range(len(amostras)):
        dentro = any(p["inicio"] <= k / TAXA < p["fim"] for p in palavras)
        amostras[k] = int((8000 if dentro else pico) * math.sin(2 * math.pi * 200 * k / TAXA))
    return amostras, TAXA


def palavra(t, inicio, fim):
    return {"t": t, "inicio": inicio, "fim": fim}


DUAS = [palavra("so", 0.5, 1.0), palavra("it", 1.2, 1.7)]


class Medidas(unittest.TestCase):
    def test_rms_de_uma_senoide_de_8000_e_o_valor_conhecido(self):
        self.assertAlmostEqual(fc.rms_db(sinal(DUAS), 0.75), FALA_DB, delta=0.3)

    def test_a_mediana_e_da_fala_da_tomada_e_nao_do_vao(self):
        self.assertAlmostEqual(fc.mediana_da_fala(sinal(DUAS, vao_db=-40), DUAS), FALA_DB, delta=0.3)

    def test_distancia_da_borda_so_existe_dentro_da_palavra(self):
        self.assertIsNone(fc.distancia_da_borda(DUAS, 1.1))
        self.assertAlmostEqual(fc.distancia_da_borda(DUAS, 0.6), 0.1)

    def test_o_limite_de_40_ms_e_de_25_db_estao_nas_constantes(self):
        self.assertEqual((fc.BORDA_S, fc.ABAIXO_DA_FALA_DB), (0.04, 25.0))


class Corte(unittest.TestCase):
    def defeitos(self, t, vao_db=None):
        s = sinal(DUAS, vao_db)
        return fc.defeitos_do_corte(DUAS, s, fc.mediana_da_fala(s, DUAS), t)

    def test_corte_no_vao_em_silencio_passa(self):
        self.assertEqual(self.defeitos(1.1), [])

    def test_mutante_de_40_ms_a_41_ms_dentro_da_palavra_reprova_e_a_39_ms_passa(self):
        s = sinal([palavra("so", 0.5, 1.0), palavra("it", 1.2, 1.7)])
        for k in range(int(0.9 * TAXA), int(1.0 * TAXA)):
            s[0][k] = 0
        mediana = fc.mediana_da_fala(s, DUAS)
        self.assertEqual(fc.defeitos_do_corte(DUAS, s, mediana, 1.0 - 0.039), [])
        reprovado = fc.defeitos_do_corte(DUAS, s, mediana, 1.0 - 0.041)
        self.assertEqual(len(reprovado), 1)
        self.assertIn("dentro de uma palavra", reprovado[0])

    def test_mutante_de_25_db_a_24_db_reprova_e_a_26_db_passa(self):
        self.assertEqual(self.defeitos(1.1, vao_db=FALA_DB - 26), [])
        reprovado = self.defeitos(1.1, vao_db=FALA_DB - 24)
        self.assertEqual(len(reprovado), 1)
        self.assertIn("abaixo da fala", reprovado[0])

    def test_o_corte_mais_baixo_que_o_vizinho_mas_a_menos_de_25_db_da_fala_reprova(self):
        s = sinal(DUAS, vao_db=FALA_DB - 15)
        for k in range(int(1.09 * TAXA), int(1.11 * TAXA)):
            s[0][k] = int(s[0][k] / 4)
        mediana = fc.mediana_da_fala(s, DUAS)
        self.assertTrue(fc.defeitos_do_corte(DUAS, s, mediana, 1.1))

    def test_corte_dentro_da_palavra_e_alto_reprova_pelas_duas_medidas(self):
        self.assertEqual(len(self.defeitos(0.75)), 2)

    def test_cortes_em_voz_diz_o_indice_de_cada_corte_que_reprova(self):
        frase = {"whisper": DUAS, "cortes": [0.3, 1.1, 0.75, 1.9]}
        self.assertEqual(sorted(fc.cortes_em_voz(frase, sinal(DUAS))), [2])

    def test_sem_whisper_nada_e_medido(self):
        self.assertEqual(fc.cortes_em_voz({"whisper": [], "cortes": [0.0, 1.0]}, sinal(DUAS)), {})


class Gerador(unittest.TestCase):
    def frase(self, whisper, palavras=None):
        palavras = palavras or [dict(p) for p in whisper]
        return {"palavras": palavras, "whisper": whisper}

    def test_o_corte_vai_para_o_ponto_mais_baixo_dentro_do_vao(self):
        s = sinal(DUAS, vao_db=-30)
        for k in range(int(1.05 * TAXA), int(1.1 * TAXA)):
            s[0][k] = 0
        corte = fc.cortes_do_vao(self.frase(DUAS), s, 0.1, 3.0)[1]
        self.assertGreaterEqual(corte, 1.05 + 0.015 - 0.005)
        self.assertLessEqual(corte, 1.1 - 0.015 + 0.005)

    def test_sem_vao_entre_as_palavras_o_corte_fica_a_menos_de_40_ms_da_borda_do_whisper(self):
        contiguas = [palavra("so", 0.5, 1.0), palavra("it", 1.0, 1.5)]
        corte = fc.cortes_do_vao(self.frase(contiguas), sinal(contiguas), 0.1, 3.0)[1]
        self.assertLessEqual(abs(corte - 1.0), fc.BORDA_S)

    def test_o_gerador_nunca_poe_o_corte_mais_de_40_ms_dentro_de_uma_palavra(self):
        contiguas = [palavra("so", 0.5, 1.0), palavra("it", 1.0, 1.5)]
        s = sinal(contiguas)
        for k in range(int(0.7 * TAXA), int(0.8 * TAXA)):
            s[0][k] = 0
        corte = fc.cortes_do_vao(self.frase(contiguas), s, 0.1, 3.0)[1]
        self.assertGreaterEqual(corte, 1.0 - fc.BORDA_S)

    def test_o_primeiro_e_o_ultimo_corte_deixam_a_folga(self):
        cortes = fc.cortes_do_vao(self.frase(DUAS), sinal(DUAS), 0.1, 3.0)
        self.assertEqual((cortes[0], cortes[-1]), (0.4, 1.8))

    def test_as_marcas_da_voz_sintetica_que_diferem_do_whisper_nao_mudam_o_vao(self):
        marcas = [palavra("so", 0.3, 0.8), palavra("it", 1.0, 1.5)]
        corte = fc.cortes_do_vao(self.frase(DUAS, marcas), sinal(DUAS), 0.1, 3.0)[1]
        self.assertTrue(1.0 <= corte <= 1.2)


class Alinhar(unittest.TestCase):
    def test_palavra_trocada_pelo_whisper_casa_na_mesma_posicao(self):
        ps = [palavra("cut", 0, 1), palavra("the", 1, 2), palavra("wait.", 2, 3)]
        w = [palavra("cut", 0, 1), palavra("the", 1, 2), palavra("weight", 2, 3)]
        self.assertEqual(fc.alinhar(ps, w), [(0, 0), (1, 1), (2, 2)])

    def test_palavra_que_o_whisper_parte_em_duas_casa_com_as_duas(self):
        ps = [palavra("codebase", 0, 1), palavra("design", 1, 2)]
        w = [palavra("code", 0, 0.5), palavra("base", 0.5, 1), palavra("design", 1, 2)]
        self.assertEqual(fc.alinhar(ps, w), [(0, 1), (2, 2)])

    def test_palavra_que_o_whisper_nao_ouviu_fica_sem_par(self):
        ps = [palavra("a", 0, 1), palavra("b", 1, 2), palavra("c", 2, 3)]
        self.assertEqual(fc.alinhar(ps, [palavra("a", 0, 1), palavra("c", 2, 3)]), [(0, 0), None, (1, 1)])


class AudioProprio(unittest.TestCase):
    def test_audio_com_silencio_nas_pontas_e_o_texto_ouvido_passa(self):
        w = [palavra("is", 0.5, 1.0)]
        self.assertEqual(fc.defeitos_do_audio_proprio(w, sinal(w, duracao=1.5)), [])

    def test_o_tempo_torto_do_whisper_nao_reprova_o_audio_cujas_pontas_estao_em_silencio(self):
        w = [palavra("is", 0.5, 1.0)]
        torto = [palavra("is", -0.2, 0.4)]
        self.assertEqual(fc.defeitos_do_audio_proprio(torto, sinal(w, duracao=1.5)), [])

    def test_mutante_comeco_em_voz_reprova(self):
        w = [palavra("is", 0.0, 1.0)]
        defeitos = fc.defeitos_do_audio_proprio(w, sinal(w, duracao=1.5))
        self.assertTrue(any("começo" in d for d in defeitos))

    def test_mutante_fim_em_voz_reprova(self):
        w = [palavra("is", 0.5, 1.5)]
        defeitos = fc.defeitos_do_audio_proprio(w, sinal(w, duracao=1.5))
        self.assertTrue(any("fim" in d for d in defeitos))

    def test_o_limite_do_silencio_nas_pontas_e_de_25_db(self):
        w = [palavra("is", 0.5, 1.0)]
        self.assertEqual(fc.defeitos_do_audio_proprio(w, sinal(w, vao_db=FALA_DB - 26, duracao=1.5)), [])
        self.assertTrue(fc.defeitos_do_audio_proprio(w, sinal(w, vao_db=FALA_DB - 24, duracao=1.5)))

    def test_whisper_que_nao_ouviu_nada_reprova(self):
        w = [palavra("is", 0.5, 1.0)]
        self.assertEqual(fc.defeitos_do_audio_proprio([], sinal(w, duracao=1.5)), ["o Whisper não ouviu palavra nenhuma neste áudio"])


if __name__ == "__main__":
    unittest.main()
