import contextlib
import importlib.util
import io
import json
import re
import tempfile
import unittest
from unittest import mock
from pathlib import Path

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o kit não é montado")

from PIL import Image

from scripts.video.prototipo_kit import marcas, montar
from scripts.video.prototipo_kit.termos import prova, termos

KIT = montar.ler_kit(montar.AQUI / "bloco_d.json")


def setUpModule():
    unittest.enterModuleContext(mock.patch.object(montar.pessoal, "dado", return_value="vps.tail000000.ts.net"))


def palavra(t, inicio):
    return {"t": t, "inicio": inicio, "fim": round(inicio + 0.3, 2)}


def frase(ident, texto, duracao=2.0):
    return {
        "id": ident,
        "audio": f"voz/{ident}.mp3",
        "texto": texto,
        "duracao": duracao,
        "palavras": [palavra(t, n * 0.5) for n, t in enumerate(texto.split())],
    }


def cena_modelo(dicas=()):
    return {
        "cena": 9,
        "titulo": "Run the skill",
        "tela": "VS Code",
        "pontos": [
            {
                "id": "c9-p1",
                "titulo": "Onde você está",
                "ideia": "Mostre a tela.",
                "instrucao": "",
                "reserva": "",
                "dicas": list(dicas),
                "frases": [frase("c9-p1-f1", "Okay, so I am back on my real repo."), frase("c9-p1-f2", "I am going down to Claude.")],
            }
        ],
    }


def cena_do_kit(linhas=None, ancoras=None, figura="vscode"):
    return {
        "cena": 9,
        "figura": figura,
        "onde": "canto",
        "antes": "abra",
        "entre": "limpe",
        "pinos": [[1, 100, 100]],
        "cobrir": [{"id": f"c9-k{n}", "ponto": "c9-p1", "texto": t} for n, t in enumerate(("Back on the repo", "Going down", "Claude"), 1)],
        "pontos": [
            {
                "id": "c9-p1",
                "rosto": "canto",
                "ancoras": ancoras or ["my real repo"],
                "faz": "mouse",
                "frases": [
                    {"id": "c9-p1-f1", "linhas": linhas or ["Ok^ay, so_<w>I'm *back", "on ~my *real r^epo. ↘ //"]},
                    {"id": "c9-p1-f2", "linhas": ["I'm g^onna go *down", "~to *Claude. ↘ / §1"]},
                ],
            }
        ],
    }


def tentativa(ident, estados, quando="2026-12-16T22:05:30+0100"):
    return {"frase": ident, "quando": quando, "palavras": [{"t": t, "estado": e, "dito": d} for t, e, d in estados]}


class Marcas(unittest.TestCase):
    def test_linha_separa_palavras_pausas_setas_e_pecas(self):
        itens = marcas.linha("~an(d)_I_<y>*ask ↗ // §2")
        self.assertEqual(marcas.palavras(itens), ["and", "I", "ask"])
        self.assertEqual(itens[0], {"t": "and", "p": [["", "an"], ["some", "d"]], "fraca": True})
        self.assertEqual(itens[1]["elo"], "")
        self.assertEqual((itens[2]["elo"], itens[2]["forte"]), ("y", True))
        self.assertEqual(itens[3:], [{"seta": "sobe"}, {"pausa": "longa"}, {"peca": 2}])

    def test_marcas_dentro_da_palavra(self):
        item = marcas.linha("del^e[t]e cu{t}")
        self.assertEqual(item[0]["p"], [["", "del"], ["tonica", "e"], ["flap", "t"], ["", "e"]])
        self.assertEqual(item[1]["p"], [["", "cu"], ["trava", "t"]])
        self.assertEqual(marcas.palavras(item), ["delete", "cut"])

    def test_linha_pode_comecar_ligada_a_anterior(self):
        self.assertEqual(marcas.linha("_in VS *Code,")[0], {"t": "in", "p": [["", "in"]], "elo": ""})

    def test_simples_devolve_o_texto_sem_marca(self):
        self.assertEqual(marcas.simples(["So_<w>I'm *back", "_in VS *Code, /"]), "So I'm back in VS Code,")

    def test_classes_de_cada_marca(self):
        self.assertEqual(marcas.classes(marcas.linha("~that_<ch>you del^e[t]e_it / jus(t) *now ↘")), {2, 3, 4, 5, 6, 7, 8, 9, 10, 11})
        self.assertEqual(marcas.classes(marcas.linha("plain words")), set())

    def test_marca_aberta_e_recusada(self):
        for ruim in ("jus(t", "del^", "wai{t", "~"):
            with self.assertRaises(marcas.MarcaInvalida):
                marcas.linha(ruim)


