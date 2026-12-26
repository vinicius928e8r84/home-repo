import contextlib
import io
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from scripts.aprender import atualizada
from scripts.video import cli, voz, voz_regras
from scripts.video.escrita import conferencia, leitura, memoria, revisor, tabela

CASOS = {
    "uma-pessoa": ("roteiro", ("Do you guys test your code?", "Vocês testam o código?", "Hey guys, the bread is ready.", "What's up everyone, the bread is ready.", "Most of you burn it."), ("Do you test your code?", "A lot of people burn their bread.", "The timer keeps the bad guys out.", "Most people skip this step.", "O repositório pessoal fica fora.")),
    "detalhe": ("roteiro", ("It breaks in `oven-queue.js`, line 40.", "It calls bake() there."), ("It breaks in the part that lines up the bread.", "Write the recipe in AGENTS.md.")),
    "dois-pontos": ("roteiro", ("The oven has one job: baking.",), ("The oven has one job, and that's baking.", "The bell rings at 10:30.")),
    "nao-diria": ("post", ("The funny part, my cat ate the dough.", "One last warning, the tray is hot.", "Salt the water, it's that simple."), ("My cat ate the dough.", "And why does dough rise?")),
    "ao-vivo": ("roteiro", ("Let's make a pizza together.", "Vamos criar um forno agora."), ("This oven bakes any bread.", "Let's build on that idea.")),
    "relembrar": ("roteiro", ("Remember the recipe, where you mix, rest, shape, proof and bake?",), ("Remember the recipe?", "And remember, bread needs time, so a rushed loaf comes out flat.")),
    "email": ("roteiro", ("Drop your email here and I'll send you the recipe.", "Bota o seu email aqui embaixo."), ("You can grab the recipe under the video.",)),
    "comentario": ("post", ("Drop yours in the comments and we'll talk.", "Comment below."), ("Write your flour brand in the comments.", "Share that recipe in the comments, with the oven time.")),
    "quem-fez": ("post", ("The dough got put in a cold oven", "I had three trays removed by noon"), ("I had my sister put the tray back", "I put the dough in a cold oven", "The bread was burned.")),
    "pergunta-seca": ("post", ("My three neighbors with bread machines? Nope, all flat",), ("Can you freeze this dough? No, it cracks.", "My three neighbors make flat bread")),
    "fragmentos": ("post", ("The dough sits in the bowl. No lid. No towel.",), ("The dough sits in the bowl, without a lid or a towel.", "That's bread. Sounds good, right?")),
    "lado-da-tela": ("roteiro", ("The first tray rose, and on the right they went flat.", "Both sides burned the same loaf.", "The left side tells the hour."), ("The pan on the right is mine.",)),
    "ponto-final": ("post", ("I baked a loaf.",), ("I baked a loaf", "I use oven 6.3", "So I waited...", "Is it flat, or did I open it too soon?", "It came out flat. So I waited more")),
    "nunca-diria": ("post", ("Hey guys, the bread is ready", "This oven is a game-changer"), ("They baked it", "Today you bake")),
    "contracao": ("post", ("It does not work with my oven", "And you are late for the bread"), ("It doesn't work with my oven", "Look, there they are, 6 warm rolls", "Look, there they are, [N] warm rolls", "That's who they are")),
    "apresentacao": ("post", ("In this video you bake bread",), ("Today you bake bread",)),
    "termo-fixo": ("post", ("It bakes with my agent fleet",), ("It bakes with my software factory",)),
    "um-video-so": ("roteiro", ("Bread is done, end of this part.", "We knead the dough in this part.", "The yeast came up in the first part."), ("The bread is ready at the end.", "This part of the oven stays cold.", "The rolls go in this part of the oven.", "The first part of the loaf burned.", "The salt is in the last part of the recipe.")),
    "primeira-linha": ("post", ("My bakery sold 90 loaves today", "You can tell good bread by the crust", "You should never open the oven early", "Você precisa deixar a massa descansar"), ("How long did your oven sit empty today?", "Can you smell when your bread is done?", "I thought the baker was lying to you about the flour", "Você acha que o seu forno está quente")),
    "bloco": ("post", ("I baked a loaf\nIt came out flat\nSo I waited more",), ("I baked a loaf\nIt came out flat\n\nSo I waited more", "0:00 Start\n1:10 Dough\n2:20 Oven")),
}


