import copy
import re
import tempfile
import unittest
from pathlib import Path

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.pecas_de_um_video import escolher, falado, quadro, sincronia, textos

FICHA = {"titulo": "A long talk", "resumo": "What it is about.", "autor": "NASA", "licenca": "Public domain", "endereco": "https://example.org/a", "link": "https://example.org/a", "idioma": "en", "hashtags": ["space", "nasa"]}


def fala(*partes):
    palavras, t = [], 0.0
    for texto, pausa in partes:
        for p in texto.split():
            palavras.append({"palavra": p, "inicio": round(t, 3), "fim": round(t + 0.35, 3)})
            t += 0.4
        t += pausa
    return palavras


def corrida(n):
    return " ".join(["word"] * (n - 1)) + " end."


ABERTURA = "Why did you never sleep up there?"
CONVERSA = fala(("Welcome everyone here.", 0.8), *[parte for _ in range(4) for parte in ((ABERTURA, 0.2), (corrida(60), 0.2), ("And that was it.", 0.9))])


def cortes(n=3, **mais):
    return [{"nome": f"corte-{k + 1}", "inicio": 20.0 + 60 * k, "fim": 50.0 + 60 * k, "titulo": f"Idea number {k + 1}", "resumo": "Short and clear.", "hashtags": [], **mais} for k in range(n)]


class TestSincronia(unittest.TestCase):
    def test_mede_a_fala_que_cai_no_silencio(self):
        palavras = [{"palavra": "a", "inicio": 0.0, "fim": 1.0}, {"palavra": "b", "inicio": 1.0, "fim": 2.0}]
        self.assertEqual(sincronia.fala_no_silencio(palavras, [(1.5, 4.0)]), 0.25)
        self.assertEqual(sincronia.problemas(0.0), [])
        self.assertIn("fora de sincronia", sincronia.problemas(0.25)[0])


class TestTranscricao(unittest.TestCase):
    def test_srt_vira_palavras_com_tempo(self):
        ps = falado.de_legenda("1\n00:00:01,000 --> 00:00:03,000\nOne <i>two</i>\n\n2\n00:00:03,000 --> 00:00:04,000\nthree.\n")
        self.assertEqual([p["palavra"] for p in ps], ["One", "two", "three."])
        self.assertEqual((ps[0]["inicio"], ps[1]["fim"], ps[2]["inicio"]), (1.0, 3.0, 3.0))

    def test_vtt_que_repete_a_linha_nao_duplica(self):
        ps = falado.de_legenda("WEBVTT\n\n00:01.000 --> 00:02.000\nfirst line\n\n00:02.000 --> 00:03.000\nfirst line\nsecond line\n")
        self.assertEqual(" ".join(p["palavra"] for p in ps), "first line second line")

    def test_marcas_de_som_e_de_quem_fala_saem(self):
        ps = falado.de_legenda("1\n00:00:01,000 --> 00:00:03,000\n>> Good morning. [ LAUGHTER ]\n")
        self.assertEqual([p["palavra"] for p in ps], ["Good", "morning."])

    def test_legenda_toda_em_maiusculas_vira_frase(self):
        ps = falado.de_legenda("1\n00:00:01,000 --> 00:00:03,000\nWOW, I THINK I'M HERE. IT IS.\n")
        self.assertEqual(" ".join(p["palavra"] for p in ps), "Wow, I think I'm here. It is.")

    def test_hifen_solto_volta_para_a_palavra(self):
        ps = falado.colar_hifen([{"palavra": "off", "inicio": 1, "fim": 2}, {"palavra": "-duty", "inicio": 2, "fim": 3}])
        self.assertEqual(ps, [{"palavra": "off-duty", "inicio": 1, "fim": 3}])

    def test_json_do_whisper(self):
        ps = falado.de_json({"segments": [{"words": [{"word": " Hi", "start": 1, "end": 2}]}]})
        self.assertEqual(ps, [{"palavra": "Hi", "inicio": 1.0, "fim": 2.0}])

    def test_json_sem_tempo_e_recusado(self):
        with self.assertRaises(falado.ErroDePecas):
            falado.de_json([{"palavra": "Hi"}])


