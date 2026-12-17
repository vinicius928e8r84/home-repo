import copy
import json
import os
import tempfile
import unittest

from scripts.video.ensaio import conferencia, config, jeitos, preparar, test_apoio


def preparado(pasta, sintetizar=test_apoio.sintetizar_falso):
    entradas = (test_apoio.mapa_de_fala(), test_apoio.prosodia_do_mapa())
    return preparar.preparar(entradas, pasta, sintetizar)


class TesteDoPreparo(unittest.TestCase):
    def test_trecho_com_tres_jeitos_e_toda_fatia_conferida(self):
        with tempfile.TemporaryDirectory() as pasta:
            resultado = preparado(pasta)
            self.assertTrue(resultado["conferida"])
            trecho = resultado["trechos"][0]
            self.assertEqual(sorted(trecho["jeitos"]), sorted(config.JEITOS))
            self.assertEqual(conferencia.conferir(resultado, pasta), [])
            self.assertTrue(os.path.exists(os.path.join(pasta, preparar.ARQUIVO)))

    def test_cada_frase_tem_palavras_tres_blocos_fortes_e_a_frase(self):
        with tempfile.TemporaryDirectory() as pasta:
            frase = preparado(pasta)["trechos"][0]["jeitos"]["neutra"]["frases"][0]
        self.assertEqual([p["t"] for p in frase["palavras"]], ["One", "two", "three", "four"])
        self.assertEqual([f["t"] for f in frase["fortes"]], ["three"])
        self.assertEqual([b["t"] for b in frase["blocos"]], ["One two", "three four"])
        self.assertEqual([t["t"] for t in frase["tres"]], ["One two three", "two three four"])
        self.assertEqual(frase["frase"]["t"], "One two three four")

    def test_fatia_isolada_da_frase_do_meio_nao_invade_as_vizinhas(self):
        mapa = test_apoio.mapa_de_fala()
        mapa[0]["pontos"][0]["modelo"].append("Nine ten.")
        entradas = (mapa, test_apoio.prosodia_do_mapa() + [{"frase": "Nine ten.", "forte": ["ten"], "blocos": ["Nine ten."], "entonacao": "desce", "intencao": "x"}])
        with tempfile.TemporaryDirectory() as pasta:
            frases = preparar.preparar(entradas, pasta, test_apoio.sintetizar_falso)["trechos"][0]["jeitos"]["neutra"]["frases"]
        antes, meio, depois = (f["frase"] for f in frases)
        self.assertEqual(meio["t"], "Five six seven eight")
        self.assertGreaterEqual(meio["a"], antes["b"])
        self.assertLessEqual(meio["b"], depois["a"])

    def test_alinhamento_que_nao_bate_com_o_roteiro_fecha_a_pagina(self):
        def torto(texto, jeito, destino):
            return test_apoio.sintetizar_falso(texto + " extra", jeito, destino)

        with tempfile.TemporaryDirectory() as pasta:
            resultado = preparado(pasta, torto)
        self.assertFalse(resultado["conferida"])
        self.assertIn("não batem", resultado["trechos"][0]["falhas"][0])

    def test_ponta_de_frase_dentro_da_fala_fecha_a_pagina(self):
        def colado(texto, jeito, destino):
            return test_apoio.falar(texto.replace(".", "").split(), destino, vale=0.0)

        with tempfile.TemporaryDirectory() as pasta:
            resultado = preparado(pasta, colado)
        self.assertFalse(resultado["conferida"])
        self.assertIn("ponta de frase", resultado["trechos"][0]["falhas"][0])

    def test_com_vale_entre_as_palavras_nenhuma_fatia_sai_ligada(self):
        with tempfile.TemporaryDirectory() as pasta:
            resultado = preparado(pasta)
        self.assertTrue(resultado["conferida"])
        self.assertTrue(all(not p["ligada"] for p in resultado["trechos"][0]["jeitos"]["neutra"]["frases"][0]["palavras"]))


class TesteDaConferencia(unittest.TestCase):
    def test_corte_adulterado_reprova_a_conferencia_independente(self):
        with tempfile.TemporaryDirectory() as pasta:
            resultado = copy.deepcopy(preparado(pasta))
            frase = resultado["trechos"][0]["jeitos"]["neutra"]["frases"][0]
            frase["palavras"][1]["a"] += 0.12
            falhas = conferencia.conferir(resultado, pasta)
        self.assertTrue(any("não é um corte conferido" in f for f in falhas))

    def test_falta_de_fatia_ou_de_jeito_ou_de_audio_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            resultado = copy.deepcopy(preparado(pasta))
            trecho = resultado["trechos"][0]
            trecho["jeitos"]["neutra"]["frases"][0]["fortes"] = []
            del trecho["jeitos"]["emotiva"]
            os.remove(os.path.join(pasta, "audio", trecho["jeitos"]["enfatica"]["audio"]))
            falhas = conferencia.conferir(resultado, pasta)
        textos = " | ".join(falhas)
        self.assertIn("falta a fatia fortes", textos)
        self.assertIn("falta o jeito emotiva", textos)
        self.assertIn("não existe", textos)

    def test_ensaio_vazio_nao_abre(self):
        self.assertEqual(conferencia.conferir({"trechos": []}, "/x"), ["o ensaio não tem nenhum trecho"])


class TesteDosJeitos(unittest.TestCase):
    def test_jeitos_com_duracao_e_energia_diferentes_sao_distintos(self):
        a = {"duracao_s": 5.0, "energia_db": -20.0, "tom_hz": 120.0}
        b = {"duracao_s": 3.5, "energia_db": -16.0, "tom_hz": 150.0}
        d = jeitos.diferenca(a, b)
        self.assertEqual(d, {"duracao_pct": 30.0, "energia_db": 4.0, "tom_st": 3.9})
        self.assertTrue(jeitos.distinto(d))

    def test_jeitos_quase_iguais_nao_sao_distintos(self):
        a = {"duracao_s": 5.0, "energia_db": -20.0, "tom_hz": 120.0}
        b = {"duracao_s": 4.9, "energia_db": -19.8, "tom_hz": 121.0}
        self.assertFalse(jeitos.distinto(jeitos.diferenca(a, b)))

    def test_so_uma_medida_acima_do_minimo_nao_basta(self):
        self.assertFalse(jeitos.distinto({"duracao_pct": 40.0, "energia_db": 0.1, "tom_st": 0.1}))

    def test_limiares_dos_jeitos_estao_no_arquivo_e_o_json_e_valido(self):
        self.assertEqual(set(config.JEITOS), {"neutra", "enfatica", "emotiva"})
        json.dumps(config.LIMIARES)


if __name__ == "__main__":
    unittest.main()
