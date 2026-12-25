import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video import cli, voz, voz_congelar, voz_regras
from scripts.video.escrita import conferencia, leitura, medidas, passiva, tabela, vocabulario

LONGA = "The agent opens the folder and reads each file from top to bottom, and the owner waits for the list with a cup of coffee in the kitchen."
LONGA_PT = "O agente abre a pasta e lê cada arquivo do começo ao fim com muita calma, e o dono espera a lista pronta com um café na mesa da cozinha."
ENCAIXADA = "The file that the agent wrote is the one which breaks when you save."
ENCAIXADA_PT = "O arquivo que o agente escreveu é aquele que quebra quando você salva."


def regras_de(frase, idioma):
    return [a.regra for a in conferencia.conferir([leitura.Frase("linha 1", frase)], idioma).avisos]


def melhor(frase, idioma, regra):
    return next(a.melhor for a in conferencia.conferir([leitura.Frase("linha 1", frase)], idioma).avisos if a.regra == regra)


def rodar(argv):
    saida = io.StringIO()
    with mock.patch("os.nice"), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
        return cli.main(argv), saida.getvalue()


class FraseAtiva(unittest.TestCase):
    def test_passiva_com_quem_fez_ganha_a_versao_ativa(self):
        for idioma, frase, ativa in (
            ("en", "The test was written by the agent.", "The agent wrote the test."),
            ("en", "So they were checked by me yesterday.", "So I checked them yesterday."),
            ("pt", "O texto foi publicado pelo agente ontem.", "O agente publicou o texto ontem."),
            ("pt", "As notas foram escritas pelos donos.", "Os donos escreveram as notas."),
        ):
            with self.subTest(frase):
                self.assertEqual(melhor(frase, idioma, "ativa"), ativa)

    def test_passiva_sem_quem_fez_passa(self):
        for idioma, frase in (("en", "The file was deleted last night."), ("pt", "O arquivo foi apagado ontem à noite."), ("en", "It was done by hand."), ("en", "A photo is accepted by its type."), ("en", "The menu is followed by the panel."), ("pt", "O link foi aberto pelo celular.")):
            with self.subTest(frase):
                self.assertNotIn("ativa", regras_de(frase, idioma))

    def test_sem_conjugacao_segura_a_troca_diz_por_onde_comecar(self):
        self.assertEqual(melhor("O erro foi corrigido pela equipe.", "pt", "ativa"), "comece por quem faz: “A equipe …”")
        self.assertEqual(melhor("Every file is opened by the agent.", "en", "ativa"), "comece por quem faz: “The agent …”")


class FraseSimplesECurta(unittest.TestCase):
    def test_tres_oracoes_encaixadas_avisam_e_duas_passam(self):
        self.assertIn("simples", regras_de(ENCAIXADA, "en"))
        self.assertIn("simples", regras_de(ENCAIXADA_PT, "pt"))
        self.assertNotIn("simples", regras_de("The file that the agent wrote breaks when you save.", "en"))
        self.assertNotIn("simples", regras_de("O arquivo que o agente escreveu quebra quando você salva.", "pt"))

    def test_lista_de_oracoes_iguais_nao_e_encaixe(self):
        self.assertNotIn("simples", regras_de("Say what finished, what needs them, and what is next.", "en"))
        self.assertNotIn("simples", regras_de("Diga o que mudou, o que ficou e o que saiu.", "pt"))
        self.assertNotIn("simples", regras_de("Say what to keep, how to test and when to stop.", "en"))

    def test_porque_e_permitido(self):
        self.assertEqual(medidas.encaixes("Eu parei porque cansei, porque choveu e porque era tarde.", "pt"), [])
        self.assertEqual(medidas.encaixes("I stopped because it rained, because it was late.", "en"), [])

    def test_a_frase_no_limite_passa_e_uma_palavra_a_mais_avisa(self):
        limite = voz_regras.ESCRITA_PALAVRAS_POR_FRASE
        self.assertNotIn("curta", regras_de(" ".join(["go"] * limite), "en"))
        self.assertIn("curta", regras_de(" ".join(["go"] * (limite + 1)), "en"))

    def test_o_corte_usa_so_as_palavras_da_frase(self):
        for idioma, frase in (("en", LONGA), ("pt", LONGA_PT)):
            nova = melhor(frase, idioma, "curta")
            self.assertEqual(nova.count(". "), 1)
            self.assertLessEqual(set(re.findall(r"\w+", nova.lower())), set(re.findall(r"\w+", frase.lower())))

    def test_o_corte_nao_parte_enumeracao(self):
        self.assertIsNone(medidas.cortar("The setup needs three things: (1) it installs alone; (2) it mends itself; (3) it says why", "en"))

    def test_o_corte_nao_abre_parentese_nem_deixa_frase_telegrafica(self):
        self.assertIsNone(medidas.cortar("The agent reads the file (it is long; you know that already) today", "en"))
        self.assertIsNone(medidas.cortar("Open it, and you see the whole list of files in there", "en"))