def avisos(texto, tipo, regras=None):
    return [a.regra for a in conferencia.conferir(leitura.do_texto(texto, tipo=tipo), None, regras or tabela.do_tipo(tipo)).avisos]


class RegrasDasRevisoes(unittest.TestCase):
    def test_o_exemplo_ruim_avisa_e_o_bom_passa(self):
        for regra, (tipo, ruins, bons) in CASOS.items():
            for texto in ruins:
                with self.subTest(regra, ruim=texto):
                    self.assertEqual(avisos(texto, tipo).count(regra), 1)
            for texto in bons:
                with self.subTest(regra, bom=texto):
                    self.assertNotIn(regra, avisos(texto, tipo))

    def test_mutante_sem_a_regra_o_exemplo_ruim_passa(self):
        for regra, (tipo, ruins, _bons) in CASOS.items():
            outras = tuple(r for r in tabela.do_tipo(tipo) if r.id != regra)
            for texto in ruins:
                with self.subTest(regra, ruim=texto):
                    self.assertNotIn(regra, avisos(texto, tipo, outras))

    def test_mutante_limites_afrouxados_deixam_passar(self):
        for limite, regra in (("ESCRITA_RELEMBRAR_ATE", "relembrar"), ("ESCRITA_LINHAS_POR_BLOCO", "bloco")):
            tipo, ruins, _bons = CASOS[regra]
            with self.subTest(regra), mock.patch.object(voz_regras, limite, 99):
                self.assertNotIn(regra, avisos(ruins[0], tipo))

    def test_toda_regra_numerada_das_revisoes_tem_exemplo(self):
        self.assertEqual({r.id for r in tabela.REGRAS if r.numero >= 12} - set(memoria.DA_MEMORIA), set(CASOS))

    def test_a_voz_dele_vale_em_todo_tipo_de_texto_e_so_em_ingles(self):
        for regra in ("nunca-diria", "contracao", "apresentacao", "termo-fixo", "uma-pessoa"):
            for tipo in conferencia.TIPOS:
                with self.subTest(regra, tipo=tipo):
                    self.assertIn(regra, avisos(CASOS[regra][1][0], tipo))
        self.assertEqual([a.regra for a in conferencia.conferir([leitura.Frase("x", "O robust é um café")], "pt").avisos], [])

    def test_mutante_pergunta_e_adverbio_ficam_livres_em_todo_tipo_de_texto(self):
        ligadas = tuple(r._replace(desligada="") for r in tabela.REGRAS if r.id in ("pergunta", "adverbio"))
        for regra, texto in (("pergunta", "Is my oven broken, or is the flour old?"), ("adverbio", "It's really good, and it heats quickly")):
            for tipo in conferencia.TIPOS:
                with self.subTest(regra, tipo=tipo):
                    self.assertNotIn(regra, avisos(texto, tipo))
                    self.assertIn(regra, [a.regra for a in conferencia.conferir(leitura.do_texto(texto, tipo=tipo), "en", ligadas).avisos])

    def test_os_padroes_que_o_neon_le_nao_proibem_pergunta_nem_adverbio(self):
        padroes = revisor.PADROES.read_text(encoding="utf-8")
        self.assertIn("Pergunta e advérbio são livres", padroes)
        self.assertEqual([r for r in ("`escrita-pergunta`", "`escrita-adverbio`") if r in padroes], [])

    def test_mutante_a_descricao_pode_dizer_que_e_so_uma_parte(self):
        texto = "This is only part 1, and in this part you bake the bread. The next part is about the oven"
        ligada = tuple(r._replace(desligada_no=()) for r in tabela.REGRAS if r.id == "um-video-so")
        for tipo in ("post", "pagina"):
            self.assertNotIn("um-video-so", avisos(texto, tipo))
            self.assertIn("um-video-so", [a.regra for a in conferencia.conferir(leitura.do_texto(texto, tipo=tipo), "en", ligada).avisos])
        self.assertNotIn("um-video-so", [a.regra for a in conferencia.do_texto(texto, "pagina").avisos])

    def test_o_voz_nao_repete_o_aviso_que_ele_ja_da(self):
        dados = {"cenas": {"1": {"nome": "Hook", "falas": [{"texto": "It does not work with my agent fleet."}]}}}
        self.assertEqual([linha for linha in voz.da_escrita(dados) if "[contracao]" in linha or "[termo-fixo]" in linha], [])
        self.assertEqual({a.regra for a in conferencia.conferir(leitura.do_roteiro(dados), "en", tabela.do_tipo("roteiro")).avisos}, {"contracao", "termo-fixo"})

    def test_regra_so_da_fala_nao_vale_em_post_nem_em_pagina(self):
        for regra in ("detalhe", "dois-pontos", "ao-vivo", "email"):
            for tipo in ("post", "pagina"):
                with self.subTest(regra, tipo=tipo):
                    self.assertNotIn(regra, avisos(CASOS[regra][1][0], tipo))

    def test_bloco_ignora_frase_que_nao_diz_a_linha(self):
        frases = [leitura.Frase(f"c1-p{n}", "I baked a loaf") for n in range(4)]
        self.assertEqual([a for a in conferencia.conferir(frases, "en", tabela.do_tipo("post")).avisos if a.regra == "bloco"], [])