class TestEscolha(unittest.TestCase):
    def setUp(self):
        self.fs = escolher.frases(CONVERSA)

    def test_todo_corte_abre_com_gancho_e_cabe_no_tempo(self):
        postos, _ = escolher.escolher(self.fs, "en", 4)
        self.assertEqual(len(postos), 4)
        for c in postos:
            self.assertEqual(c["abre"], ABERTURA)
            self.assertTrue(20 <= c["fim"] - c["inicio"] <= 58)
        self.assertTrue(all(a["fim"] <= b["inicio"] for a, b in zip(postos, postos[1:])))

    def test_recusa_abertura_que_depende_do_antes(self):
        i = next(k for k, f in enumerate(self.fs) if f["texto"].startswith("And that"))
        self.assertTrue(any("depende" in p for p in escolher.problemas(self.fs, i, i + 2, "en")))

    def test_limites_de_duracao(self):
        curtas = escolher.frases(fala(("Hello there my friend.", 0.1), (corrida(30), 0.1)))
        self.assertTrue(any("precisa ter de" in p for p in escolher.problemas(curtas, 1, 1, "en")))
        longas = escolher.frases(fala(("Hello there my friend.", 0.1), ("Word " + corrida(150), 0.1)))
        self.assertTrue(any("precisa ter de" in p for p in escolher.problemas(longas, 1, 1, "en")))

    def test_recusa_pausa_longa_no_meio(self):
        fs = escolher.frases(fala(("My first idea is simple.", 5), ("My " + corrida(60), 0.5)))
        self.assertTrue(any("pausa" in p for p in escolher.problemas(fs, 0, 1, "en")))

    def test_recusa_frase_sem_fim(self):
        fs = escolher.frases(fala(("My " + corrida(60), 0.1), ("then it stops", 3), ("Next one.", 0)))
        self.assertIn("acaba no meio de uma frase", escolher.problemas(fs, 0, 1, "en"))
        self.assertIn("começa no meio de uma frase", escolher.problemas(fs, 2, 2, "en"))

    def test_correcao_a_mao_fora_de_uma_frase_e_recusada(self):
        self.assertTrue(escolher.encaixar(self.fs, {"inicio": self.fs[1]["inicio"] + 1.2, "fim": self.fs[2]["fim"]}, "en")[2])
        self.assertFalse(escolher.encaixar(self.fs, {"inicio": self.fs[1]["inicio"] + 0.2, "fim": self.fs[2]["fim"]}, "en")[2])

    def test_recusa_fim_em_pergunta(self):
        fs = escolher.frases(fala(("My " + corrida(60), 0.1), ("And what now?", 0.5)))
        self.assertIn("acaba numa pergunta sem resposta", escolher.problemas(fs, 0, 1, "en"))

    def test_muleta_sai_da_abertura(self):
        fs = escolher.frases(fala(("He laughed.", 0.3), ("Okay, well, the first thing I do is sleep.", 0.5)))
        self.assertEqual([f["texto"] for f in fs], ["He laughed.", "Okay, well,", "The first thing I do is sleep."])
        self.assertTrue(fs[1]["inteira"])

    def test_janela_nao_pega_a_palavra_vizinha(self):
        inicio, fim = escolher.janela(self.fs, 1, 2)
        self.assertGreaterEqual(inicio, self.fs[0]["fim"])
        self.assertLessEqual(fim, self.fs[3]["inicio"])

    def test_poucos_trechos_e_erro(self):
        with self.assertRaises(falado.ErroDePecas):
            escolher.escolher(self.fs[:3], "en", 3)


class TestQuadro(unittest.TestCase):
    SONDA = {"largura": 1920, "altura": 1080}

    def test_recorte_e_vertical_e_fica_dentro(self):
        for centro in (0.0, 0.5, 1.0):
            c = quadro.recorte(1920, 1080, centro)
            self.assertAlmostEqual(c["w"] / c["h"], 9 / 16, places=2)
            self.assertTrue(0 <= c["x"] <= 1920 - c["w"])

    def test_segue_o_rosto_e_ignora_engano_isolado(self):
        achados = [(k, 0.60, 0.68) for k in range(10)] + [(3, 0.1, 0.2)]
        lugar = quadro.enquadrar(achados, self.SONDA)
        self.assertAlmostEqual(lugar["centro"], 0.64)
        self.assertEqual((lugar["rostos"], lugar["fora"]), (10, 0))

    def test_rosto_que_nao_cabe_e_contado(self):
        achados = [(k, 0.1, 0.45) for k in range(5)]
        self.assertEqual(quadro.enquadrar(achados, self.SONDA)["fora"], 5)

    def test_sem_rosto_avisa(self):
        self.assertIn("confira", quadro.enquadrar([], self.SONDA)["modo"])