class Termos(unittest.TestCase):
    def test_trocada_pesa_mais_que_fraca_e_o_limite_vale(self):
        registro = [
            tentativa("c9-p1-f1", [("Okay,", "fraca", ""), ("repo.", "fraca", ""), ("back", "clara", ""), ("so", "trocada", "saw")]),
            tentativa("c9-p1-f1", [("repo.", "fraca", "")]),
            tentativa("c9-p1-f2", [("down", "trocada", "on"), ("Claude.", "trocada", "cloud")]),
        ]
        achados = termos(cena_modelo(), registro, limite=3)
        self.assertEqual([t["palavra"] for t in achados], ["down", "Claude", "repo"])
        self.assertEqual(achados[0]["prova"], "practice of Dec 16: heard as “on” in 1 of 1")
        self.assertEqual(achados[2]["prova"], "practice of Dec 16: unclear in 2 of 2")
        self.assertEqual((achados[0]["audio"], achados[0]["ini"], achados[0]["fim"]), ("voz/c9-p1-f2.mp3", 1.5, 1.8))

    def test_tentativa_de_outra_cena_nao_conta(self):
        self.assertEqual(termos(cena_modelo(), [tentativa("c10-p1-f1", [("repo.", "trocada", "ripple")])]), [])

    def test_dica_com_ouvido_entra_depois_do_registro(self):
        dicas = [
            {"word": "repo", "respell": "REE-poh", "tip": "Long ee. Heard as ripple 5 of 24 times on Dec 10."},
            {"word": "Claude", "respell": "KLAWD", "tip": "One syllable."},
        ]
        achados = termos(cena_modelo(dicas), [tentativa("c9-p1-f2", [("Claude.", "trocada", "cloud")])])
        self.assertEqual([t["palavra"] for t in achados], ["Claude", "repo"])
        self.assertEqual((achados[0]["respell"], achados[0]["tip"]), ("KLAWD", "One syllable"))
        self.assertEqual(achados[1]["tip"], "Long ee")
        self.assertEqual(achados[1]["prova"], "recording of Dec 10: heard as “ripple” in 5 of 24")

    def test_dica_extra_do_kit_cobre_palavra_sem_dica_no_treino(self):
        registro = [tentativa("c9-p1-f2", [("down", "trocada", "on")])]
        achado = termos(cena_modelo(), registro, {"down": {"respell": "DOWN", "tip": "clear d"}})[0]
        self.assertEqual((achado["respell"], achado["tip"]), ("DOWN", "clear d"))