class SoAFala(unittest.TestCase):
    ROTEIRO = """# Forno: o plano

### Scene (Cena)

**Tela**

Desenho: um forno aberto.

**Fala**

- The oven has one job, and that's baking.  
  *O forno tem um trabalho: assar.*
- It bakes one thing: bread.  
  *Ele assa uma coisa só.*

**Fazer**

Abra `oven-queue.js`.

**Ponte**

- Let's open your oven.  
  *Vamos abrir.*
"""

    def test_so_a_fala_em_ingles_e_lida_na_linha_certa(self):
        frases = leitura.do_texto(self.ROTEIRO, tipo="roteiro")
        self.assertEqual([(f.onde, f.texto) for f in frases], [("linha 11", "The oven has one job, and that's baking."), ("linha 13", "It bakes one thing: bread."), ("linha 22", "Let's open your oven.")])
        self.assertEqual(avisos(self.ROTEIRO, "roteiro"), ["dois-pontos"])

    def test_mutante_sem_o_filtro_a_tela_e_a_traducao_acusam(self):
        with mock.patch.object(leitura, "so_a_fala", lambda texto: texto):
            self.assertGreater(len(avisos(self.ROTEIRO, "roteiro")), 1)

    def test_roteiro_sem_secao_de_fala_e_lido_inteiro(self):
        self.assertEqual([f.texto for f in leitura.do_texto("# Bread\n\nIt bakes.", tipo="roteiro")], ["Bread", "It bakes."])


class VozDeHoje(unittest.TestCase):
    AGORA = datetime(2026, 12, 25, 15, 0, tzinfo=UTC)

    def conferir(self, quando):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "voz").mkdir()
            Path(pasta, "fuso.txt").write_text("America/Fortaleza", encoding="utf-8")
            if quando:
                boa = {"boa": {"quando": quando, "fontes": {}, "regras_mudadas": 0}}
                Path(pasta, "voz", "atualizada.json").write_text(json.dumps(boa), encoding="utf-8")
            return atualizada.conferir(Path(pasta), self.AGORA)

    def test_de_hoje_passa_de_ontem_e_nunca_avisam_com_a_data(self):
        self.assertTrue(self.conferir("2026-12-25T06:00-03:00")[0])
        certo, frase = self.conferir("2026-12-24T23:59-03:00")
        self.assertFalse(certo)
        self.assertIn("24/12 às 23:59", frase)
        self.assertFalse(self.conferir(None)[0])

    def rodar(self, argv, **resposta):
        saida = io.StringIO()
        with mock.patch("os.nice"), mock.patch.object(atualizada, "conferir", **resposta), contextlib.redirect_stdout(saida):
            return cli.main(argv), saida.getvalue()

    def test_o_escrita_mostra_a_data_e_nunca_barra(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta, "post.txt")
            arquivo.write_text("I baked a loaf", encoding="utf-8")
            argv = ["escrita", str(arquivo), "--tipo", "post", "--so-codigo"]
            codigo, texto = self.rodar(argv, return_value=(False, "Voz desatualizada: teste."))
            self.assertEqual((codigo, texto.splitlines()[-1]), (0, "Voz desatualizada: teste."))
            codigo, texto = self.rodar(argv, side_effect=ValueError)
            self.assertEqual(codigo, 0)
            self.assertIn("não deu para ler a data", texto)

    def test_voz_hoje_sai_com_um_quando_nao_e_de_hoje(self):
        for certo, esperado in ((True, 0), (False, 1)):
            self.assertEqual(self.rodar(["voz-hoje"], return_value=(certo, "x"))[0], esperado)
