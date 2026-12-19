import contextlib
import io
import re
import unittest
from unittest import mock

from scripts.video import roteiro_cenas, roteiro_exemplo, roteiro_sintaxe, roteiro_trava

PASTA = "scripts/video/dados_de_teste/roteiro/"
ANTES, FINAL, TERMOS = (PASTA + n for n in ("cena-12-antes.json", "cena-12-final.json", "cena-12-termos.json"))
PADARIA = PASTA + "padaria-antes.json"


def cenas_de(*textos):
    return roteiro_cenas.do_roteiro({"cenas": {"1": {"nome": "Cena", "falas": [{"titulo": "t", "texto": " ".join(textos)}]}}})


def exemplos_de(*textos):
    return [a.regra for a in roteiro_exemplo.exemplos(cenas_de(*textos))]


def rodar(caminho, *extra):
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        codigo = roteiro_trava.main([caminho, "--termos", TERMOS, *extra])
    return codigo, saida.getvalue()


def regras_da_saida(texto):
    return [(m.group(1), m.group(2)) for m in (re.match(r"  (\S+): \[(\S+)\]", linha) for linha in texto.splitlines()) if m]


@unittest.skipUnless(roteiro_sintaxe.disponivel(), "sem spaCy: pip install -r scripts/video/requirements-montar.txt")
class ExemploConcreto(unittest.TestCase):
    def test_mutante_categoria_solta_como_exemplo_reprova_depois_de_cada_marca(self):
        for frase in (
            "Some code can't run in a test, like an AI model.",
            "Some code can't run in a test, such as the network.",
            "For example, the clock.",
            "For instance, an oven.",
            "Say, the network, the clock.",
            "Some steps can't be rushed, including the oven.",
        ):
            self.assertEqual(exemplos_de(frase), ["exemplo-concreto"], frase)

    def test_acao_com_efeito_real_passa_em_qualquer_tema(self):
        for frase in (
            "Some code can't run in a test, like sending an email or charging a card.",
            "Things like a database migration, an email going out, a credit card charge.",
            "Some steps can't be rushed, like waiting an hour or covering the bowl.",
            "It's like a factory.",
            "I like cake.",
            "Say hello.",
            "It touches the network.",
            "You can say, we call it a seam.",
        ):
            self.assertEqual(exemplos_de(frase), [], frase)

    def test_a_acusacao_diz_o_item_e_pede_a_acao(self):
        achado = roteiro_exemplo.exemplos(cenas_de("It can't run in a test, like the network."))[0]
        self.assertIn("the network", achado.detalhe)
        self.assertIn("charging a card", achado.detalhe)

    def test_lista_com_a_mesma_preposicao_repetida_e_exemplo_sem_marca(self):
        self.assertEqual(exemplos_de("It talks to the database, to the network, to the clock."), ["exemplo-concreto"])
        self.assertEqual(exemplos_de("It talks to the database and to the network."), [])

    def test_mutante_sem_o_substantivo_de_acao_a_migracao_reprova(self):
        self.assertEqual(exemplos_de("Some things can't be tested, like a database migration."), [])
        with mock.patch.object(roteiro_exemplo, "acoes", return_value=frozenset()), mock.patch.object(roteiro_exemplo, "SUFIXOS_DE_ACAO", ()):
            self.assertEqual(exemplos_de("Some things can't be tested, like a database migration."), ["exemplo-concreto"])

    def test_mutante_sem_o_verbo_na_frase_do_item_a_acao_reprova(self):
        with mock.patch.object(roteiro_exemplo, "e_acao", return_value=False):
            self.assertEqual(exemplos_de("It can't run, like sending an email."), [])
            self.assertEqual(exemplos_de("It can't run, like the network."), ["exemplo-concreto"])

    def test_a_frase_antiga_c12_p3_f1_reprova_e_a_final_passa(self):
        antiga = roteiro_exemplo.exemplos(roteiro_cenas.ler(ANTES))
        self.assertEqual([(a.onde, a.regra) for a in antiga], [("c12-p3-f1", "exemplo-concreto")])
        self.assertIn("the database, the network, the clock", antiga[0].detalhe)
        self.assertEqual(roteiro_exemplo.exemplos(roteiro_cenas.ler(FINAL)), [])

    def test_o_roteiro_de_outro_tema_padaria_reprova_e_a_final_passa(self):
        achados = roteiro_exemplo.exemplos(roteiro_cenas.ler(PADARIA))
        self.assertEqual([(a.onde, a.regra) for a in achados], [("c5-p3", "exemplo-concreto")])
        self.assertEqual(roteiro_exemplo.exemplos(roteiro_cenas.ler(PASTA + "padaria-final.json")), [])

    def test_nenhuma_palavra_do_tema_esta_no_codigo(self):
        with open(roteiro_exemplo.__file__, encoding="utf-8") as arquivo:
            codigo = arquivo.read().lower()
        for palavra in ("database", "network", "clock", "ai model", "llm"):
            self.assertNotIn(palavra, codigo.replace("(charging a card, sending an email, running a migration)", ""))


@unittest.skipUnless(roteiro_sintaxe.disponivel(), "sem spaCy: pip install -r scripts/video/requirements-montar.txt")
class ACena12DoDono(unittest.TestCase):
    def test_a_antiga_reprova_em_1_2_3_e_4_nas_frases_certas_e_so_a_do_mapa_e_firme(self):
        codigo, texto = rodar(ANTES)
        self.assertEqual(codigo, 1)
        antes, _, experimental = texto.partition("experimental: reprovaria")
        self.assertEqual(regras_da_saida(antes), [("c12-p2-f3", "posicao-no-mapa")])
        self.assertEqual(sorted(regras_da_saida(experimental)), sorted([("c12-p1-f4", "quem-faz"), ("c12-p2-f1", "quem-faz"), ("c12-p3-f1", "exemplo-concreto"), ("c12-p3-f2", "fecho-sem-o-proximo")]))

    def test_a_final_passa_em_todas(self):
        codigo, texto = rodar(FINAL)
        self.assertEqual(codigo, 0)
        self.assertTrue(texto.startswith("10 frases; 4 termos no glossário; ACUSAÇÕES: 0\n"))
        self.assertIn("sem --mapa: usando o mapa da série de código", texto)

    def test_o_passo_pode_vir_do_argumento_e_o_mapa_do_outro_arquivo(self):
        self.assertEqual(rodar(FINAL, "--passo", "2")[0], 0)
        codigo, texto = rodar(FINAL, "--passo", "5")
        self.assertEqual(codigo, 1)
        self.assertEqual({r for _o, r in regras_da_saida(texto)}, {"proximo-passo-errado"})

    def test_o_outro_tema_roda_com_o_mapa_dele(self):
        codigo, texto = rodar(PADARIA, "--mapa", PASTA + "padaria-mapa.json")
        self.assertEqual(codigo, 1)
        self.assertEqual(sorted(r for _o, r in regras_da_saida(texto.partition("experimental")[0])), ["posicao-no-mapa"])
        self.assertEqual(rodar(PASTA + "padaria-final.json", "--mapa", PASTA + "padaria-mapa.json")[0], 0)


if __name__ == "__main__":
    unittest.main()