class Montagem(unittest.TestCase):
    def test_diferencas_mostram_so_o_que_mudou(self):
        self.assertEqual(montar.diferencas("I will pick this one.", "I'm gonna pick this one."), [{"treino": "i will", "kit": "i'm gonna"}])
        self.assertEqual(montar.diferencas("Okay, here.", "okay here"), [])

    def test_cena_junta_kit_e_treino(self):
        pronta = montar.cena_do_kit(cena_do_kit(), cena_modelo(), ([], {}), None)
        ponto = pronta["pontos"][0]
        self.assertEqual((pronta["titulo"], pronta["primeira"], pronta["palavras"]), ("Run the skill", "c9-p1-f1", 15))
        self.assertEqual((ponto["titulo"], ponto["ideia"], pronta["tela"]), ("Onde você está", "Mostre a tela.", cena_modelo()["tela"]))
        em_ingles = cena_do_kit()
        em_ingles["tela"] = "Alt+Tab to VS Code."
        em_ingles["pontos"][0].update(titulo="Where you are", ideia="Show the screen.")
        pronta = montar.cena_do_kit(em_ingles, cena_modelo(), ([], {}), None)
        self.assertEqual((pronta["pontos"][0]["titulo"], pronta["pontos"][0]["ideia"], pronta["tela"]), ("Where you are", "Show the screen.", "Alt+Tab to VS Code."))
        self.assertEqual(ponto["frases"][0]["difere"], [{"treino": "i am", "kit": "i'm"}])
        self.assertEqual(ponto["frases"][1]["difere"], [{"treino": "i am going", "kit": "i'm gonna go"}])
        self.assertAlmostEqual(sum(ponto["frases"][0]["segundos"]), 2.0 + montar.FOLGA_S["longa"], places=1)

    def test_cena_so_com_texto_do_kit_tem_titulo_proprio_e_termos_proprios(self):
        cena = cena_do_kit()
        termo = {"frase": "c9-p1-f1", "audio": "voz/c9-novo.mp3", "ini": 0.1, "fim": 0.5, "palavra": "Okay", "texto": "Okay.", "respell": "oh-KAY", "tip": "", "prova": "new"}
        cena.update(titulo="Outro título", termos_do_kit=[termo])
        cena["pontos"][0].update(texto_do_kit=True, titulo="Novo", ideia="Nova ideia.")
        pronta = montar.cena_do_kit(cena, cena_modelo(), ([], {}), None)
        self.assertEqual((pronta["titulo"], pronta["termos"], "termos_do_kit" in pronta), ("Outro título", [termo], False))
        self.assertGreater(pronta["ppm_modelo"], 0)

    def test_linha_longa_e_recusada(self):
        with self.assertRaisesRegex(montar.KitInvalido, "passa de 5 palavras"):
            montar.cena_do_kit(cena_do_kit(linhas=["Okay, so I'm back on my real repo."]), cena_modelo(), ([], {}), None)

    def test_ancora_fora_do_treino_e_recusada(self):
        with self.assertRaisesRegex(montar.KitInvalido, "âncora"):
            montar.cena_do_kit(cena_do_kit(ancoras=["my fake repo"]), cena_modelo(), ([], {}), None)

    def test_frase_que_nao_e_do_treino_e_recusada(self):
        outra = cena_do_kit()
        outra["pontos"][0]["frases"].pop()
        with self.assertRaisesRegex(montar.KitInvalido, "frases do kit"):
            montar.cena_do_kit(outra, cena_modelo(), ([], {}), None)

    def test_peca_do_mapa_ganha_a_deixa_do_texto(self):
        mapa = {"pagina": "p2-c9.html", "inicio": "Título", "largura": 1920, "altura": 1080, "pecas": [{"nome": "Uma", "caixas": [[1, 2, 3, 4]]}, {"nome": "Duas", "caixas": [[5, 6, 7, 8]]}]}
        pronta = montar.cena_do_kit(cena_do_kit(figura="mapa"), cena_modelo(), ([], {}), mapa)
        self.assertEqual(pronta["mapa"]["pecas"][0], {"nome": "Uma", "caixas": [[1, 2, 3, 4]], "ponto": 1, "deixa": "to Claude."})
        self.assertEqual(pronta["mapa"]["pecas"][1], {"nome": "Duas", "caixas": [[5, 6, 7, 8]]})
        self.assertEqual((pronta["mapa"]["pagina"], pronta["mapa"]["inicio"]), ("p2-c9.html", "Título"))
        with self.assertRaisesRegex(montar.KitInvalido, "cena 9: não há página do mapa desta cena"):
            montar.cena_do_kit(cena_do_kit(figura="mapa"), cena_modelo(), ([], {}), None)

    def pastas(self, raiz, base):
        treino = raiz / "treino"
        (treino / "voz").mkdir(parents=True)
        (treino / "fontes").mkdir()
        for nome in montar.FONTES:
            (treino / "fontes" / nome).write_bytes(b"f")
        for ident in ("c9-p1-f1", "c9-p1-f2"):
            (treino / "voz" / f"{ident}.mp3").write_bytes(b"som")
        (treino / "dados.json").write_text(json.dumps({"voz": "v", "cenas": [cena_modelo()]}), "utf-8")
        (treino / "tentativas.jsonl").write_text(json.dumps(tentativa("c9-p1-f2", [("down", "trocada", "on")])) + "\n", "utf-8")
        passos = [{"arquivo": "img/00.png", "nome": "Título", "deixa": "@start"}, {"arquivo": "img/01.png", "nome": "Uma", "deixa": "to Claude."}]
        (raiz / "mapa" / "img").mkdir(parents=True)
        for passo, borda in zip(passos, ((10, 10, 50, 20), (64, 36, 128, 72))):
            camada = Image.new("RGBA", (256, 144), (0, 0, 0, 0))
            camada.paste((255, 255, 255, 255), borda)
            camada.save(raiz / "mapa" / passo["arquivo"])
        (raiz / "mapa" / "p2-c9.html").write_text("<script>\nconst CENA = " + json.dumps({"chave": "p2-c9", "passos": passos}) + ";\n</script>", "utf-8")
        (raiz / "kit.json").write_text(json.dumps(base), "utf-8")
        return ["--saida", str(raiz / "saida"), "--treino", str(treino), "--mapa", str(raiz / "mapa"), "--kit", str(raiz / "kit.json"), "--quadros", str(raiz / "quadros")]

    def test_montar_escreve_a_pagina_os_dados_e_so_os_audios_dos_termos(self):
        base = {"bloco": "D", "treino": "https://treino/", "ritmo_ppm": 160, "focos": [], "classes": [{"n": 2, "nome": "Ligação", "como": "arco", "exemplo": "back_in"}], "cenas": [cena_do_kit(figura="mapa")]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            saida, erros = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erros):
                codigo = montar.main(self.pastas(raiz, base))
            self.assertEqual((codigo, erros.getvalue()), (0, ""))
            self.assertIn("cena 9: 1 pontos, 15 palavras, termos: down", saida.getvalue())
            feito = raiz / "saida"
            for nome in ("index.html", "faixa.html", "kit.js", "faixa.js", "marcas.js", "cobrir.js", "cobrir.json", "base.css", "mapa/cena-9.png", "fontes/" + montar.FONTES[0]):
                self.assertTrue((feito / nome).is_file(), nome)
            self.assertEqual(sorted(p.name for p in (feito / "voz").iterdir()), ["c9-p1-f2.mp3"])
            texto = (feito / "dados.js").read_text("utf-8")
            dados = json.loads(texto[len("window.KIT = ") : -2])
            self.assertEqual(dados["classes"][0]["exemplo"][1]["elo"], "")
            self.assertEqual(dados["cenas"][0]["termos"][0]["palavra"], "down")
            self.assertEqual(dados["cenas"][0]["ppm_modelo"], 225)
            self.assertEqual(dados["cenas"][0]["cobrir"][0], {"id": "c9-k1", "ponto": "c9-p1", "texto": "Back on the repo"})
            mapa = dados["cenas"][0]["mapa"]
            self.assertEqual((mapa["pagina"], mapa["inicio"], mapa["pecas"][0]["nome"], mapa["pecas"][0]["caixas"]), ("p2-c9.html", "Título", "Uma", [[480, 270, 480, 270]]))
            self.assertEqual(Image.open(feito / "mapa" / "cena-9.png").size, montar.TELA)
            lista = json.loads((feito / "cobrir.json").read_text("utf-8"))
            self.assertEqual(lista, {"bloco": "D", "cenas": [{"cena": 9, "titulo": "Run the skill", "cobrir": dados["cenas"][0]["cobrir"]}]})

    def test_kit_invalido_sai_com_1_e_diz_o_motivo(self):
        base = {"classes": [], "cenas": [cena_do_kit(linhas=["jus(t *now"])]}
        with tempfile.TemporaryDirectory() as pasta:
            erros = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(erros):
                codigo = montar.main(self.pastas(Path(pasta), base))
        self.assertEqual(codigo, 1)
        self.assertIn("kit não montado: ( sem )", erros.getvalue())


