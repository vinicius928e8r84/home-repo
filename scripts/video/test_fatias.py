import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import fatias

TEXTO = "Okay, the answer is here and now."
PALAVRAS = TEXTO.split()


def frase(**mudancas):
    n = len(PALAVRAS)
    ps = [{"t": p, "inicio": 0.1 + i * 0.3, "fim": 0.35 + i * 0.3} for i, p in enumerate(PALAVRAS)]
    cortes = [0.0] + [round((ps[i - 1]["fim"] + ps[i]["inicio"]) / 2, 3) for i in range(1, n)] + [2.5]
    base = {
        "id": "c10-p1-f1", "audio": "voz/a.mp3", "texto": TEXTO, "palavras": ps, "cortes": cortes, "fortes": [2],
        "mapa": {"blocos": ["Okay,", "the answer is here and now."]},
        "jeitos": {"neutra": "voz/n.mp3", "enfatica": "voz/e.mp3", "emotiva": "voz/m.mp3"},
    }
    return {**base, **mudancas}


def dados(*frases, cena=10):
    return {"cenas": [{"cena": cena, "pontos": [{"frases": list(frases)}]}]}


class Fatias(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.pasta, "voz"))
        for nome in ("a", "n", "e", "m"):
            open(os.path.join(self.pasta, "voz", nome + ".mp3"), "wb").close()

    def achados(self, f, esperadas=None):
        esperadas = esperadas or [(10, "c10-p1", TEXTO)]
        return fatias.conferir(dados(f), esperadas, self.pasta)

    def test_frase_completa_passa(self):
        self.assertEqual(self.achados(frase()), [])

    def test_gerar_traz_palavra_trios_bloco_frase_e_fortes(self):
        g = fatias.gerar(frase())
        self.assertEqual([len(g[k]) for k in ("palavra", "trios", "bloco", "frase", "fortes")], [7, 2, 2, 1, 1])
        self.assertEqual((g["bloco"][0]["de"], g["bloco"][0]["ate"]), (0, 1))

    def test_trio_sobrando_com_uma_palavra_gruda_no_anterior(self):
        self.assertEqual(fatias.trios(7), [[0, 3], [3, 7]])
        self.assertEqual(fatias.trios(6), [[0, 3], [3, 6]])

    def test_mutante_faltou_a_cena_12_e_dita(self):
        achados = fatias.conferir(dados(frase()), [(10, "c10-p1", TEXTO), (12, "c12-p1", "Other.")], self.pasta)
        self.assertEqual([a.detalhe[:16] for a in achados], ["faltou a cena 12"])

    def test_mutante_duas_frases_no_mesmo_audio_reprova_o_ouvir_frase_por_frase(self):
        g = fatias.gerar(frase())
        self.assertTrue(all(0 <= f["ini"] < f["fim"] <= frase()["cortes"][-1] for tipo in g.values() for f in tipo))
        outra = frase(id="c10-p1-f2", texto="Other words.")
        achados = fatias.conferir(dados(frase(), outra), [(10, "c10-p1", TEXTO)], self.pasta)
        self.assertIn("o mesmo áudio", " ".join(a.detalhe for a in achados))

    def test_mutante_sem_audio_reprova(self):
        self.assertIn("sem o áudio modelo", self.achados(frase(audio="voz/nao.mp3"))[0].detalhe)

    def test_mutante_sem_tempo_das_palavras_reprova(self):
        self.assertIn("sem o tempo", self.achados(frase(palavras=[]))[0].detalhe)

    def test_mutante_corte_que_parte_palavra_reprova(self):
        cortes = frase()["cortes"]
        cortes[3] = frase()["palavras"][3]["inicio"] + 0.1
        self.assertIn("parte a palavra", self.achados(frase(cortes=cortes))[0].detalhe)

    def test_mutante_corte_fora_de_ordem_reprova(self):
        cortes = frase()["cortes"]
        cortes[2], cortes[3] = cortes[3], cortes[2]
        self.assertIn("cortes não separam", self.achados(frase(cortes=cortes))[0].detalhe)

    def test_mutante_cortes_faltando_reprova(self):
        self.assertIn("cortes não separam", self.achados(frase(cortes=frase()["cortes"][:-1]))[0].detalhe)

    def test_mutante_sem_um_dos_tres_jeitos_reprova(self):
        achados = self.achados(frase(jeitos={"neutra": "voz/n.mp3", "enfatica": "voz/e.mp3"}))
        self.assertIn("sem o jeito emotiva", achados[0].detalhe)

    def test_mutante_sem_palavra_forte_reprova(self):
        self.assertIn("fatia 5", self.achados(frase(fortes=[]))[0].detalhe)

    def test_frase_do_mapa_fora_do_dados_reprova(self):
        self.assertIn("fora do dados.json", self.achados(frase(), [(10, "c10-p2", "Something else.")])[0].detalhe)

    def test_gravar_poe_as_fatias_no_arquivo(self):
        caminho, mapa = os.path.join(self.pasta, "dados.json"), os.path.join(self.pasta, "mapa.json")
        json.dump(dados(frase()), open(caminho, "w"))
        json.dump([{"cena": 10, "pontos": [{"modelo": [TEXTO], "ponte": None}]}], open(mapa, "w"))
        with mock.patch("sys.stdout"):
            self.assertEqual(fatias.main([caminho, "--mapa", mapa, "--gravar"]), 0)
        self.assertEqual(len(json.load(open(caminho))["cenas"][0]["pontos"][0]["frases"][0]["fatias"]["palavra"]), 7)


if __name__ == "__main__":
    unittest.main()
