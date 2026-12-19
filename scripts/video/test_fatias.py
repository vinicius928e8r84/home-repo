import array
import json
import math
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import fatias, fatias_corte, fatias_gerar, fatias_sintese

TEXTO = "Okay, the answer is here and now."
PALAVRAS = TEXTO.split()
TAXA = 16000


def gravar_json(caminho, conteudo):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(conteudo, arquivo)


def ler_json(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def tocar(caminho):
    with open(caminho, "wb"):
        pass


def frase(**mudancas):
    n = len(PALAVRAS)
    ps = [{"t": p, "inicio": 0.1 + i * 0.3, "fim": 0.35 + i * 0.3} for i, p in enumerate(PALAVRAS)]
    cortes = [0.0] + [round((ps[i - 1]["fim"] + ps[i]["inicio"]) / 2, 3) for i in range(1, n)] + [2.5]
    base = {
        "id": "c10-p1-f1", "audio": "voz/a.mp3", "texto": TEXTO, "palavras": ps, "cortes": cortes, "fortes": [2],
        "whisper": [dict(p) for p in ps],
        "mapa": {"blocos": ["Okay,", "the answer is here and now."]},
        "jeitos": {"neutra": "voz/n.mp3", "enfatica": "voz/e.mp3", "emotiva": "voz/m.mp3"},
    }
    base.update(mudancas)
    if "fatias" not in mudancas:
        try:
            base["fatias"] = fatias_gerar.gerar(base)
        except IndexError:
            base["fatias"] = {}
    return base


def sinal_de(f, nivel_do_vao_db=None, duracao=2.6):
    amostras = array.array("h", bytes(2 * int(duracao * TAXA)))
    for p in f["palavras"]:
        for k in range(int(p["inicio"] * TAXA), int(p["fim"] * TAXA)):
            amostras[k] = int(8000 * math.sin(2 * math.pi * 200 * k / TAXA))
    if nivel_do_vao_db is not None:
        pico = int(32768 * 10 ** (nivel_do_vao_db / 20) * math.sqrt(2))
        for k in range(len(amostras)):
            if amostras[k] == 0:
                amostras[k] = int(pico * math.sin(2 * math.pi * 90 * k / TAXA))
    return amostras, TAXA


def dados(*frases, cena=10):
    return {"cenas": [{"cena": cena, "pontos": [{"frases": list(frases)}]}]}


class Fatias(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.pasta, "voz", "fatias"))
        for nome in ("a", "n", "e", "m"):
            tocar(os.path.join(self.pasta, "voz", nome + ".mp3"))

    def achados(self, f, esperadas=None, sinal=None):
        esperadas = esperadas or [(10, "c10-p1", TEXTO)]
        return fatias.conferir(dados(f), esperadas, self.pasta, sinal or (lambda caminho: sinal_de(frase())))

    def test_frase_completa_passa(self):
        self.assertEqual(self.achados(frase()), [])

    def test_gerar_traz_palavra_trios_bloco_frase_e_fortes(self):
        g = fatias_gerar.gerar(frase())
        self.assertEqual([len(g[k]) for k in ("palavra", "trios", "bloco", "frase", "fortes")], [7, 2, 2, 1, 1])
        self.assertEqual((g["bloco"][0]["de"], g["bloco"][0]["ate"]), (0, 1))

    def test_trio_sobrando_com_uma_palavra_gruda_no_anterior(self):
        self.assertEqual(fatias_gerar.trios(7), [[0, 3], [3, 7]])
        self.assertEqual(fatias_gerar.trios(6), [[0, 3], [3, 6]])

    def test_mutante_faltou_a_cena_12_e_dita(self):
        achados = fatias.conferir(dados(frase()), [(10, "c10-p1", TEXTO), (12, "c12-p1", "Other.")], self.pasta, lambda caminho: sinal_de(frase()))
        self.assertEqual([a.detalhe[:16] for a in achados], ["faltou a cena 12"])

    def test_mutante_sem_audio_reprova(self):
        self.assertIn("sem o áudio modelo", self.achados(frase(audio="voz/nao.mp3"))[0].detalhe)

    def test_mutante_sem_tempo_das_palavras_reprova(self):
        self.assertIn("sem o tempo", self.achados(frase(palavras=[]))[0].detalhe)

    def test_mutante_sem_o_tempo_do_whisper_reprova(self):
        self.assertIn("sem o tempo do Whisper", self.achados(frase(whisper=[]))[0].detalhe)

    def test_mutante_sem_as_fatias_gravadas_reprova(self):
        f = frase()
        del f["fatias"]
        self.assertIn("sem as fatias gravadas", self.achados(f)[0].detalhe)

    def test_mutante_corte_a_mais_de_40_ms_dentro_da_palavra_reprova_mesmo_em_silencio(self):
        f = frase()
        f["fatias"]["palavra"][2]["fim"] = f["whisper"][2]["fim"] - 0.05
        silencio = f["whisper"][2]["inicio"] + 0.1
        sinal = sinal_de(f)
        for k in range(int((silencio - 0.05) * TAXA), int((silencio + 0.05) * TAXA)):
            sinal[0][k] = 0
        self.assertIn("dentro de uma palavra", self.achados(f, sinal=lambda c: sinal)[0].detalhe)

    def test_corte_a_menos_de_40_ms_da_borda_da_palavra_passa(self):
        f = frase()
        corte = f["whisper"][2]["fim"] - 0.03
        f["fatias"]["palavra"][2]["fim"] = corte
        sinal = sinal_de(f)
        for k in range(int((corte - 0.02) * TAXA), int((corte + 0.02) * TAXA)):
            sinal[0][k] = 0
        self.assertEqual(self.achados(f, sinal=lambda c: sinal), [])

    def test_mutante_corte_em_voz_no_vao_reprova_por_25_db(self):
        self.assertEqual(self.achados(frase(), sinal=lambda c: sinal_de(frase(), nivel_do_vao_db=-45)), [])
        achados = self.achados(frase(), sinal=lambda c: sinal_de(frase(), nivel_do_vao_db=-25))
        self.assertIn("abaixo da fala", achados[0].detalhe)

    def test_a_fatia_propria_passa_quando_o_audio_dela_tem_silencio_nas_pontas(self):
        f = frase(cortes=frase()["cortes"])
        g = fatias_gerar.gerar(f, {0, 1, 2, 3, 5, 6, 7}, lambda texto: ("voz/fatias/x.mp3", 1.0))
        self.assertTrue(g["palavra"][3]["audio"])
        f["fatias"] = g
        arquivo = os.path.join(self.pasta, "voz/fatias/x.mp3")
        tocar(arquivo)
        gravar_json(arquivo + ".json", {"whisper": [{"t": "is", "inicio": 0.3, "fim": 0.6}]})
        clip = (array.array("h", [int(8000 * math.sin(k / 3)) if 4800 <= k < 9600 else 0 for k in range(TAXA)]), TAXA)
        sinal = lambda caminho: clip if caminho.endswith("x.mp3") else sinal_de(frase())
        self.assertEqual(self.achados(f, sinal=sinal), [])
        clip[0][0:200] = array.array("h", [8000] * 200)
        self.assertIn("começo do áudio não está em silêncio", self.achados(f, sinal=sinal)[0].detalhe)

    def test_a_fatia_propria_sem_o_whisper_reprova(self):
        f = frase()
        f["fatias"] = fatias_gerar.gerar(f, {0, 1, 2, 3, 5, 6, 7}, lambda texto: ("voz/fatias/x.mp3", 1.0))
        tocar(os.path.join(self.pasta, "voz/fatias/x.mp3"))
        self.assertIn("ainda não passou pelo Whisper", self.achados(f)[0].detalhe)

    def test_a_fatia_propria_com_o_audio_apagado_reprova(self):
        f = frase()
        f["fatias"] = fatias_gerar.gerar(f, {0, 1, 2, 3, 5, 6, 7}, lambda texto: ("voz/fatias/x.mp3", 1.0))
        self.assertIn("não existe", self.achados(f)[0].detalhe)

    def test_frase_do_mapa_que_junta_duas_do_dados_passa(self):
        outra = frase(id="c10-p1-f2", texto="Second one is here.", palavras=frase()["palavras"][:4], cortes=frase()["cortes"][:5], whisper=frase()["whisper"][:4], mapa={"blocos": ["Second one is here."]})
        achados = fatias.conferir(dados(frase(), outra), [(10, "c10-p1", TEXTO + " Second one is here.")], self.pasta, lambda caminho: sinal_de(frase()))
        self.assertEqual(achados, [])

    def test_frase_com_o_mesmo_corte_dos_dois_lados_de_uma_palavra_reprova(self):
        cortes = frase()["cortes"]
        cortes[3] = cortes[2]
        self.assertIn("cortes não separam", self.achados(frase(cortes=cortes))[0].detalhe)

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
        sem_fatias = frase()
        del sem_fatias["fatias"]
        gravar_json(caminho, dados(sem_fatias))
        gravar_json(mapa, [{"cena": 10, "pontos": [{"modelo": [TEXTO], "ponte": None}]}])
        with mock.patch("sys.stdout"), mock.patch.object(fatias_corte, "sinal_do_audio", lambda c: sinal_de(frase())):
            self.assertEqual(fatias.main([caminho, "--mapa", mapa, "--gravar"]), 0)
        self.assertEqual(len(ler_json(caminho)["cenas"][0]["pontos"][0]["frases"][0]["fatias"]["palavra"]), 7)

    def test_gravar_com_sintetizar_faz_audio_proprio_so_da_fatia_sem_vao_limpo(self):
        caminho, mapa = os.path.join(self.pasta, "dados.json"), os.path.join(self.pasta, "mapa.json")
        sem_fatias = frase()
        del sem_fatias["fatias"]
        pedidos = []

        def sintetizar(texto, pasta, voz, velocidade):
            pedidos.append((texto, voz, velocidade))
            tocar(os.path.join(pasta, "voz/fatias/y.mp3"))
            return "voz/fatias/y.mp3"

        gravar_json(caminho, {**dados(sem_fatias), "voz": "en-US-AndrewNeural", "velocidade": "-20%"})
        gravar_json(mapa, [{"cena": 10, "pontos": [{"modelo": [TEXTO], "ponte": None}]}])
        com_ruido = sinal_de(frase())
        for k in range(int(0.66 * TAXA), int(0.69 * TAXA)):
            com_ruido[0][k] = 9000
        with mock.patch("sys.stdout"), mock.patch.object(fatias_corte, "sinal_do_audio", lambda c: com_ruido), mock.patch.object(fatias_sintese, "sintetizar", sintetizar):
            fatias.main([caminho, "--mapa", mapa, "--gravar", "--sintetizar"])
        gravado = ler_json(caminho)["cenas"][0]["pontos"][0]["frases"][0]["fatias"]
        com_audio = [(f["de"], f["ate"]) for g in gravado.values() for f in g if f.get("audio")]
        self.assertEqual(sorted(com_audio)[:2], [(1, 2), (2, 3)])
        self.assertNotIn((0, 1), com_audio)
        self.assertEqual(pedidos[0][1:], ("en-US-AndrewNeural", "-20%"))