class PalavraComum(unittest.TestCase):
    def test_troca_a_palavra_e_guarda_a_caixa(self):
        self.assertEqual(melhor("Utilize the tool in order to test.", "en", "comum"), "Use the tool to test.")
        self.assertEqual(melhor("Você precisa realizar o teste.", "pt", "comum"), "Você precisa fazer o teste.")

    def test_palavra_citada_nao_e_acusada(self):
        self.assertNotIn("comum", regras_de("Never write \"utilize\" in a post.", "en"))

    def test_palavra_comum_e_termo_tecnico_passam(self):
        self.assertNotIn("comum", regras_de("You use the interface to test the implementation.", "en"))
        self.assertNotIn("comum", regras_de("Você usa a interface para testar a extensão.", "pt"))

    def test_nenhuma_troca_traz_numero_urgencia_ou_promessa(self):
        from scripts.video.escrita import quatro_us
        for tabela_do_idioma in vocabulario.TROCAS.values():
            for velha, nova in tabela_do_idioma.items():
                self.assertEqual(quatro_us.invencoes(nova, velha), [], velha)


class IndiceDeLeitura(unittest.TestCase):
    def test_silabas(self):
        for idioma, casos in {"en": {"module": 2, "table": 2, "passed": 1, "wanted": 2}, "pt": {"história": 3, "situação": 4, "guia": 2, "não": 1}}.items():
            for palavra, esperado in casos.items():
                self.assertEqual(medidas.silabas(palavra, idioma), esperado, palavra)

    def test_a_formula_de_cada_idioma(self):
        self.assertAlmostEqual(medidas.nivel(["the cat sat"], "en"), 0.39 * 3 + 11.8 - 15.59)
        self.assertAlmostEqual(medidas.nivel(["a casa boa"], "pt"), 0.36 * 3 + 10.4 * 5 / 3 - 18)

    def test_texto_curto_nao_mostra_anos_de_escola(self):
        for vezes, aparece in ((1, False), (20, True)):
            resultado = conferencia.conferir([leitura.Frase("x", "You go up and see the cat now.")] * vezes, "en")
            self.assertEqual("anos de escola" in conferencia.linhas(resultado)[0], aparece)

    def test_texto_dificil_avisa_uma_vez_e_texto_facil_ou_pequeno_passa(self):
        dificil = [leitura.Frase(f"linha {n}", "Organizational implementation considerations necessitate comprehensive documentation.") for n in range(20)]
        avisos = [a for a in conferencia.conferir(dificil, "en").avisos if a.regra == "leitura"]
        self.assertEqual(len(avisos), 1)
        self.assertNotIn("leitura", [a.regra for a in conferencia.conferir(dificil[:3], "en").avisos])
        self.assertEqual(conferencia.conferir([leitura.Frase(f"linha {2 * n}", "You go up and see the cat now.") for n in range(20)], "en").avisos, [])