class BlocoD(unittest.TestCase):
    def linhas(self):
        return [l for c in KIT["cenas"] for p in c["pontos"] for f in p["frases"] for l in f["linhas"]]

    def test_quatro_cenas_e_sete_focos(self):
        self.assertEqual([c["cena"] for c in KIT["cenas"]], [9, 10, 11, 12])
        self.assertEqual(len(KIT["focos"]), 7)
        self.assertEqual([c["n"] for c in KIT["classes"]], list(range(1, 12)))

    def test_linha_da_faixa_tem_de_3_a_5_palavras_e_so_uma_tem_2(self):
        tamanhos = [len(marcas.palavras(marcas.linha(texto))) for texto in self.linhas()]
        self.assertEqual(set(tamanhos), {2, 3, 4, 5})
        self.assertEqual(tamanhos.count(2), 1)

    def test_o_texto_usa_as_onze_classes(self):
        usadas = set()
        for texto in self.linhas():
            usadas |= marcas.classes(marcas.linha(texto))
        self.assertEqual(usadas, set(range(2, 12)) - {6})
        simples = marcas.simples(self.linhas()).lower()
        for falada in ("gonna", "lemme", "'cause", "i'm", "it's"):
            self.assertIn(falada, simples)

    def test_as_formas_faladas_nao_ficam_por_extenso(self):
        faladas = [t for c in KIT["cenas"] for p in c["pontos"] for f in p["frases"] for t in f["linhas"]]
        deixas = [a for c in KIT["cenas"] for p in c["pontos"] for a in p["ancoras"]] + [i["texto"] for c in KIT["cenas"] for i in c["cobrir"]]
        simples = (marcas.simples(faladas) + " " + " ".join(deixas)).lower()
        escritas = r"\b(going to|want to|got to|let me|kind of|sort of|give me|don't know|out of|a lot of|i will|cannot)\b"
        self.assertIsNone(re.search(escritas, simples))
        for falada in ("wanna", "gimme"):
            self.assertIn(falada, simples)

    def test_cada_ponto_diz_onde_esta_o_rosto(self):
        rostos = [p["rosto"] for c in KIT["cenas"] for p in c["pontos"]]
        self.assertEqual(set(rostos), {"canto", "grande"})
        for c in KIT["cenas"]:
            for p in c["pontos"]:
                self.assertTrue(p["ancoras"] and p["faz"], p["id"])
                if p["rosto"] == "grande":
                    self.assertTrue(p.get("rosto_porque"), p["id"])

    def test_as_cenas_do_mapa_apontam_para_o_mapa_no_tldraw(self):
        self.assertEqual(KIT["mapas"], "http://192.0.2.10:8091/mapas-todas/tldraw/?tudo=1&foco=1")
        self.assertEqual([t for t, _ in KIT["mapa_teclas"]][:2], ["Alt+→", "Ctrl+."])
        self.assertIn("&reset=1", KIT["mapa_nota"])
        for n in (11, 12):
            cena = (montar.AQUI / f"cena_{n}.json").read_text("utf-8")
            self.assertIn("tldraw map", cena)
            self.assertIsNone(re.search(r"map page|\(F\)|or Home", cena), n)
        doze = (montar.AQUI / "cena_12.json").read_text("utf-8")
        for velho in ("frame 9/9", "seven times", "three times"):
            self.assertNotIn(velho, doze)
        self.assertIn("three empty boxes", doze)
        self.assertEqual(max(i["peca"] for p in KIT["cenas"][3]["pontos"] for f in p["frases"] for l in f["linhas"] for i in marcas.linha(l) if "peca" in i), 4)

    def test_cada_peca_marcada_existe_uma_vez_e_em_ordem(self):
        for c in KIT["cenas"]:
            pecas = [i["peca"] for p in c["pontos"] for f in p["frases"] for l in f["linhas"] for i in marcas.linha(l) if "peca" in i]
            self.assertEqual(pecas, list(range(1, len(pecas) + 1)), c["cena"])
            self.assertEqual(bool(pecas), c["figura"] == "mapa", c["cena"])