class TestTextos(unittest.TestCase):
    def test_seis_redes_dentro_do_limite(self):
        with tempfile.TemporaryDirectory() as pasta:
            feitas, achados = textos.escrever(FICHA, cortes(), Path(pasta))
            self.assertEqual(sorted(p.stem for p in Path(pasta).iterdir()), sorted(textos.REDES))
        self.assertEqual(achados, [])
        self.assertTrue(all(p["titulo"].endswith("#Shorts") for p in feitas["shorts"]))

    def test_x_encurta_o_resumo_e_guarda_o_link(self):
        texto = textos.x(FICHA, cortes(resumo="palavra " * 100), textos.FRASES["en"])[0]["texto"]
        self.assertLessEqual(textos.tamanho_no_x(texto), 280)
        self.assertTrue(texto.endswith(FICHA["link"]))

    def test_link_pesa_23_no_x(self):
        self.assertEqual(textos.tamanho_no_x("a https://example.org/" + "b" * 90), 25)

    def test_texto_grande_demais_e_acusado(self):
        self.assertTrue(textos.problemas("x", {"texto": "a" * 281}))
        self.assertTrue(textos.problemas("shorts", {"titulo": "a" * 101, "texto": "b"}))

    def test_capitulos_comecam_no_zero(self):
        linhas = textos.capitulos(FICHA, cortes(), textos.FRASES["en"]).split("\n")
        self.assertEqual(linhas[0], "00:00 Start")
        self.assertEqual(linhas[1], "00:20 Idea number 1")
        self.assertEqual(textos.capitulos(FICHA, cortes()[::-1], textos.FRASES["en"]).split("\n"), linhas)


@exige_numpy
class TestComando(unittest.TestCase):
    def test_legenda_cabe_e_acompanha_a_fala(self):
        from scripts.video.pecas_de_um_video import legenda

        ps = escolher.frases(CONVERSA)[1]["palavras"]
        ass, maior = legenda.montar(ps, ps[0]["inicio"], ps[-1]["fim"] + 0.4)
        self.assertLessEqual(maior, legenda.LARGURA_DA_LINHA)
        ditas = re.sub(r"\{[^}]*\}", "", " ".join(x.split(",,0,0,0,,")[1] for x in ass.splitlines() if x.startswith("Dialogue")))
        self.assertEqual(ditas, ABERTURA)
        self.assertIn("Dialogue: 0,0:00:00.00", ass)

    def test_legenda_fora_da_area_segura_e_acusada(self):
        from scripts.video.pecas_de_um_video import render

        self.assertEqual(render.fora_da_area((200, 900, 1300, 1420)), [])
        self.assertTrue(render.fora_da_area((200, 1000, 1300, 1420)))
        self.assertTrue(render.fora_da_area((200, 900, 1300, 1700)))
        self.assertTrue(render.fora_da_area(None))

    def test_taxa_respeita_o_teto_de_tamanho(self):
        from scripts.video.pecas_de_um_video import render

        kbps = render.taxa(200, 50)
        self.assertLessEqual((kbps + render.SOM_KBPS) * 200 / 8000, 50)

    def test_corte_repetido_e_recusado(self):
        from scripts.video.pecas_de_um_video import __main__ as comando

        fs = escolher.frases(CONVERSA)
        dados = comando.nova_escolha(fs, "en", 3)
        self.assertEqual(len(comando.planejar(copy.deepcopy(dados), fs, "en")), 3)
        dados["cortes"][1].update({"inicio": dados["cortes"][0]["inicio"], "fim": dados["cortes"][0]["fim"]})
        with self.assertRaisesRegex(falado.ErroDePecas, "repetem"):
            comando.planejar(dados, fs, "en")


if __name__ == "__main__":
    unittest.main()