class Mutantes(unittest.TestCase):
    CASOS = {"ativa": ("The test was written by the agent.", "en"), "simples": (ENCAIXADA, "en"), "curta": (LONGA, "en"), "comum": ("Utilize the tool.", "en")}

    def test_mutante_cada_regra_desligada_deixa_o_caso_ruim_passar(self):
        for regra, (frase, idioma) in self.CASOS.items():
            with self.subTest(regra):
                self.assertIn(regra, regras_de(frase, idioma))
                outras = tuple(r for r in tabela.REGRAS if r.id != regra)
                avisos = conferencia.conferir([leitura.Frase("x", frase)], idioma, outras).avisos
                self.assertNotIn(regra, [a.regra for a in avisos])

    def test_mutante_limite_afrouxado_deixa_passar(self):
        with mock.patch.object(voz_regras, "ESCRITA_PALAVRAS_POR_FRASE", 99), mock.patch.object(voz_regras, "ESCRITA_ORACOES_ENCAIXADAS", 9):
            self.assertEqual(regras_de(LONGA, "en") + regras_de(ENCAIXADA, "en"), [])

    def test_mutante_passiva_sem_a_excecao_do_dono_acusaria_quem_nao_se_sabe(self):
        self.assertIsNone(passiva.achar("The file was deleted.", "en"))
        self.assertIsNotNone(passiva.achar("The file was deleted by the agent.", "en"))


class TabelaDeRegras(unittest.TestCase):
    def test_regra_nova_e_uma_entrada_a_mais(self):
        nova = tabela.Regra("grito", 6, "sem grito", "cansa", lambda frase, _idioma: [("grito", frase.lower())] if frase.isupper() else [])
        avisos = conferencia.conferir([leitura.Frase("x", "BUY IT")], "en", (*tabela.REGRAS, nova)).avisos
        self.assertEqual([(a.regra, a.melhor) for a in avisos], [("grito", "buy it")])

    def test_regra_desligada_diz_o_motivo_e_so_roda_com_todas(self):
        frase = [leitura.Frase("x", "The implementation is here.")]
        self.assertEqual(conferencia.conferir(frase, "en").avisos, [])
        self.assertEqual([a.regra for a in conferencia.conferir(frase, "en", todas=True).avisos], ["longa"])
        self.assertTrue(all(r.desligada for r in tabela.REGRAS if r.id == "longa"))


class RoteiroSemTeto(unittest.TestCase):
    def avisos(self, tipo, **opcoes):
        return [a.regra for a in conferencia.conferir([leitura.Frase("x", LONGA)], "en", tabela.do_tipo(tipo), **opcoes).avisos]

    def test_o_teto_de_palavras_vale_para_post_e_pagina_e_nao_para_roteiro(self):
        self.assertEqual([self.avisos(t) for t in ("post", "pagina", "roteiro")], [["curta"], ["curta"], []])
        self.assertEqual(self.avisos("roteiro", todas=True), ["curta"])

    def test_mutante_roteiro_com_teto_contraria_o_voto_do_dono(self):
        with mock.patch.object(tabela, "REGRAS", tuple(r._replace(desligada_no=()) for r in tabela.REGRAS)):
            self.assertEqual(self.avisos("roteiro"), ["curta"])

    def test_o_comando_nao_mostra_o_teto_no_roteiro(self):
        arquivo = str(Path(__file__).parents[1] / "dados_de_teste" / "roteiro" / "cena-12-final.json")
        self.assertNotIn("[curta]", rodar(["escrita", arquivo, "--tipo", "roteiro"])[1])
        self.assertIn("[curta]", rodar(["escrita", arquivo, "--tipo", "roteiro", "--todas"])[1])


