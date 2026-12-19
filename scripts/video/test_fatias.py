import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import fatias, fatias_corte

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


def curva(f, passo=0.01):
    tempos = [i * passo for i in range(int(2.6 / passo))]
    return tempos, [-20.0 if any(p["inicio"] <= t <= p["fim"] for p in f["palavras"]) else -70.0 for t in tempos]


def dados(*frases, cena=10):
    return {"cenas": [{"cena": cena, "pontos": [{"frases": list(frases)}]}]}


class Fatias(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.pasta, "voz"))
        for nome in ("a", "b", "n", "e", "m"):
            open(os.path.join(self.pasta, "voz", nome + ".mp3"), "wb").close()

    def achados(self, f, esperadas=None, energia=None):
        esperadas = esperadas or [(10, "c10-p1", TEXTO)]
        return fatias.conferir(dados(f), esperadas, self.pasta, energia or (lambda caminho: curva(frase())))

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
        achados = fatias.conferir(dados(frase()), [(10, "c10-p1", TEXTO), (12, "c12-p1", "Other.")], self.pasta, lambda caminho: curva(frase()))
        self.assertEqual([a.detalhe[:16] for a in achados], ["faltou a cena 12"])

    def test_mutante_duas_frases_no_mesmo_audio_reprova_o_ouvir_frase_por_frase(self):
        g = fatias.gerar(frase())
        self.assertTrue(all(0 <= f["ini"] < f["fim"] <= frase()["cortes"][-1] for tipo in g.values() for f in tipo))
        outra = frase(id="c10-p1-f2", texto="Other words.")
        achados = fatias.conferir(dados(frase(), outra), [(10, "c10-p1", TEXTO)], self.pasta, lambda caminho: curva(frase()))
        self.assertIn("o mesmo áudio", " ".join(a.detalhe for a in achados))

    def test_mutante_sem_audio_reprova(self):
        self.assertIn("sem o áudio modelo", self.achados(frase(audio="voz/nao.mp3"))[0].detalhe)

    def test_mutante_sem_tempo_das_palavras_reprova(self):
        self.assertIn("sem o tempo", self.achados(frase(palavras=[]))[0].detalhe)

    def test_mutante_corte_no_meio_da_palavra_reprova(self):
        cortes = frase()["cortes"]
        cortes[3] = frase()["palavras"][3]["inicio"] + 0.1
        self.assertIn("cai em áudio com voz", self.achados(frase(cortes=cortes))[0].detalhe)

    def test_corte_no_vale_dentro_do_limite_que_o_whisper_deu_passa(self):
        ps = frase()["palavras"]
        cortes = frase()["cortes"]
        cortes[3] = ps[3]["fim"] - 0.03
        tempos, db = curva(frase())
        db = [-70.0 if abs(t - cortes[3]) <= 0.02 else v for t, v in zip(tempos, db)]
        self.assertEqual(self.achados(frase(cortes=cortes), energia=lambda caminho: (tempos, db)), [])

    def test_mutante_vale_de_so_3_db_ainda_passa_e_de_20_db_reprova(self):
        cortes = frase()["cortes"]
        tempos, db = curva(frase())
        raso = [-67.0 if abs(t - cortes[3]) <= 0.01 else v for t, v in zip(tempos, db)]
        self.assertEqual(fatias_corte.cortes_em_voz(frase(), tempos, raso), [])
        fundo = [-50.0 if abs(t - cortes[3]) <= 0.01 else v for t, v in zip(tempos, db)]
        self.assertEqual(fatias_corte.cortes_em_voz(frase(), tempos, fundo), [3])

    def test_frase_do_mapa_que_junta_duas_do_dados_passa(self):
        outra = frase(audio="voz/b.mp3", texto="Second one is here.", palavras=frase()["palavras"][:4], cortes=frase()["cortes"][:5], mapa={"blocos": ["Second one is here."]})
        achados = fatias.conferir(dados(frase(), outra), [(10, "c10-p1", TEXTO + " Second one is here.")], self.pasta, lambda caminho: curva(frase()))
        self.assertEqual(achados, [])

    def test_frase_com_o_mesmo_corte_dos_dois_lados_de_uma_palavra_reprova(self):
        cortes = frase()["cortes"]
        cortes[3] = cortes[2]
        self.assertIn("cortes não separam", self.achados(frase(cortes=cortes))[0].detalhe)

    def test_cortes_reais_do_treino_v2_passam_e_o_mutante_no_meio_da_palavra_reprova(self):
        dados_reais = "/home/factory/video-dados/treino-v2/dados.json"
        try:
            __import__("parselmouth")
        except ImportError:
            self.skipTest("sem parselmouth")
        if not os.path.isfile(dados_reais):
            self.skipTest("dados reais só existem na VPS")
        pasta = os.path.dirname(dados_reais)
        reais = [f for _, f in fatias._frases(json.load(open(dados_reais))) if f.get("cortes")]
        for f in reais:
            tempos, db = fatias_corte.energia_do_audio(os.path.join(pasta, f["audio"]))
            self.assertEqual(fatias_corte.cortes_em_voz(f, tempos, db), [], f["id"])
        f = next(f for f in reais if f["id"] == "c10-p1-f1")
        tempos, db = fatias_corte.energia_do_audio(os.path.join(pasta, f["audio"]))
        p = f["palavras"][2]
        mutante = dict(f, cortes=[*f["cortes"][:2], max(zip(db, tempos), key=lambda x: x[0] if p["inicio"] <= x[1] <= p["fim"] else -999)[1], *f["cortes"][3:]])
        self.assertEqual(fatias_corte.cortes_em_voz(mutante, tempos, db), [2])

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
        with mock.patch("sys.stdout"), mock.patch.object(fatias_corte, "energia_do_audio", lambda c: curva(frase())):
            self.assertEqual(fatias.main([caminho, "--mapa", mapa, "--gravar"]), 0)
        self.assertEqual(len(json.load(open(caminho))["cenas"][0]["pontos"][0]["frases"][0]["fatias"]["palavra"]), 7)


if __name__ == "__main__":
    unittest.main()