@unittest.skipUnless(os.path.isfile("/home/factory/video-dados/treino-v2/dados.json"), "dados reais só existem na VPS")
class DadosReais(unittest.TestCase):
    PASTA = "/home/factory/video-dados/treino-v2"

    def setUp(self):
        try:
            __import__("parselmouth")
        except ImportError:
            self.skipTest("sem parselmouth")
        with open(os.path.join(self.PASTA, "dados.json"), encoding="utf-8") as arquivo:
            self.frases = [f for _, f in fatias._frases(json.load(arquivo)) if f.get("whisper")]
        if not self.frases:
            self.skipTest("o dados.json real ainda não tem o campo whisper")

    def test_mutante_do_revisor_corte_no_ponto_mais_baixo_dentro_da_palavra_reprova_em_224_de_225(self):
        from scripts.video import acustica, audio

        feitos, vivos = 0, []
        for f in self.frases:
            sinal = fatias_corte.sinal_do_audio(os.path.join(self.PASTA, f["audio"]))
            with audio.pasta_de_trabalho() as pasta:
                wav = audio.extrair(os.path.join(self.PASTA, f["audio"]), os.path.join(pasta, "f.wav"), faixa=0)
                curvas = acustica.curvas(acustica.carregar_som(wav))
            for i in range(1, len(f["palavras"])):
                w = f["palavras"][i]
                if w["fim"] - w["inicio"] < 0.25:
                    continue
                miolo = [(v, t) for t, v in zip(curvas["energia_t"], curvas["energia_db"]) if w["inicio"] + 0.3 * (w["fim"] - w["inicio"]) <= t <= w["fim"] - 0.3 * (w["fim"] - w["inicio"])]
                if not miolo or min(miolo)[1] >= f["cortes"][i + 1]:
                    continue
                feitos += 1
                mutante = dict(f, cortes=[*f["cortes"][:i], min(miolo)[1], *f["cortes"][i + 1:]])
                if i not in fatias_corte.cortes_em_voz(mutante, sinal):
                    vivos.append((f["id"], i))
        self.assertGreaterEqual(feitos, 200)
        self.assertEqual(vivos, [("c9-p1-f1", 12)], "o único mutante que passa cai a 6 ms da borda de 'Chrome' no Whisper, num vão 35 dB abaixo da fala: é um corte limpo de verdade")


if __name__ == "__main__":
    unittest.main()