class ExcecaoNaLinha(unittest.TestCase):
    def conferir(self, marca):
        return conferencia.do_texto(f"Fine.\n\n{LONGA} {marca}\n", "post")

    def test_com_motivo_aceita_e_mostra_o_motivo(self):
        resultado = self.conferir("<!-- escrita-ok curta: é citação -->")
        self.assertEqual(resultado.avisos, [])
        self.assertIn("aceito pela exceção: é citação", "\n".join(conferencia.linhas(resultado)))

    def test_sem_motivo_de_outra_regra_ou_com_nome_errado_nao_vale(self):
        self.assertEqual([a.regra for a in self.conferir("<!-- escrita-ok curta -->").avisos], ["curta", "excecao"])
        self.assertEqual([a.regra for a in self.conferir("<!-- escrita-ok ativa: outra -->").avisos], ["curta"])
        self.assertEqual([a.regra for a in self.conferir("<!-- escrita-ok crta: erro -->").avisos], ["curta", "excecao"])

    def test_no_ponto_do_roteiro(self):
        dados = {"cenas": {"1": {"nome": "Hook", "falas": [{"texto": LONGA, "escrita_ok": ["curta: ele fala assim"]}, {"texto": LONGA}]}}}
        resultado = conferencia.conferir(leitura.do_roteiro(dados))
        self.assertEqual([a.onde for a in resultado.avisos], ["c1-p2"])
        self.assertEqual([motivo for _a, motivo in resultado.aceitos], ["ele fala assim"])


class Leitura(unittest.TestCase):
    def test_markdown_pula_codigo_tabela_e_endereco_e_diz_a_linha(self):
        texto = "# Title here\n\n```\ncode is here.\n```\n| a | b |\n\n- One [link](http://x.y/z) and\n  more. Two is `x`.\n"
        self.assertEqual([(f.onde, f.texto) for f in leitura.do_texto(texto)], [("linha 1", "Title here"), ("linha 8", "One link and more."), ("linha 9", "Two is x.")])

    def test_post_nao_junta_linhas(self):
        self.assertEqual([f.texto for f in leitura.do_texto("One line\nTwo line", tipo="post")], ["One line", "Two line"])

    def test_html_le_so_o_que_a_pessoa_ve(self):
        texto = "<head><style>p{}</style></head><p>Oi <b>você</b>.</p>\n<script>x()</script><li>Um</li>"
        self.assertEqual([(f.onde, f.texto) for f in leitura.do_texto(texto, "html")], [("linha 1", "Oi você."), ("linha 2", "Um")])

    def test_html_link_no_meio_da_frase_nao_parte_a_frase(self):
        self.assertEqual([f.texto for f in leitura.do_texto('<p>Leia a <a href="/x">política</a> hoje.</p><nav><a>Um</a><a>Dois</a></nav>', "html")], ["Leia a política hoje.", "Um", "Dois"])

    def test_markdown_pula_endereco_de_rodape(self):
        self.assertEqual([f.texto for f in leitura.do_texto("Oi.\n[s1]: https://x.y/z\n")], ["Oi."])

    def test_idioma(self):
        self.assertEqual(medidas.idioma_do_texto(LONGA_PT), "pt")
        self.assertEqual(medidas.idioma_do_texto(LONGA), "en")


