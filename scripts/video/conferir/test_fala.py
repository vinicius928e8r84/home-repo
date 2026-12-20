import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import fala, ouvidos, uma_linha
    from scripts.video.conferir.base import Relatorio
    from scripts.video.montar import padrao

ASS = """[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 1,0:00:00.50,0:00:03.50,Cena,,0,0,0,,{\\fad(200,300)}01  ·  WHAT IT IS
Dialogue: 0,0:00:00.00,0:00:02.30,Fala960,,0,0,0,,{\\fad(80,60)}I built {\\1c&H0038CCFA&}three{\\1c&H00FFFFFF&} tools\\Nin public,
Dialogue: 0,0:00:02.30,0:00:03.00,Fala960,,0,0,0,,{\\fad(80,60)}and shipped one 12
"""


def palavras(texto, t0=0.0, passo=0.4):
    return [{"palavra": w, "inicio": t0 + i * passo, "fim": t0 + i * passo + 0.3} for i, w in enumerate(texto.split())]


@exige_numpy
class Texto(unittest.TestCase):
    def test_repeticao_de_sete_palavras_e_achada(self):
        ouvido = {"palavras": palavras("so the map shows every step you take now. later the map shows every step you take now again")}
        self.assertEqual(len(fala.repetidos(ouvido)), 1)
        self.assertEqual(fala.repetidos({"palavras": palavras("one two three four five six seven eight")}), [])

    def test_semelhanca_da_legenda_com_a_fala(self):
        pal = palavras("I built three tools in public")
        self.assertGreater(fala.semelhanca("I built three tools in public", pal, 0, 3), 0.95)
        self.assertLess(fala.semelhanca("completely different words here", pal, 0, 3), 0.3)

    def test_anuncio_de_tomada_sobrando_reprova(self):
        c = SimpleNamespace(rel=Relatorio())
        fala.conferir_denso(c, {"palavras": palavras("a b c"), "ditas": 5})
        self.assertEqual(c.rel.itens[1]["estado"], "falha")


@exige_numpy
class Legenda(unittest.TestCase):
    def conferir(self, ass, ouvido):
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "l.ass"
            arq.write_text(ass, encoding="utf-8")
            c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(pd=padrao.carregar()))
            return c, fala.conferir_legenda(c, ouvido, arq)

    def test_le_so_os_blocos_de_fala(self):
        c, blocos = self.conferir(ASS, {"palavras": palavras("I built three tools in public and shipped one twelve")})
        self.assertEqual(len(blocos), 2)
        estados = {i["nome"]: i["estado"] for i in c.rel.itens}
        self.assertEqual(estados["5 legenda em uma linha só, dentro da largura livre"], "falha")
        self.assertEqual(estados["5 legenda com 1,1 s na tela, ou 0,8 s sem pausa depois"], "falha")
        self.assertEqual(estados["5 número em destaque na legenda"], "falha")

    def test_texto_diferente_da_fala_reprova(self):
        c, _ = self.conferir(ASS, {"palavras": palavras("nothing like that at all today friends")})
        self.assertEqual({i["nome"]: i["estado"] for i in c.rel.itens}["legenda igual à fala, palavra por palavra"], "falha")


@exige_numpy
class LegendaCaneta(unittest.TestCase):
    def blocos(self, *linhas):
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "l.ass"
            arq.write_text("[Events]\n" + "\n".join(f"Dialogue: 0,{a},{b},{e},,0,0,0,,{t}" for a, b, e, t in linhas) + "\n", encoding="utf-8")
            return [(round(b["ini"], 2), round(b["fim"], 2), b["puro"]) for b in fala.blocos_da_legenda(arq)]

    def test_o_mesmo_bloco_pintado_palavra_a_palavra_vira_um_so(self):
        vistos = self.blocos(("0:00:01.00", "0:00:01.40", "Fala800", "{\\1c&H0038CCFA&}An{\\1c&H00FFFFFF&} agent"),
                             ("0:00:01.40", "0:00:01.90", "Fala800", "An {\\1c&H0038CCFA&}agent"),
                             ("0:00:01.90", "0:00:02.50", "Fala800", "Next one"))
        self.assertEqual(vistos, [(1.0, 1.9, "An agent"), (1.9, 2.5, "Next one")])

    def test_vao_estilo_diferente_ou_rodape_nao_juntam(self):
        vistos = self.blocos(("0:00:01.00", "0:00:01.40", "Fala800", "An agent"),
                             ("0:00:01.42", "0:00:01.90", "Fala800", "An agent"),
                             ("0:00:01.90", "0:00:02.30", "FalaTela", "An agent"),
                             ("0:00:03.00", "0:00:04.00", "Rodape", "01 · HOOK"),
                             ("0:00:04.00", "0:00:05.00", "Rodape", "01 · HOOK"))
        self.assertEqual(len(vistos), 5)