class TestRetroDaGravacao(unittest.TestCase):
    def web(self, nome):
        return (montar.AQUI / "web" / nome).read_text("utf-8")

    def test_a_tela_da_cena_diz_as_decisoes_da_retro(self):
        tela = self.web("kit.js")
        for frase in (
            "Shadow before recording",
            "~10 min in total · on the recording day",
            "It is not 2 min per scene and not a separate daily session.",
            "reading the floating strip under the camera",
            " before scene 1, record 10 s and check that the strip does not show and that your eyes stay on the camera.",
            "The articulation score is not per scene: it is one only, at the end of the session.",
            "You can switch passes in the middle of a scene, between two pauses, if it feels natural.",
            "Take tie-break: the most natural and spontaneous one",
        ):
            self.assertIn(frase, tela)

    def test_por_cena_so_o_esforco_e_o_resto_no_fim_da_sessao(self):
        perguntas = re.findall(r'\{ id: "(\w+)", nome: [^\n]*?(fim: true)? \},', self.web("kit.js"))
        self.assertEqual(perguntas, [("esforco", ""), ("eu", "fim: true")])
        pagina = self.web("index.html")
        self.assertLess(pagina.index('id="sessao"'), pagina.index('id="resumo"'))
        self.assertIn("one score only, for the whole session", pagina)
        self.assertIn("the most natural and spontaneous one", pagina)
        self.assertNotIn("is it me talking", self.web("faixa.js"))

    def test_o_kit_inteiro_esta_em_ingles(self):
        textos = {nome: self.web(nome) for nome in ("index.html", "kit.js")}
        textos["bloco_d.json"] = json.dumps(KIT, ensure_ascii=False)
        for nome, texto in textos.items():
            self.assertEqual(re.findall(r"[^\n\"<>]*[ãõçáéíóúâêôàªº][^\n\"<>]*", texto.replace("“Só eu”", "")), [], nome)
        self.assertIn('<html lang="en"', textos["index.html"])
        for cena in KIT["cenas"]:
            self.assertTrue(cena.get("tela"), cena["cena"])
            for ponto in cena["pontos"]:
                self.assertTrue(ponto.get("titulo") and ponto.get("ideia"), ponto["id"])
        self.assertEqual(prova({"origem": "gravacao", "ditos": ["sin"], "trocada": 8, "vezes": 8}), "practice log: heard as “sin” in 8 of 8")


if __name__ == "__main__":
    unittest.main()