class Comando(unittest.TestCase):
    def test_avisa_com_a_frase_a_regra_o_porque_e_a_versao_melhor_e_sai_com_zero(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta, "post.txt")
            arquivo.write_text("The test was written by the agent.", encoding="utf-8")
            codigo, texto = rodar(["escrita", str(arquivo), "--tipo", "post"])
        self.assertEqual(codigo, 0)
        for parte in ("linha 1: [ativa]", "frase: The test was written by the agent.", "por quê: quem faz vem primeiro", "melhor: The agent wrote the test."):
            self.assertIn(parte, texto)

    def test_json_que_nao_e_roteiro_sai_com_dois(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta, "x.json")
            arquivo.write_text(json.dumps({"a": 1}), encoding="utf-8")
            codigo, texto = rodar(["escrita", str(arquivo), "--tipo", "roteiro"])
        self.assertEqual(codigo, 2)
        self.assertIn("não é roteiro", texto)

    def test_o_voz_mostra_os_avisos_sem_mudar_o_codigo_de_saida(self):
        roteiro = str(Path(__file__).parents[1] / "dados_de_teste" / "roteiro" / "padaria-final.json")
        codigo, texto = rodar(["voz", roteiro])
        with mock.patch.object(tabela, "REGRAS", ()), mock.patch.object(conferencia, "linhas", return_value=[]):
            sem_escrita, _texto = rodar(["voz", roteiro])
        self.assertIn("escrita: ", texto)
        self.assertEqual(codigo, sem_escrita)

    def test_escrita_ok_malformado_vira_aviso_e_nao_erro(self):
        for valor in (None, [1], 7, ["ele fala assim"]):
            with self.subTest(valor):
                avisos = conferencia.conferir(leitura.do_roteiro(self.mapa(valor)), "en").avisos
                self.assertIn("excecao", [a.regra for a in avisos])

    def test_escrita_ok_como_texto_solto_vale_como_uma_excecao(self):
        excecoes = leitura.do_roteiro(self.mapa("ativa: ele fala assim"))[0].excecoes
        self.assertEqual([(e.regra, e.motivo) for e in excecoes], [("ativa", "ele fala assim")])

    def test_o_voz_le_a_escrita_antes_de_congelar(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta, "mapa_fala.json")
            arquivo.write_text("[]", encoding="utf-8")
            with mock.patch.object(voz, "conferir"), mock.patch.object(voz_congelar, "aprovar") as aprovar, mock.patch.object(leitura, "do_roteiro", side_effect=TypeError), self.assertRaises(TypeError):
                rodar(["voz", str(arquivo), "--aprovar"])
        aprovar.assert_not_called()

    def test_mutante_roteiro_limpo_com_aviso_de_escrita_sai_com_zero(self):
        real = voz.conferir_roteiro

        def limpo(*argumentos):
            resultado = real(*argumentos)
            resultado.achados.clear()
            return resultado

        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(voz, "conferir_roteiro", limpo):
            arquivo = Path(pasta, "roteiro.json")
            arquivo.write_text(json.dumps(self.mapa(None)), encoding="utf-8")
            codigo, texto = rodar(["voz", str(arquivo)])
        self.assertIn("[excecao]", texto)
        self.assertEqual(codigo, 0)

    @staticmethod
    def mapa(escrita_ok):
        roteiro = json.loads((Path(__file__).parents[1] / "dados_de_teste" / "roteiro" / "padaria-final.json").read_text(encoding="utf-8"))
        ponto = next(iter(roteiro["cenas"].values()))["falas"][0]
        ponto["escrita_ok"] = escrita_ok
        return roteiro


class TrocaSegura(unittest.TestCase):
    def test_a_ativa_guarda_o_adverbio_ou_nao_reescreve(self):
        casos = (
            ("en", "The code was partially reviewed by the agent.", "The agent partially reviewed the code."),
            ("en", "The menu was barely tested by the agent.", "The agent barely tested the menu."),
            ("pt", "O código foi parcialmente revisado pelo agente.", "O agente revisou parcialmente o código."),
            ("pt", "Depois o arquivo foi apagado pelo agente.", "comece por quem faz: “O agente …”"),
            ("en", "No file was deleted by the agent.", "comece por quem faz: “The agent …”"),
        )
        for idioma, frase, esperada in casos:
            with self.subTest(frase):
                self.assertEqual(passiva.ativa(frase, idioma), esperada)

    def test_a_troca_de_palavra_nao_quebra_a_frase(self):
        casos = (
            ("en", "In addition to the tests, we ship docs.", "Besides the tests, we ship docs."),
            ("en", "It needs a sufficient amount of disk.", "It needs enough disk."),
            ("pt", "Começa aproximadamente às 10h.", "Começa por volta das 10h."),
        )
        for idioma, frase, esperada in casos:
            with self.subTest(frase):
                self.assertEqual(vocabulario.trocar(frase, idioma)[0], esperada)


if __name__ == "__main__":
    unittest.main()