ESTILOS = """[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Fala960,Noto Sans ExtraBold,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,0,0,1,4.5,2,2,60,60,58,1
Style: FalaTela,Noto Sans ExtraBold,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,0,0,1,4.5,2,2,0,0,58,1
Style: Fala800,Noto Sans ExtraBold,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,0,0,1,4.5,2,2,60,380,58,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass_de(*blocos):
    linhas = [f"Dialogue: 0,{ini},{fim},{estilo},,0,0,0,,{{\\fad(80,60)}}{texto}" for ini, fim, estilo, texto in blocos]
    return ESTILOS + "\n".join(linhas) + "\n"


@exige_numpy
class LegendaEmUmaLinha(unittest.TestCase):
    PEDIDO = ("0:00:23.16", "0:00:25.00", "Fala960", "to be in place before you can turn one on.")
    CURTO = ("0:00:30.00", "0:00:31.50", "Fala960", "Then I will show you")

    def achados(self, *blocos):
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "l.ass"
            arq.write_text(ass_de(*blocos), encoding="utf-8")
            pd = padrao.carregar()
            lidos = [b for b in fala.blocos_da_legenda(arq) if b["estilo"].startswith("Fala")]
            return uma_linha.forma_dos_blocos(lidos, uma_linha.margens_dos_estilos(arq), pd), uma_linha.tempo_dos_blocos(lidos)

    def test_blocos_em_uma_linha_e_dentro_da_largura_passam(self):
        self.assertEqual(self.achados(self.PEDIDO, self.CURTO), ([], []))

    def test_quebra_dentro_do_bloco_reprova_dizendo_bloco_e_tempo(self):
        quebrado = self.PEDIDO[:3] + ("to be in place before\\Nyou can turn one on.",)
        forma, _ = self.achados(quebrado, self.CURTO)
        self.assertEqual(len(forma), 1)
        self.assertIn("bloco de 00:23.16: 2 linhas", forma[0])
        self.assertIn("to be in place before / you can turn one on.", forma[0])

    def test_bloco_mais_largo_que_a_largura_livre_reprova(self):
        longo = self.PEDIDO[:3] + ("to be in place before you can turn one on, and then the whole factory starts up by itself, every single time we ask it, and then it keeps going on and on",)
        forma, _ = self.achados(longo)
        self.assertEqual(len(forma), 1)
        self.assertRegex(forma[0], r"bloco de 00:23.16: linha de \d+ px e a largura livre é 1800 px")

    def test_a_largura_livre_vem_do_estilo_do_bloco(self):
        meio = self.PEDIDO[:2] + ("Fala800", "to be in place before you can turn one on, and then the whole factory starts up by itself, ok yes and then it keeps going on")
        igual = meio[:2] + ("Fala960",) + meio[3:]
        self.assertEqual(self.achados(igual)[0], [])
        forma, _ = self.achados(meio)
        self.assertIn("a largura livre é 1480 px", forma[0])

    def test_o_teto_de_1800_px_vale_mesmo_com_o_estilo_sem_margem(self):
        larga = self.PEDIDO[:2] + ("FalaTela", "to be in place before you can turn one on, and then the whole factory starts up by itself, every single time we ask it, and then it keeps going on and on")
        forma, _ = self.achados(larga)
        self.assertEqual(len(forma), 1)
        self.assertIn("a largura livre é 1800 px", forma[0])

    def test_bloco_abaixo_do_piso_de_0_8_s_reprova(self):
        curto = ("0:00:30.00", "0:00:30.60", "Fala960", "Then I will show you")
        _, tempo = self.achados(curto, ("0:00:30.60", "0:00:32.00", "Fala960", "how it works"))
        self.assertEqual(len(tempo), 1)
        self.assertIn("bloco de 00:30.00: 0.60 s na tela, abaixo do piso de 0.8 s", tempo[0])

    def test_sem_pausa_o_piso_cai_para_0_8_s_e_com_pausa_vale_1_1_s(self):
        seguido = ("0:00:30.00", "0:00:30.90", "Fala960", "Then I will show you")
        proximo = ("0:00:30.90", "0:00:32.50", "Fala960", "how it works")
        self.assertEqual(self.achados(seguido, proximo)[1], [])
        _, tempo = self.achados(seguido, ("0:00:33.00", "0:00:34.50") + proximo[2:])
        self.assertEqual(len(tempo), 1)
        self.assertIn("bloco de 00:30.00: 0.90 s na tela com pausa depois", tempo[0])


@exige_numpy
class Trechos(unittest.TestCase):
    def test_dez_trechos_com_as_piores_primeiro(self):
        frases = [{"frase": f"f{i}", "inicio": i * 10.0, "fim": i * 10.0 + 4, "cor": "vermelha" if i == 7 else "verde", "pontos": 5 if i == 7 else 0, "pontos_por_medida": {}} for i in range(30)]
        escolhidos = ouvidos.escolher_trechos({"frases": frases, "palavras": palavras("a b c")}, 300.0)
        self.assertEqual(len(escolhidos), 10)
        self.assertIn("f7", [f["frase"] for f in escolhidos])
        self.assertEqual(escolhidos, sorted(escolhidos, key=lambda f: f["inicio"]))

    def test_sem_mapa_espalha_pelo_video(self):
        pal = palavras(" ".join(["w"] * 200), passo=1.0)
        escolhidos = ouvidos.escolher_trechos({"frases": [], "palavras": pal}, 200.0)
        self.assertEqual(len(escolhidos), 10)


@exige_numpy
class Frases(unittest.TestCase):
    TRECHOS = [{"cena": 1, "t0": 0.0, "t1": 8.0}, {"cena": 2, "t0": 8.0, "t1": 16.0}]

    def conferir(self, cena1, cena2, avisadas=()):
        P = SimpleNamespace(cfg={"cobertura_minima": 0.6}, pd=SimpleNamespace(regras=SimpleNamespace(cobertura_minima=0.6, janela_minima=8, janela_por_palavra=1.5)))
        c = SimpleNamespace(parte=P, rel=Relatorio())
        frases = [(1, "t", "The factory keeps working while you sleep."), (2, "t", "Brakes matter more than prompts here.")]
        ouvido = {"palavras": palavras(cena1, 0.0) + palavras(cena2, 8.0)}
        with mock.patch.object(fala, "frases_do_roteiro", return_value=frases), mock.patch.object(fala, "trechos_no_video", return_value=self.TRECHOS), \
                mock.patch.object(fala, "regra_frases", return_value=([], list(avisadas), [])):
            fala.conferir_frases(c, ouvido)
        return c.rel.itens

    def test_frase_dita_com_erro_de_transcricao_ainda_conta(self):
        itens = self.conferir("the factory keeps working while you sleep", "brakes matter more than prompts here")
        self.assertEqual([i["estado"] for i in itens], ["ok", "ok"])

    def test_frase_que_some_do_video_reprova(self):
        itens = self.conferir("the factory keeps working while you sleep", "and that is all")
        self.assertEqual(itens[0]["estado"], "falha")
        self.assertIn("cena 2", itens[0]["detalhes"][0])

    def test_frase_dita_so_na_cena_vizinha_reprova(self):
        itens = self.conferir("the factory keeps working while you sleep brakes matter more than prompts here", "and that is all")
        self.assertEqual(itens[0]["estado"], "falha")
        self.assertIn("cena 2", itens[0]["detalhes"][0])

    def test_frase_que_perde_o_final_reprova_mesmo_com_o_resto_da_cena_por_perto(self):
        longa = SimpleNamespace(cfg={}, pd=SimpleNamespace(regras=SimpleNamespace(cobertura_minima=0.6)))
        frases = [(1, "t", "An accelerator with no brakes is a slop cannon: a lot of bad code, very fast.")]
        dito = "an accelerator with no brakes is just a super slop cannon machine you know " + "so on we go with other things " * 3 + "bad code very fast"
        c = SimpleNamespace(parte=longa, rel=Relatorio())
        with mock.patch.object(fala, "frases_do_roteiro", return_value=frases), mock.patch.object(fala, "trechos_no_video", return_value=[{"cena": 1, "t0": 0.0, "t1": 20.0}]), \
                mock.patch.object(fala, "regra_frases", return_value=([], [], [])):
            fala.conferir_frases(c, {"palavras": palavras(dito)})
        self.assertEqual(c.rel.itens[0]["estado"], "falha")

    def test_frase_com_palavras_de_fora_da_cena_nao_chega_a_60_por_cento(self):
        itens = self.conferir("the factory keeps working while you sleep brakes matter", "more than here")
        self.assertEqual(itens[0]["estado"], "falha")

    def test_frase_dita_mais_de_1_s_depois_da_cena_dela_reprova(self):
        ouvido = {"palavras": palavras("the factory keeps working while you sleep", 9.2, 0.05)}
        c = SimpleNamespace(parte=SimpleNamespace(cfg={"cobertura_minima": 0.6}, pd=SimpleNamespace(regras=SimpleNamespace(cobertura_minima=0.6))), rel=Relatorio())
        frases = [(1, "t", "The factory keeps working while you sleep.")]
        with mock.patch.object(fala, "frases_do_roteiro", return_value=frases), mock.patch.object(fala, "trechos_no_video", return_value=self.TRECHOS), \
                mock.patch.object(fala, "regra_frases", return_value=([], [], [])):
            fala.conferir_frases(c, ouvido)
        self.assertEqual(c.rel.itens[0]["estado"], "falha")

    def test_cena_sem_nenhum_trecho_reprova_a_frase(self):
        with mock.patch.object(Frases, "TRECHOS", [{"cena": 1, "t0": 0.0, "t1": 8.0}]):
            itens = self.conferir("the factory keeps working while you sleep", "brakes matter more than prompts here")
        self.assertEqual(itens[0]["estado"], "falha")

    def test_frase_que_o_montar_ja_avisou_vira_aviso(self):
        itens = self.conferir("the factory keeps working while you sleep", "and that is all", ["cena 2, “Brakes matter more than prompts here.”: no corte só 0%"])
        self.assertEqual([i["estado"] for i in itens], ["ok", "aviso"])

    def test_frase_ja_avisada_que_some_de_vez_do_video_reprova(self):
        aviso = "cena 2, “Brakes matter more than prompts here.”: no corte só 60% das palavras-chave"
        itens = self.conferir("the factory keeps working while you sleep", "and that is all", [aviso])
        self.assertEqual(itens[0]["estado"], "falha")

    def test_frase_ja_avisada_que_perde_mais_do_que_o_montar_viu_reprova(self):
        aviso = "cena 2, “Brakes matter more than prompts here.”: no corte só 80% das palavras-chave"
        itens = self.conferir("the factory keeps working while you sleep", "brakes and that is all", [aviso])
        self.assertEqual(itens[0]["estado"], "falha")


@exige_numpy
class LegendaDoPlano(unittest.TestCase):
    def conferir(self, feitos):
        pedidos = [{"ini": 1.0, "puro": "I built three / tools"}, {"ini": 3.0, "puro": "and shipped one"}]
        c = SimpleNamespace(parte=object(), rel=Relatorio())
        with mock.patch.object(fala, "blocos_do_plano", return_value=pedidos):
            fala.legenda_do_plano(c, feitos)
        return c.rel.itens[0]

    def test_texto_e_tempo_iguais_passam_com_etiquetas_de_cor(self):
        feitos = [{"ini": 1.0, "texto": "I {\\1c&H0038CCFA&}built{\\1c&H00FFFFFF&} three\\Ntools"}, {"ini": 3.02, "texto": "and shipped one"}]
        self.assertEqual(self.conferir(feitos)["estado"], "ok")

    def test_palavra_trocada_e_bloco_fora_do_tempo_reprovam(self):
        feitos = [{"ini": 1.0, "texto": "I built tree tools"}, {"ini": 3.5, "texto": "and shipped one"}]
        self.assertEqual(len(self.conferir(feitos)["detalhes"]), 2)
